"""Explicitly authorized one-request check with no account, catalogue or order access."""

import argparse
import asyncio

import httpx
from pydantic import ValidationError

from apps.api.config import Settings
from apps.api.genie.language import Google, interpret


async def check(approved: bool, transport: httpx.AsyncBaseTransport | None = None) -> int:
    if not approved:
        print("Skipped. Explicit approval required.")
        return 2
    try:
        settings = Settings()
    except (ValidationError, ValueError):
        print("Skipped. Check local configuration.")
        return 2
    if not (settings.genie_live and settings.genie_google_model and settings.genie_google_key):
        print("Skipped. Live interpretation is disabled or unconfigured.")
        return 2
    key = settings.genie_google_key.get_secret_value().strip()
    if not key or not key.isascii() or not key.isprintable():
        print("Skipped. Check local configuration.")
        return 2
    provider = Google(key, settings.genie_google_model, transport)
    try:
        result = await interpret("show dosa", provider)
    except Exception:
        # Never print HTTP exceptions, provider output or configuration.
        print("Provider check failed.")
        return 1
    if result.action != "search" or result.filters.get("query") != "dosa":
        print("Provider check failed.")
        return 1
    print("Synthetic search passed.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "--authorized-one-request",
        action="store_true",
        help="Only after explicit approval of inference and possible cost",
    )
    raise SystemExit(asyncio.run(check(parser.parse_args().authorized_one_request)))
