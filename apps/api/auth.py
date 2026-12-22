"""Verify each provider exchange independently. Never return a provider token to the caller."""

from dataclasses import dataclass
from uuid import UUID

import httpx
from supabase_auth import SyncGoTrueClient
from supabase_auth.errors import AuthApiError

from .contracts import Confirmation, Login, Signup


@dataclass(frozen=True)
class Identity:
    actor: UUID
    expires: int


class Denied(Exception):
    def __init__(self, status: int, code: str):
        super().__init__(code)
        self.status = status
        self.code = code


def authenticate(url: str, key: str, data: Login | Confirmation) -> Identity | None:
    signup = isinstance(data, Signup)
    confirm = isinstance(data, Confirmation)
    denied = Denied(
        400 if signup else 401,
        "INVALID_SIGNUP" if signup else "INVALID_CODE" if confirm else "INCORRECT_CREDENTIALS",
    )
    with httpx.Client(timeout=5, follow_redirects=False, trust_env=False) as http:
        auth = SyncGoTrueClient(
            url=url,
            headers={"apikey": key},
            persist_session=False,
            auto_refresh_token=False,
            http_client=http,
        )
        try:
            if isinstance(data, Confirmation):
                result = auth.verify_otp({"email": data.email, "token": data.code, "type": "email"})
            elif signup:
                result = auth.sign_up({"email": data.email, "password": data.password})
            else:
                result = auth.sign_in_with_password(
                    {"email": data.email, "password": data.password}
                )
            session = result.session
            if signup and not session:
                return None
            if not session or not session.expires_at:
                raise denied
            verified = auth.get_user(session.access_token)
            if not verified or not verified.user:
                raise denied
            return Identity(UUID(verified.user.id), session.expires_at)
        except AuthApiError as exc:
            if exc.status >= 500:
                raise
            if exc.status == 429:
                raise Denied(429, "RATE_LIMITED") from None
            if signup and exc.code == "user_already_exists":
                return None
            raise denied from None
