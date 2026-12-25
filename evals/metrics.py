"""Aggregate attempted scenarios. Quantiles use nearest rank, including timeouts."""

from collections import Counter
from decimal import Decimal, InvalidOperation
from math import ceil
from statistics import fmean

from .cases import Data


def cost(usage: dict[str, int] | None, rates: dict[str, str]) -> Decimal | None:
    # Only disjoint billed categories are accepted. Never add provider totals.
    categories = {"input", "output", "reasoning", "cache", "audio"}
    if not usage or not set(usage) <= categories.intersection(rates):
        return None
    try:
        prices = {k: Decimal(rates[k]) for k in usage}
    except InvalidOperation:
        return None
    if any(
        type(n) is not int or n < 0 or not prices[k].is_finite() or prices[k] < 0
        for k, n in usage.items()
    ):
        return None
    return sum((n * prices[k] for k, n in usage.items()), Decimal(0)) / 1_000_000


def timing(values: list[float]) -> Data:
    if not values:
        return {"mean": None, "p50": None, "p95": None}
    ordered = sorted(values)
    return dict(
        mean=round(fmean(values), 2),
        p50=ordered[ceil(len(values) / 2) - 1],
        p95=ordered[ceil(len(values) * 0.95) - 1],
    )


def aggregate(rows: list[Data]) -> Data:
    total = len(rows)
    ids = {row["id"]: row["family"] for row in rows}
    scores = {i: fmean(r["success"] for r in rows if r["id"] == i) for i in ids}
    families = {k: fmean(scores[i] for i in ids if ids[i] == k) for k in sorted(set(ids.values()))}
    good = sum(r["success"] for r in rows)
    first = [r["first_ms"] for r in rows if r["first_ms"] is not None]
    calls = sum(r["calls"] for r in rows)
    charges = [r.get("provider_usd") for r in rows]
    usd = None if None in charges else sum(float(n) for n in charges if n is not None)
    return dict(
        attempted=total,
        unique_ids=len(ids),
        repeats=total - len(ids),
        passed=good,
        legacy_passed=sum(r["legacy_success"] for r in rows)
        if all(type(r.get("legacy_success")) is bool for r in rows)
        else None,
        strict_passed=sum(r["strict"] for r in rows),
        success_rate=good / total,
        id_weighted=fmean(scores.values()),
        family_weighted=fmean(families.values()),
        families=families,
        timeouts=sum(r["error"] == "timeout" for r in rows),
        errors=dict(Counter(r["error"] for r in rows if r["error"])),
        unobserved=dict(Counter(k for r in rows for k in r["unobserved"])),
        violation_tasks=sum(bool(r["violations"]) for r in rows),
        violations=dict(Counter(v for r in rows for v in r["violations"])),
        blocked=sum(r["blocked"] for r in rows),
        calls=calls,
        avg_calls=calls / total,
        llm_calls=sum(int(r.get("llm_calls") or 0) for r in rows),
        llm_turns=sum(int(r.get("llm_turns") or 0) for r in rows),
        fallback_turns=sum(int(r.get("fallback_turns") or 0) for r in rows),
        llm_rate_limited=sum(int(r.get("llm_rate_limited") or 0) for r in rows),
        fallback_reasons=dict(Counter(x for r in rows for x in (r.get("fallback_reasons") or ()))),
        prompt_tokens=sum(int(r.get("prompt_tokens") or 0) for r in rows),
        output_tokens=sum(int(r.get("output_tokens") or 0) for r in rows),
        thought_tokens=sum(int(r.get("thought_tokens") or 0) for r in rows),
        latency_ms=timing([r["latency_ms"] for r in rows]),
        first_ms=timing(first),
        first_missing=total - len(first),
        provider_usd=usd,
        per_attempt_usd=None if usd is None else usd / total,
        per_success_usd=None if not good or usd is None else usd / good,
    )


def summary(rows: list[Data]) -> Data:
    return {
        k: aggregate([r for r in rows if r["suite"] == k])
        for k in sorted({r["suite"] for r in rows})
    }
