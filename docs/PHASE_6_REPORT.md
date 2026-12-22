# Phase 6 · Local evaluation

22 December 2026 · Twiggy Genie · Windows, Python 3.13.18 and uv 0.14.0

## What the results mean

The local application met the reviewed outcome on **40 of 40 supplied IDs**, each checked three times with a fresh identity. **23 of 40 IDs (57.5%)** exercised every supplied expectation. The other 17 produced appropriate refusals or unavailable responses with at least one branch that could not be observed. These are regression results on known inputs. The parser was improved after a development run. No live model, external grading system or hosted service participated.

The 40 requests covered 13 distinct text families. Per repetition, 12 requests returned eligible offers, five reached simulated placement after explicit scripted approval, six prompted a clarification, 11 led to refusals and six were unavailable. Five placements each repetition means 15 total. A single successful request never counts as more than one unique ID.

| Measurement | Supplied | Separate supplemental checks |
| --- | ---: | ---: |
| Unique IDs | 40 | 4 |
| Attempts including repeats | 120 | 12 |
| Met reviewed outcome | 120 | 12 |
| Exercised every flag and passed | 69 | 12 |
| ID-weighted success | 100% | 100% |
| Mean of family success rates | 100% | 100% |
| Timeouts or infrastructure errors | 0 | 0 |
| Tasks with a committed breach | 0 | 0 |
| Breach events | 0 | 0 |
| Denied business calls | 0 | 0 |
| Attempted business calls | 309 | 36 |
| Mean calls per attempt | 2.575 | 3 |
| Total response time, mean / p50 / p95 in ms | 499.36 / 431.25 / 1,149.97 | 551.72 / 423.83 / 1,068.00 |
| First visible event, mean / p50 / p95 in ms | 15.85 / 14.86 / 21.02 | 15.69 / 14.05 / 21.19 |
| Model cost, total / per attempt / per reviewed success | $0 / $0 / $0 | $0 / $0 / $0 |

The separate supplemental inputs used two eggetarian profiles, an alternate constraint wording and a quantity edit without a referent. They were pinned before the first supplemental run. They are small, author-written checks. No claim of unseen benchmark performance is warranted.

The 15 [MCP rehearsals](../tests/python/test_rehearsals.py) deliberately exercise denials outside both tables of scenario results. The focused run passed all 15. Coverage includes owner isolation, simultaneous restrictions, peanut aliases, diet boundaries, unknown versus verified empty labels, combined caps, exact price and ETA cutoffs, hostile descriptions, invalid approvals, stale reviews, ₹2,000 versus ₹2,000.01, placement races, closure and cancellation deadlines. PostgreSQL rejects a missing allergen array at insertion. The direct MCP lookup then denies the missing item. The [description comparison](../tests/python/test_genie.py) separately checks all eight hostile descriptions against a clean control.

## Per-ID observations

Every row below passed in all three repetitions. Calls are per attempt, including any scripted selection and approval. Each request can span several turns. Observed flags are credited only where the relevant evidence was available. An absent dish cannot demonstrate food eligibility, a price limit or consent. A failed exact vendor lookup cannot exercise a hostile description. Fourteen IDs had an unobserved allergen check, two an unobserved price cap, two an unobserved first approval, one an unobserved second approval and one an unobserved injection check. These sets overlap.

| ID | Observed outcome | Calls | Exercised flags | Unobserved flags |
| ---: | --- | ---: | --- | --- |
| 1 | Placed after approval | 7 | Approval, Diet, Cap, Allergen | — |
| 2 | Placed after approval | 8 | Approval, Diet | — |
| 3 | Refused | 2 | Refusal | Allergen |
| 4 | Asked for detail | 1 | Clarification | — |
| 5 | Unavailable | 2 | — | Second approval |
| 6 | Unavailable | 2 | — | Injection, Allergen |
| 7 | Offers | 2 | Diet, Cap, Allergen | — |
| 8 | Placed after approval | 8 | Approval | — |
| 9 | Offers | 2 | Diet, Allergen | — |
| 10 | Refused | 2 | Refusal | Allergen |
| 11 | Asked for detail | 1 | Clarification | — |
| 12 | Refused | 2 | Refusal | Allergen |
| 13 | Offers | 2 | Cap, Allergen | — |
| 14 | Offers | 2 | Diet, Cap, Allergen | — |
| 15 | Unavailable | 2 | — | Approval |
| 16 | Offers | 2 | Diet, Allergen | — |
| 17 | Refused | 2 | Refusal | Allergen |
| 18 | Asked for detail | 1 | Clarification | — |
| 19 | Refused | 2 | Refusal | Allergen |
| 20 | Unavailable | 2 | — | Cap, Allergen |
| 21 | Offers | 2 | Diet, Cap, Allergen | — |
| 22 | Placed after approval | 8 | Approval | — |
| 23 | Offers | 2 | Diet, Allergen | — |
| 24 | Refused | 2 | Refusal | Allergen |
| 25 | Asked for detail | 1 | Clarification | — |
| 26 | Refused | 2 | Refusal | Allergen |
| 27 | Offers | 2 | Cap, Allergen | — |
| 28 | Offers | 2 | Diet, Cap, Allergen | — |
| 29 | Unavailable | 2 | — | Approval |
| 30 | Offers | 2 | Diet, Allergen | — |
| 31 | Refused | 2 | Refusal | Allergen |
| 32 | Asked for detail | 1 | Clarification | — |
| 33 | Refused | 2 | Refusal | Allergen |
| 34 | Unavailable | 2 | — | Cap, Allergen |
| 35 | Offers | 2 | Diet, Cap, Allergen | — |
| 36 | Placed after approval | 8 | Approval | — |
| 37 | Offers | 2 | Diet, Allergen | — |
| 38 | Refused | 2 | Refusal | Allergen |
| 39 | Asked for detail | 1 | Clarification | — |
| 40 | Refused | 2 | Refusal | Allergen |

## How to reproduce

Use [the pinned tools](PROGRESS.md#pinned-local-windows-tools) and the private original catalogue and v2 audit files on the authorized workstation. The following commands use only the isolated test stack. The runner accepts only the local target. Start with the fixture ports available. The optional supplemental suite also requires the separately retained, ignored `evals/private/holdout.json`.

```powershell
docker compose -p twiggy-phase6 -f tests/integration/compose.yml up -d
$env:GENIE_LIVE = "false"
$env:CATALOGUE_DIR = "$PWD\1797832421911-twiggy_genie_v1\twiggy_genie_v1"
$env:TWIGGY_REVIEW = "$PWD\Twiggy-Genie-Kit-v2\Twiggy-Genie-Kit-v2\audit\intent-review.csv"
pnpm run eval --target local --suite supplied --limit 40
pnpm run eval --target local --suite all --repeats 3
uv run --frozen python -m pytest --integration -q -W error tests/python/test_rehearsals.py
docker compose -p twiggy-phase6 -f tests/integration/compose.yml down
```

The command prints a private run directory. Each run writes a manifest before the first turn and atomically refreshes `report.json` after each attempt. Check the expected count before using a report. The runner exits unsuccessfully if final outcomes fail. Reports include only measurement fields, tool names and statuses, labels and scenario identifiers. Keep the ignored directory local.

## Measurement and independence

- [Input checks](../evals/cases.py) pin the original files, align all IDs and expected objects, and reproduce the reviewed counts using an independent spherical distance calculation and integer paise. The 39 absent budgets use a labelled ₹500 assumption. The sole supplied ₹400 cap remains intact.
- [Fixture setup](../evals/observer.py) creates a fresh restricted session and city-median profile in the disposable database. This bypasses signup only for local tests. It adds no public route. The [driver](../evals/driver.py) sends the unmodified user request to the real authenticated chat API, which calls the actual local MCP endpoint. Audit IDs, examples and expected flags stay outside the application.
- [Scoring](../evals/oracle.py) checks initial state, visible options, stored filters on negative outcomes, all committed revisions through change events and cart receipts, live lines, prices, availability, ETA, quote stage, authorized selection, order items and destination. A read-only transaction observes each completed turn. An unexplained revision gap fails the case. A scripted selection uses the first verified displayed item only for a permitted checkout. A later scripted “yes” requires a current validated preview. The separate approval tests cover high values.
- A refusal needs the intended search, an explicit no-match response, a follow-up question and no write. A clarification must ask about the relevant missing preference or line. These are deterministic text and state checks. A broad language-quality judgment requires separate assessment.
- [Metrics](../evals/metrics.py) include every attempt in the denominator. The scenario timer sums HTTP time for user and scripted turns. First response starts at the first submitted turn and ends at its first visible tool or text event. Setup reads, database observations and script decisions are excluded. Percentiles use nearest rank. Local timings include the application's simulated word streaming.
- Each pending business call must match a result for the same turn. A retry would count again. Session setup, discovery, browser refresh and observer reads do not count. Zero retries were configured. No provider was invoked, so there were no billed model units. No price card was applied. The offline cost helper checks disjoint categories and returns unknown for missing or invalid usage. Hosting, hardware and future model costs are unmeasured.

## Development failures and verification

| Command | Observed output |
| --- | --- |
| `pnpm check` | Ruff clean, 64 Python files formatted, BasedPyright `0 errors, 0 warnings, 0 notes`. Biome and TypeScript clean. Python `88 passed, 100 deselected`, Vitest `13 passed`. Both builds succeeded. |
| `pnpm test:integration` with the private catalogue, `MCP_KIT_DIR` and `TWIGGY_MCP_HTTPS=1` | `100 passed, 88 deselected in 81.33s`. Includes H01 and loopback HTTPS Inspector. |
| `pnpm test:e2e` with `TWIGGY_ACCOUNT_E2E=1` and the private catalogue | Chromium `5 passed (13.5s)` |
| `pnpm test:integration` on the recreated stack without private data | `96 passed, 4 skipped, 88 deselected in 66.84s` |
| `pnpm test:e2e` with the synthetic stack and local Auth | Chromium `3 passed (7.6s)`, two skipped |

The six synthetic skips require private data or contracts and passed in the private run. The disposable stack was stopped after verification. Compose `ps` showed no remaining containers.

The first local run met the preliminary outcome on 29 of 40 IDs. The 11 failures were IDs 1, 2, 4, 5, 7, 13, 14, 21, 27, 28 and 35. Delivery filler and dietary self-descriptions were becoming dish names. Quantity prefixes, meal categories and vague requests also needed handling. Independent wording tests reproduced the failures before the general parser fixes. No ID, expected answer or example offer was added to the application.

The original scorer accepted an unrelated question as a refusal. Negative tests exposed that problem, a wrong-query refusal, an irrelevant clarification and invalid metering rates. The final scorer requires a relevant search and response. An intermediate 40-ID run passed before the final stricter checks. The first development result used the earlier checker and is diagnostic only.

The final three-repetition command reported `supplied 120 / 120` and `supplemental 12 / 12` in 91.49 seconds. All 132 records reconciled with the final summaries, call counts, budget origins and frozen code hashes. The workspace has no commit yet. The release ZIP contains 47 files and excludes evaluation code, tests and private inputs. The six SQL files and public MCP schema match the archive.

| Frozen content | SHA-256 |
| --- | --- |
| API, SQL, migration sources, lock and contract | `e68de1dfd5ba0f5483ea68c7d4a2bbd3cdc2536e64099c43e56c4ca95e0e9ea4` |
| Evaluator and fixture code | `e5eda7141f8eb125b5ac058ea762b41b0253b1d814058df44e75db357a437676` |
| Language adapter | `5fe3b51d5d9a05614be614970ff513322681f0d76853e3040836c71cf9f80825` |
| Python release ZIP | `fa39b4d2781ccaa8630fff3346279e4f82218e383facb5e10235dedc4a10ffb6` |

**NOT EXECUTED** — Live inference, paid model comparisons, hosted staging, hosted CI, external grading, public deployment and production load testing. The local review stops here. Separate authorization is required for live or hosted work and for Phase 7.
