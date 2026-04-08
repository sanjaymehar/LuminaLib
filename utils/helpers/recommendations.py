import logging
from collections import defaultdict
from uuid import UUID

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from models import Book, Borrow, UserPreference
from utils.config import get_settings
from utils.embeddings import create_embeddings
from utils.embeddings.embedding_ops import (
    book_text_for_embedding,
    embedding_row_count,
    search_similar_book_ids,
)

logger = logging.getLogger(__name__)


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    denom = (np.linalg.norm(a) * np.linalg.norm(b)) or 1.0
    return float(np.dot(a, b) / denom)


async def _popular_excluding(
    session: AsyncSession,
    borrowed_ids: set[UUID],
    limit: int,
    *,
    reason: str = "popular",
) -> list[tuple[Book, float, str]]:
    stmt = select(Book).options(selectinload(Book.tags))
    books = (await session.execute(stmt)).scalars().all()
    if not books:
        return []
    counts: dict[UUID, int] = defaultdict(int)
    for b in (await session.execute(select(Borrow))).scalars().all():
        counts[b.book_id] += 1
    candidates = [bk for bk in books if bk.id not in borrowed_ids]
    ranked = sorted(candidates, key=lambda bk: counts.get(bk.id, 0), reverse=True)
    return [
        (bk, float(counts.get(bk.id, 0)), reason)
        for bk in ranked[:limit]
    ]


async def _build_user_profile_text(session: AsyncSession, user_id: UUID) -> str:
    prefs = (
        await session.execute(select(UserPreference).where(UserPreference.user_id == user_id))
    ).scalars().all()
    parts: list[str] = [f"tag:{p.tag}" for p in prefs]
    borrows = (
        await session.execute(
            select(Borrow)
            .options(selectinload(Borrow.book).selectinload(Book.tags))
            .where(Borrow.user_id == user_id),
        )
    ).scalars().all()
    for br in borrows:
        if br.book:
            parts.append(book_text_for_embedding(br.book))
    return " ".join(parts)


async def _tag_based_recommend(
    session: AsyncSession,
    user_id: UUID,
    *,
    limit: int,
) -> list[tuple[Book, float, str]]:
    pref_rows = (
        await session.execute(select(UserPreference).where(UserPreference.user_id == user_id))
    ).scalars().all()
    user_vec: dict[str, float] = defaultdict(float)
    for p in pref_rows:
        user_vec[p.tag] += float(p.weight)

    borrows = (
        await session.execute(
            select(Borrow)
            .options(selectinload(Borrow.book).selectinload(Book.tags))
            .where(Borrow.user_id == user_id),
        )
    ).scalars().all()
    borrowed_ids: set[UUID] = set()
    for br in borrows:
        borrowed_ids.add(br.book_id)
        if br.book and br.book.tags:
            for t in br.book.tags:
                user_vec[t.tag] += 0.5

    if not user_vec:
        return await _popular_excluding(
            session,
            borrowed_ids,
            limit,
            reason="popular (no preferences yet)",
        )

    all_tags = sorted(set(user_vec.keys()))
    u = np.array([user_vec[t] for t in all_tags], dtype=float)

    books = (await session.execute(select(Book).options(selectinload(Book.tags)))).scalars().all()
    scored: list[tuple[Book, float, str]] = []
    for book in books:
        if book.id in borrowed_ids:
            continue
        tag_set = {t.tag for t in (book.tags or [])}
        if not tag_set:
            continue
        v = np.array([1.0 if t in tag_set else 0.0 for t in all_tags], dtype=float)
        overlap = [t for t in all_tags if t in tag_set and user_vec[t] > 0]
        score = _cosine(u, v)
        if score > 0:
            reason = f"tag overlap: {', '.join(overlap[:5])}"
            scored.append((book, score, reason))

    scored.sort(key=lambda x: x[1], reverse=True)
    if not scored:
        return await _popular_excluding(
            session,
            borrowed_ids,
            limit,
            reason="popular (no tagged matches)",
        )
    return scored[:limit]


async def recommend_books(
    session: AsyncSession,
    user_id: UUID,
    *,
    limit: int = 10,
) -> list[tuple[Book, float, str]]:
    settings = get_settings()
    borrowed_rows = (
        await session.execute(select(Borrow.book_id).where(Borrow.user_id == user_id))
    ).scalars().all()
    borrowed_ids = set(borrowed_rows)

    if settings.recommend_vector_first and await embedding_row_count(session) > 0:
        profile = await _build_user_profile_text(session, user_id)
        if profile.strip():
            try:
                embedder = create_embeddings(settings)
                query_vec = await embedder.aembed_query(profile)
                if len(query_vec) == settings.embedding_dimensions:
                    candidates = await search_similar_book_ids(
                        session,
                        settings,
                        query_vec,
                        limit=limit * 4,
                    )
                    out: list[tuple[Book, float, str]] = []
                    for bid, score in candidates:
                        if bid in borrowed_ids:
                            continue
                        book = await session.get(Book, bid, options=[selectinload(Book.tags)])
                        if book:
                            out.append(
                                (
                                    book,
                                    float(score),
                                    "langchain embedding + pgvector similarity",
                                )
                            )
                        if len(out) >= limit:
                            break
                    if out:
                        return out[:limit]
            except Exception:
                logger.exception("Vector recommendation path failed; using tag fallback")

    return await _tag_based_recommend(session, user_id, limit=limit)
