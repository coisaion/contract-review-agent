from __future__ import annotations

import hashlib
import secrets
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from threading import Lock

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.passwords import hash_password, verify_password
from app.config import Settings
from app.models import AuthSession, User, utc_now


SESSION_COOKIE = "contract_review_session"


class LoginRateLimiter:
    def __init__(self, attempts: int = 5, window_seconds: int = 300):
        self.attempts = attempts
        self.window = timedelta(seconds=window_seconds)
        self._failures: dict[str, deque[datetime]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str) -> None:
        now = datetime.now(timezone.utc)
        with self._lock:
            failures = self._failures[key]
            while failures and now - failures[0] > self.window:
                failures.popleft()
            if len(failures) >= self.attempts:
                raise HTTPException(
                    status_code=429,
                    detail="登录失败次数过多，请稍后再试",
                )

    def fail(self, key: str) -> None:
        with self._lock:
            self._failures[key].append(datetime.now(timezone.utc))

    def clear(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


login_limiter = LoginRateLimiter()


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _as_aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class AuthService:
    def __init__(self, db: Session, settings: Settings):
        self.db = db
        self.settings = settings

    def authenticate(
        self,
        *,
        email: str,
        password: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[User, str]:
        normalized = email.strip().lower()
        limiter_key = f"{normalized}:{ip_address or 'local'}"
        login_limiter.check(limiter_key)
        user = self.db.scalar(select(User).where(User.email == normalized))
        if user is None or not user.is_active or not verify_password(password, user.password_hash):
            login_limiter.fail(limiter_key)
            raise HTTPException(status_code=401, detail="邮箱或密码错误")
        login_limiter.clear(limiter_key)

        token = secrets.token_urlsafe(48)
        now = utc_now()
        session = AuthSession(
            id=f"ses_{secrets.token_hex(8)}",
            user_id=user.id,
            token_hash=_token_hash(token),
            expires_at=now + timedelta(hours=self.settings.session_hours),
            last_seen_at=now,
            user_agent=(user_agent or "")[:300] or None,
            ip_address=ip_address,
        )
        user.last_login_at = now
        self.db.add(session)
        self.db.commit()
        return user, token

    def resolve_session(self, token: str | None) -> User | None:
        if not token:
            return None
        session = self.db.scalar(
            select(AuthSession).where(
                AuthSession.token_hash == _token_hash(token),
                AuthSession.revoked_at.is_(None),
            )
        )
        if session is None:
            return None
        now = datetime.now(timezone.utc)
        if _as_aware(session.expires_at) <= now:
            session.revoked_at = now
            self.db.commit()
            return None
        user = self.db.get(User, session.user_id)
        if user is None or not user.is_active:
            return None
        if _as_aware(session.last_seen_at) < now - timedelta(minutes=5):
            session.last_seen_at = now
            self.db.commit()
        return user

    def logout(self, token: str | None) -> None:
        if not token:
            return
        session = self.db.scalar(
            select(AuthSession).where(
                AuthSession.token_hash == _token_hash(token),
                AuthSession.revoked_at.is_(None),
            )
        )
        if session:
            session.revoked_at = utc_now()
            self.db.commit()

    def change_password(
        self,
        user: User,
        *,
        current_password: str,
        new_password: str,
    ) -> None:
        if not verify_password(current_password, user.password_hash):
            raise HTTPException(status_code=400, detail="当前密码不正确")
        if len(new_password) < 8:
            raise HTTPException(status_code=422, detail="新密码至少需要 8 个字符")
        user.password_hash = hash_password(new_password)
        sessions = list(
            self.db.scalars(
                select(AuthSession).where(
                    AuthSession.user_id == user.id,
                    AuthSession.revoked_at.is_(None),
                )
            )
        )
        for session in sessions:
            session.revoked_at = utc_now()
        self.db.commit()
