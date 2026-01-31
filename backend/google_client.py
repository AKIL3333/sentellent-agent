"""
Google API Client for Gmail and Calendar access.
Handles OAuth token management and API initialization.
"""

from typing import Optional, List, Dict, Any
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import base64
from datetime import datetime, timedelta
import dateparser

from config import get_settings

settings = get_settings()


class GoogleClient:
    """Client for interacting with Google APIs using OAuth tokens."""

    GMAIL_SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']
    CALENDAR_SCOPES = ['https://www.googleapis.com/auth/calendar.readonly']

    def __init__(self, access_token: str, refresh_token: Optional[str] = None):
        """
        Initialize Google client with OAuth tokens.

        Args:
            access_token: The OAuth access token from NextAuth
            refresh_token: Optional refresh token for token renewal
        """
        self.access_token = access_token
        self.refresh_token = refresh_token
        self._credentials = None

    def _get_credentials(self) -> Credentials:
        """Create Google credentials from OAuth tokens."""
        if self._credentials is None:
            self._credentials = Credentials(
                token=self.access_token,
                refresh_token=self.refresh_token,
                token_uri="https://oauth2.googleapis.com/token",
                client_id=settings.google_client_id,
                client_secret=settings.google_client_secret,
            )
        return self._credentials

    def get_gmail_service(self):
        """Get Gmail API service client."""
        credentials = self._get_credentials()
        return build('gmail', 'v1', credentials=credentials)

    def get_calendar_service(self):
        """Get Calendar API service client."""
        credentials = self._get_credentials()
        return build('calendar', 'v3', credentials=credentials)


class GmailClient:
    """Client specifically for Gmail operations."""

    def __init__(self, access_token: str, refresh_token: Optional[str] = None):
        self.google_client = GoogleClient(access_token, refresh_token)
        self.service = None

    def _get_service(self):
        """Lazy initialization of Gmail service."""
        if self.service is None:
            self.service = self.google_client.get_gmail_service()
        return self.service

    async def get_recent_emails(self, max_results: int = 10) -> List[Dict[str, Any]]:
        """
        Fetch recent emails from the user's inbox.

        Args:
            max_results: Maximum number of emails to fetch (default 10)

        Returns:
            List of email dictionaries with subject, sender, snippet, date
        """
        try:
            service = self._get_service()

            # Get list of recent messages
            results = service.users().messages().list(
                userId='me',
                maxResults=max_results,
                labelIds=['INBOX']
            ).execute()

            messages = results.get('messages', [])

            if not messages:
                return []

            emails = []
            for msg in messages:
                # Get full message details
                message = service.users().messages().get(
                    userId='me',
                    id=msg['id'],
                    format='metadata',
                    metadataHeaders=['From', 'Subject', 'Date']
                ).execute()

                # Extract headers
                headers = {h['name']: h['value'] for h in message.get('payload', {}).get('headers', [])}

                # Parse internal date (milliseconds since epoch)
                internal_date = int(message.get('internalDate', 0))
                date_obj = datetime.fromtimestamp(internal_date / 1000)

                emails.append({
                    'id': message['id'],
                    'thread_id': message.get('threadId'),
                    'subject': headers.get('Subject', '(No Subject)'),
                    'sender': headers.get('From', 'Unknown'),
                    'snippet': message.get('snippet', ''),
                    'date': date_obj.isoformat(),
                    'timestamp': internal_date,
                    'labels': message.get('labelIds', []),
                })

            return emails

        except HttpError as error:
            print(f"Gmail API error: {error}")
            raise Exception(f"Failed to fetch emails: {error}")

    async def get_email_content(self, message_id: str) -> Dict[str, Any]:
        """
        Get full content of a specific email.

        Args:
            message_id: The Gmail message ID

        Returns:
            Dictionary with full email content
        """
        try:
            service = self._get_service()

            message = service.users().messages().get(
                userId='me',
                id=message_id,
                format='full'
            ).execute()

            # Extract headers
            headers = {h['name']: h['value'] for h in message.get('payload', {}).get('headers', [])}

            # Extract body
            body = self._extract_body(message.get('payload', {}))

            return {
                'id': message['id'],
                'subject': headers.get('Subject', '(No Subject)'),
                'sender': headers.get('From', 'Unknown'),
                'to': headers.get('To', ''),
                'date': headers.get('Date', ''),
                'body': body,
                'snippet': message.get('snippet', ''),
            }

        except HttpError as error:
            print(f"Gmail API error: {error}")
            raise Exception(f"Failed to fetch email content: {error}")

    def _extract_body(self, payload: Dict) -> str:
        """Extract email body from payload, handling multipart messages."""
        body = ""

        if 'body' in payload and payload['body'].get('data'):
            body = base64.urlsafe_b64decode(payload['body']['data']).decode('utf-8', errors='ignore')
        elif 'parts' in payload:
            for part in payload['parts']:
                if part.get('mimeType') == 'text/plain':
                    if part.get('body', {}).get('data'):
                        body = base64.urlsafe_b64decode(part['body']['data']).decode('utf-8', errors='ignore')
                        break
                elif part.get('mimeType') == 'text/html' and not body:
                    if part.get('body', {}).get('data'):
                        body = base64.urlsafe_b64decode(part['body']['data']).decode('utf-8', errors='ignore')
                elif 'parts' in part:
                    # Nested multipart
                    body = self._extract_body(part)
                    if body:
                        break

        return body[:5000] if body else ""  # Limit body length

    async def send_email(self, to: str, subject: str, body: str, reply_to_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Send an email.

        Args:
            to: Recipient email address
            subject: Email subject
            body: Email body (plain text)
            reply_to_id: Optional message ID to reply to

        Returns:
            Dictionary with sent message info
        """
        try:
            service = self._get_service()

            # Create the email message
            message_text = f"To: {to}\nSubject: {subject}\n\n{body}"

            # Encode to base64
            encoded_message = base64.urlsafe_b64encode(message_text.encode('utf-8')).decode('utf-8')

            create_message = {'raw': encoded_message}

            # If replying, add thread ID
            if reply_to_id:
                # Get the original message to get thread ID
                original = service.users().messages().get(
                    userId='me',
                    id=reply_to_id,
                    format='minimal'
                ).execute()
                create_message['threadId'] = original.get('threadId')

            # Send the message
            sent_message = service.users().messages().send(
                userId='me',
                body=create_message
            ).execute()

            return {
                'id': sent_message['id'],
                'threadId': sent_message.get('threadId'),
                'status': 'sent'
            }

        except HttpError as error:
            print(f"Gmail API error: {error}")
            raise Exception(f"Failed to send email: {error}")

    async def create_draft(self, to: str, subject: str, body: str) -> Dict[str, Any]:
        """
        Create an email draft.

        Args:
            to: Recipient email address
            subject: Email subject
            body: Email body (plain text)

        Returns:
            Dictionary with draft info
        """
        try:
            service = self._get_service()

            # Create the email message
            message_text = f"To: {to}\nSubject: {subject}\n\n{body}"
            encoded_message = base64.urlsafe_b64encode(message_text.encode('utf-8')).decode('utf-8')

            draft = service.users().drafts().create(
                userId='me',
                body={'message': {'raw': encoded_message}}
            ).execute()

            return {
                'id': draft['id'],
                'message_id': draft['message']['id'],
                'status': 'draft_created'
            }

        except HttpError as error:
            print(f"Gmail API error: {error}")
            raise Exception(f"Failed to create draft: {error}")


class CalendarClient:
    """Client specifically for Google Calendar operations."""

    def __init__(self, access_token: str, refresh_token: Optional[str] = None):
        self.google_client = GoogleClient(access_token, refresh_token)
        self.service = None

    def _get_service(self):
        """Lazy initialization of Calendar service."""
        if self.service is None:
            self.service = self.google_client.get_calendar_service()
        return self.service

    async def get_upcoming_events(self, hours: int = 48, max_results: int = 10) -> List[Dict[str, Any]]:
        """
        Fetch upcoming calendar events.

        Args:
            hours: Number of hours to look ahead (default 48)
            max_results: Maximum number of events to fetch (default 10)

        Returns:
            List of event dictionaries
        """
        try:
            service = self._get_service()

            now = datetime.utcnow()
            time_min = now.isoformat() + 'Z'
            time_max = (now + timedelta(hours=hours)).isoformat() + 'Z'

            events_result = service.events().list(
                calendarId='primary',
                timeMin=time_min,
                timeMax=time_max,
                maxResults=max_results,
                singleEvents=True,
                orderBy='startTime'
            ).execute()

            events = events_result.get('items', [])

            formatted_events = []
            for event in events:
                start = event.get('start', {})
                end = event.get('end', {})

                # Handle all-day events vs timed events
                if 'dateTime' in start:
                    start_time = datetime.fromisoformat(start['dateTime'].replace('Z', '+00:00'))
                    end_time = datetime.fromisoformat(end['dateTime'].replace('Z', '+00:00'))
                    all_day = False
                else:
                    start_time = datetime.fromisoformat(start.get('date', ''))
                    end_time = datetime.fromisoformat(end.get('date', ''))
                    all_day = True

                formatted_events.append({
                    'id': event.get('id'),
                    'summary': event.get('summary', '(No title)'),
                    'description': event.get('description', ''),
                    'location': event.get('location', ''),
                    'start': start_time.isoformat(),
                    'end': end_time.isoformat(),
                    'all_day': all_day,
                    'attendees': [a.get('email') for a in event.get('attendees', [])],
                    'organizer': event.get('organizer', {}).get('email', ''),
                    'status': event.get('status', 'confirmed'),
                    'html_link': event.get('htmlLink', ''),
                })

            return formatted_events

        except HttpError as error:
            print(f"Calendar API error: {error}")
            raise Exception(f"Failed to fetch calendar events: {error}")

    async def get_events_for_date(self, date_str: str) -> List[Dict[str, Any]]:
        """
        Get events for a specific date (e.g., "tomorrow", "next Monday").

        Args:
            date_str: Natural language date string

        Returns:
            List of events for that date
        """
        try:
            # Parse the natural language date
            parsed_date = dateparser.parse(
                date_str,
                settings={
                    'PREFER_DATES_FROM': 'future',
                    'RELATIVE_BASE': datetime.now()
                }
            )

            if not parsed_date:
                return []

            # Get events for that specific day
            start_of_day = parsed_date.replace(hour=0, minute=0, second=0, microsecond=0)
            end_of_day = start_of_day + timedelta(days=1)

            service = self._get_service()

            events_result = service.events().list(
                calendarId='primary',
                timeMin=start_of_day.isoformat() + 'Z',
                timeMax=end_of_day.isoformat() + 'Z',
                singleEvents=True,
                orderBy='startTime'
            ).execute()

            events = events_result.get('items', [])

            formatted_events = []
            for event in events:
                start = event.get('start', {})
                end = event.get('end', {})

                if 'dateTime' in start:
                    start_time = datetime.fromisoformat(start['dateTime'].replace('Z', '+00:00'))
                    end_time = datetime.fromisoformat(end['dateTime'].replace('Z', '+00:00'))
                    all_day = False
                else:
                    start_time = datetime.fromisoformat(start.get('date', ''))
                    end_time = datetime.fromisoformat(end.get('date', ''))
                    all_day = True

                formatted_events.append({
                    'id': event.get('id'),
                    'summary': event.get('summary', '(No title)'),
                    'start': start_time.isoformat(),
                    'end': end_time.isoformat(),
                    'all_day': all_day,
                    'location': event.get('location', ''),
                })

            return formatted_events

        except HttpError as error:
            print(f"Calendar API error: {error}")
            raise Exception(f"Failed to fetch calendar events: {error}")

    async def create_event(
        self,
        summary: str,
        start_time: str,
        end_time: str,
        description: str = "",
        location: str = "",
        attendees: List[str] = None
    ) -> Dict[str, Any]:
        """
        Create a new calendar event.

        Args:
            summary: Event title
            start_time: Start time (ISO format or natural language)
            end_time: End time (ISO format or natural language)
            description: Event description
            location: Event location
            attendees: List of attendee email addresses

        Returns:
            Dictionary with created event info
        """
        try:
            service = self._get_service()

            # Parse natural language dates if needed
            start_parsed = dateparser.parse(start_time)
            end_parsed = dateparser.parse(end_time)

            if not start_parsed or not end_parsed:
                raise Exception("Could not parse start or end time")

            # Use Asia/Kolkata timezone for Indian users
            timezone = 'Asia/Kolkata'

            event = {
                'summary': summary,
                'description': description,
                'location': location,
                'start': {
                    'dateTime': start_parsed.isoformat(),
                    'timeZone': timezone,
                },
                'end': {
                    'dateTime': end_parsed.isoformat(),
                    'timeZone': timezone,
                },
            }

            print(f"[CALENDAR] Creating event: {summary} at {start_parsed.isoformat()}")

            if attendees:
                event['attendees'] = [{'email': email} for email in attendees]

            created_event = service.events().insert(
                calendarId='primary',
                body=event
            ).execute()

            return {
                'id': created_event['id'],
                'summary': created_event['summary'],
                'start': created_event['start'],
                'end': created_event['end'],
                'html_link': created_event.get('htmlLink', ''),
                'status': 'created'
            }

        except HttpError as error:
            print(f"[CALENDAR] Google API HttpError: {error}")
            print(f"[CALENDAR] Error details: {error.error_details if hasattr(error, 'error_details') else 'N/A'}")
            raise Exception(f"Google Calendar API error: {error}")
        except Exception as e:
            print(f"[CALENDAR] General error creating event: {type(e).__name__}: {e}")
            raise Exception(f"Failed to create calendar event: {e}")


def extract_dates_from_text(text: str) -> List[Dict[str, Any]]:
    """
    Extract dates and times from natural language text.
    Returns list of extracted date information with context.
    """
    import re
    extracted = []

    # Clean text - remove unicode characters that might interfere with regex
    text = text.encode('ascii', 'ignore').decode('ascii')
    text_lower = text.lower()

    # Common date keywords
    date_keywords = [
        "tomorrow", "today", "next week", "next monday", "next tuesday",
        "next wednesday", "next thursday", "next friday", "this week",
        "this weekend", "monday", "tuesday", "wednesday", "thursday", "friday",
        "saturday", "sunday", "end of day", "eod", "end of week", "eow",
        "asap", "urgent", "deadline"
    ]

    for keyword in date_keywords:
        if keyword in text_lower:
            parsed = dateparser.parse(
                keyword,
                settings={
                    'PREFER_DATES_FROM': 'future',
                    'RELATIVE_BASE': datetime.now()
                }
            )
            if parsed:
                extracted.append({
                    'keyword': keyword,
                    'parsed_date': parsed.isoformat(),
                    'date_only': parsed.strftime('%Y-%m-%d'),
                    'is_urgent': keyword in ['asap', 'urgent', 'eod', 'today']
                })

    # Extract specific date patterns - comprehensive list (order matters - most specific first)
    date_patterns = [
        # COMBINED TIME + DATE: "9:30 am, Feb 6th", "10 am on Feb 6th", "at 9:30 am, Feb 6"
        r'(\d{1,2}[.:]\d{2}\s*(?:am|pm)[,\s]+(?:on\s+)?(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}(?:st|nd|rd|th)?(?:\s*,?\s*\d{4})?)',
        r'(\d{1,2}\s*(?:am|pm)[,\s]+(?:on\s+)?(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}(?:st|nd|rd|th)?(?:\s*,?\s*\d{4})?)',
        # DATE + TIME: "Feb 6th at 9:30 am", "6th Feb, 10am"
        r'((?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}(?:st|nd|rd|th)?(?:\s*,?\s*\d{4})?\s*(?:at|,)?\s*\d{1,2}[.:]\d{2}\s*(?:am|pm))',
        r'(\d{1,2}(?:st|nd|rd|th)?\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s*(?:\d{4})?\s*(?:at|,)?\s*\d{1,2}[.:]\d{2}\s*(?:am|pm))',
        # DOT-SEPARATED DATES: 03.02.2026, 3.2.2026
        r'(\d{1,2}\.\d{1,2}\.\d{4})',
        r'(\d{1,2}\.\d{1,2}\.\d{2})',
        # "2nd Feb 2026", "15th January 2024", "1st March", "2 Feb 2026"
        r'(\d{1,2}(?:st|nd|rd|th)?\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s*(?:\d{4})?)',
        # "Feb 2nd 2026", "January 15, 2024", "Feb 2 2026", "Feb 6th"
        r'((?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}(?:st|nd|rd|th)?(?:\s*,?\s*\d{4})?)',
        # "on 2nd Feb", "by 15th", "scheduled on 2nd", "scheduled for Feb 6"
        r'(?:on|by|before|after|scheduled|scheduled for|due)\s+(\d{1,2}(?:st|nd|rd|th)?\s+\w+(?:\s+\d{4})?)',
        r'(?:on|by|before|after|scheduled|scheduled for|due)\s+((?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}(?:st|nd|rd|th)?)',
        # Date formats: 2024-01-15, 01/15/2024, 15-01-2024, 15/01/2024
        r'(\d{4}[-/]\d{1,2}[-/]\d{1,2})',
        r'(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})',
        # ISO format with time: 2024-01-15T09:30:00
        r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?)',
        # Times with context: "8.30 am", "8:30 AM", "3pm", "at 9 am", "by 8.30 am"
        r'(\d{1,2}[.:]\d{2}\s*(?:am|pm|a\.m\.|p\.m\.))',
        r'(?:at|by|from|until|starts?|ends?)\s+(\d{1,2}[.:]\d{2}\s*(?:am|pm|a\.m\.|p\.m\.))',
        r'(?:at|by|from|until|starts?|ends?)\s+(\d{1,2}\s*(?:am|pm|a\.m\.|p\.m\.))',
        r'(\d{1,2}\s*(?:am|pm|a\.m\.|p\.m\.))',
        # Written out times: "nine thirty am", "ten am" (basic)
        r'((?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s*(?:thirty|fifteen|forty-five)?\s*(?:am|pm|a\.m\.|p\.m\.|in the morning|in the evening|in the afternoon))',
    ]

    print(f"[DATE EXTRACTION] Checking patterns in text...")

    for pattern in date_patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        for match in matches:
            # Clean up the match
            clean_match = match.strip()
            if len(clean_match) < 3:
                continue

            parsed = dateparser.parse(
                clean_match,
                settings={
                    'PREFER_DATES_FROM': 'future',
                    'RELATIVE_BASE': datetime.now(),
                    'DATE_ORDER': 'DMY'  # Handle formats like 2nd Feb
                }
            )
            if parsed:
                date_str = parsed.strftime('%Y-%m-%d')
                time_str = parsed.strftime('%H:%M') if parsed.hour != 0 or parsed.minute != 0 else None

                print(f"[DATE EXTRACTION] Found: {clean_match} -> {date_str} {time_str}")

                # Check if this date+time combo already exists
                existing = False
                for d in extracted:
                    if d.get('date_only') == date_str and d.get('time_only') == time_str:
                        existing = True
                        break

                if not existing:
                    extracted.append({
                        'keyword': clean_match,
                        'parsed_date': parsed.isoformat(),
                        'date_only': date_str,
                        'time_only': time_str,
                        'is_urgent': False,
                    })

    print(f"[DATE EXTRACTION] Total found: {len(extracted)} dates")
    return extracted


def extract_dates_from_email(subject: str, snippet: str, body: str = "") -> List[Dict[str, Any]]:
    """
    Extract all date/time mentions from an email.
    Returns structured data for memory storage and calendar suggestions.
    """
    # Combine all text sources
    combined_text = f"{subject} {snippet} {body}"

    # Debug: print what we're searching
    print(f"[DATE EXTRACTION] Searching in: {combined_text[:200]}...")
    dates = extract_dates_from_text(combined_text)

    # Add source info
    for d in dates:
        d['source'] = 'email'
        d['email_subject'] = subject[:50]

    return dates
