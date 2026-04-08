from utils.config import Settings
from utils.llm.base import ChatLLMService


class MockChatService(ChatLLMService):
    def __init__(self, _settings: Settings) -> None:
        pass

    async def complete(self, system: str, user: str) -> str:
        snippet = user[:200].replace("\n", " ")
        return f"[mock-llm] Based on instructions: {snippet!r}..."
