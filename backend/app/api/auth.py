from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, BackgroundTasks, Form, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from app.api.deps import CurrentSession, DbSession, RuntimeSettings
from app.application.serializers import user_dict
from app.auth.service import CSRF_COOKIE, SESSION_COOKIE, AuthService
from app.auth.sso import (
    OidcProvider,
    saml_complete,
    saml_login,
    saml_metadata,
)
from app.schemas import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    ResetPasswordRequest,
)
from app.services.email import deliver_password_reset_email


router = APIRouter(prefix="/auth", tags=["auth"])


def _set_auth_cookies(
    response: Response,
    *,
    session_token: str,
    csrf_token: str,
    settings,
) -> None:
    max_age = settings.session_hours * 3600
    response.set_cookie(
        key=SESSION_COOKIE,
        value=session_token,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE,
        value=csrf_token,
        httponly=False,
        secure=settings.secure_cookies,
        samesite="lax",
        max_age=max_age,
        path="/",
    )


def _delete_auth_cookies(response: Response, settings) -> None:
    response.delete_cookie(
        SESSION_COOKIE,
        path="/",
        secure=settings.secure_cookies,
        samesite="lax",
    )
    response.delete_cookie(
        CSRF_COOKIE,
        path="/",
        secure=settings.secure_cookies,
        samesite="lax",
    )


@router.post("/login")
def login(
    payload: LoginRequest,
    response: Response,
    request: Request,
    db: DbSession,
    settings: RuntimeSettings,
) -> dict:
    user, session_token, csrf_token = AuthService(db, settings).authenticate(
        email=payload.email,
        password=payload.password,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    _set_auth_cookies(
        response,
        session_token=session_token,
        csrf_token=csrf_token,
        settings=settings,
    )
    return {"user": user_dict(user), "csrf_token": csrf_token}


@router.post("/logout")
def logout(
    response: Response,
    request: Request,
    db: DbSession,
    settings: RuntimeSettings,
    _session: CurrentSession,
) -> dict:
    AuthService(db, settings).logout(request.cookies.get(SESSION_COOKIE))
    _delete_auth_cookies(response, settings)
    return {"ok": True}


@router.get("/me")
def me(session: CurrentSession) -> dict:
    return {"user": user_dict(session.user)}


@router.get("/csrf")
def refresh_csrf(
    response: Response,
    db: DbSession,
    settings: RuntimeSettings,
    session: CurrentSession,
) -> dict:
    token = AuthService(db, settings).rotate_csrf(session)
    response.set_cookie(
        key=CSRF_COOKIE,
        value=token,
        httponly=False,
        secure=settings.secure_cookies,
        samesite="lax",
        max_age=settings.session_hours * 3600,
        path="/",
    )
    return {"csrf_token": token}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    db: DbSession,
    settings: RuntimeSettings,
    session: CurrentSession,
) -> dict:
    AuthService(db, settings).change_password(
        session.user,
        current_password=payload.current_password,
        new_password=payload.new_password,
    )
    _delete_auth_cookies(response, settings)
    return {"ok": True, "message": "密码已修改，请重新登录"}


@router.post("/password/forgot")
def forgot_password(
    payload: ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    db: DbSession,
    settings: RuntimeSettings,
) -> dict:
    token, delivery, reset_url = AuthService(db, settings).request_password_reset(
        email=payload.email,
        ip_address=request.client.host if request.client else None,
    )
    if delivery == "disabled":
        message = "密码重置当前未启用，请联系管理员"
    else:
        message = "如果账户存在，密码重置请求已受理"
    if delivery == "email" and reset_url:
        background_tasks.add_task(
            deliver_password_reset_email,
            settings,
            recipient=payload.email.strip().lower(),
            reset_url=reset_url,
        )
        response_delivery = "accepted"
    elif delivery == "disabled":
        response_delivery = "disabled"
    elif delivery == "debug":
        response_delivery = "debug"
    else:
        response_delivery = "accepted"
    return {
        "ok": True,
        "message": message,
        "delivery": response_delivery,
        "reset_token": token,
    }


@router.post("/password/reset")
def reset_password(
    payload: ResetPasswordRequest,
    response: Response,
    db: DbSession,
    settings: RuntimeSettings,
) -> dict:
    AuthService(db, settings).reset_password(
        token=payload.token,
        new_password=payload.new_password,
    )
    _delete_auth_cookies(response, settings)
    return {"ok": True, "message": "密码已重置，请重新登录"}


@router.get("/sessions")
def list_sessions(
    db: DbSession,
    settings: RuntimeSettings,
    session: CurrentSession,
) -> list[dict]:
    return AuthService(db, settings).list_sessions(
        session.user,
        current_session_id=session.id,
    )


@router.post("/sessions/{session_id}/revoke")
def revoke_session(
    session_id: str,
    response: Response,
    db: DbSession,
    settings: RuntimeSettings,
    current_session: CurrentSession,
) -> dict:
    AuthService(db, settings).revoke_session(current_session.user, session_id)
    if session_id == current_session.id:
        _delete_auth_cookies(response, settings)
    return {"ok": True}


@router.post("/sessions/revoke-others")
def revoke_other_sessions(
    db: DbSession,
    settings: RuntimeSettings,
    session: CurrentSession,
) -> dict:
    count = AuthService(db, settings).revoke_other_sessions(
        session.user,
        session.id,
    )
    return {"ok": True, "count": count}


@router.get("/sso/status")
def sso_status(settings: RuntimeSettings) -> dict:
    return {
        "oidc_enabled": settings.oidc_enabled,
        "saml_enabled": settings.saml_enabled,
        "password_login_enabled": True,
        "password_reset_enabled": settings.password_reset_enabled,
    }


@router.get("/sso/oidc/login")
def oidc_login(db: DbSession, settings: RuntimeSettings) -> RedirectResponse:
    url = OidcProvider(db, settings).authorization_url()
    return RedirectResponse(url, status_code=302)


@router.get("/sso/oidc/callback")
def oidc_callback(
    request: Request,
    db: DbSession,
    settings: RuntimeSettings,
    code: str = "",
    state: str = "",
    error: str = "",
) -> RedirectResponse:
    if error:
        query = urlencode({"sso_error": error})
        return RedirectResponse(f"{settings.frontend_url.rstrip('/')}/?{query}", status_code=302)
    if not code or not state:
        raise HTTPException(status_code=400, detail="OIDC 回调参数不完整")
    session_token, csrf_token = OidcProvider(db, settings).complete(
        code=code,
        state=state,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    response = RedirectResponse(settings.frontend_url, status_code=302)
    _set_auth_cookies(
        response,
        session_token=session_token,
        csrf_token=csrf_token,
        settings=settings,
    )
    return response


@router.get("/sso/saml/metadata")
def saml_sp_metadata(settings: RuntimeSettings) -> Response:
    metadata = saml_metadata(settings)
    return Response(metadata, media_type="application/samlmetadata+xml")


@router.get("/sso/saml/login")
def saml_login_redirect(
    request: Request,
    db: DbSession,
    settings: RuntimeSettings,
) -> RedirectResponse:
    return RedirectResponse(saml_login(db, settings, request), status_code=302)


@router.post("/sso/saml/acs")
def saml_acs(
    request: Request,
    response: Response,
    db: DbSession,
    settings: RuntimeSettings,
    SAMLResponse: str = Form(...),
    RelayState: str = Form(default=""),
) -> RedirectResponse:
    session_token, csrf_token = saml_complete(
        db,
        settings,
        request,
        saml_response=SAMLResponse,
        relay_state=RelayState,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    redirect = RedirectResponse(settings.frontend_url, status_code=302)
    _set_auth_cookies(
        redirect,
        session_token=session_token,
        csrf_token=csrf_token,
        settings=settings,
    )
    return redirect
