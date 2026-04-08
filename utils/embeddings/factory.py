from langchain_core.embeddings import Embeddings

from utils.config import Settings


def create_embeddings(settings: Settings) -> Embeddings:
    name = settings.embedding_backend.strip().lower()

    if name == "mock":
        from langchain_core.embeddings import FakeEmbeddings

        return FakeEmbeddings(size=settings.embedding_dimensions)

    if name == "openai":
        from langchain_openai import OpenAIEmbeddings

        return OpenAIEmbeddings(
            model=settings.embedding_model_openai,
            api_key=settings.openai_api_key or None,
            dimensions=settings.embedding_dimensions,
        )

    if name == "ollama":
        from langchain_ollama import OllamaEmbeddings

        return OllamaEmbeddings(
            model=settings.embedding_model_ollama,
            base_url=settings.ollama_base_url,
        )

    if name in ("gemini", "google"):
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        return GoogleGenerativeAIEmbeddings(
            model=settings.embedding_model_gemini,
            google_api_key=settings.google_api_key or None,
        )

    raise ValueError(
        f"Unknown EMBEDDING_BACKEND {settings.embedding_backend!r}; "
        "expected openai, ollama, gemini, or mock",
    )
