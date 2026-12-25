from ipaddress import IPv4Address, IPv6Address
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def allowed_hosts(origin: str | None) -> set[str]:
    hosts = {"127.0.0.1", "localhost", "[::1]"}
    if origin and (name := urlsplit(origin).hostname):
        hosts.add(f"[{name}]" if ":" in name else name)
    return hosts


def valid_host(headers: list[str], allowed: set[str]) -> bool:
    if len(headers) != 1:
        return False
    host = headers[0].lower()
    if host in allowed:
        return True
    address, sep, port = host.rpartition(":")
    return bool(
        sep
        and address in allowed
        and 1 <= len(port) <= 5
        and not port.startswith("0")
        and port.isascii()
        and port.isdigit()
        and 1 <= int(port) <= 65535
    )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True, extra="ignore")
    port: int = Field(default=3000, ge=1, le=65535)
    log_level: Literal["silent", "error", "warn", "info", "debug"] = "info"
    database_url: SecretStr | None = None
    supabase_auth_url: str | None = None
    supabase_public_key: SecretStr | None = None
    web_origin: str | None = None
    genie_google_key: SecretStr | None = None
    genie_google_model: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9._-]{1,80}$")
    genie_live: bool = False
    twiggy_serve_web: bool = False
    twiggy_container: bool = False
    twiggy_trusted_proxy: IPv4Address | IPv6Address | None = None
    twiggy_clock_ist: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")

    @field_validator("twiggy_clock_ist", mode="before")
    @classmethod
    def empty_clock(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("port", mode="before")
    @classmethod
    def port_syntax(cls, value: object) -> object:
        if isinstance(value, str) and not (value.isascii() and value.isdigit() and len(value) <= 5):
            raise ValueError("Invalid port")
        return value

    @field_validator("supabase_public_key")
    @classmethod
    def public_key(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        key = value.get_secret_value().strip()
        if not key or len(key) > 4096:
            raise ValueError("Invalid Supabase public key")
        return SecretStr(key)

    @field_validator("genie_google_key")
    @classmethod
    def provider_key(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        key = value.get_secret_value()
        if not key or len(key) > 4096 or not key.isascii() or not key.isprintable() or " " in key:
            raise ValueError("Invalid Google key")
        return value

    @field_validator("supabase_auth_url", "web_origin")
    @classmethod
    def trusted_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        u = urlsplit(value)
        local = u.hostname in {"localhost", "127.0.0.1", "::1"}
        if (
            not u.hostname
            or u.username is not None
            or u.password is not None
            or u.query
            or u.fragment
            or u.port == 0
            or any(c.isspace() or c == "\\" for c in value)
            or not (u.scheme == "https" or (u.scheme == "http" and local))
        ):
            raise ValueError("Expected HTTPS or loopback HTTP")
        host = f"[{u.hostname}]" if ":" in u.hostname else u.hostname
        default = 443 if u.scheme == "https" else 80
        port = "" if u.port in (None, default) else f":{u.port}"
        return f"{u.scheme}://{host}{port}{u.path.rstrip('/')}"

    @model_validator(mode="after")
    def complete(self) -> Self:
        if self.twiggy_container and not (self.twiggy_serve_web and self.web_origin):
            raise ValueError("Container mode requires a configured single-origin release")
        if self.genie_live and not (self.genie_google_key and self.genie_google_model):
            raise ValueError("Live language interpretation requires a model and key")
        fields = (
            self.database_url,
            self.supabase_auth_url,
            self.supabase_public_key,
            self.web_origin,
        )
        if all(field is None for field in fields):
            return self
        if not all(fields) or not self.database_url or not self.web_origin:
            raise ValueError("Configure all four account settings together")
        if urlsplit(self.web_origin).path:
            raise ValueError("WEB_ORIGIN cannot include a path")
        db = urlsplit(self.database_url.get_secret_value())
        if db.scheme not in {"postgres", "postgresql", "postgresql+psycopg"} or not db.hostname:
            raise ValueError("Expected a PostgreSQL connection")
        return self
