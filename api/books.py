import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from main import get_storage
from models import Book, BookAnalysis, BookTag, Borrow, Review, SummaryStatus
from schema import (
    BookAnalysisOut,
    BookCreateMeta,
    BookOut,
    BookUpdate,
    PaginatedBooks,
    ReviewCreate,
    ReviewOut,
)
from utils.auth import CurrentUser
from utils.config import Settings, get_settings
from utils.database import get_session
from utils.storage import ObjectStorage
from utils.tasks import run_book_summary_task, run_review_consensus_task

router = APIRouter(prefix="/books", tags=["books"])


def _book_out(book: Book) -> BookOut:
    tags = [t.tag for t in (book.tags or [])]
    return BookOut(
        id=book.id,
        title=book.title,
        author=book.author,
        description=book.description,
        content_type=book.content_type,
        file_size=book.file_size,
        summary=book.summary,
        summary_status=book.summary_status,
        tags=tags,
        created_at=book.created_at,
        updated_at=book.updated_at,
    )


@router.post("", response_model=BookOut, status_code=status.HTTP_201_CREATED)
async def create_book(
    background_tasks: BackgroundTasks,
    _user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    storage: Annotated[ObjectStorage, Depends(get_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
    file: Annotated[UploadFile, File(...)],
    meta_json: Annotated[
        str,
        Form(..., description="JSON: title, author, description?, tags?"),
    ],
) -> BookOut:
    try:
        meta = BookCreateMeta.model_validate_json(meta_json)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid meta JSON: {e}") from e
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    key = f"books/{uuid.uuid4().hex}/{file.filename or 'book.bin'}"
    ct = file.content_type or "application/octet-stream"
    await storage.put(key, data, ct)
    book = Book(
        title=meta.title,
        author=meta.author,
        description=meta.description,
        storage_key=key,
        content_type=ct,
        file_size=len(data),
        summary_status=SummaryStatus.PENDING,
    )
    session.add(book)
    await session.flush()
    for tag in meta.tags:
        session.add(BookTag(book_id=book.id, tag=tag))
    await session.commit()
    await session.refresh(book, attribute_names=["tags"])
    stmt = select(Book).where(Book.id == book.id).options(selectinload(Book.tags))
    book = (await session.execute(stmt)).scalar_one()
    background_tasks.add_task(run_book_summary_task, book.id)
    return _book_out(book)


@router.get("", response_model=PaginatedBooks)
async def list_books(
    _user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    skip: int = 0,
    limit: int = 20,
) -> PaginatedBooks:
    if limit > 100:
        limit = 100
    total = await session.scalar(select(func.count()).select_from(Book)) or 0
    stmt = (
        select(Book)
        .options(selectinload(Book.tags))
        .order_by(Book.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    rows = (await session.execute(stmt)).scalars().all()
    return PaginatedBooks(
        items=[_book_out(b) for b in rows],
        total=int(total),
        skip=skip,
        limit=limit,
    )


@router.get("/{book_id}", response_model=BookOut)
async def get_book(
    book_id: uuid.UUID,
    _user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> BookOut:
    stmt = select(Book).where(Book.id == book_id).options(selectinload(Book.tags))
    book = (await session.execute(stmt)).scalar_one_or_none()
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    return _book_out(book)


@router.put("/{book_id}", response_model=BookOut)
async def update_book(
    book_id: uuid.UUID,
    body: BookUpdate,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> BookOut:
    stmt = select(Book).where(Book.id == book_id).options(selectinload(Book.tags))
    book = (await session.execute(stmt)).scalar_one_or_none()
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    if body.title is not None:
        book.title = body.title
    if body.author is not None:
        book.author = body.author
    if body.description is not None:
        book.description = body.description
    if body.tags is not None:
        await session.execute(delete(BookTag).where(BookTag.book_id == book.id))
        for tag in body.tags:
            session.add(BookTag(book_id=book.id, tag=tag))
    await session.commit()
    await session.refresh(book, attribute_names=["tags"])
    stmt = select(Book).where(Book.id == book_id).options(selectinload(Book.tags))
    book = (await session.execute(stmt)).scalar_one()
    return _book_out(book)


@router.delete("/{book_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_book(
    book_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    storage: Annotated[ObjectStorage, Depends(get_storage)],
) -> None:
    stmt = select(Book).where(Book.id == book_id).options(selectinload(Book.tags))
    book = (await session.execute(stmt)).scalar_one_or_none()
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    key = book.storage_key
    session.delete(book)
    await session.commit()
    try:
        await storage.delete(key)
    except Exception:
        pass


@router.post("/{book_id}/borrow", status_code=status.HTTP_201_CREATED)
async def borrow_book(
    book_id: uuid.UUID,
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict:
    book = await session.get(Book, book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    active_other = await session.scalar(
        select(Borrow.id).where(
            Borrow.book_id == book_id,
            Borrow.returned_at.is_(None),
            Borrow.user_id != user.id,
        )
    )
    if active_other:
        raise HTTPException(status_code=409, detail="Book is borrowed by another user")
    active_self = await session.scalar(
        select(Borrow.id).where(
            Borrow.book_id == book_id,
            Borrow.user_id == user.id,
            Borrow.returned_at.is_(None),
        )
    )
    if active_self:
        raise HTTPException(status_code=409, detail="You already borrowed this book")
    br = Borrow(user_id=user.id, book_id=book_id)
    session.add(br)
    await session.commit()
    return {"borrow_id": str(br.id), "borrowed_at": br.borrowed_at.isoformat()}


@router.post("/{book_id}/return", status_code=status.HTTP_200_OK)
async def return_book(
    book_id: uuid.UUID,
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict:
    stmt = select(Borrow).where(
        Borrow.book_id == book_id,
        Borrow.user_id == user.id,
        Borrow.returned_at.is_(None),
    )
    br = (await session.execute(stmt)).scalar_one_or_none()
    if not br:
        raise HTTPException(status_code=404, detail="No active borrow for this book")
    br.returned_at = datetime.now(UTC)
    await session.commit()
    return {"returned_at": br.returned_at.isoformat()}


@router.post("/{book_id}/reviews", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
async def create_review(
    book_id: uuid.UUID,
    body: ReviewCreate,
    background_tasks: BackgroundTasks,
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Review:
    book = await session.get(Book, book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    ever = await session.scalar(
        select(Borrow.id).where(Borrow.user_id == user.id, Borrow.book_id == book_id)
    )
    if not ever:
        raise HTTPException(
            status_code=403,
            detail="You must borrow this book before reviewing it",
        )
    rev = Review(
        user_id=user.id,
        book_id=book_id,
        rating=body.rating,
        body=body.body,
    )
    session.add(rev)
    await session.commit()
    await session.refresh(rev)
    background_tasks.add_task(run_review_consensus_task, book_id, body.body, body.rating)
    return rev


@router.get("/{book_id}/analysis", response_model=BookAnalysisOut)
async def get_book_analysis(
    book_id: uuid.UUID,
    _user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> BookAnalysisOut:
    book = await session.get(Book, book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    row = await session.get(BookAnalysis, book_id)
    if not row:
        return BookAnalysisOut(
            book_id=book_id,
            rolling_consensus=None,
            updated_at=None,
        )
    return BookAnalysisOut(
        book_id=book_id,
        rolling_consensus=row.rolling_consensus,
        updated_at=row.updated_at,
    )
