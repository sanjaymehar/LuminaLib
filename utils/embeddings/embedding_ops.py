import logging
from uuid import UUID

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from models import Book, BookEmbedding
from utils.config import Settings
from utils.embeddings import create_embeddings

logger = logging.getLogger(__name__)


def _pg_vector_literal(vec: list[float]) -> str:
    return "[" + ",".join(str(float(x)) for x in vec) + "]"


def book_text_for_embedding(book: Book) -> str:
    tags = " ".join(t.tag for t in (book.tags or []))
    return " ".join(
        part
        for part in (
            book.title,
            book.author,
            tags,
            book.description or "",
            book.summary or "",
        )
        if part
    )


async def upsert_book_embedding_for_book(
    session: AsyncSession,
    settings: Settings,
    book_id: UUID,
) -> None:
    stmt = select(Book).where(Book.id == book_id).options(selectinload(Book.tags))
    book = (await session.execute(stmt)).scalar_one_or_none()
    if not book:
        return
    text_in = book_text_for_embedding(book)
    if not text_in.strip():
        return
    embedder = create_embeddings(settings)
    vec = await embedder.aembed_query(text_in)
    if len(vec) != settings.embedding_dimensions:
        logger.warning(
            "Embedding length %s != expected %s; check EMBEDDING_BACKEND / model / DB vector dim",
            len(vec),
            settings.embedding_dimensions,
        )
        return

    lit = _pg_vector_literal(vec)
    await session.execute(
        text(
            """
            INSERT INTO book_embeddings (book_id, embedding)
            VALUES (:bid, CAST(:emb AS vector))
            ON CONFLICT (book_id) DO UPDATE SET embedding = EXCLUDED.embedding
            """
        ),
        {"bid": book_id, "emb": lit},
    )


async def embedding_row_count(session: AsyncSession) -> int:
    n = await session.scalar(select(func.count()).select_from(BookEmbedding))
    return int(n or 0)


async def search_similar_book_ids(
    session: AsyncSession,
    settings: Settings,
    query_vector: list[float],
    *,
    limit: int,
    fetch_multiplier: int = 4,
) -> list[tuple[UUID, float]]:
    if len(query_vector) != settings.embedding_dimensions:
        return []
    lit = _pg_vector_literal(query_vector)
    fetch = max(limit * fetch_multiplier, limit + 5)
    rows = (
        await session.execute(
            text(
                """
                SELECT book_id,
                       1 - (embedding <=> CAST(:qv AS vector)) AS score
                FROM book_embeddings
                ORDER BY embedding <=> CAST(:qv AS vector)
                LIMIT :lim
                """
            ),
            {"qv": lit, "lim": fetch},
        )
    ).all()
    return [(r[0], float(r[1])) for r in rows]


async def delete_embedding_for_book(session: AsyncSession, book_id: UUID) -> None:
    await session.execute(delete(BookEmbedding).where(BookEmbedding.book_id == book_id))
