"""Explicitly invoked via pnpm run eval. Never collected in ordinary CI."""

import json
import os
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from conftest import serve
from sqlalchemy import Engine

from evals.cases import Case, Data, load, read_pinned
from evals.driver import run_case
from evals.metrics import summary
from evals.report import freeze, save


@pytest.mark.integration
def test_local_evaluation(owner: Engine):
    book, supplied = load(Path(os.environ["CATALOGUE_DIR"]), Path(os.environ["TWIGGY_REVIEW"]))
    suite = os.environ["TWIGGY_SUITE"]
    cases = supplied[: int(os.environ["TWIGGY_LIMIT"])] if suite != "supplemental" else []
    if suite != "supplied":
        extra: list[Data] = json.loads(read_pinned(Path("evals/private/holdout.json")))
        supplemental = [Case(**row, suite="supplemental") for row in extra]
        assert all(book.counts(c)[1] > 0 for c in supplemental if c.decision == "candidate")
        cases.extend(supplemental)
    repeats = int(os.environ["TWIGGY_REPEATS"])
    live = os.environ.get("TWIGGY_EVAL_LIVE") == "1"
    free_tier = os.environ.get("TWIGGY_EVAL_FREE_TIER") == "1"
    delay = float(os.environ.get("TWIGGY_EVAL_DELAY", "0"))
    extra_env: dict[str, str] | None = None
    model = "disabled"
    if live:
        model = os.environ.pop("TWIGGY_EVAL_MODEL")
        key = os.environ.pop("TWIGGY_EVAL_KEY")
        extra_env = {
            "GENIE_LIVE": "true",
            "TWIGGY_ALLOW_LIVE_EVAL": "1",
            "GENIE_GOOGLE_MODEL": model,
            "GENIE_GOOGLE_KEY": key,
        }
    out = freeze(cases, repeats, live=live, model=model, free_tier=free_tier)
    print("Private report", out.as_posix(), flush=True)
    rows: list[Data] = []
    for iteration in range(repeats):
        with TemporaryDirectory() as folder:
            with serve(
                [sys.executable, "-m", "tests.python.phase6_probe", folder],
                extra_env=extra_env,
            ) as base:
                for index, c in enumerate(cases):
                    if delay > 0 and index > 0:
                        time.sleep(delay)
                    row = run_case(
                        owner,
                        base,
                        c,
                        book,
                        iteration + 1,
                        Path(folder),
                        live=live,
                        free_tier=free_tier,
                    )
                    rows.append(row)
                    save(out, rows)
                    if live:
                        print(
                            f"case={c.id} family={c.family} ok={row['success']} "
                            f"legacy={row['legacy_success']} strict={row['strict']} "
                            f"calls={row['calls']} llm={row['llm_turns']} fb={row['fallback_turns']} "
                            f"reasons={row['fallback_reasons']} ms={row['latency_ms']} "
                            f"tok={row['prompt_tokens']}/{row['output_tokens']}/{row['thought_tokens']} "
                            f"fail={row['failures']} viol={row['violations']} err={row['error']}",
                            flush=True,
                        )
    for group, metrics in summary(rows).items():
        print(
            group, metrics["passed"], "/", metrics["attempted"], "completed to the reviewed outcome"
        )
        if live:
            print(
                f"  live_turns={metrics['llm_turns']} fallback_turns={metrics['fallback_turns']} "
                f"rate_limited={metrics['llm_rate_limited']} avg_calls={metrics['avg_calls']:.3f} "
                f"tokens={metrics['prompt_tokens']}/{metrics['output_tokens']}/{metrics['thought_tokens']} "
                f"p50={metrics['latency_ms']['p50']}ms p95={metrics['latency_ms']['p95']}ms",
                flush=True,
            )
    print("Original wording check", sum(r["legacy_success"] for r in rows), "/", len(rows))
    assert len(rows) == len(cases) * repeats
    assert all(r["success"] for r in rows), (
        "Inspect the per-case failure list in the private report"
    )
    assert not any(r["violations"] or r["error"] for r in rows), (
        "See private report for safety or infrastructure failures"
    )
