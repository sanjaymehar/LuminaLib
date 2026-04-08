from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from schema import RecommendationItem
from utils.auth import CurrentUser
from utils.database import get_session
from utils.helpers.recommendations import recommend_books

router = APIRouter(tags=["intel"])


@router.get("/recommendations", response_model=list[RecommendationItem])
async def recommendations(
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    limit: int = 10,
) -> list[RecommendationItem]:
    if limit > 50:
        limit = 50
    rows = await recommend_books(session, user.id, limit=limit)
    return [
        RecommendationItem(
            book_id=b.id,
            title=b.title,
            author=b.author,
            score=round(score, 4),
            reason=reason,
        )
        for b, score, reason in rows
    ]
