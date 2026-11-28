from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.auth.passwords import hash_password, validate_password_strength, verify_password
from app.config import Settings
from app.constants import ALL_ROLES, ROLE_SUBMITTER
from app.models import (
    AuthSession,
    LoginFailure,
    PasswordResetToken,
    User,
    utc_now,
)


SESSION_COOKIE = "contract_review_session"
CSRF_COOKIE = "contract_review_csrf"
def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _as_aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _safe_email(value: str | None) -> str:
    return (value or "").strip().lower()


def _initials(name: str, email: str | None) -> str:
    normalized = name.strip()
    if normalized:
        return normalized[:1].upper()
    return (email or "U")[:1].upper()


class AuthService:
    def __init__(self, db: Session, settings: Settings):
        self.db = db
        self.settings = settings

    def _limiter_key(self, scope: str, identity: str, ip_address: str | None) -> str:
        raw = f"{scope}|{identity.strip().lower()}|{ip_address or 'local'}"
        return hashlib.sha256(
            f"{self.settings.app_secret}:{raw}".encode("utf-8")
        ).hexdigest()

    def _check_rate_limit(self, limiter_key: str) -> None:
        cutoff = utc_now() - timedelta(
            seconds=self.settings.login_rate_limit_window_seconds
        )
        self.db.execute(delete(LoginFailure).where(LoginFailure.created_at < cutoff))
        count = len(
            list(
                self.db.scalars(
                    select(LoginFailure.id).where(
                        LoginFailure.limiter_key == limiter_key,
                        LoginFailure.created_at >= cutoff,
                    )
                )
            )
        )
        if count >= self.settings.login_rate_limit_attempts:
            self.db.commit()
            raise HTTPException(
                status_code=429,
                detail="登录尝试次数过多，请稍后再试",
            )

    def _record_failure(self, limiter_key: str) -> None:
        self.db.add(
            LoginFailure(
                id=f"lof_{uuid.uuid4().hex[:12]}",
                limiter_key=limiter_key,
                created_at=utc_now(),
            )
        )
        self.db.commit()

    def _clear_failures(self, limiter_key: str) -> None:
        self.db.execute(delete(LoginFailure).where(LoginFailure.limiter_key == limiter_key))

    @staticmethod
    def _csrf_token() -> str:
        return secrets.token_urlsafe(32)

    def _new_session(
        self,
        *,
        user: User,
        user_agent: str | None,
        ip_address: str | None,
    ) -> tuple[AuthSession, str, str]:
        now = utc_now()
        session_token = secrets.token_urlsafe(48)
        csrf_token = self._csrf_token()
        session = AuthSession(
            id=f"ses_{secrets.token_hex(8)}",
            user_id=user.id,
            token_hash=_token_hash(session_token),
            csrf_hash=_token_hash(csrf_token),
            expires_at=now + timedelta(hours=self.settings.session_hours),
            last_seen_at=now,
            user_agent=(user_agent or "")[:300] or None,
            ip_address=ip_address,
        )
        user.last_login_at = now
        self.db.add(session)
        self.db.flush()
        return session, session_token, csrf_token

    def authenticate(
        self,
        *,
        email: str,
        password: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[User, str, str]:
        normalized = _safe_email(email)
        limiter_key = self._limiter_key("login", normalized, ip_address)
        self._check_rate_limit(limiter_key)
        user = self.db.scalar(select(User).where(User.email == normalized))
        if (
            user is None
            or not user.is_active
            or not verify_password(password, user.password_hash)
        ):
            self._record_failure(limiter_key)
            raise HTTPException(status_code=401, detail="邮箱或密码错误")
        self._clear_failures(limiter_key)
        _session, session_token, csrf_token = self._new_session(
            user=user,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        self.db.commit()
        return user, session_token, csrf_token

    def get_session(self, token: str | None) -> AuthSession | None:
        if not token:
            return None
        session = self.db.scalar(
            select(AuthSession)
            .where(
                AuthSession.token_hash == _token_hash(token),
                AuthSession.revoked_at.is_(None),
            )
            .options(joinedload(AuthSession.user))
        )
        if session is None:
            return None
        now = utc_now()
        if _as_aware(session.expires_at) <= now:
            session.revoked_at = now
            self.db.commit()
            return None
        if session.user is None or not session.user.is_active:
            return None
        if _as_aware(session.last_seen_at) < now - timedelta(minutes=5):
            session.last_seen_at = now
            self.db.commit()
        return session

    def csrf_valid(self, session: AuthSession, token: str | None) -> bool:
        if not token or not session.csrf_hash:
            return False
        return hmac.compare_digest(_token_hash(token), session.csrf_hash)

    def rotate_csrf(self, session: AuthSession) -> str:
        token = self._csrf_token()
        session.csrf_hash = _token_hash(token)
        self.db.commit()
        return token

    def logout(self, token: str | None) -> None:
        session = self.get_session(token)
        if session:
            session.revoked_at = utc_now()
            self.db.commit()

    def revoke_session(self, user: User, session_id: str) -> bool:
        session = self.db.get(AuthSession, session_id)
        if session is None or session.user_id != user.id:
            raise HTTPException(status_code=404, detail="会话不存在")
        if session.revoked_at is None:
            session.revoked_at = utc_now()
            self.db.commit()
        return True

    def revoke_other_sessions(self, user: User, current_session_id: str) -> int:
        sessions = list(
            self.db.scalars(
                select(AuthSession).where(
                    AuthSession.user_id == user.id,
                    AuthSession.id != current_session_id,
                    AuthSession.revoked_at.is_(None),
                )
            )
        )
        now = utc_now()
        for session in sessions:
            session.revoked_at = now
        self.db.commit()
        return len(sessions)

    def revoke_all_sessions(self, user: User) -> int:
        sessions = list(
            self.db.scalars(
                select(AuthSession).where(
                    AuthSession.user_id == user.id,
                    AuthSession.revoked_at.is_(None),
                )
            )
        )
        now = utc_now()
        for session in sessions:
            session.revoked_at = now
        self.db.commit()
        return len(sessions)

    def list_sessions(
        self,
        user: User,
        *,
        current_session_id: str | None = None,
    ) -> list[dict]:
        sessions = self.db.scalars(
            select(AuthSession)
            .where(
                AuthSession.user_id == user.id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > utc_now(),
            )
            .order_by(AuthSession.created_at.desc())
        )
        return [
            {
                "id": item.id,
                "created_at": item.created_at.isoformat(),
                "expires_at": item.expires_at.isoformat(),
                "last_seen_at": item.last_seen_at.isoformat(),
                "user_agent": item.user_agent,
                "ip_address": item.ip_address,
                "current": item.id == current_session_id,
            }
            for item in sessions
        ]

    def change_password(
        self,
        user: User,
        *,
        current_password: str,
        new_password: str,
    ) -> None:
        if not verify_password(current_password, user.password_hash):
            raise HTTPException(status_code=400, detail="当前密码不正确")
        try:
            validate_password_strength(
                new_password,
                email=user.email,
                name=user.name,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if verify_password(new_password, user.password_hash):
            raise HTTPException(status_code=422, detail="新密码不能与当前密码相同")
        user.password_hash = hash_password(new_password)
        self.revoke_all_sessions(user)

    def request_password_reset(
        self,
        *,
        email: str,
        ip_address: str | None = None,
    ) -> tuple[str | None, str, str | None]:
        normalized = _safe_email(email)
        limiter_key = self._limiter_key("password-reset", normalized, ip_address)
        self._check_rate_limit(limiter_key)
        self._record_failure(limiter_key)
        if not self.settings.password_reset_enabled:
            return None, "disabled", None
        user = self.db.scalar(select(User).where(User.email == normalized))
        if user is None or not user.is_active or not user.password_hash:
            return None, "accepted", None

        now = utc_now()
        existing = list(
            self.db.scalars(
                select(PasswordResetToken).where(
                    PasswordResetToken.user_id == user.id,
                    PasswordResetToken.used_at.is_(None),
                )
            )
        )
        for item in existing:
            item.used_at = now
        token = secrets.token_urlsafe(48)
        reset_record = PasswordResetToken(
            id=f"prt_{uuid.uuid4().hex[:12]}",
            user_id=user.id,
            token_hash=_token_hash(token),
            expires_at=now + timedelta(minutes=self.settings.password_reset_minutes),
        )
        self.db.add(reset_record)
        if self.settings.password_reset_expose_token:
            self.db.commit()
            return token, "debug", None

        reset_url = (
            f"{self.settings.frontend_url.rstrip('/')}/?"
            f"{urlencode({'reset_token': token})}"
        )
        self.db.commit()
        return None, "email", reset_url

    def reset_password(self, *, token: str, new_password: str) -> User:
        record = self.db.scalar(
            select(PasswordResetToken)
            .where(PasswordResetToken.token_hash == _token_hash(token))
            .options(joinedload(PasswordResetToken.user))
        )
        now = utc_now()
        if (
            record is None
            or record.used_at is not None
            or _as_aware(record.expires_at) <= now
            or record.user is None
            or not record.user.is_active
        ):
            raise HTTPException(status_code=400, detail="密码重置链接无效或已过期")
        try:
            validate_password_strength(
                new_password,
                email=record.user.email,
                name=record.user.name,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        record.used_at = now
        record.user.password_hash = hash_password(new_password)
        self.revoke_all_sessions(record.user)
        return record.user

    def upsert_sso_user(
        self,
        *,
        provider: str,
        subject: str,
        email: str,
        name: str | None,
        role: str | None,
        default_role: str | None = None,
        email_verified: bool = True,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[User, str, str]:
        subject = subject.strip()
        normalized_email = _safe_email(email)
        if not subject or not normalized_email:
            raise HTTPException(status_code=401, detail="企业身份缺少必要声明")
        if not email_looks_valid(normalized_email):
            raise HTTPException(status_code=401, detail="企业身份邮箱格式无效")
        if not email_verified:
            raise HTTPException(status_code=403, detail="企业身份邮箱未经验证")
        normalized_role = role if role in ALL_ROLES else None
        user = self.db.scalar(
            select(User).where(
                User.sso_provider == provider,
                User.sso_subject == subject,
            )
        )
        if user is None:
            user = self.db.scalar(select(User).where(User.email == normalized_email))
            if user is not None and user.sso_provider and user.sso_subject:
                raise HTTPException(status_code=409, detail="该邮箱已绑定其他企业身份")
            if user is not None:
                user.sso_provider = provider
                user.sso_subject = subject
        if user is None:
            provider_default = (
                self.settings.saml_default_role
                if provider == "saml"
                else self.settings.oidc_default_role
            )
            role_value = normalized_role or default_role or provider_default
            if role_value not in ALL_ROLES:
                role_value = ROLE_SUBMITTER
            user = User(
                id=f"usr_{uuid.uuid4().hex[:12]}",
                name=(name or normalized_email.split("@", 1)[0])[:80],
                email=normalized_email,
                password_hash=None,
                sso_provider=provider,
                sso_subject=subject,
                role=role_value,
                title="企业身份用户",
                initials=_initials(name or normalized_email, normalized_email),
                color="#2f6f68",
                is_active=True,
            )
            self.db.add(user)
        elif role:
            user.role = role
        if name and name.strip():
            user.name = name.strip()[:80]
            user.initials = _initials(user.name, normalized_email)
        user.email = normalized_email
        _session, session_token, csrf_token = self._new_session(
            user=user,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        self.db.commit()
        return user, session_token, csrf_token


def email_looks_valid(value: str) -> bool:
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", value))
