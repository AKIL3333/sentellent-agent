from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from contextlib import asynccontextmanager
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from database import init_db, get_db
from agent import ContextualAgent
from memory import MemoryManager
from google_client import GmailClient, CalendarClient

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager for the application."""
    # Startup
    await init_db()
    yield
    # Shutdown
    pass


app = FastAPI(
    title=settings.app_name,
    description="A contextual AI assistant that learns and remembers user preferences",
    version="1.0.0",
    lifespan=lifespan,
)

# Configure CORS - Allow all origins for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request/Response Models
class ChatRequest(BaseModel):
    """Request model for chat endpoint."""
    message: str
    user_id: Optional[str] = "default_user"
    access_token: Optional[str] = None  # OAuth token for Gmail access


class ChatResponse(BaseModel):
    """Response model for chat endpoint."""
    response: str
    extracted_preferences: List[Dict[str, Any]]
    detected_dates: List[Dict[str, Any]] = []
    action_type: Optional[str] = None
    data: Optional[Dict[str, Any]] = None


class MemoryRequest(BaseModel):
    """Request model for storing memory."""
    user_id: str
    key: str
    value: str
    category: Optional[str] = "preference"


class HealthResponse(BaseModel):
    """Response model for health check."""
    status: str
    app_name: str
    version: str


class UserContextResponse(BaseModel):
    """Response model for user context."""
    memories: List[Dict[str, Any]]
    recent_chat_history: List[Dict[str, str]]


class EmailSummary(BaseModel):
    """Model for email summary."""
    id: str
    subject: str
    sender: str
    snippet: str
    date: str


class GmailResponse(BaseModel):
    """Response model for Gmail endpoint."""
    emails: List[EmailSummary]
    count: int


# Endpoints
@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    return HealthResponse(
        status="healthy",
        app_name=settings.app_name,
        version="1.0.0"
    )


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "Welcome to Sentellent Agent API",
        "docs": "/docs",
        "health": "/health"
    }


@app.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Main chat endpoint for interacting with the AI assistant.

    The agent will:
    1. Extract any preferences from the user's message
    2. Store them in memory
    3. Use stored memories to generate a contextual response
    4. If access_token provided and user asks about inbox, fetch and analyze emails
    """
    try:
        agent = ContextualAgent(db, access_token=request.access_token)
        result = await agent.chat(request.user_id, request.message)

        return ChatResponse(
            response=result["response"],
            extracted_preferences=result.get("extracted_preferences", []),
            detected_dates=result.get("detected_dates", []),
            action_type=result.get("action_type"),
            data=result.get("data")
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/context/{user_id}", response_model=UserContextResponse)
async def get_user_context(
    user_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get all stored context (memories and chat history) for a user."""
    try:
        agent = ContextualAgent(db)
        context = await agent.get_user_context(user_id)

        return UserContextResponse(
            memories=context["memories"],
            recent_chat_history=context["recent_chat_history"]
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/memory")
async def store_memory(
    request: MemoryRequest,
    db: AsyncSession = Depends(get_db)
):
    """Manually store a memory for a user."""
    try:
        memory_manager = MemoryManager(db)
        memory = await memory_manager.store_memory(
            request.user_id,
            request.key,
            request.value,
            request.category
        )
        return {
            "status": "success",
            "message": f"Memory stored: {request.key}",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/memory/{user_id}")
async def get_memories(
    user_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get all memories for a user."""
    try:
        memory_manager = MemoryManager(db)
        memories = await memory_manager.get_all_memories(user_id)
        return {"memories": memories}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/memory/{user_id}/{key}")
async def delete_memory(
    user_id: str,
    key: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a specific memory for a user."""
    try:
        memory_manager = MemoryManager(db)
        deleted = await memory_manager.delete_memory(user_id, key)
        if deleted:
            return {"status": "success", "message": f"Memory '{key}' deleted"}
        else:
            raise HTTPException(status_code=404, detail="Memory not found")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# Gmail Endpoints
@app.get("/gmail/recent", response_model=GmailResponse)
async def get_recent_emails(
    max_results: int = 10,
    authorization: Optional[str] = Header(None)
):
    """
    Fetch recent emails from user's Gmail inbox.

    Requires OAuth access token in Authorization header.
    Format: "Bearer <access_token>"
    """
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Authorization header required. Format: Bearer <access_token>"
        )

    # Extract token from "Bearer <token>" format
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Invalid authorization format. Use: Bearer <access_token>"
        )

    access_token = parts[1]

    try:
        gmail_client = GmailClient(access_token)
        emails = await gmail_client.get_recent_emails(max_results=max_results)

        return GmailResponse(
            emails=[
                EmailSummary(
                    id=email['id'],
                    subject=email['subject'],
                    sender=email['sender'],
                    snippet=email['snippet'],
                    date=email['date']
                )
                for email in emails
            ],
            count=len(emails)
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gmail API error: {str(e)}")


@app.get("/gmail/email/{message_id}")
async def get_email_content(
    message_id: str,
    authorization: Optional[str] = Header(None)
):
    """
    Get full content of a specific email.

    Requires OAuth access token in Authorization header.
    """
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Authorization header required"
        )

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Invalid authorization format"
        )

    access_token = parts[1]

    try:
        gmail_client = GmailClient(access_token)
        email = await gmail_client.get_email_content(message_id)
        return email
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gmail API error: {str(e)}")


# Calendar Endpoints
class CalendarEvent(BaseModel):
    """Model for calendar event."""
    id: str
    summary: str
    start: str
    end: str
    all_day: bool
    location: Optional[str] = ""


class CalendarResponse(BaseModel):
    """Response model for Calendar endpoint."""
    events: List[CalendarEvent]
    count: int


@app.get("/calendar/upcoming", response_model=CalendarResponse)
async def get_upcoming_events(
    hours: int = 48,
    max_results: int = 10,
    authorization: Optional[str] = Header(None)
):
    """
    Fetch upcoming calendar events.

    Args:
        hours: Number of hours to look ahead (default 48)
        max_results: Maximum events to return (default 10)

    Requires OAuth access token in Authorization header.
    Format: "Bearer <access_token>"
    """
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Authorization header required. Format: Bearer <access_token>"
        )

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Invalid authorization format. Use: Bearer <access_token>"
        )

    access_token = parts[1]

    try:
        calendar_client = CalendarClient(access_token)
        events = await calendar_client.get_upcoming_events(hours=hours, max_results=max_results)

        return CalendarResponse(
            events=[
                CalendarEvent(
                    id=event['id'],
                    summary=event['summary'],
                    start=event['start'],
                    end=event['end'],
                    all_day=event['all_day'],
                    location=event.get('location', '')
                )
                for event in events
            ],
            count=len(events)
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Calendar API error: {str(e)}")


@app.get("/calendar/date/{date_str}")
async def get_events_for_date(
    date_str: str,
    authorization: Optional[str] = Header(None)
):
    """
    Get calendar events for a specific date.

    Args:
        date_str: Natural language date (e.g., "tomorrow", "next monday")

    Requires OAuth access token in Authorization header.
    """
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Authorization header required"
        )

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Invalid authorization format"
        )

    access_token = parts[1]

    try:
        calendar_client = CalendarClient(access_token)
        events = await calendar_client.get_events_for_date(date_str)

        return {
            "date_query": date_str,
            "events": events,
            "count": len(events)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Calendar API error: {str(e)}")


# Email Send/Draft Endpoints
class SendEmailRequest(BaseModel):
    """Request model for sending email."""
    user_id: str
    access_token: str
    to: str
    subject: str
    body: str


class CreateDraftRequest(BaseModel):
    """Request model for creating draft."""
    user_id: str
    access_token: str
    to: str
    subject: str
    body: str


class CreateEventRequest(BaseModel):
    """Request model for creating calendar event."""
    user_id: str
    access_token: str
    title: str
    date: str
    time: str
    duration_minutes: int = 60
    description: str = ""


@app.post("/email/send")
async def send_email(request: SendEmailRequest):
    """
    Send an email via Gmail.
    """
    try:
        gmail_client = GmailClient(request.access_token)
        result = await gmail_client.send_email(
            to=request.to,
            subject=request.subject,
            body=request.body
        )
        return {
            "status": "success",
            "message": f"Email sent to {request.to}",
            "data": result
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to send email: {str(e)}")


@app.post("/email/draft")
async def create_email_draft(request: CreateDraftRequest):
    """
    Create an email draft in Gmail.
    """
    try:
        gmail_client = GmailClient(request.access_token)
        result = await gmail_client.create_draft(
            to=request.to,
            subject=request.subject,
            body=request.body
        )
        return {
            "status": "success",
            "message": "Draft created",
            "data": result
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create draft: {str(e)}")


@app.post("/calendar/event")
async def create_calendar_event(request: CreateEventRequest):
    """
    Create a calendar event.
    """
    try:
        from datetime import datetime, timedelta

        # Parse date and time
        date_str = request.date
        time_str = request.time

        # Combine date and time
        start_datetime = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
        end_datetime = start_datetime + timedelta(minutes=request.duration_minutes)

        calendar_client = CalendarClient(request.access_token)
        result = await calendar_client.create_event(
            summary=request.title,
            start_time=start_datetime.isoformat(),
            end_time=end_datetime.isoformat(),
            description=request.description
        )
        print(f"[CALENDAR API] Successfully created event: {result}")
        return {
            "status": "success",
            "message": f"Event '{request.title}' created",
            "data": result
        }
    except Exception as e:
        print(f"[CALENDAR API] Error creating event: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Failed to create event: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
