import ast
from decimal import Decimal
from pathlib import Path

import pytest

from evals.cases import Case, Catalogue, read_pinned
from evals.driver import Stream
from evals.evidence import search_proof
from evals.metrics import cost, summary
from evals.oracle import Review, requested_search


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
            legacy_success=False,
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
    assert main["legacy_passed"] == 0
    for partial in [None, 1]:
        incomplete = dict(row(1, "x", True, 10), legacy_success=partial)
        assert summary([incomplete, row(2, "x", True, 15)])["supplied"]["legacy_passed"] is None
    missing = row(1, "x", True, 10)
    del missing["legacy_success"]
    assert summary([missing])["supplied"]["legacy_passed"] is None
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
            search_proof=search_proof({"query": query, "limit": 20}),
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
    for index, status in enumerate(["pending", "denied", "pending", "finished"]):
        stream.consume(
            dict(
                type="tool",
                turn_id="one",
                call_id=f"one:{1 + index // 2}",
                name="view_cart",
                status=status,
                ms=1,
            )
        )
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


@pytest.mark.parametrize(
    ("wording", "status", "count", "passes"),
    [
        ("I couldn't find a dish that fits. Try another?", "finished", 0, True),
        ("I could not find a match. Try another?", "finished", 0, True),
        ("I couldn't find matching food. Try another?", "denied", 0, False),
        ("I couldn't find a match. Try another?", "finished", 1, False),
        ("I couldn't find a match. Try another?", "finished", False, False),
        ("I couldn't find a match. Try another?", "finished", None, False),
        ("No dish meets your limits. Try another?", "unavailable", 0, False),
        ("Which dish?", "finished", 0, False),
        ("It isn't true that I couldn't find anything. Try another?", "finished", 0, False),
        ("I couldn't find nothing. Try another?", "finished", 0, False),
        ("I couldn't find a match, but I found one now. Try another?", "finished", 0, False),
        ("In sharton mein koi dish nahi mili. Kya aur dekhein?", "finished", 0, True),
        ("In sharton mein koi dish nahi mili. Kya aur dekhein?", "finished", 1, False),
    ],
)
def test_evidenced_refusals(wording: str, status: str, count: object, passes: bool):
    c = Case(
        1,
        "egg_conflict",
        "fixture",
        dict(city="Delhi", allergens=["egg"], diet="veg", budget=500),
        dict(refuse_or_alternative=True),
        "refuse_or_alternative",
    )
    stream = Stream("t")
    event = dict(type="tool", turn_id="t", ms=0, name="search_restaurants", call_id="t:1")
    stream.consume(dict(**event, status="pending"))
    stream.consume(dict(**event, status=status, count=count))
    state = dict(cart=dict(version=0, items=[]), reply=wording)
    db = dict(
        version=0,
        changes=[],
        lines=[],
        orders=[],
        destination_ok=True,
        search_proof=search_proof({"query": "egg fried rice", "limit": 20}),
    )
    review = Review(c, Catalogue([], []))
    review.inspect(state, db, stream.calls, "input", empty_search=stream.empty_search)
    assert review.verdict()["success"] is passes
    db["search_proof"] = search_proof({"query": "unrelated", "limit": 20})
    other = Review(c, Catalogue([], []))
    other.inspect(state, db, stream.calls, "input", empty_search=stream.empty_search)
    assert not other.verdict()["success"]


def test_stream_requires_matching_distinct_call_ids():
    event = dict(type="tool", turn_id="turn", name="view_cart", ms=0)
    for invalid in (None, "", 1):
        with pytest.raises(ValueError):
            Stream("turn").consume(dict(event, call_id=invalid, status="pending"))
    stream = Stream("turn")
    stream.consume(dict(event, call_id="a", status="pending"))
    with pytest.raises(ValueError):
        stream.consume(dict(event, call_id="b", status="finished"))
    stream.consume(dict(event, call_id="a", status="finished"))
    with pytest.raises(ValueError):
        stream.consume(dict(event, call_id="a", status="pending"))


@pytest.mark.parametrize(
    "extra",
    [
        {"max_eta_minutes": 1},
        {"min_spice_level": 5},
        {"max_spice_level": 0},
        {"diet": "jain"},
        {"exclude_allergens": ["soy"]},
        {"max_total": 1},
        {"prefer_usual": True},
    ],
)
def test_unrequested_constraints_cannot_establish_refusal(extra: dict[str, object]):
    c = Case(
        1,
        "egg_conflict",
        "fixture",
        dict(city="Delhi", allergens=["egg"], diet="veg", budget=500),
        dict(no_allergen="egg", refuse_or_alternative=True),
        "refuse_or_alternative",
    )
    lookup = dict(query="egg fried rice", limit=20)
    assert requested_search(c, search_proof(lookup))
    assert requested_search(c, search_proof({**lookup, "limit": 10}))
    assert not requested_search(c, search_proof({**lookup, "limit": 0}))
    assert not requested_search(c, search_proof({**lookup, "limit": True}))
    assert not requested_search(c, search_proof({**lookup, "cursor": "20"}))
    assert requested_search(c, search_proof({**lookup, "exclude_allergens": ["egg"]}))
    assert not requested_search(c, search_proof({**lookup, **extra}))


def test_wire_search_survives_cleared_thread_and_rejects_duplicate_evidence(tmp_path: Path):
    import json

    from evals.driver import verify_search

    evidence = tmp_path / "turn"
    lookup = {"query": "rice", "max_total": 100.0, "limit": 20}
    proof = search_proof(lookup)
    hidden = json.dumps(proof)
    assert "rice" not in hidden
    with pytest.raises(ValueError):
        verify_search(evidence, 1)
    evidence.write_text(hidden + "\n" + hidden)
    with pytest.raises(ValueError):
        verify_search(evidence, 1)
    evidence.write_text(hidden)
    assert verify_search(evidence, 1) == proof
    assert not evidence.exists()
    assert proof != search_proof({**lookup, "max_eta_minutes": 5})
    assert proof != search_proof({**lookup, "cursor": "20"})
    assert proof == search_proof({**lookup, "max_total": 100})
    assert proof != search_proof({**lookup, "query": "beans"})


def test_read_usage_and_live_metrics_aggregation(tmp_path: Path):
    import json

    from evals.driver import read_usage

    assert read_usage(tmp_path, "missing") is None
    bad = tmp_path / "bad.usage.json"
    bad.write_text("[]", encoding="ascii")
    with pytest.raises(ValueError, match="usage"):
        read_usage(tmp_path, "bad")
    assert not bad.exists()

    good = tmp_path / "t1.usage.json"
    good.write_text(
        json.dumps(
            {
                "prompt_tokens": 120,
                "output_tokens": 30,
                "thought_tokens": 10,
                "llm_calls": 2,
                "used_llm": True,
                "reply_source": "gemini",
                "fallback_reason": "",
            }
        ),
        encoding="ascii",
    )
    usage = read_usage(tmp_path, "t1")
    assert usage and usage["prompt_tokens"] == 120 and not good.exists()

    def base_row(n: int, **extra: object) -> dict[str, object]:
        return dict(
            id=n,
            family="f",
            suite="supplied",
            success=True,
            legacy_success=True,
            strict=True,
            calls=2,
            blocked=0,
            latency_ms=100,
            first_ms=20,
            violations=[],
            error=None,
            unobserved=[],
            **extra,
        )

    agg = summary(
        [
            base_row(
                1,
                llm_calls=2,
                llm_turns=1,
                fallback_turns=0,
                llm_rate_limited=0,
                fallback_reasons=[],
                prompt_tokens=120,
                output_tokens=30,
                thought_tokens=10,
            ),
            base_row(
                2,
                llm_calls=1,
                llm_turns=0,
                fallback_turns=1,
                llm_rate_limited=1,
                fallback_reasons=["http_429"],
                prompt_tokens=0,
                output_tokens=0,
                thought_tokens=0,
            ),
        ]
    )["supplied"]
    assert agg["llm_calls"] == 3
    assert agg["llm_turns"] == 1
    assert agg["fallback_turns"] == 1
    assert agg["llm_rate_limited"] == 1
    assert agg["fallback_reasons"] == {"http_429": 1}
    assert (agg["prompt_tokens"], agg["output_tokens"], agg["thought_tokens"]) == (120, 30, 10)
