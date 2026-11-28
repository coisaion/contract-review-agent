from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import uuid
from datetime import timedelta
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.service import AuthService
from app.config import Settings
from app.constants import ALL_ROLES
from app.models import AuthFlow, utc_now


def _hash_state(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _as_aware(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=utc_now().tzinfo)
    return value


def _role_mapping(raw: str) -> dict[str, str]:
    try:
        value = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    if not isinstance(value, dict):
        return {}
    return {
        str(key): str(role)
        for key, role in value.items()
        if str(role) in ALL_ROLES
    }


def _claim_values(value: Any) -> list[str]:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def map_sso_role(
    claim_value: Any,
    raw_mapping: str,
    default_role: str,
) -> str | None:
    mapping = _role_mapping(raw_mapping)
    for claim in _claim_values(claim_value):
        if claim in mapping:
            return mapping[claim]
    return default_role if default_role in ALL_ROLES else None


class OidcProvider:
    def __init__(self, db: Session, settings: Settings):
        self.db = db
        self.settings = settings

    def _metadata(self) -> dict:
        if not self.settings.oidc_enabled:
            raise HTTPException(status_code=404, detail="OIDC 登录未启用")
        if not self.settings.oidc_issuer or not self.settings.oidc_client_id:
            raise HTTPException(status_code=503, detail="OIDC 配置不完整")
        url = self.settings.oidc_issuer.rstrip("/") + "/.well-known/openid-configuration"
        try:
            response = httpx.get(
                url,
                timeout=self.settings.oidc_http_timeout_seconds,
                follow_redirects=True,
            )
            response.raise_for_status()
            metadata = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(status_code=502, detail=f"无法读取 OIDC 元数据：{exc}") from exc
        if metadata.get("issuer", "").rstrip("/") != self.settings.oidc_issuer.rstrip("/"):
            raise HTTPException(status_code=502, detail="OIDC issuer 不匹配")
        if not metadata.get("authorization_endpoint") or not metadata.get("token_endpoint"):
            raise HTTPException(status_code=502, detail="OIDC 元数据缺少必要端点")
        return metadata

    def authorization_url(self) -> str:
        metadata = self._metadata()
        state = secrets.token_urlsafe(32)
        nonce = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(64)
        challenge = (
            __import__("base64")
            .urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
            .rstrip(b"=")
            .decode("ascii")
        )
        self.db.add(
            AuthFlow(
                id=f"auf_{uuid.uuid4().hex[:12]}",
                provider="oidc",
                state_hash=_hash_state(state),
                payload={
                    "nonce": nonce,
                    "code_verifier": verifier,
                    "redirect_url": self.settings.oidc_redirect_url,
                },
                expires_at=utc_now() + timedelta(minutes=10),
            )
        )
        self.db.commit()
        params = {
            "response_type": "code",
            "client_id": self.settings.oidc_client_id,
            "redirect_uri": self.settings.oidc_redirect_url,
            "scope": self.settings.oidc_scopes,
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        return str(httpx.URL(metadata["authorization_endpoint"]).copy_merge_params(params))

    def complete(
        self,
        *,
        code: str,
        state: str,
        user_agent: str | None,
        ip_address: str | None,
    ) -> tuple[str, str]:
        flow = self.db.scalar(
            select(AuthFlow).where(
                AuthFlow.provider == "oidc",
                AuthFlow.state_hash == _hash_state(state),
            )
        )
        if (
            flow is None
            or flow.used_at is not None
            or _as_aware(flow.expires_at) <= utc_now()
        ):
            raise HTTPException(status_code=400, detail="SSO 登录状态无效或已过期")
        flow.used_at = utc_now()
        self.db.commit()

        metadata = self._metadata()
        try:
            token_response = httpx.post(
                metadata["token_endpoint"],
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": self.settings.oidc_redirect_url,
                    "client_id": self.settings.oidc_client_id,
                    "client_secret": self.settings.oidc_client_secret,
                    "code_verifier": flow.payload["code_verifier"],
                },
                timeout=self.settings.oidc_http_timeout_seconds,
            )
            token_response.raise_for_status()
            tokens = token_response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(status_code=502, detail=f"OIDC 令牌交换失败：{exc}") from exc
        id_token = tokens.get("id_token")
        if not id_token:
            raise HTTPException(status_code=502, detail="OIDC 未返回 id_token")

        try:
            import jwt

            jwks_client = jwt.PyJWKClient(
                metadata["jwks_uri"],
                cache_keys=True,
                timeout=self.settings.oidc_http_timeout_seconds,
            )
            signing_key = jwks_client.get_signing_key_from_jwt(id_token)
            claims = jwt.decode(
                id_token,
                signing_key.key,
                algorithms=metadata.get(
                    "id_token_signing_alg_values_supported",
                    ["RS256"],
                ),
                audience=self.settings.oidc_client_id,
                issuer=metadata["issuer"],
                options={"require": ["exp", "iat", "sub", "iss", "aud"]},
            )
        except Exception as exc:
            raise HTTPException(status_code=401, detail=f"OIDC 身份令牌校验失败：{exc}") from exc
        if not hmac.compare_digest(
            str(claims.get("nonce", "")),
            str(flow.payload.get("nonce", "")),
        ):
            raise HTTPException(status_code=401, detail="OIDC nonce 校验失败")
        email = str(claims.get("email") or "").strip().lower()
        if not email:
            raise HTTPException(status_code=401, detail="OIDC 未返回邮箱声明")
        role = map_sso_role(
            claims.get(self.settings.oidc_role_claim),
            self.settings.oidc_role_mapping,
            "",
        )
        _user, session_token, csrf_token = AuthService(
            self.db,
            self.settings,
        ).upsert_sso_user(
            provider="oidc",
            subject=str(claims.get("sub")),
            email=email,
            name=str(claims.get("name") or claims.get("preferred_username") or ""),
            role=role,
            email_verified=claims.get("email_verified") in (True, "true", "1", 1),
            user_agent=user_agent,
            ip_address=ip_address,
        )
        return session_token, csrf_token


def _saml_settings(settings: Settings) -> dict:
    if not settings.saml_enabled:
        raise HTTPException(status_code=404, detail="SAML 登录未启用")
    required = (
        settings.saml_idp_entity_id,
        settings.saml_idp_sso_url,
        settings.saml_idp_x509_cert,
    )
    if not all(required):
        raise HTTPException(status_code=503, detail="SAML 配置不完整")
    return {
        "strict": True,
        "debug": False,
        "sp": {
            "entityId": settings.saml_sp_entity_id,
            "assertionConsumerService": {
                "url": settings.saml_acs_url,
                "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST",
            },
            "NameIDFormat": "urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress",
            "x509cert": settings.saml_sp_x509_cert or None,
            "privateKey": settings.saml_sp_private_key or None,
        },
        "idp": {
            "entityId": settings.saml_idp_entity_id,
            "singleSignOnService": {
                "url": settings.saml_idp_sso_url,
                "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect",
            },
            "x509cert": settings.saml_idp_x509_cert,
        },
        "security": {
            "wantAssertionsSigned": True,
            "wantMessagesSigned": False,
            "authnRequestsSigned": bool(
                settings.saml_sp_private_key and settings.saml_sp_x509_cert
            ),
        },
    }


def _saml_request_data(request) -> dict:
    return {
        "https": "on" if request.url.scheme == "https" else "off",
        "http_host": request.url.hostname,
        "server_port": request.url.port or (443 if request.url.scheme == "https" else 80),
        "script_name": request.url.path,
        "get_data": dict(request.query_params),
        "post_data": {},
    }


def saml_metadata(settings: Settings) -> str:
    try:
        from onelogin.saml2.settings import OneLogin_Saml2_Settings
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="SAML 依赖未安装") from exc
    try:
        return OneLogin_Saml2_Settings(_saml_settings(settings)).get_sp_metadata()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"SAML 元数据生成失败：{exc}") from exc


def saml_login(db: Session, settings: Settings, request) -> str:
    try:
        from onelogin.saml2.auth import OneLogin_Saml2_Auth
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="SAML 依赖未安装") from exc
    auth = OneLogin_Saml2_Auth(_saml_request_data(request), old_settings=_saml_settings(settings))
    relay_state = secrets.token_urlsafe(32)
    redirect_url = auth.login(return_to=relay_state)
    db.add(
        AuthFlow(
            id=f"auf_{uuid.uuid4().hex[:12]}",
            provider="saml",
            state_hash=_hash_state(relay_state),
            payload={"request_id": auth.get_last_request_id()},
            expires_at=utc_now() + timedelta(minutes=10),
        )
    )
    db.commit()
    return redirect_url


def saml_complete(
    db: Session,
    settings: Settings,
    request,
    *,
    saml_response: str,
    relay_state: str | None,
    user_agent: str | None,
    ip_address: str | None,
) -> tuple[str, str]:
    try:
        from onelogin.saml2.auth import OneLogin_Saml2_Auth
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="SAML 依赖未安装") from exc
    if not relay_state:
        raise HTTPException(status_code=400, detail="SAML RelayState 缺失")
    flow = db.scalar(
        select(AuthFlow).where(
            AuthFlow.provider == "saml",
            AuthFlow.state_hash == _hash_state(relay_state),
        )
    )
    if (
        flow is None
        or flow.used_at is not None
        or _as_aware(flow.expires_at) <= utc_now()
    ):
        raise HTTPException(status_code=400, detail="SAML 登录状态无效或已过期")
    request_data = _saml_request_data(request)
    request_data["post_data"] = {"SAMLResponse": saml_response}
    auth = OneLogin_Saml2_Auth(request_data, old_settings=_saml_settings(settings))
    try:
        auth.process_response(request_id=flow.payload.get("request_id"))
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"SAML 响应校验失败：{exc}") from exc
    if auth.get_errors():
        reason = auth.get_last_error_reason() or ", ".join(auth.get_errors())
        raise HTTPException(status_code=401, detail=f"SAML 响应无效：{reason}")
    if not auth.is_authenticated():
        raise HTTPException(status_code=401, detail="SAML 身份验证未通过")
    flow.used_at = utc_now()
    db.commit()

    attributes = auth.get_attributes()
    email_values = _claim_values(
        attributes.get(settings.saml_email_attribute)
        or auth.get_nameid()
    )
    email = email_values[0].strip().lower() if email_values else ""
    name_values = _claim_values(attributes.get(settings.saml_name_attribute))
    role = map_sso_role(
        attributes.get(settings.saml_role_attribute),
        settings.saml_role_mapping,
        "",
    )
    subject_values = _claim_values(auth.get_nameid())
    subject = subject_values[0] if subject_values else email
    _user, session_token, csrf_token = AuthService(
        db,
        settings,
    ).upsert_sso_user(
        provider="saml",
        subject=subject,
        email=email,
        name=name_values[0] if name_values else None,
        role=role,
        email_verified=True,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    return session_token, csrf_token
