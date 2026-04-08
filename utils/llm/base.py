from abc import ABC, abstractmethod


class ChatLLMService(ABC):
    """Chat completion used by API routes and background tasks."""

    @abstractmethod
    async def complete(self, system: str, user: str) -> str:
        """Return assistant text for a system + user message pair."""
