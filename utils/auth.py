from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models import User, UserToken
from utils.config import Settings, get_settings
from utils.database import get_session

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

security_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def _encode(
    settings: Settings,
    subject: str,
    *,
    secret: str,
    token_type: str,
    expire_at: datetime,
) -> str:
    exp_ts = int(expire_at.timestamp())
    payload: dict[str, Any] = {
        "sub": subject,
        "exp": exp_ts,
        "type": token_type,
    }
    return jwt.encode(payload, secret, algorithm=settings.jwt_algorithm)


def create_access_token(settings: Settings, subject: str) -> tuple[str, datetime]:
    expire = datetime.now(UTC) + timedelta(minutes=settings.access_token_expire_minutes)
    token = _encode(
        settings,
        subject,
        secret=settings.jwt_secret,
        token_type="access",
        expire_at=expire,
    )
    return token, expire


def create_refresh_token(settings: Settings, subject: str) -> tuple[str, datetime]:
    expire = datetime.now(UTC) + timedelta(minutes=settings.refresh_token_expire_minutes)
    token = _encode(
        settings,
        subject,
        secret=settings.jwt_refresh_secret,
        token_type="refresh",
        expire_at=expire,
    )
    return token, expire


def decode_access_token(settings: Settings, token: str) -> dict[str, Any]:
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def decode_refresh_token(settings: Settings, token: str) -> dict[str, Any]:
    return jwt.decode(
        token,
        settings.jwt_refresh_secret,
        algorithms=[settings.jwt_algorithm],
    )


def safe_decode_access(settings: Settings, token: str) -> dict[str, Any] | None:
    try:
        return decode_access_token(settings, token)
    except JWTError:
        return None


def safe_decode_refresh(settings: Settings, token: str) -> dict[str, Any] | None:
    try:
        return decode_refresh_token(settings, token)
    except JWTError:
        return None


class JWTBearer(HTTPBearer):
    """Bearer credentials after a quick JWT check; DB session validation still required."""

    def __init__(self, auto_error: bool = True) -> None:
        super().__init__(auto_error=auto_error)

    async def __call__(self, request: Request) -> HTTPAuthorizationCredentials:
        credentials = await super().__call__(request)
        if credentials.scheme.lower() != "bearer":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid authentication scheme.",
            )
        settings = get_settings()
        payload = safe_decode_access(settings, credentials.credentials)
        if not payload or payload.get("type") != "access":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid token or expired token.",
            )
        return credentials


async def get_current_user(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_session)],
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(security_scheme)],
) -> User:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    token = creds.credentials
    payload = safe_decode_access(settings, token)
    if not payload or payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid token or expired token.",
        )
    sub = payload.get("sub")
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid token or expired token.",
        )
    try:
        uid = UUID(sub)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid token or expired token.",
        ) from exc

    row = await session.scalar(
        select(UserToken).where(
            UserToken.access_token == token,
            UserToken.user_id == uid,
            UserToken.status.is_(True),
        )
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Token blocked")

    user = await session.get(User, uid)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
