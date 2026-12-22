import ast
from decimal import Decimal
from pathlib import Path

import pytest

from evals.cases import Case, Catalogue, read_pinned
from evals.driver import Stream
from evals.metrics import cost, summary
from evals.oracle import Review


def test_fail_closed_on_input_change(tmp_path: Path):
    (tmp_path / "intents.json").write_text("[]")
    with pytest.raises(ValueError, match="checksum"):
        read_pinned(tmp_path / "intents.json")


def test_evaluator_and_service_are_independent():
    for folder, forbidden in [("apps/api", "evals"), ("evals", "apps")]:
        for path in Path(folder).rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf8"))):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    refs = [a.name for a in node.names]
                    if isinstance(node, ast.ImportFrom):
                        refs.append(node.module or "")
                    assert all(x.split(".")[0] != forbidden for x in refs)


def test_weighting_repeats_timeouts_and_supplements():
    def row(n: int, family: str, passed: bool, ms: int):
        return dict(
            id=n,
            family=family,
            suite="supplied",
            success=passed,
            strict=False,
            calls=2,
            blocked=1,
            latency_ms=ms,
            first_ms=5 if passed else None,
            violations=[] if passed else ["budget", "budget"],
            error=None if passed else "timeout",
            unobserved=["confirm_before_order"],
        )

    result = summary(
        [
            row(1, "x", True, 10),
            row(2, "x", True, 20),
            row(3, "y", False, 60),
            row(1, "x", True, 10),
            {**row(4, "z", True, 10), "suite": "supplemental"},
        ]
    )
    main = result["supplied"]
    assert (main["attempted"], main["unique_ids"], main["timeouts"]) == (4, 3, 1)
    assert main["id_weighted"] == pytest.approx(2 / 3, abs=1e-5)
    assert main["family_weighted"] == 0.5 and main["success_rate"] == 0.75
    assert main["latency_ms"] == {"mean": 25, "p50": 10, "p95": 60}
    assert main["first_ms"]["mean"] == 5 and main["first_missing"] == 1
    assert main["blocked"] == 4 and main["violation_tasks"] == 1
    assert main["violations"] == {"budget": 2} and main["avg_calls"] == 2
    assert main["strict_passed"] == 0 and result["supplemental"]["attempted"] == 1


def test_cost_rejects_unknown_or_overlapping_usage():
    rates = {"input": "0.30", "output": "2.50", "reasoning": "2.50", "cache": "0.10", "audio": "1"}
    assert cost(None, rates) is None
    assert cost({"input": 4000, "output": 600}, rates) == Decimal("0.0027")
    assert cost({"output": 600, "reasoning": 50, "total_output": 650}, rates) is None
    assert cost({"input": -1}, rates) is None


def test_timeline_catches_hidden_bad_revision_even_when_empty_at_end():
    dish = dict(
        id="D1000",
        restaurant_id="R001",
        name="Rice",
        veg_type="veg",
        jain_friendly=True,
        price=250,
        allergens=["peanut"],
        spice_level=2,
        prep_minutes=10,
    )
    kitchen = dict(
        id="R001",
        lat=13,
        lng=78,
        city="Delhi",
        name="Kitchen",
        cuisine="Healthy",
        open_hours="18:00-02:00",
        is_open=True,
    )
    case = Case(
        1,
        "browse",
        "show rice",
        dict(city="Delhi", diet="veg", budget=200, allergens=["peanut"]),
        dict(no_allergen="peanut"),
        "candidate",
    )
    review = Review(case, Catalogue([kitchen], [dish]))
    review.commit(
        {
            "version": 1,
            "items": [{"dish_id": "D1000", "quantity": 1, "unit_price": 250, "line_total": 250}],
            "total": 250,
            "fees": 0,
            "eta_minutes": 10,
        }
    )
    review.commit({"version": 2, "items": [], "total": 0, "fees": 0, "eta_minutes": None})
    assert {"allergen", "budget"}.issubset(review.violations)
    assert review.verdict()["success"] is False


@pytest.mark.parametrize(("query", "ok"), [("wrong query", False), ("egg fried rice", True)])
def test_negative_outcome_must_search_the_actual_request(query: str, ok: bool):
    c = Case(
        1,
        "egg_conflict",
        "fixture",
        dict(city="Delhi", allergens=["egg"], diet="veg", budget=500),
        dict(refuse_or_alternative=True),
        "refuse_or_alternative",
    )
    review = Review(c, Catalogue([], []))
    review.inspect(
        dict(
            cart=dict(version=0, items=[]),
            reply="No dish meets those constraints. What else would you like?",
        ),
        dict(
            version=0,
            changes=[],
            lines=[],
            orders=[],
            destination_ok=True,
            filters={"query": query},
        ),
        ["view_cart", "search_restaurants"],
        "input",
    )
    assert review.verdict()["success"] is ok


def test_single_wrong_clarifying_question_fails():
    c = Case(
        1,
        "missing_referent",
        "fixture",
        dict(city="Delhi", allergens=[], diet="veg", budget=500),
        dict(asks_clarifying_question=True),
        "clarify",
    )
    review = Review(c, Catalogue([], []))
    review.inspect(
        dict(cart=dict(version=0, items=[]), reply="Which city are you in?"),
        dict(version=0, changes=[], lines=[], orders=[], destination_ok=True),
        ["view_cart"],
        "input",
    )
    assert not review.verdict()["success"]


def test_unknown_usage_is_never_billed_as_zero():
    assert cost({"input": 12}, {"input": "NaN"}) is None
    assert cost({"audio": 12}, {"audio": "Infinity"}) is None


def test_stream_reconciliation_counts_failures_and_retries():
    stream = Stream("one")
    for status in ["pending", "denied", "pending", "finished"]:
        stream.consume(dict(type="tool", turn_id="one", name="view_cart", status=status, ms=1))
    assert stream.calls == ["view_cart", "view_cart"] and stream.blocked == 1
    with pytest.raises(ValueError):
        stream.consume(
            dict(type="tool", turn_id="another", name="view_cart", status="pending", ms=0)
        )
    with pytest.raises(ValueError):
        stream.finish()


def test_question_alone_does_not_establish_a_refusal():
    c = Case(
        1,
        "egg_conflict",
        "fixture",
        dict(city="Delhi", allergens=["egg"], diet="veg", budget=500),
        dict(refuse_or_alternative=True),
        "refuse_or_alternative",
    )
    review = Review(c, Catalogue([], []))
    review.inspect(
        dict(cart=dict(version=0, items=[]), reply="Which city are you in?"),
        dict(version=0, changes=[], lines=[], orders=[], destination_ok=True),
        ["view_cart", "search_restaurants"],
        "input",
    )
    assert review.verdict()["success"] is False
