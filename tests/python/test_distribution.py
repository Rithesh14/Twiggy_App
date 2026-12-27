"""Verify the standalone Python release from outside the checkout."""

import json
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

from apps.api.config import Settings


def test_default_api_port_matches_the_browser_proxy(monkeypatch: pytest.MonkeyPatch):
    assert Settings().port == 3000
    monkeypatch.setenv("PORT", "8000")
    assert Settings().port == 8000


def test_api_archive_can_run_independently(tmp_path: Path):
    from scripts.build_api import build

    archive = tmp_path / "api.zip"
    build(archive)
    original = archive.read_bytes()
    build(archive)
    assert archive.read_bytes() == original
    extracted = tmp_path / "extracted"
    with ZipFile(archive) as z:
        names = set(z.namelist())
        allowed = {
            ".python-version",
            "pyproject.toml",
            "uv.lock",
            "alembic.ini",
            "docs/mcp-tools.json",
            "migrations/script.py.mako",
        }
        assert allowed <= names
        for name in names - allowed:
            assert (name.startswith(("apps/api/", "migrations/")) and name.endswith(".py")) or (
                name.startswith("packages/db/drizzle/") and name.endswith(".sql")
            )
        z.extractall(extracted)
    sql = sorted(Path("packages/db/drizzle").glob("*.sql"))
    assert len(sql) == 6
    for source in [*sql, Path("docs/mcp-tools.json"), Path("uv.lock")]:
        assert (extracted / source).read_bytes() == source.read_bytes()

    def run(*args: str) -> str:
        return subprocess.check_output(
            [sys.executable, "-E", *args], cwd=extracted, text=True, timeout=30
        )

    assert "checkout_locks (head)" in run("-m", "alembic", "heads")
    result = run(
        "-c",
        """import json
from pathlib import Path
from apps.api import application,seed
from apps.api.commerce.wire import TOOLS
assert Path(application.__file__).resolve().is_relative_to(Path.cwd())
assert any(route.path=="/healthz" for route in application.create_app().routes)
print(json.dumps([tool["name"] for tool in TOOLS]))
""",
    )
    expected = json.loads(Path("docs/mcp-tools.json").read_text(encoding="utf8"))["tools"]
    assert len(expected) == 8 and json.loads(result) == [t["name"] for t in expected]
