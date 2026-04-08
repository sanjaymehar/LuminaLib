from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from models import User, UserPreference, UserToken
from schema import (
    ChangePasswordRequest,
    LoginRequest,
    PreferenceOut,
    PreferenceUpsert,
    RefreshRequest,
    SignupRequest,
    TokenSchema,
    UserPublic,
    UserUpdate,
)
from utils.auth import (
    CurrentUser,
    create_access_token,
    create_refresh_token,
    hash_password,
    safe_decode_refresh,
    security_scheme,
    verify_password,
)
from utils.config import Settings, get_settings
from utils.database import get_session

router = APIRouter(prefix="/auth", tags=["auth"])

_INVALID_REFRESH = "Invalid refresh token"


@router.post("/signup", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
async def signup(
    body: SignupRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> User:
    email = body.email.lower()
    exists = await session.scalar(select(User.id).where(User.email == email))
    if exists:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    user = User(
        email=email,
        hashed_password=hash_password(body.password),
        full_name=body.full_name,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


@router.post("/login", response_model=TokenSchema)
async def login(
    body: LoginRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenSchema:
    user = await session.scalar(select(User).where(User.email == body.email.lower()))
    if user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Incorrect email")
    if not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Incorrect password")
    access, access_exp = create_access_token(settings, str(user.id))
    refresh, _refresh_exp = create_refresh_token(settings, str(user.id))
    row = UserToken(
        user_id=user.id,
        access_token=access,
        refresh_token=refresh,
        status=True,
    )
    session.add(row)
    await session.commit()
    return TokenSchema(
        access_token=access,
        refresh_token=refresh,
        expires_at=access_exp,
    )


@router.post("/refresh", response_model=TokenSchema)
async def refresh_tokens(
    body: RefreshRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenSchema:
    payload = safe_decode_refresh(settings, body.refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=_INVALID_REFRESH)
    sub = payload.get("sub")
    if not sub:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=_INVALID_REFRESH)
    row = await session.scalar(
        select(UserToken).where(
            UserToken.refresh_token == body.refresh_token,
            UserToken.status.is_(True),
        )
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=_INVALID_REFRESH)
    access, access_exp = create_access_token(settings, sub)
    refresh, _re = create_refresh_token(settings, sub)
    row.access_token = access
    row.refresh_token = refresh
    await session.commit()
    return TokenSchema(
        access_token=access,
        refresh_token=refresh,
        expires_at=access_exp,
    )


@router.post("/logout")
async def logout(
    session: Annotated[AsyncSession, Depends(get_session)],
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(security_scheme)],
) -> dict[str, str]:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing bearer token")
    token = creds.credentials
    row = await session.scalar(select(UserToken).where(UserToken.access_token == token))
    if row:
        row.status = False
        await session.commit()
    await _purge_expired_sessions(session)
    return {"message": "Logout successfully"}


async def _purge_expired_sessions(session: AsyncSession) -> None:
    """Drop very old inactive rows (article-style housekeeping)."""
    cutoff = datetime.now(UTC) - timedelta(days=30)
    await session.execute(
        delete(UserToken).where(UserToken.status.is_(False), UserToken.created_at < cutoff)
    )
    await session.commit()


@router.post("/change-password")
async def change_password(
    body: ChangePasswordRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, str]:
    user = await session.scalar(select(User).where(User.email == body.email.lower()))
    if user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User not found")
    if not verify_password(body.old_password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid old password")
    user.hashed_password = hash_password(body.new_password)
    await session.execute(delete(UserToken).where(UserToken.user_id == user.id))
    await session.commit()
    return {"message": "Password changed successfully"}


@router.get("/me", response_model=UserPublic)
async def me(user: CurrentUser) -> User:
    return user


@router.patch("/me", response_model=UserPublic)
async def update_me(
    body: UserUpdate,
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> User:
    if body.full_name is not None:
        user.full_name = body.full_name
    await session.commit()
    await session.refresh(user)
    return user


@router.get("/preferences", response_model=list[PreferenceOut])
async def list_preferences(
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[PreferenceOut]:
    rows = (
        await session.execute(select(UserPreference).where(UserPreference.user_id == user.id))
    ).scalars().all()
    return [PreferenceOut(tag=r.tag, weight=r.weight) for r in rows]


@router.put("/preferences", response_model=list[PreferenceOut])
async def replace_preferences(
    body: list[PreferenceUpsert],
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[PreferenceOut]:
    await session.execute(delete(UserPreference).where(UserPreference.user_id == user.id))
    for p in body:
        session.add(
            UserPreference(user_id=user.id, tag=p.tag.strip().lower(), weight=p.weight)
        )
    await session.commit()
    rows = (
        await session.execute(select(UserPreference).where(UserPreference.user_id == user.id))
    ).scalars().all()
    return [PreferenceOut(tag=r.tag, weight=r.weight) for r in rows]
