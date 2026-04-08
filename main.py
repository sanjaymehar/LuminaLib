import logging
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI

from utils.config import Settings, get_settings
from utils.llm import ChatLLMService, create_chat_llm_service
from utils.storage import ObjectStorage, create_storage_backend

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def get_storage(settings: Annotated[Settings, Depends(get_settings)]) -> ObjectStorage:
    return create_storage_backend(settings)


def get_llm(settings: Annotated[Settings, Depends(get_settings)]) -> ChatLLMService:
    return create_chat_llm_service(settings)


from api.auth import router as auth_router
from api.books import router as books_router
from api.intel import router as intel_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    backend = settings.storage_backend.strip().lower()
    if backend in ("minio", "s3", "aws", "aws_s3"):
        storage = create_storage_backend(settings)
        await storage.ensure_bucket()
        bucket = (
            settings.minio_bucket
            if backend == "minio"
            else settings.aws_bucket
        )
        logger.info("Object storage bucket ready (%s): %s", backend, bucket)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.include_router(auth_router)
    app.include_router(books_router)
    app.include_router(intel_router)

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
