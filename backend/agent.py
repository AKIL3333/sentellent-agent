"""
Smart Agent - Uses OpenAI only for general questions.
Mock responses for preferences, fallback when credits run out.
"""

from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
import re
import openai

from memory import MemoryManager, ChatHistoryManager
from google_client import GmailClient, CalendarClient, extract_dates_from_text, extract_dates_from_email
from sqlalchemy.ext.asyncio import AsyncSession
from config import get_settings

settings = get_settings()


class SmartAgent:
    """Smart assistant - OpenAI for general questions, mock for preferences."""

    # Mock responses for preference statements
    PREFERENCE_RESPONSES = [
        "Got it! I've saved that to my memory.",
        "Noted! I'll remember that.",
        "Thanks for telling me! I've stored that.",
        "I'll keep that in mind!",
        "Understood! That's saved now.",
    ]

    def __init__(self, session, access_token: Optional[str] = None):
        self.session = session
        self.memory_manager = MemoryManager(session)
        self.chat_history_manager = ChatHistoryManager(session)
        self.access_token = access_token
        self.response_index = 0

        # Initialize OpenAI client
        if settings.openai_api_key:
            openai.api_key = settings.openai_api_key

    async def chat(self, user_id: str, message: str, access_token: Optional[str] = None) -> Dict[str, Any]:
        """Main chat - handles everything without LLM."""
        token = access_token or self.access_token
        user_input = message.strip()
        user_input_lower = user_input.lower()

        # Result structure
        result = {
            "response": "",
            "extracted_preferences": [],
            "detected_dates": [],
            "action_type": None,
            "data": None,
        }

        # ALWAYS extract and store preferences/info first
        extracted_prefs = await self._extract_and_store_preferences(user_id, user_input)
        result["extracted_preferences"] = extracted_prefs

        # Extract dates from user message
        dates = extract_dates_from_text(user_input)
        result["detected_dates"] = dates

        # Classify intent
        intent = self._classify_intent(user_input_lower)
        print(f"[AGENT] Input: '{user_input}' -> Intent: {intent}, Prefs extracted: {len(extracted_prefs)}")

        # Handle based on intent
        if intent == "inbox":
            result = await self._handle_inbox(user_id, token, result)
        elif intent == "calendar":
            result = await self._handle_calendar(user_id, token, result)
        elif intent == "draft_email":
            result["response"] = "Opening email composer for you..."
            result["action_type"] = "show_email_composer"
            result["data"] = {"to": "", "subject": "", "body": ""}
        elif intent == "create_event":
            result["response"] = "Opening calendar event creator..."
            result["action_type"] = "show_event_creator"
            result["data"] = {"title": "", "date": "", "time": "09:00", "duration": "60"}
        elif intent == "memory_query":
            result = await self._handle_memory_query(user_id, result)
        elif intent == "greeting":
            result["response"] = await self._get_greeting(user_id)
        elif intent == "help":
            result["response"] = self._get_help()
        elif intent == "preference":
            if extracted_prefs:
                result["response"] = self._get_mock_preference_response()
            else:
                result["response"] = "I'll remember that!"
        else:
            # General query - check if it's a preference statement first
            if extracted_prefs:
                result["response"] = self._get_mock_preference_response()
            elif dates:
                result["response"] = f"I noticed a date: {dates[0]['keyword']}. Want me to add it to your calendar?"
                result["action_type"] = "date_detected"
            else:
                # Use LLM (Gemini or OpenAI) for general questions
                result["response"] = await self._ask_llm(user_id, user_input)

        # Save to chat history
        await self.chat_history_manager.add_message(user_id, "user", user_input)
        await self.chat_history_manager.add_message(user_id, "assistant", result["response"])

        return result

    def _classify_intent(self, text: str) -> str:
        """Simple intent classification."""
        # Inbox
        if any(w in text for w in ["inbox", "email", "mail", "message", "unread"]):
            if any(w in text for w in ["draft", "write", "compose", "send", "reply"]):
                return "draft_email"
            return "inbox"

        # Calendar - must be asking about calendar/schedule specifically
        calendar_keywords = ["calendar", "schedule", "meeting", "event", "busy", "free"]
        if any(w in text for w in calendar_keywords):
            if any(w in text for w in ["add", "create", "schedule", "book", "set"]):
                return "create_event"
            return "calendar"
        # "what's on today/tomorrow" type queries
        if any(phrase in text for phrase in ["what's on today", "what's on tomorrow", "what do i have today", "what do i have tomorrow", "today's schedule", "tomorrow's schedule"]):
            return "calendar"

        # Draft email
        if any(w in text for w in ["draft", "compose", "write email", "send email"]):
            return "draft_email"

        # Memory
        if any(w in text for w in ["remember", "know about me", "my preference", "what do you know"]):
            return "memory_query"

        # Greeting
        if any(text.startswith(g) for g in ["hi", "hello", "hey", "good morning", "good afternoon"]):
            return "greeting"

        # Help
        if text in ["help", "/help", "what can you do"]:
            return "help"

        # Preference detection - must START with these phrases (not just contain)
        preference_starters = [
            "i love", "i like", "i hate", "i prefer", "i dislike",
            "i always", "i never", "i am ", "i'm ", "i have", "my "
        ]
        if any(text.startswith(w) for w in preference_starters):
            return "preference"

        return "general"

    async def _extract_and_store_preferences(self, user_id: str, text: str) -> List[Dict]:
        """Extract and store ALL preferences from user input."""
        stored = []
        text_lower = text.lower().strip()

        # Skip questions - they are not preferences
        if '?' in text or text_lower.startswith(('what', 'where', 'when', 'who', 'why', 'how', 'is ', 'are ', 'can ', 'do ', 'does ', 'will ', 'would ')):
            print(f"[PREF] Skipping question: {text[:50]}")
            return stored

        # Skip inbox/calendar commands
        if any(cmd in text_lower for cmd in ['inbox', 'calendar', 'email', 'schedule', 'check my', 'show my']):
            print(f"[PREF] Skipping command: {text[:50]}")
            return stored

        # Patterns to extract
        patterns = [
            (r"i (?:really )?love (.+?)(?:\.|,|!|$)", "loves"),
            (r"i (?:really )?like (.+?)(?:\.|,|!|$)", "likes"),
            (r"i (?:really )?hate (.+?)(?:\.|,|!|$)", "hates"),
            (r"i (?:really )?dislike (.+?)(?:\.|,|!|$)", "dislikes"),
            (r"i (?:really )?prefer (.+?)(?:\.|,|!|$)", "prefers"),
            (r"i always (.+?)(?:\.|,|!|$)", "always"),
            (r"i never (.+?)(?:\.|,|!|$)", "never"),
            (r"i(?:'m| am) (?:a |an )?(.+?)(?:\.|,|!|$)", "identity"),
            (r"i have (?:a |an )?(.+?)(?:\.|,|!|$)", "has"),
            (r"my name is (\w+)", "name"),
            (r"call me (\w+)", "nickname"),
            (r"my (?:favorite|fav) (.+?) is (.+?)(?:\.|,|!|$)", "favorite"),
            (r"my (.+?) is (.+?)(?:\.|,|!|$)", "my_info"),
            (r"my (.+?)(?:\.|,|!|$)", "my_thing"),
            (r"remember (?:that )?(.+?)(?:\.|$)", "note"),
        ]

        for pattern, pref_type in patterns:
            matches = re.findall(pattern, text_lower)
            print(f"[PREF] Pattern '{pref_type}' matches: {matches}")
            for match in matches:
                if isinstance(match, tuple):
                    value = f"{match[0]}: {match[1]}"
                else:
                    value = match.strip()

                if len(value) > 2 and len(value) < 200:
                    key = f"user_{pref_type}"
                    print(f"[PREF] Storing: {key} = {value}")
                    await self.memory_manager.store_memory(user_id, key, value, "preference")
                    stored.append({"key": key, "value": value, "category": "preference"})

        # Time preferences
        time_match = re.search(r"(?:no|hate|avoid|don't like) (\d{1,2}\s*(?:am|pm))\s*(?:meeting|call)?", text_lower)
        if time_match:
            value = time_match.group(1)
            await self.memory_manager.store_memory(user_id, "dislike_meeting_time", value, "preference")
            stored.append({"key": "dislike_meeting_time", "value": value, "category": "preference"})

        return stored

    async def _handle_inbox(self, user_id: str, token: str, result: Dict) -> Dict:
        """Handle inbox request - extract dates and auto-create calendar events."""
        if not token:
            result["response"] = "Please sign in with Google to check your inbox."
            return result

        try:
            gmail = GmailClient(token)
            cal = CalendarClient(token)
            emails = await gmail.get_recent_emails(max_results=10)

            if not emails:
                result["response"] = "Your inbox is empty!"
                return result

            # Format response
            response = f"You have {len(emails)} recent emails:\n\n"
            events_created = []

            for i, email in enumerate(emails[:5], 1):
                sender = email['sender'].split('<')[0].strip()[:30]
                subject = email['subject']
                snippet = email.get('snippet', '')
                response += f"{i}. **{subject[:50]}**\n   From: {sender}\n\n"

                # Use snippet for date extraction (faster, no extra API call)
                full_body = f"{subject} {snippet}"

                # Extract dates from subject + snippet
                clean_subject = subject.encode('ascii', 'ignore').decode('ascii')
                clean_snippet = snippet.encode('ascii', 'ignore').decode('ascii')
                email_dates = extract_dates_from_email(clean_subject, clean_snippet, full_body)

                # Auto-create calendar events for each date found
                for date_info in email_dates:
                    try:
                        # Find the sentence containing the date for event title
                        event_title = self._find_sentence_with_date(
                            clean_subject + " " + full_body,
                            date_info['keyword']
                        )
                        if not event_title:
                            event_title = f"{clean_subject} - {date_info['keyword']}"

                        # Create calendar event
                        parsed_date = date_info.get('parsed_date')
                        if parsed_date:
                            # Calculate end time (1 hour after start)
                            start_dt = datetime.fromisoformat(parsed_date)
                            end_dt = start_dt + timedelta(hours=1)

                            # Check if event already exists (avoid duplicates)
                            event_key = f"event_{email['id'][:6]}_{date_info['keyword'][:10]}"
                            existing = await self.memory_manager.get_memory(user_id, event_key)

                            if not existing:
                                print(f"[CALENDAR] Attempting to create event: {event_title[:50]} on {parsed_date}")
                                try:
                                    created = await cal.create_event(
                                        summary=event_title[:100],
                                        start_time=parsed_date,
                                        end_time=end_dt.isoformat(),
                                        description=f"Auto-created from email: {clean_subject}"
                                    )
                                    print(f"[CALENDAR] Successfully created event: {created}")

                                    # Mark as created in memory to avoid duplicates
                                    await self.memory_manager.store_memory(
                                        user_id, event_key,
                                        f"Created event: {event_title[:50]}",
                                        "calendar_event"
                                    )
                                    events_created.append({
                                        'title': event_title[:50],
                                        'date': date_info.get('date_only'),
                                        'time': date_info.get('time_only')
                                    })
                                except Exception as cal_error:
                                    print(f"[CALENDAR] FAILED to create event: {cal_error}")
                                    # Don't store in memory if creation failed
                            else:
                                print(f"[CALENDAR] Event already exists in memory: {event_key}")
                    except Exception as e:
                        print(f"[CALENDAR] Error processing date: {e}")
                        continue

                # Store ALL important info from emails in memory
                email_text = (subject + " " + full_body).lower()

                # Important keywords that indicate email should be remembered
                important_keywords = [
                    'urgent', 'important', 'deadline', 'asap', 'reminder', 'action required',
                    'meeting', 'scheduled', 'appointment', 'call', 'session', 'interview', 'sync',
                    'confirm', 'confirmation', 'booking', 'reservation', 'ticket', 'flight',
                    'payment', 'invoice', 'due', 'expiry', 'expires', 'renewal',
                    'offer', 'opportunity', 'invitation', 'invite', 'rsvp',
                    'password', 'otp', 'verification', 'code', 'pin',
                    'order', 'delivery', 'shipment', 'tracking', 'dispatch',
                    'result', 'score', 'grade', 'admission', 'accepted', 'rejected',
                    'interview', 'job', 'application', 'hiring', 'selected'
                ]

                # Check if email has important content
                has_important_content = any(kw in email_text for kw in important_keywords)

                if has_important_content:
                    # Store email summary in memory
                    memory_key = f"email_{email['id'][:8]}"
                    existing_mem = await self.memory_manager.get_memory(user_id, memory_key)
                    if not existing_mem:
                        # Create a useful summary
                        summary = f"{subject} from {sender}"
                        if email_dates:
                            date_str = ", ".join([d['keyword'] for d in email_dates[:2]])
                            summary += f" | Dates: {date_str}"

                        # Determine category based on content
                        category = "email_info"
                        if any(w in email_text for w in ['meeting', 'scheduled', 'appointment', 'call', 'interview']):
                            category = "scheduled_event"
                        elif any(w in email_text for w in ['urgent', 'asap', 'deadline', 'action required']):
                            category = "urgent_email"
                        elif any(w in email_text for w in ['payment', 'invoice', 'due', 'order', 'delivery']):
                            category = "transaction"
                        elif any(w in email_text for w in ['otp', 'verification', 'code', 'password']):
                            category = "verification"

                        await self.memory_manager.store_memory(
                            user_id,
                            memory_key,
                            summary[:200],
                            category
                        )
                        print(f"[MEMORY] Stored email: {summary[:50]}... as {category}")

            # Report events created
            if events_created:
                response += f"\n✅ **Added {len(events_created)} event(s) to your calendar:**\n"
                for evt in events_created[:5]:
                    time_str = f" at {evt['time']}" if evt['time'] else ""
                    response += f"• {evt['title'][:40]}... ({evt['date']}{time_str})\n"

            result["response"] = response
            result["action_type"] = "inbox"
            result["data"] = {"emails": emails, "events_created": events_created}

        except Exception as e:
            result["response"] = f"Error checking inbox: {str(e)}"

        return result

    def _find_sentence_with_date(self, text: str, date_keyword: str) -> str:
        """Find the sentence containing the date keyword to use as event title."""
        # Split into sentences
        sentences = re.split(r'[.!?\n]', text)
        for sentence in sentences:
            if date_keyword.lower() in sentence.lower():
                # Clean up and return
                clean = sentence.strip()
                if len(clean) > 10:
                    return clean[:150]
        return None

    async def _handle_calendar(self, user_id: str, token: str, result: Dict) -> Dict:
        """Handle calendar request."""
        if not token:
            result["response"] = "Please sign in with Google to check your calendar."
            return result

        try:
            cal = CalendarClient(token)
            events = await cal.get_upcoming_events(hours=168, max_results=50)

            if not events:
                result["response"] = "Your calendar is clear! No upcoming events in the next week."
                return result

            # Group by date
            events_by_date = {}
            for event in events:
                try:
                    start_str = event['start']
                    if 'T' in start_str:
                        start = datetime.fromisoformat(start_str.replace('Z', '+00:00'))
                        date_key = start.strftime('%A, %B %d')
                        time_str = start.strftime('%I:%M %p')
                    else:
                        start = datetime.fromisoformat(start_str)
                        date_key = start.strftime('%A, %B %d')
                        time_str = 'All day'

                    if date_key not in events_by_date:
                        events_by_date[date_key] = []
                    events_by_date[date_key].append({
                        'summary': event['summary'],
                        'time': time_str,
                        'location': event.get('location', '')
                    })
                except Exception as e:
                    print(f"Error parsing event: {e}")
                    continue

            response = f"📅 **Your Calendar** ({len(events)} events)\n\n"
            # Sort dates chronologically
            sorted_dates = sorted(events_by_date.keys(), key=lambda d: datetime.strptime(d, '%A, %B %d').replace(year=2026))
            for date in sorted_dates[:7]:
                day_events = events_by_date[date]
                response += f"**{date}**\n"
                for evt in day_events:
                    response += f"  • {evt['time']} - {evt['summary']}\n"
                    if evt['location']:
                        response += f"    📍 {evt['location']}\n"
                response += "\n"

            result["response"] = response
            result["action_type"] = "calendar"
            result["data"] = {"events": events}

        except Exception as e:
            result["response"] = f"Error checking calendar: {str(e)}"

        return result

    async def _handle_memory_query(self, user_id: str, result: Dict) -> Dict:
        """Show what we remember about user."""
        memories = await self.memory_manager.get_all_memories(user_id)

        if not memories:
            result["response"] = "I don't have anything stored yet. Tell me your preferences or check your inbox!"
            return result

        response = "🧠 **What I Remember:**\n\n"

        # Group by category
        by_category = {}
        for mem in memories:
            cat = mem.get('category', 'other')
            if cat not in by_category:
                by_category[cat] = []
            by_category[cat].append(mem)

        category_names = {
            'preference': '💭 Your Preferences',
            'email_date': '📅 Dates from Emails',
            'important_email': '⚠️ Important Emails',
            'other': '📝 Other'
        }

        for cat, items in by_category.items():
            cat_name = category_names.get(cat, cat.title())
            response += f"**{cat_name}**\n"
            for item in items[:5]:
                key = item['key'].replace('user_', '').replace('_', ' ')
                response += f"  • {item['value']}\n"
            if len(items) > 5:
                response += f"  _...and {len(items) - 5} more_\n"
            response += "\n"

        result["response"] = response
        result["data"] = {"memories": memories}
        return result

    async def _get_greeting(self, user_id: str) -> str:
        """Get personalized greeting."""
        memories = await self.memory_manager.get_all_memories(user_id)
        name = None
        for m in memories:
            if m['key'] in ['user_name', 'user_nickname']:
                name = m['value']
                break

        greeting = f"Hello{f' {name}' if name else ''}! "
        greeting += "I can check your inbox, calendar, help draft emails, or remember your preferences. What do you need?"
        return greeting

    def _get_help(self) -> str:
        """Return help text."""
        return """I'm your Chief of Staff! Here's what I can do:

**📧 Inbox**: "What's in my inbox?" - Shows emails & extracts dates
**📅 Calendar**: "What's on my calendar?" - Shows your events
**✍️ Draft Email**: Click the button to compose
**➕ Add Event**: Click the button to create calendar event
**🧠 Memory**: Tell me things like "I hate 9am meetings" and I'll remember!

Dates from your emails are automatically saved to memory!"""

    async def get_user_context(self, user_id: str) -> Dict[str, Any]:
        """Get user context."""
        memories = await self.memory_manager.get_all_memories(user_id)
        history = await self.chat_history_manager.get_recent_history(user_id, limit=20)
        return {"memories": memories, "recent_chat_history": history}

    def _get_mock_preference_response(self) -> str:
        """Get a rotating mock response for preference statements."""
        response = self.PREFERENCE_RESPONSES[self.response_index % len(self.PREFERENCE_RESPONSES)]
        self.response_index += 1
        return response

    async def _ask_llm(self, user_id: str, question: str) -> str:
        """Try multiple free/cheap models in order of cost."""
        fallback_msg = "I can help you check your inbox, calendar, draft emails, or remember your preferences. What would you like?"

        print(f"[LLM] Called with question: {question[:50]}")
        print(f"[LLM] OPENAI_API_KEY starts with: {settings.openai_api_key[:15] if settings.openai_api_key else 'NOT SET'}...")

        # Get user context for personalized responses
        memories = await self.memory_manager.get_all_memories(user_id)
        memory_context = ""
        if memories:
            memory_context = "User preferences: " + ", ".join([f"{m['key']}: {m['value']}" for m in memories[:10]])

        # Free/cheap models in order (all FREE on OpenRouter) - Updated Jan 2026
        # Note: Some models require privacy settings, put reliable ones first
        free_models = [
            "google/gemma-3n-e2b-it:free",           # 1st - Gemma 3n (tested working)
            "nvidia/nemotron-nano-9b-v2:free",       # 2nd - Nemotron Nano
            "arcee-ai/trinity-mini:free",            # 3rd - Trinity Mini
            "liquid/lfm-2.5-1.2b-instruct:free",     # 4th - Liquid LFM
            "upstage/solar-pro-3:free",              # 5th - Solar Pro
        ]

        if settings.openai_api_key and settings.openai_api_key.startswith("sk-or-"):
            import requests
            url = "https://openrouter.ai/api/v1/chat/completions"
            headers = {
                "Authorization": f"Bearer {settings.openai_api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "http://localhost:3002",
                "X-Title": "Sentellent Agent"
            }

            for model in free_models:
                try:
                    payload = {
                        "model": model,
                        "messages": [
                            {
                                "role": "system",
                                "content": f"You are a helpful Chief of Staff assistant. Keep responses brief (2-3 sentences max). {memory_context}"
                            },
                            {"role": "user", "content": question}
                        ],
                        "max_tokens": 150,
                        "temperature": 0.7
                    }
                    response = requests.post(url, headers=headers, json=payload, timeout=10)
                    if response.status_code == 200:
                        data = response.json()
                        if 'choices' in data and data['choices']:
                            print(f"[OPENROUTER] Success with {model}")
                            return data['choices'][0]['message']['content']
                    else:
                        print(f"[OPENROUTER] {model} failed: {response.status_code}")
                        continue  # Try next model
                except Exception as e:
                    print(f"[OPENROUTER] {model} error: {e}")
                    continue  # Try next model

        # Final fallback to Gemini (free tier)
        if settings.gemini_api_key:
            try:
                import requests
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
                payload = {
                    "contents": [{
                        "parts": [{
                            "text": f"You are a helpful Chief of Staff assistant. Keep responses brief. {memory_context}\n\nUser: {question}"
                        }]
                    }],
                    "generationConfig": {
                        "maxOutputTokens": 150,
                        "temperature": 0.7
                    }
                }
                response = requests.post(url, json=payload, timeout=30)
                if response.status_code == 200:
                    data = response.json()
                    if 'candidates' in data and data['candidates']:
                        print(f"[GEMINI] Success")
                        return data['candidates'][0]['content']['parts'][0]['text']
                else:
                    print(f"[GEMINI] Error {response.status_code}")
            except Exception as e:
                print(f"[GEMINI] Error: {e}")

        return fallback_msg


# Alias for backward compatibility
ContextualAgent = SmartAgent
