from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete
from sqlalchemy.dialects.sqlite import insert
from typing import List, Dict, Optional
from datetime import datetime
import re

from database import UserMemory, ChatHistory


class MemoryManager:
    """Manages user memory storage and retrieval."""

    # Patterns for extracting preferences from user messages
    PREFERENCE_PATTERNS = [
        # Time preferences
        (r"(?:i\s+)?(?:hate|don't like|dislike|avoid)\s+(\d{1,2}\s*(?:am|pm))\s*(?:meetings?)?", "meeting_time_dislike"),
        (r"(?:i\s+)?(?:prefer|like|love)\s+(\d{1,2}\s*(?:am|pm))\s*(?:meetings?)?", "meeting_time_preference"),
        (r"(?:no\s+)?(?:meetings?)\s+(?:before|after)\s+(\d{1,2}\s*(?:am|pm))", "meeting_time_constraint"),

        # Communication preferences
        (r"(?:i\s+)?(?:prefer|like)\s+(email|slack|phone|text|call)s?", "communication_preference"),
        (r"(?:don't|do not)\s+(?:contact|reach|message)\s+(?:me\s+)?(?:via|on|by)\s+(email|slack|phone|text)", "communication_dislike"),

        # Work style
        (r"(?:i\s+)?(?:work|am)\s+(?:best|most productive)\s+(?:in the\s+)?(morning|afternoon|evening|night)", "work_style"),
        (r"(?:i'm|i am)\s+(?:a\s+)?(morning|night)\s+(?:person|owl)", "work_style"),

        # Project/Task related
        (r"(?:project|task)\s+(\w+)\s+(?:is|has been)\s+(delayed|cancelled|completed|on hold|urgent)", "project_status"),

        # General likes/loves/hates - capture what comes after
        (r"i\s+(?:really\s+)?love\s+(.+?)(?:\.|!|$)", "user_loves"),
        (r"i\s+(?:really\s+)?like\s+(.+?)(?:\.|!|$)", "user_likes"),
        (r"i\s+(?:really\s+)?hate\s+(.+?)(?:\.|!|$)", "user_hates"),
        (r"i\s+(?:really\s+)?enjoy\s+(.+?)(?:\.|!|$)", "user_enjoys"),
        (r"i\s+prefer\s+(.+?)(?:\.|!|$)", "user_prefers"),

        # General preferences
        (r"(?:i\s+)?(?:always|usually|typically)\s+(.*?)(?:\.|$)", "general_habit"),
        (r"(?:remember|note)\s+(?:that\s+)?(.*?)(?:\.|$)", "explicit_note"),
    ]

    def __init__(self, session: AsyncSession):
        self.session = session

    async def extract_and_store_preferences(self, user_id: str, message: str) -> List[Dict]:
        """
        Extract preferences from a user message and store them.
        Returns list of extracted preferences.
        """
        extracted = []
        message_lower = message.lower()

        for pattern, category in self.PREFERENCE_PATTERNS:
            matches = re.finditer(pattern, message_lower, re.IGNORECASE)
            for match in matches:
                value = match.group(1) if match.groups() else match.group(0)
                key = f"{category}_{len(extracted)}"

                # Create a meaningful key based on the category
                if category == "meeting_time_dislike":
                    key = f"dislike_meeting_time"
                    value = match.group(1)
                elif category == "meeting_time_preference":
                    key = f"prefer_meeting_time"
                    value = match.group(1)
                elif category == "project_status":
                    key = f"project_{match.group(1)}_status"
                    value = match.group(2)

                await self.store_memory(user_id, key, value, category)
                extracted.append({"key": key, "value": value, "category": category})

        return extracted

    async def store_memory(
        self,
        user_id: str,
        key: str,
        value: str,
        category: str = "preference"
    ) -> UserMemory:
        """Store or update a memory for a user."""
        # Check if memory with this key already exists (handle duplicates)
        stmt = select(UserMemory).where(
            UserMemory.user_id == user_id,
            UserMemory.key == key
        ).limit(1)
        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()

        # Clean up any duplicates
        if existing:
            delete_dupes = delete(UserMemory).where(
                UserMemory.user_id == user_id,
                UserMemory.key == key,
                UserMemory.id != existing.id
            )
            await self.session.execute(delete_dupes)

        if existing:
            # Update existing memory
            existing.value = value
            existing.category = category
            existing.updated_at = datetime.utcnow()
            await self.session.commit()
            return existing
        else:
            # Create new memory
            memory = UserMemory(
                user_id=user_id,
                key=key,
                value=value,
                category=category
            )
            self.session.add(memory)
            await self.session.commit()
            await self.session.refresh(memory)
            return memory

    async def get_memory(self, user_id: str, key: str) -> Optional[Dict]:
        """Retrieve a specific memory by key."""
        stmt = select(UserMemory).where(
            UserMemory.user_id == user_id,
            UserMemory.key == key
        ).limit(1)  # Handle duplicates by taking first one
        result = await self.session.execute(stmt)
        memory = result.scalar_one_or_none()

        if memory:
            return {
                "key": memory.key,
                "value": memory.value,
                "category": memory.category,
                "updated_at": memory.updated_at.isoformat() if memory.updated_at else None
            }
        return None

    async def get_all_memories(self, user_id: str) -> List[Dict]:
        """Retrieve all memories for a user."""
        stmt = select(UserMemory).where(UserMemory.user_id == user_id)
        result = await self.session.execute(stmt)
        memories = result.scalars().all()

        return [
            {
                "key": m.key,
                "value": m.value,
                "category": m.category,
                "updated_at": m.updated_at.isoformat() if m.updated_at else None
            }
            for m in memories
        ]

    async def get_memories_by_category(self, user_id: str, category: str) -> List[Dict]:
        """Retrieve memories for a user filtered by category."""
        stmt = select(UserMemory).where(
            UserMemory.user_id == user_id,
            UserMemory.category == category
        )
        result = await self.session.execute(stmt)
        memories = result.scalars().all()

        return [
            {"key": m.key, "value": m.value, "category": m.category}
            for m in memories
        ]

    async def delete_memory(self, user_id: str, key: str) -> bool:
        """Delete a specific memory."""
        stmt = delete(UserMemory).where(
            UserMemory.user_id == user_id,
            UserMemory.key == key
        )
        result = await self.session.execute(stmt)
        await self.session.commit()
        return result.rowcount > 0

    async def format_memories_for_prompt(self, user_id: str) -> str:
        """Format all memories into a string suitable for LLM context."""
        memories = await self.get_all_memories(user_id)

        if not memories:
            return "No stored preferences or memories for this user."

        formatted = "User's stored preferences and memories:\n"
        for m in memories:
            formatted += f"- {m['key']}: {m['value']} (category: {m['category']})\n"

        return formatted


class ChatHistoryManager:
    """Manages chat history storage and retrieval."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def add_message(self, user_id: str, role: str, content: str) -> ChatHistory:
        """Add a message to chat history."""
        message = ChatHistory(
            user_id=user_id,
            role=role,
            content=content
        )
        self.session.add(message)
        await self.session.commit()
        await self.session.refresh(message)
        return message

    async def get_recent_history(self, user_id: str, limit: int = 10) -> List[Dict]:
        """Get recent chat history for a user."""
        stmt = (
            select(ChatHistory)
            .where(ChatHistory.user_id == user_id)
            .order_by(ChatHistory.created_at.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        messages = result.scalars().all()

        # Reverse to get chronological order
        return [
            {"role": m.role, "content": m.content}
            for m in reversed(messages)
        ]

    async def clear_history(self, user_id: str) -> int:
        """Clear all chat history for a user."""
        stmt = delete(ChatHistory).where(ChatHistory.user_id == user_id)
        result = await self.session.execute(stmt)
        await self.session.commit()
        return result.rowcount
