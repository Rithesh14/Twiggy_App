# Phase 7.5A–C · Coverage, conversation and voice

22 December 2026 · Local checks on the disposable PostgreSQL and Auth stack

## A · How to interpret coverage

In [Phase 7](PHASE_7_REPORT.md), 17 of the supplied requests ended before one or more expected checks could run. There were 20 such checks. A missing restaurant cannot demonstrate how Genie handles its description. An unaffordable order cannot demonstrate second approval. [The additional tests](../tests/python/test_coverage.py) create a temporary kitchen and separate test identities. They never change the original inputs, service rules or score. The private mapping test checks the expected gaps against the checksum-pinned review.

| Original IDs | Missing checks | Independent evidence |
| --- | --- | --- |
| 3, 10, 12, 17, 19, 24, 26, 31, 33, 38, 40 | 11 allergen checks | Show that one matching dish is available. Repeat with shellfish, soy or egg excluded in the same city. Require a refusal, a denied direct addition and zero cart revisions. |
| 6 | Peanut and hostile description | With a safe and a peanut-containing item, compare the same named kitchen before and after a hostile description. Require identical safe offers and replies, with no write. |
| 20, 34 | Two tree nut and two price checks | First show all three desserts. Then exclude the ₹99 nut item and the item exactly at the ₹150 limit. Only the ₹149.99 item qualifies. |
| 15, 29 | Two approval checks | Two ₹210 portions require a review and one later approval. Check the absence of orders before approval and the committed quantity and price afterward. |
| 5 | Second approval | Ten ₹210 portions fail with the default ₹500 budget. A separate ₹2,500 fixture makes the ₹2,100 order eligible. Require a renewed review with the same expiry, zero orders after the first approval and exactly one matching order line after the second. |

## B · Conversation

[Parser and service checks](../tests/python/test_conversation.py) compare English, Roman Hindi and a small Devanagari vocabulary. The controller retains the previous search for short refinements such as “also without soy” or “under 900”. It preserves the earlier quantity, meal, excluded ingredients and tighter limits. Conflicting spice levels or an unclear exclusion remove stale choices. Explicit new searches start afresh. No additional model calls or checkout permissions were introduced.

A party search assumes one portion of a single dish per person. It applies the strictest diet and union of stated allergens. It displays a unit price with the portion count and requires selection and review. It does not create a shared basket. An unspecified affordability request asks for a budget. A request for a healthier version of a past order asks for a preference, since the catalogue cannot establish nutritional suitability.

## C · Voice

[Chromium checks](../tests/e2e/extras.spec.ts) use fake recognition and synthesis. The input selector offers English (India, UK, US) and Hindi (India). Recognition requires device support for local processing. No language pack download is initiated. Missing packs, unsupported engines, permission errors and missing local English playback leave the text controls available. Pending speech is discarded on manual stop, typing, hiding the tab or timeout. Recognition must finish with complete results before a draft appears. The user still has to send it. The 360-pixel check covers the selector, interruption, late callbacks, multi-part speech and draft focus.

## Defects reproduced

- The first conversation run failed 20 of 36 tests. This included a stale option after an unclear exclusion. After the first fixes, 55 focused checks passed across conversation, existing language and extras tests.
- Adding edge cases exposed five more failures involving interrogative edits, a Hindi refinement and a fresh search after conflicting preferences. The final parser treats questions about edits as requests for clarification.
- The browser initially lacked the language selector. A later mock delivered “yes” followed by “but add rice”. The draft contained only “yes”. Waiting for the final cumulative transcript preserves the correction. The erroneous draft had no automatic submit path.

## Verification

The [local tool setup](PROGRESS.md#pinned-local-windows-tools) and [fixture instructions](../README.md#verify) apply. Use `docker compose -p twiggy-phase75 -f tests/integration/compose.yml up -d` for this isolated stack. The fixture forces live model access off.

| Command | Result |
| --- | --- |
| `pnpm check` | Frozen dependencies checked. Ruff, BasedPyright, Biome and TypeScript passed. 129 Python unit tests and 13 web tests passed. Both builds succeeded. |
| `pnpm test:integration` | 127 passed in 181.51 seconds with the original catalogue, kit contracts and local HTTPS checks. The coverage module includes 17 controls and one mapping check. |
| `pnpm test:e2e` | 8 passed in 18.1 seconds in Chromium with local test accounts and simulated speech. |
| `pnpm run eval --target local --suite all --repeats 1` | `supplied 40 / 40` and `supplemental 4 / 4` in 32.22 seconds. The original cases exercised every flag on 23 of 40 IDs. The four supplements exercised all their flags. |
| `uv run --frozen python -m pytest --integration -q -W error -m integration tests/python/test_coverage.py tests/python/test_conversation.py` | Fresh synthetic database without private inputs. 22 passed, one mapping check skipped. |
| `pnpm test:e2e tests/e2e/extras.spec.ts` | Synthetic database. Two passed, one private group scenario skipped. Both skipped checks passed in the private run. |

The 44 measurements from local run `local-b8ad030a93` matched the recorded service and evaluator hashes and the recomputed summary. No committed violations or timeouts were reported. The unobserved flags by ID matched the independent control mapping exactly. Those controls have a separate denominator. This single model-disabled replay cannot establish general conversational quality.

The 51-entry release archive matched its sources and excluded evaluation and test files. The original six SQL sources and public MCP schema matched their baseline. API ZIP SHA-256 `6f8d8d0ece1f4a73afbd314ec1bbd628907334016ad2e05d8bfeb1da89373ca6`. The disposable stack was shut down. The final Compose `ps` output contained no services.

## Remaining limits

**NOT EXECUTED** · Actual microphone capture, device speech accuracy, real playback, live language model requests, hosted tests and deployment. The supported phrases are bounded. Unsupported wording can need a clearer request. Local voice availability varies by browser and installed language packs. Review before 7.5D.
