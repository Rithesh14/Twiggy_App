# Phase 9 · Batch 3 · local verification

27 December 2026. This work builds on [Batch 2](PHASE_9_BATCH_2.md) and covers 9F and 9G. The next review gate is 9H.

## 9F · Delivery conversations

Recognized delivery questions use authenticated HTTP MCP, including in the Google-enabled path. The controller reads the basket before answering. It rechecks a displayed choice against the kitchen menu and tracks a placed order through the order tool. If it needs a choice, “the second one” identifies a dish to inspect. An immediate “Can I get it within 25 minutes?” can refer to that same dish. The inspection never adds it. An outdated menu or changed quote can require a fresh search.

A search can combine a restaurant, budget and delivery time. “Within 25 minutes” allows 25, while “under 25 minutes” allows at most 24 whole minutes. Ambiguous or unusable deadlines prompt a question. The fastest option uses the filtered search results. English and selected Hindi and Hinglish questions are supported. Examples include “How far is the first option?”, “What are the opening hours?”, “Kitna time lagega?” and “When will my order arrive?”

The chat client validates delegated MCP delivery metadata. Public clients keep the eight reviewed tool contracts. Prices, availability and order transitions remain commerce decisions. No new model, map service or dependency is required.

## 9G · Browser presentation

The basket and review show prep and travel when the sum agrees with the verified ETA. Multiple items cook together. The longest prep counts once. Travel uses straight-line distance at 18 km/h rounded up to the next whole minute. The UI distinguishes a city estimate from a saved point and shows kitchen hours in IST when available. Closure and city conflicts suppress unusable basket estimates. The host can review group delivery details without sharing the host's location breakdown with guests.

Tracking separates the original estimated duration from the accelerated simulator. The simulated delivery is scheduled 150 seconds after placement. The current stage comes from the order record. Neither an original estimate nor a scheduled transition is a live courier countdown.

## Verification environment

Local frozen uv environment, installed catalogue and reviewed kit, disposable PostgreSQL and Auth, loopback MCP, synthetic accounts and local browser. Settings included `UV_OFFLINE=1`, `GENIE_LIVE=false`, `TWIGGY_ACCOUNT_E2E=1` and `TWIGGY_MCP_HTTPS=1`. Browser location and voice tests used fixtures. Provider tests used simulated responses.

## Reproductions and fixes

- `uv run --frozen python -m pytest --integration -q -W error --tb=short tests/python/test_delivery_dialog.py` initially reported 12 failed and 2 passed. Failures included time expressions after restaurant names, invalid deadlines, lost context and delivery questions treated as searches. Later assertions caught unsupported fastest-option wording and missing overnight hours.
- `uv run --frozen python -m pytest -q -W error --tb=short tests/python/test_agent.py -k "delivery_question or invent_delivery"` initially reported 6 failures. Delivery questions now use local evidence, and recognized unsupported provider claims are replaced with tool-backed replies or a clarification. A subsequent combined run had 69 passes and 2 failures because the guard also lost an offer name and a kitchen closure. Both regressions were corrected.
- `pnpm.cmd test:e2e tests/e2e/genie.spec.ts --workers=1` initially failed when asking about an ETA started a new dish search. The browser scenario now checks the menu read and the prep and travel reply.
- `uv run --frozen python -m pytest --integration -q -W error --tb=short tests/python/test_delivery_dialog.py tests/python/test_agent.py -k "missing_context_and_ambiguous_options or local_fallback_explains"` reproduced 2 failures. The immediate follow-up lost the selected option, and a city-conflicted basket quoted 25 minutes. `pnpm.cmd exec vitest run apps/web/test/chat.test.ts -t "basket ETA"` failed before the shared browser formatter existed.
- Strict typing caught an MCP metadata alias and a travel-time type issue during development. The unavailable Prettier command was replaced with the project's installed Biome formatter.

## Checks on the final changes

The focused Python run includes both unit and integration tests. Its count overlaps the unit suite.

| Command | Observed result |
| --- | --- |
| `docker compose -p twiggy-batch3-test -f tests/integration/compose.yml up -d --wait --pull never` | Disposable services started. |
| `pnpm.cmd check` | Passed Ruff, strict type checks, lint, formatting, 398 Python unit tests and 38 web tests. Both archives built. Python reported 207 deselected. |
| `uv run --frozen python -m pytest --integration -q -W error --tb=short tests/python/test_delivery_dialog.py tests/python/test_delivery.py tests/python/test_agent.py tests/python/test_genie.py tests/python/test_shared_sync.py tests/python/test_mcp.py` | 110 passed in 81.78 seconds. |
| `pnpm.cmd test:e2e --workers=2 --grep "signed-in shopper\|independent accounts\|a signed-in browser\|voice drafts"` | 4 passed in 27.4 seconds. Covers account budget enforcement, voice drafts, group review, mobile delivery cards and review, and cross-tab checkout. Node emitted colour-setting warnings. |
| `docker compose -p twiggy-batch3-test -f tests/integration/compose.yml down` | Removed only the disposable containers and their network. |
| `git diff --check` | No whitespace errors. |

The sandbox denied the first archive read. The approved local retry returned `ZIP integrity, delivery module and browser entry verified`. SHA-256 matched the build output, `fe4107046e847012c34b8f6776718d330f2d83eb6fcf4ffbc3208dd1113216f4`.

```powershell
.venv/Scripts/python.exe -c "from zipfile import ZipFile;from pathlib import Path;from hashlib import sha256;p=Path('dist/twiggy-release.zip');print(sha256(p.read_bytes()).hexdigest());z=ZipFile(p);assert z.testzip() is None;assert 'apps/api/genie/delivery.py' in z.namelist();assert 'apps/web/dist/index.html' in z.namelist();print('ZIP integrity, delivery module and browser entry verified')"
```

## Not executed

The complete 9H verification suite and release review remain pending. No live inference, paid API calls, hosted database operations, deployment or actual device location or microphone checks were run for this batch. See [known issues](KNOWN_ISSUES.md) for the limits of phrasing, distance and simulation.
