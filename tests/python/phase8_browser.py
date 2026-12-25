"""Run only the exact approval boundaries inside the isolated shop fixture."""

import os
import shutil
import subprocess

import httpx
import pytest


@pytest.mark.integration
def test_chromium_with_price_boundaries(shop: httpx.Client):
    # The fixture owns setup and cleanup. Never use the separate demo stack.
    assert shop.get("/api/profile").is_success
    pnpm = shutil.which("pnpm")
    assert pnpm
    subprocess.run(
        [
            pnpm,
            "exec",
            "playwright",
            "test",
            "tests/e2e/extras.spec.ts",
            "--grep",
            "checkout approval boundary",
        ],
        env=dict(
            os.environ,
            TWIGGY_THRESHOLD_FIXTURE="1",
            TWIGGY_ACCOUNT_E2E="1",
            TWIGGY_RELEASE_E2E="0",
            GENIE_LIVE="false",
        ),
        check=True,
    )
