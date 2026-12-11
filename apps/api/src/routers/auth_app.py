"""Sessions for the native app (``/auth/app/*``).

The app's local screens are not served from the community's origin, so they
cannot rely on the browser's httpOnly cookies. Each app install holds its own
session family (``cli: "app"``) and carries its tokens itself: the access
token as a Bearer header, the refresh token in the request body. Nothing here
sets or reads a cookie.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.events.database import get_db_session
from src.db.users import PublicUser
from src.routers.auth import _rotate_refresh, get_token_expiry_ms
from src.security.auth import (
    CLIENT_APP,
    CLIENT_CLAIM,
    FAMILY_CLAIM,
    decode_jwt,
    decode_refresh_token,
    extract_jwt_from_request,
    get_authenticated_user,
    revoke_session_family,
)
from src.security.session_context import AMR_CLAIM, AUTH_METHOD_API_TOKEN
from src.services.auth.session import mint_app_session

router = APIRouter()


class AppRefreshRequest(BaseModel):
    refresh_token: str


@router.post(
    "/sessions",
    summary="Open an app session",
    description=(
        "Open a new session for the native app from the current signed-in "
        "session. The app session is independent: signing out of it leaves "
        "the browser signed in, and the other way round."
    ),
    responses={
        200: {"description": "Access and refresh tokens of the new app session."},
        401: {"description": "No signed-in session"},
        403: {"description": "API tokens cannot open app sessions"},
    },
)
async def open_app_session(
    request: Request,
    current_user=Depends(get_authenticated_user),
):
    if not isinstance(current_user, PublicUser):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only a signed-in person can open an app session",
        )
    token = extract_jwt_from_request(request)
    payload = (decode_jwt(token) if token else None) or {}
    if payload.get(AMR_CLAIM) == AUTH_METHOD_API_TOKEN:
        # A short-lived session an org API token minted for a user (admin
        # impersonation) must not be upgraded into a long-lived, self-renewing
        # app session — that would defeat its deliberately short lifetime.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only a signed-in person can open an app session",
        )
    result = mint_app_session(current_user.email, payload)
    return {
        "access_token": result.access_token,
        "refresh_token": result.refresh_token,
        "expiry": get_token_expiry_ms(),
    }


@router.post(
    "/refresh",
    summary="Refresh an app session",
    description=(
        "Rotate an app refresh token sent in the request body. Only app "
        "refresh tokens are accepted. Subject to IP-based rate limiting."
    ),
    responses={
        200: {"description": "Rotated access and refresh tokens."},
        401: {"description": "Refresh token is missing, invalid, revoked or not an app token"},
        429: {"description": "Too many refresh attempts from this IP"},
    },
)
async def refresh_app_session(
    body: AppRefreshRequest,
    request: Request,
    db_session: AsyncSession = Depends(get_db_session),
):
    return await _rotate_refresh(request, db_session, body.refresh_token, CLIENT_APP)


@router.post(
    "/logout",
    summary="Sign the app out",
    description="End this app session only; the browser and other devices stay signed in.",
    responses={
        200: {"description": "App session ended."},
        401: {"description": "Not a valid app refresh token"},
    },
)
async def logout_app_session(body: AppRefreshRequest):
    payload = decode_refresh_token(body.refresh_token)
    family = payload.get(FAMILY_CLAIM) if payload else None
    if not payload or payload.get(CLIENT_CLAIM) != CLIENT_APP or not family:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    revoke_session_family(family)
    return {"msg": "Logged out"}
