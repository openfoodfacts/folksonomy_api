"""Authentication and current user routes."""

import asyncio
import uuid
from typing import Annotated

import aiohttp
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from fastapi.security import OAuth2PasswordRequestForm

from .. import db, settings
from ..models import TokenResponse
from ..utils.auth import CurrentUser, get_user_roles_from_db

router = APIRouter()


def _extract_user_roles(auth_response_data):
    """
    Extract user role information from auth server response
    """
    user_info = auth_response_data.get("user", {})
    is_admin = user_info.get("admin", 0) == 1
    is_moderator = user_info.get("moderator", 0) == 1
    is_user = (
        not is_admin and not is_moderator
    )  # true if both admin and moderator are 0
    return is_admin, is_moderator, is_user


def _normalized_user_id(auth_response_data, supplied_user_id):
    """User id to store the token under.

    The auth server returns the canonical user_id; the value the client
    supplied (form username or session cookie) may differ in case, which
    would otherwise create a second token row for the same user instead
    of replacing the existing one. Fall back to the supplied value when
    the response carries no usable user_id.
    """
    if isinstance(auth_response_data, dict):
        server_user_id = auth_response_data.get("user_id")
        if isinstance(server_user_id, str) and server_user_id:
            return server_user_id
    return supplied_user_id


def _get_auth_server():
    """
    Get the authentication server URL

    It comes from server-side configuration only, never from the request:
    deriving it from the request base URL (Host header) would let any
    caller redirect credentials to a server they control and have the
    roles that server asserts (admin / moderator) trusted.
    """
    # For dev purposes, we can use a static auth server with AUTH_SERVER_STATIC
    # which can be specified in local_settings.py
    if hasattr(settings, "AUTH_SERVER_STATIC") and settings.AUTH_SERVER_STATIC:
        return settings.AUTH_SERVER_STATIC
    return settings.AUTH_SERVER


@router.post("/auth", response_model=TokenResponse, tags=["Authentication"])
async def authentication(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    response: Response,
):
    """
    Authentication: provide user/password and get a bearer token in return

    - **username**: Open Food Facts user_id (not email)
    - **password**: user password (clear text, but HTTPS encrypted)

    token is returned, to be used in later requests with usual "Authorization: bearer token" headers
    """

    user_id = form_data.username
    password = form_data.password
    auth_url = _get_auth_server() + "/cgi/auth.pl"
    auth_data = {"user_id": user_id, "password": password, "body": "1"}
    async with (
        aiohttp.ClientSession() as http_session,
        http_session.post(auth_url, data=auth_data) as resp,
    ):
        status_code = resp.status
        try:
            response_data = await resp.json()
        except (aiohttp.ContentTypeError, ValueError):
            response_data = {}
    if status_code == 200:
        user_id = _normalized_user_id(response_data, user_id)
        token = user_id + "__U" + str(uuid.uuid4())
        is_admin, is_moderator, is_user = _extract_user_roles(response_data)

        cur, _timing = await db.db_exec(
            """
            DELETE FROM auth WHERE user_id = %s;
            INSERT INTO auth (user_id, token, last_use, admin, moderator, "user")
            VALUES (%s, %s, current_timestamp AT TIME ZONE 'GMT', %s, %s, %s);
        """,
            (user_id, user_id, token, is_admin, is_moderator, is_user),
        )
        if cur.rowcount == 1:
            return {"access_token": token, "token_type": "bearer"}
    elif status_code == 403:
        await asyncio.sleep(settings.FAILED_AUTH_WAIT_TIME)  # prevents brute-force
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    elif status_code == 404:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid auth server: 404",
            headers={"WWW-Authenticate": "Bearer"},
        )
    raise HTTPException(status_code=500, detail="Server error")


@router.post("/auth_by_cookie", response_model=TokenResponse, tags=["Authentication"])
async def authentication_by_cookie(
    response: Response, session: str | None = Cookie(None)
):
    """
    Authentication: provide Open Food Facts session cookie and get a bearer token in return

    - **session cookie**: Open Food Facts session cookie

    token is returned, to be used in later requests with usual "Authorization: bearer token" headers
    """
    if not session or session == "":
        raise HTTPException(status_code=422, detail="Missing 'session' cookie")

    try:
        session_data = session.split("&")
        user_id = session_data[session_data.index("user_id") + 1]
    except (ValueError, IndexError):
        raise HTTPException(status_code=422, detail="Malformed 'session' cookie")

    auth_url = _get_auth_server() + "/cgi/auth.pl"
    async with (
        aiohttp.ClientSession() as http_session,
        http_session.post(
            auth_url, cookies={"session": session}, data={"body": "1"}
        ) as resp,
    ):
        status_code = resp.status
        try:
            auth_data = await resp.json()
        except (aiohttp.ContentTypeError, ValueError):
            auth_data = {}

    if status_code == 200:
        user_id = _normalized_user_id(auth_data, user_id)
        token = user_id + "__U" + str(uuid.uuid4())
        is_admin, is_moderator, is_user = _extract_user_roles(auth_data)

        cur, _timing = await db.db_exec(
            """
            DELETE FROM auth WHERE user_id = %s;
            INSERT INTO auth (user_id, token, last_use, admin, moderator, "user")
            VALUES (%s, %s, current_timestamp AT TIME ZONE 'GMT', %s, %s, %s);
            """,
            (user_id, user_id, token, is_admin, is_moderator, is_user),
        )
        if cur.rowcount == 1:
            return {"access_token": token, "token_type": "bearer"}
    elif status_code == 403:
        await asyncio.sleep(settings.FAILED_AUTH_WAIT_TIME)  # prevents brute-force
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    raise HTTPException(status_code=500, detail="Server error")


@router.get("/user/me")
async def get_user_info(user: CurrentUser):
    """
    Get current user roles (admin, moderator, user)
    """
    if not user or not user.user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_roles = await get_user_roles_from_db(user.user_id)

    return {
        "user_id": user.user_id,
        "admin": user_roles["admin"],
        "moderator": user_roles["moderator"],
        "user": user_roles["user"],
    }
