from langchain_core.language_models.chat_models import BaseChatModel

from utils.config import Settings
from utils.llm.base import ChatLLMService
from utils.llm.langchain_chat import LangChainChatService
from utils.llm.mock_service import MockChatService


def create_chat_llm_service(settings: Settings) -> ChatLLMService:
    name = settings.llm_backend.strip().lower()
    if name == "mock":
        return MockChatService(settings)

    model = _build_chat_model(settings)
    return LangChainChatService(model)


def _build_chat_model(settings: Settings) -> BaseChatModel:
    name = settings.llm_backend.strip().lower()
    timeout = float(settings.llm_timeout_seconds)

    if name == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=settings.openai_model,
            api_key=settings.openai_api_key or None,
            timeout=timeout,
        )

    if name == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=settings.ollama_model,
            base_url=settings.ollama_base_url,
            timeout=timeout,
        )

    if name in ("gemini", "google"):
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=settings.gemini_model,
            google_api_key=settings.google_api_key or None,
        )

    raise ValueError(
        f"Unknown LLM_BACKEND {settings.llm_backend!r}; "
        "expected openai, ollama, gemini, or mock",
    )
