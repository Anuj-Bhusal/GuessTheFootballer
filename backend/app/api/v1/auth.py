"""Authentication endpoints (cookie-based server-side sessions)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.serializers import me_out
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import get_logger
from app.core.rate_limit import hit, rate_limit
from app.db.redis import get_redis
from app.db.session import get_db
from app.models import User
from app.schemas.auth import (
    AuthProvidersOut,
    CsrfOut,
    ForgotPasswordRequest,
    LoginRequest,
    MeOut,
    RegisterRequest,
    ResetPasswordRequest,
    SessionOut,
    VerifyEmailRequest,
    WsTicketOut,
)
from app.schemas.common import ERROR_RESPONSES, Message
from app.security.cookies import clear_session_cookies, set_csrf_cookie, set_session_cookies
from app.security.deps import get_current_user, get_current_user_optional
from app.security.tokens import constant_time_equals
from app.services import auth_service, google_oauth
from app.websocket.tickets import issue_ws_ticket

router = APIRouter(prefix="/auth", tags=["auth"], responses=ERROR_RESPONSES)
log = get_logger(__name__)

OAUTH_STATE_COOKIE = "gtf_oauth_state"
OAUTH_COOKIE_PATH = "/api/v1/auth/google"


async def _start_session(db: AsyncSession, request: Request, response: Response, user: User) -> None:
    """Sign ``user`` in on this browser, ending whatever session the browser had before."""
    await auth_service.revoke_session(db, request.cookies.get(get_settings().session_cookie_name))
    issued = await auth_service.create_session(db, user, request.headers.get("user-agent"))
    set_session_cookies(response, issued.token, issued.expires_at)


@router.get("/csrf", response_model=CsrfOut, summary="Obtain a CSRF token (sets the CSRF cookie)")
async def csrf(request: Request, response: Response) -> CsrfOut:
    existing = request.cookies.get(get_settings().csrf_cookie_name)
    return CsrfOut(csrf_token=set_csrf_cookie(response, existing))


@router.get("/providers", response_model=AuthProvidersOut, summary="Sign-in methods this site offers")
async def providers() -> AuthProvidersOut:
    return AuthProvidersOut(google=get_settings().google_enabled)


@router.post("/guest", response_model=MeOut, dependencies=[Depends(rate_limit("guest", 10, 3600))],
             summary="Play without an account: creates a guest named after a footballer")
async def guest(request: Request, response: Response, current: User | None = Depends(get_current_user_optional),
                db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> MeOut:
    """Idempotent: a browser that is already signed in (as a guest or not) keeps its account."""
    if current is not None:
        return await me_out(db, current)
    # Site-wide budget as well as the per-IP limit, so a botnet cannot fill the database.
    await hit(redis, "guest:all", get_settings().guest_creation_hourly_cap, 3600)
    user = await auth_service.create_guest(db)
    await _start_session(db, request, response, user)
    return await me_out(db, user)


@router.post("/register", response_model=MeOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(rate_limit("register", 5, 600))])
async def register(body: RegisterRequest, request: Request, response: Response,
                   current: User | None = Depends(get_current_user_optional),
                   db: AsyncSession = Depends(get_db)) -> MeOut:
    """Create an account and sign in; a verification e-mail is sent.

    Called by a guest, the guest account itself becomes the new account, so its games
    (and today's daily wins, which start the streak) are kept.
    """
    guest_user = current if current is not None and current.is_guest else None
    user = await auth_service.register(db, email=body.email, username=body.username, password=body.password,
                                       guest=guest_user)
    await _start_session(db, request, response, user)
    return await me_out(db, user)


@router.post("/login", response_model=MeOut, dependencies=[Depends(rate_limit("login", 10, 300))])
async def login(body: LoginRequest, request: Request, response: Response,
                db: AsyncSession = Depends(get_db)) -> MeOut:
    user = await auth_service.authenticate(db, identifier=body.identifier, password=body.password)
    await _start_session(db, request, response, user)
    return await me_out(db, user)


@router.post("/logout", response_model=Message)
async def logout(request: Request, response: Response, db: AsyncSession = Depends(get_db)) -> Message:
    await auth_service.revoke_session(db, request.cookies.get(get_settings().session_cookie_name))
    clear_session_cookies(response)
    return Message(message="Signed out.")


@router.get("/me", response_model=MeOut)
async def me(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> MeOut:
    return await me_out(db, user)


@router.get("/session", response_model=SessionOut, summary="Current session, if any (never 401)")
async def session(user: User | None = Depends(get_current_user_optional),
                  db: AsyncSession = Depends(get_db)) -> SessionOut:
    """Like `/auth/me`, but answers anonymous visitors with 200 `{"authenticated": false}`.

    The web client calls this on every page load; a 401 there would be logged as a browser
    console error for every signed-out visitor.
    """
    if user is None:
        return SessionOut(authenticated=False)
    return SessionOut(authenticated=True, user=await me_out(db, user))


@router.post("/refresh", response_model=MeOut, dependencies=[Depends(rate_limit("refresh", 30, 300))])
async def refresh(request: Request, response: Response, user: User = Depends(get_current_user),
                  db: AsyncSession = Depends(get_db)) -> MeOut:
    """Rotate the session token and extend its lifetime."""
    token = request.cookies.get(get_settings().session_cookie_name, "")
    issued = await auth_service.rotate_session(db, user, token, request.headers.get("user-agent"))
    set_session_cookies(response, issued.token, issued.expires_at)
    return await me_out(db, user)


@router.post("/forgot-password", response_model=Message, status_code=status.HTTP_202_ACCEPTED,
             dependencies=[Depends(rate_limit("forgot", 5, 900))])
async def forgot_password(body: ForgotPasswordRequest, db: AsyncSession = Depends(get_db)) -> Message:
    await auth_service.request_password_reset(db, body.email)
    return Message(message="If an account exists for that e-mail, a reset link has been sent.")


@router.post("/reset-password", response_model=Message, dependencies=[Depends(rate_limit("reset", 10, 900))])
async def reset_password(body: ResetPasswordRequest, response: Response,
                         db: AsyncSession = Depends(get_db)) -> Message:
    await auth_service.reset_password(db, body.token, body.new_password)
    clear_session_cookies(response)
    return Message(message="Your password has been reset. Please sign in.")


@router.post("/verify-email", response_model=Message, dependencies=[Depends(rate_limit("verify", 20, 900))])
async def verify_email(body: VerifyEmailRequest, db: AsyncSession = Depends(get_db)) -> Message:
    await auth_service.verify_email(db, body.token)
    return Message(message="Your e-mail address is verified.")


@router.post("/resend-verification", response_model=Message,
             dependencies=[Depends(rate_limit("resend_verify", 3, 900, by="user"))])
async def resend_verification(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> Message:
    await auth_service.resend_verification(db, user)
    return Message(message="Verification e-mail sent.")


@router.post("/ws-ticket", response_model=WsTicketOut,
             dependencies=[Depends(rate_limit("ws_ticket", 30, 60, by="user"))])
async def ws_ticket(user: User = Depends(get_current_user), redis: Redis = Depends(get_redis)) -> WsTicketOut:
    """Short-lived single-use ticket for opening the realtime WebSocket (`/ws?ticket=...`)."""
    ticket = await issue_ws_ticket(redis, user.id)
    return WsTicketOut(ticket=ticket, expires_in=get_settings().ws_ticket_ttl_seconds)


# ---------------------------------------------------------------- Google sign-in
def _login_error(reason: str) -> RedirectResponse:
    response = RedirectResponse(f"/login?error={reason}", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(OAUTH_STATE_COOKIE, path=OAUTH_COOKIE_PATH)
    return response


@router.get("/google/start", include_in_schema=True, response_class=RedirectResponse,
            dependencies=[Depends(rate_limit("google_start", 30, 600))],
            summary="Begin signing in with Google (browser navigation, not XHR)")
async def google_start(next_path: str = Query("/dashboard", alias="next", max_length=512),
                       redis: Redis = Depends(get_redis)) -> RedirectResponse:
    settings = get_settings()
    if not settings.google_enabled:
        return _login_error("google_unavailable")
    state, url = await google_oauth.begin(redis, next_path)
    response = RedirectResponse(url, status_code=status.HTTP_302_FOUND)
    # SameSite=Lax: sent on Google's top-level redirect back to us, never on cross-site subrequests.
    response.set_cookie(OAUTH_STATE_COOKIE, state, max_age=google_oauth.STATE_TTL_SECONDS, httponly=True,
                        secure=settings.secure_cookies, samesite="lax", path=OAUTH_COOKIE_PATH)
    return response


@router.get("/google/callback", include_in_schema=True, response_class=RedirectResponse,
            dependencies=[Depends(rate_limit("google_callback", 30, 600))],
            summary="Google redirects here after the user chose an account")
async def google_callback(request: Request, code: str | None = Query(None, max_length=2048),
                          state: str | None = Query(None, max_length=256),
                          error: str | None = Query(None, max_length=128),
                          current: User | None = Depends(get_current_user_optional),
                          db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> RedirectResponse:
    if not get_settings().google_enabled:
        return _login_error("google_unavailable")
    if error:
        return _login_error("google_cancelled" if error == "access_denied" else "google_failed")
    if not code or not state or not constant_time_equals(state, request.cookies.get(OAUTH_STATE_COOKIE)):
        log.warning("google_sign_in_rejected", reason="state_mismatch")
        return _login_error("google_failed")
    try:
        identity, next_path = await google_oauth.complete(redis, state, code)
        user, _outcome = await auth_service.sign_in_with_provider(
            db, auth_service.ExternalProfile(provider="google", subject=identity.subject, email=identity.email),
            current)
    except google_oauth.OAuthError as exc:
        log.warning("google_sign_in_rejected", reason=exc.reason)
        return _login_error("google_failed")
    except AppError as exc:
        log.warning("google_sign_in_rejected", reason=exc.code)
        return _login_error("account_disabled" if exc.code == "account_disabled" else "google_failed")
    response = RedirectResponse(next_path, status_code=status.HTTP_303_SEE_OTHER)
    await _start_session(db, request, response, user)
    response.delete_cookie(OAUTH_STATE_COOKIE, path=OAUTH_COOKIE_PATH)
    return response

