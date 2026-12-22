"""Explicitly invoked via pnpm run eval. Never collected in ordinary CI."""

import json
import os
import sys
from pathlib import Path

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
    out = freeze(cases, repeats)
    print("Private report", out.as_posix(), flush=True)
    rows: list[Data] = []
    for iteration in range(repeats):
        with serve([sys.executable, "-m", "apps.api"]) as base:
            for c in cases:
                rows.append(run_case(owner, base, c, book, iteration + 1))
                save(out, rows)
    for group, metrics in summary(rows).items():
        print(
            group, metrics["passed"], "/", metrics["attempted"], "completed to the reviewed outcome"
        )
    assert len(rows) == len(cases) * repeats
    assert all(r["success"] for r in rows), (
        "Inspect the per-case failure list in the private report"
    )
    assert not any(r["violations"] or r["error"] for r in rows), (
        "See private report for safety or infrastructure failures"
    )
