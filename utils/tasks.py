import logging
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from models import Book, BookAnalysis, SummaryStatus
from utils.config import get_settings
from utils.database import SessionLocal
from utils.embeddings.content_extract import bytes_to_text
from utils.embeddings.embedding_ops import upsert_book_embedding_for_book
from utils.llm import create_chat_llm_service
from utils.prompts import (
    BOOK_SUMMARY_SYSTEM,
    REVIEW_ROLLUP_SYSTEM,
    book_summary_user_prompt,
    review_rollup_user_prompt,
)
from utils.storage import create_storage_backend

logger = logging.getLogger(__name__)


def _llm():
    return create_chat_llm_service(get_settings())


async def run_book_summary_task(book_id: UUID) -> None:
    settings = get_settings()
    async with SessionLocal() as session:
        book = await session.get(Book, book_id)
        if not book:
            return
        try:
            storage = create_storage_backend(settings)
            llm = create_chat_llm_service(settings)
            raw = await storage.get(book.storage_key)
            text = bytes_to_text(raw, book.content_type)
            excerpt = text[: settings.summary_max_chars]
            summary = await llm.complete(
                BOOK_SUMMARY_SYSTEM,
                book_summary_user_prompt(excerpt),
            )
            book.summary = summary
            book.summary_status = SummaryStatus.DONE
        except Exception:
            logger.exception("Summary failed for book %s", book_id)
            book.summary_status = SummaryStatus.FAILED
        await session.commit()

    async with SessionLocal() as session:
        try:
            await upsert_book_embedding_for_book(session, settings, book_id)
            await session.commit()
        except Exception:
            logger.exception("Embedding upsert failed for book %s", book_id)
            await session.rollback()


async def run_review_consensus_task(book_id: UUID, review_body: str, rating: int) -> None:
    llm = _llm()
    async with SessionLocal() as session:
        stmt = select(Book).where(Book.id == book_id).options(selectinload(Book.analysis))
        book = (await session.execute(stmt)).scalar_one_or_none()
        if not book:
            return
        analysis = book.analysis
        if not analysis:
            analysis = BookAnalysis(book_id=book.id, rolling_consensus=None)
            session.add(analysis)
            await session.flush()

        previous = analysis.rolling_consensus
        try:
            updated = await llm.complete(
                REVIEW_ROLLUP_SYSTEM,
                review_rollup_user_prompt(previous, review_body, rating),
            )
            analysis.rolling_consensus = updated
        except Exception:
            logger.exception("Consensus update failed for book %s", book_id)
        await session.commit()
