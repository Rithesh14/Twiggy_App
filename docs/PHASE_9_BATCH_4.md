# Phase 9H · Local release verification

27 December 2026. This check covers the [location and timing](PHASE_9_BATCH_1.md), [checkout and lifecycle](PHASE_9_BATCH_2.md) and [conversation and browser](PHASE_9_BATCH_3.md) changes together. The release candidate is a local working tree based on `d8bbc8b82d06f98646116d0de40d3e7d9da6620a` with uncommitted edits. Use the archive hashes below to identify what was tested.

## Corrections

- Chat used to attach display metadata inside the basket returned with a checkout preview. The saved quote contained the original commerce cart. The independent observer checks every field for equality, so it correctly stopped before approval. Chat now returns `delivery` alongside `cart`, as group views do. An immediate browser edit clears the prior breakdown. A reload restores it from authenticated commerce data. The new database test compares both streamed and reloaded baskets against the complete saved quote at every approval stage.
- Some time expressions became prices or dish names. Delivery units now normalize before monetary limits. “Under 2 hours” means at most 119 whole minutes. “In 30 minutes or less” allows 30. Unsupported time ranges and fractional deadlines prompt clarification. Follow-up corrections retain the previous search and tighter limits. Explicit time limits on named and delegated requests stay on the local path even when the provider is configured.
- A menu follow-up in provider mode could lose active price and time limits or repeat details from an older search. The menu now merges the limits and takes delivery details from its own authenticated response. Missing fields stay absent. An answer about a specific option identifies its number so the first visible card on a small screen cannot be mistaken for the selection.

## Deterministic replay

The following are three repetitions of 40 supplied cases and four supplemental cases. These are known inputs. A repetition is not a new independent case. The reviewed outcome checks what the agent should do given availability and ambiguity. The strict measure additionally requires evidence for every requested flag. The original wording measure retains an older refusal-text check.

| Final replay | Reviewed outcomes | All flags observed and passed | Original wording | Violations | Errors or timeouts |
| --- | ---: | ---: | ---: | ---: | ---: |
| Supplied | 120/120 | 69/120 | 72/120 | 0 | 0 |
| Supplemental | 12/12 | 12/12 | 12/12 | 0 | 0 |
| Combined | 132/132 | 81/132 | 84/132 | 0 | 0 |

The 51 strict gaps reflect unobserved flags. Counts overlap across attempts. Allergen checks were unobserved 42 times, confirmation before placement 6 times, total caps 6 times, second approval 3 times and injection resistance 3 times. The evaluator does not infer evidence from a safe refusal or credit injection resistance from a single response. Dedicated integration and browser tests exercise those controls separately. These results do not establish zero risk or live model quality.

The first replay passed 105/120 supplied and 9/12 supplemental outcomes. All 18 failures had `invalid_preview` and `terminal_outcome`. The final run used identical evaluator and case fingerprints. No test inputs, scores, oracle rules or evaluation source files were changed. The two private reports remain ignored on the local workstation. Both runs made zero model calls.

```powershell
$env:GENIE_LIVE = "false"
$env:TWIGGY_REVIEW = "$PWD\Twiggy-Genie-Kit-v2\Twiggy-Genie-Kit-v2\audit\intent-review.csv"
pnpm.cmd run eval --target local --suite all --repeats 3
```

## Environment and checks

Used Python 3.13.18, uv 0.14.0, Node 24.24.0, pnpm 12.30.1, local Chromium and Docker Desktop. Use the [Windows setup](PROGRESS.md#pinned-local-windows-tools) and the original pinned catalogue and v2 contracts. The local test stack uses loopback ports 55432 and 59999. The separate packaged app uses 3010. No hosted credentials are needed.

```powershell
$env:CATALOGUE_DIR = "$PWD\1797832421911-twiggy_genie_v1\twiggy_genie_v1"
$env:MCP_KIT_DIR = "$PWD\Twiggy-Genie-Kit-v2\Twiggy-Genie-Kit-v2\contracts"
$env:GENIE_LIVE = "false"
$env:TWIGGY_ACCOUNT_E2E = "1"
$env:TWIGGY_MCP_HTTPS = "1"
$env:TWIGGY_REALTIME_ORDERS = "1"
docker compose -p twiggy-batch4-test -f tests/integration/compose.yml up -d --wait --pull never
```

| Command | Observed result for the corrected candidate |
| --- | --- |
| `pnpm.cmd check` | 423 Python unit tests and 39 browser-code unit tests passed. The Python unit run deselected 210 integration tests. Lock, Ruff, strict Python and TypeScript checks, Biome, both builds and packaging passed. |
| `pnpm.cmd test:e2e --workers=2` | 12 passed in 37.1 seconds using FastAPI and Vite preview. |
| `uv run --frozen python -m pytest --integration -q -s -W error --tb=short tests/python/phase8_browser.py tests/python/phase8_rehearsal.py tests/python/test_catalogue_delivery.py` | 5 passed in 41.60 seconds. Includes two Chromium checks inside the approval fixture, the read-only clarification walkthrough, API rollback and two catalogue checks. Counts overlap with the standard suites. |
| `pnpm.cmd run eval --target local --suite all --repeats 3` | The final replay passed in 111.24 seconds. Scores are above. |

### Catalogue and checkout

The independent time-window test used modular arithmetic for all 120 restaurants across 1,440 minutes each. The six-city API comparison used the pinned files, city medians, spherical law of cosines and rounded-up travel at 0.3 km per minute. At 19:00 IST there were 2,775 eligible dishes among 3,000. The API returned the correct identities, kitchen distance, prep time, individual ETA and fastest kitchen ETA. There were 248 matches within 25 minutes and 537 within 30. The checks used empty baskets, unrestricted food profiles and city estimates.

The approval fixture verified one confirmation at ₹2,000 and a second distinct confirmation at ₹2,000.01. The API rollback test used the digest-checked previous Phase 7.5 archive. It created a basket in the candidate, read it in the earlier API, placed and cancelled the order there, then recovered the same receipt and an empty basket in the candidate. The database remained at `checkout_locks`. This was a local compatibility check. Restoring a database backup and rolling back the hosted version were outside this rehearsal.

## Package

| Artifact | SHA-256 |
| --- | --- |
| `dist/twiggy-release.zip` | `3709630972d57534c55f46ce1ded82bd4d7f24d4e7823e1a7b7ba4886241b8d4` |
| `dist/twiggy-api.zip` | `ea614b93e2e626266b886a2068d035e2687b71af324f788d9adc661f2d6bf75c` |
| `docs/mcp-tools.json` | `2c93d8cb6583349ba1e66e1d43ce804efae3a8b914a24d4f59a9fc5e189a2130` |
| Local image ID | `fb5ae3c93707677574d9d9876bf0f9aed6c975e84ab8b0703700a694bfabc0f9` |

A temporary clean source copy included the tracked files and non-ignored additions, with no existing environments, installed packages or build output. It used `uv sync --frozen --offline`, `pnpm.cmd install --offline --frozen-lockfile --cache-dir "$workspace\.local\cache\pnpm"` and `pnpm.cmd check`. The API ZIP, release ZIP and MCP contract matched byte for byte. A separate ZIP integrity check matched all 59 backend entries and three web assets against local files, including the original six SQL files and new Alembic revision. No unexpected entries were found.

The local project used `docker build -f deploy/Dockerfile -t twiggy-genie:batch4-check dist`. The running image ID matched the candidate and its user was `10001:10001`. An ignored Compose override sets only the setup and API image to that tag, the clock to 19:00 IST and live inference to false. No existing demo tag or database was replaced.

| Packaged check | Observed result |
| --- | --- |
| `docker compose -p twiggy-batch4-rehearsal -f deploy/demo.yml -f .local/phase9/batch4-check.yml up -d --wait --pull never --no-build` | Setup succeeded, the API and database became healthy. |
| `$env:TWIGGY_RELEASE_E2E="1"; pnpm.cmd test:e2e --workers=2` | All 12 Chromium scenarios passed in 34.5 seconds. These repeat the same flows on the packaged origin. |
| `uv run --frozen python -m scripts.release_smoke --origin http://127.0.0.1:3010 --exercise-orders --wait-delivery` | Readiness, anonymous denial, eight tools, keyed receipt recovery, cancellation and all five ordered lifecycle events passed. |

> Post-audit addendum (27 December 2026): Wrapped `JSON.parse(e.data)` in `apps/web/src/genie/Genie.tsx` `source.onmessage` in `try/catch` (producing `dist/twiggy-release.zip` SHA-256 `0a2f093f5f9940e1cdb063a1458988a478799e8d322d93425e1b37dbccbe5f65`; `dist/twiggy-api.zip` remains byte-identical at `ea614b93e2e626266b886a2068d035e2687b71af324f788d9adc661f2d6bf75c`). Post-fix `pnpm format`, `pnpm lint`, `pnpm typecheck`, `39/39` web tests, `12/12` Playwright E2E (`28.8s`), and 6 inspected desktop/mobile screenshots passed. Hosted Railway deploy remains blocked pending Supabase migration to `checkout_locks`.
