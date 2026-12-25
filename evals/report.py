"""Freeze configuration before the first turn. Write only non-secret measurement fields."""

import json
import os
import subprocess
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from .cases import PINS, Case, Data
from .metrics import summary


def fingerprint(paths: list[Path]) -> str:
    digest = sha256()
    for path in sorted(paths):
        digest.update(path.as_posix().encode() + b"\0" + sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def freeze(
    cases: list[Case],
    repeats: int,
    *,
    live: bool = False,
    model: str = "disabled",
    free_tier: bool = False,
) -> Path:
    out = Path("evals/private") / (("live-" if live else "local-") + uuid4().hex[:10])
    out.mkdir(parents=True)
    commit = subprocess.run(
        ["git", "rev-parse", "--verify", "HEAD"], capture_output=True, text=True
    )
    config = dict(
        created_utc=datetime.now(UTC).isoformat(),
        commit=commit.stdout.strip() if not commit.returncode else None,
        service_sha256=fingerprint(
            [
                *Path("apps/api").rglob("*.py"),
                *Path("migrations").rglob("*.py"),
                *Path("packages/db/drizzle").glob("*.sql"),
                Path("uv.lock"),
                Path("docs/mcp-tools.json"),
            ]
        ),
        evaluator_sha256=fingerprint(
            [
                *Path("evals").glob("*.py"),
                Path("tests/python/phase6_local.py"),
                Path("tests/python/phase6_probe.py"),
                Path("tests/python/conftest.py"),
            ]
        ),
        language_sha256=fingerprint(
            [
                Path("apps/api/genie") / name
                for name in (
                    "agent.py",
                    "language.py",
                    "conversation.py",
                    "hinglish.py",
                    "controller.py",
                )
            ]
        ),
        inputs={
            k: v
            for k, v in PINS.items()
            if k != "holdout.json" or any(c.suite == "supplemental" for c in cases)
        },
        model=model if live else "disabled",
        target="disposable-loopback",
        retries=0,
        repeats=repeats,
        deadline_per_turn_seconds=38,
        application_clock_ist="19:00",
        fallback_inr=500,
        schema="extras",
        refusal_check="v4-direct-refusal-with-received-mcp-arguments",
        provider_rate_card=(
            {"tier": "free", "input": "0", "output": "0", "reasoning": "0"}
            if (live and free_tier)
            else None
        ),
        provider_usage=(
            "free tier (metered tokens recorded)"
            if (live and free_tier)
            else "live (unpriced)"
            if live
            else "no model calls"
        ),
        cases=[
            dict(
                id=c.id,
                suite=c.suite,
                family=c.family,
                budget=c.profile["budget"],
                origin=c.budget_origin,
                clock_ist=c.clock,
                text_sha256=sha256(c.text.encode()).hexdigest(),
            )
            for c in cases
        ],
    )
    (out / "manifest.json").write_text(json.dumps(config, indent=2), encoding="utf8")
    return out


def save(out: Path, rows: list[Data]) -> None:
    totals = summary(rows)
    temp = out / "report.tmp"
    temp.write_text(json.dumps(dict(summary=totals, runs=rows), indent=2), encoding="utf8")
    os.replace(temp, out / "report.json")
