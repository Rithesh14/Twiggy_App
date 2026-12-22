# Phase 5 · Genie ordering

22 December 2026 · Local verification on Windows with Python 3.13.18, uv 0.14.0, Node 24.24.0 and pnpm 12.30.1.

## What changed

- FastAPI serves an authenticated [chat stream and change feed](../apps/api/chat.py). The [controller](../apps/api/genie/controller.py) loads the basket and dispatches commerce solely through the [official MCP client](../apps/api/genie/client.py) over loopback HTTP. Each call has a separate session-bound grant. A turn stops after six distinct business calls or 32 seconds.
- Alembic [revision genie](../migrations/versions/0002_genie.py) adds three tables with owner policies, bringing the application schema to 17 tables. A lease serializes turns without holding locks over network calls. Turn receipts reject duplicates. Cart, thread and order changes enter the replay log in the same transaction as their source.
- The [React interface](../apps/web/src/genie/Genie.tsx) includes streamed replies, tool progress and durations, eligible dishes, a live basket, review, approval, cancellation and recent orders. The desktop panel becomes a keyboard-accessible dialog on narrow screens. See [local setup](../README.md#shop-with-genie).
- The [language adapter](../apps/api/genie/language.py) uses a constrained English parser and supports “haan”. Optional Google phrase extraction uses Python HTTPX and structured output as described in [Google’s generateContent reference](https://ai.google.dev/api/generate-content). Tests use a mock transport. Only the controller can authorize commerce. The browser receives a review reference and masked destination. The actual redeemable value stays server-side.

## Verification

The commands below ran at the repository root with the [pinned local tools](PROGRESS.md#pinned-local-windows-tools). Database and browser runs used the disposable Compose project `twiggy-phase45` on loopback. `GENIE_LIVE=false` was enforced for the test servers. Private inputs remained local.

| Command or check | Observed result |
| --- | --- |
| `pnpm check` | Ruff clean, 53 files formatted, BasedPyright `0 errors, 0 warnings, 0 notes`, Biome and TypeScript clean, `69 passed, 85 deselected` in Python, `13 passed` in Vitest, API ZIP and web bundle built |
| `pnpm test:integration` with `TWIGGY_MCP_HTTPS=1`, `CATALOGUE_DIR` and `MCP_KIT_DIR` | `85 passed, 69 deselected in 77.36s` on the disposable stack, including local HTTPS Inspector and the eight-description comparison |
| `pnpm test:e2e` with `TWIGGY_ACCOUNT_E2E=1` and the private catalogue | `5 passed (14.3s)` in Chromium, including high-value order review, cross-tab trace clearing and cancellation |
| `pnpm test:integration` on a recreated synthetic stack with `TWIGGY_MCP_HTTPS=1` | `81 passed, 4 skipped, 69 deselected in 62.12s`. The private import, six-city comparison, hostile description and private schema checks were skipped. |
| `TWIGGY_ACCOUNT_E2E=1 pnpm test:e2e` without private data | `3 passed (7.0s)`, two catalogue-dependent checks skipped. All six skips across the synthetic suites passed in the private run. |
| `uv sync --frozen --no-dev --offline` and `uv run --frozen --no-dev --offline alembic heads` in a fresh extraction | 48 runtime packages installed, `genie (head)`. API imports resolved inside the extracted folder with pytest absent |
| Extracted Python with `-E -m alembic upgrade head`, `-E -m alembic check` and `-E -m apps.api.seed` on a temporary local database | `No new upgrade operations detected.` and `Imported 120 restaurants and 3000 dishes` |
| Extracted `python -E -m apps.api` with local HTTP assertions | Health, isolated evaluation credential, eight advertised tools, empty evaluation cart, signed-in account, profile, chat snapshot and read-only streamed search passed. The temporary database was discarded. |
| Archive and source comparison | All 47 entries matched the extracted package and workspace. All six SQL sources and the public MCP discovery JSON matched the archived baseline. |

After verification, `docker compose -p twiggy-phase45 -f tests/integration/compose.yml down` removed the disposable containers and network. The corresponding `ps` returned no rows.

The SHA-256 of `dist/twiggy-api.zip` is `fe36ecf97193b172109c5284d007fc62cbf7d04c1c892e73c09d4976351c6e3d`. The MCP discovery snapshot remains `1b45aa9e8f94ae5d144855aa731fb201845ccfe1870293cd9bdf378144f3eb9d`.

## Observed behavior and regressions

- [HTTP transcripts](../tests/python/test_genie.py) correlate streamed tool calls and committed cart changes by turn ID. A deliberately closed MCP port produced `MCP_UNAVAILABLE` and no cart mutation. Stale and duplicate turns returned 409. Anonymous chat and events returned 401.
- A 20-minute prep fixture at the delivery point failed a 19-minute limit. With a 30-minute limit the same eligible spicy vegetarian line reached review with a ₹299.99 ceiling and peanut exclusion. A quantity edit above the ceiling left the basket unchanged. A repeated “make it two” avoided a second write. Swaps retained quantity, and an unavailable milder replacement left the original intact.
- Quoted approval, mixed approval and edits, stale previews and duplicates failed to place. ₹2,000 required a single confirmation. ₹2,000.01 required a new card and a later second approval with the original deadline. Multiple orders prompted clarification. Order and cart replay resumed by cursor and excluded other users.
- All eight hostile descriptions were copied in turn into one disposable fixture and compared with an empty description. The same item, total, masked destination, approval stage and sequence of calls were observed. The fixture was restored. A browser label containing markup rendered literally. [Scripted provider tests](../tests/python/test_language.py) covered malformed proposals and timeouts. [Controller tests](../tests/python/test_controller.py) verified grant expiry and replay, module boundaries and receipt recovery after a simulated lost response.
- [Browser checks](../tests/e2e/genie.spec.ts) exercise two tabs, a ₹272 to ₹544 edit, clearing a stale draft, an accessible live announcement, Escape on a 360 px dialog, a ₹2,176 second approval across reload, order placement and cancellation. Desktop and mobile screenshots were inspected using local fixture accounts.

## Failures found during development

The initial chat route returned 404 and the browser had no chat input. Subsequent red tests caught an incorrectly parsed swap target, an overly broad per-peer turn limit, combined time and budget phrasing, missing exact-vendor lookup and the “with no peanuts” alias. One description test initially expected a wrapped profile response. The assertion was corrected to match the actual API.

A two-tab edit returned 409 because an intermediate snapshot combined a new cart with the previous thread revision. Chat now rejects such snapshots and retries only reads. A second regression exposed stale message and tool details after another tab advanced the thread. They now clear on revision changes. Screenshot inspection caught the profile form retaining the viewport after save. The interface now brings chat into view and scrolls the transcript independently.

## Limits and review

**NOT EXECUTED** — Live Google requests, paid inference, Phase 6 evaluation, hosted Supabase, email delivery, public endpoints, hosted CI, load testing and manual screen-reader testing. The optional full-duration worker demonstration was previously recorded in the migration report. The present results cover scripted local behavior.

The grant registry assumes one API process per loopback port. Search language is bounded. Chat displays the five most recently accessed orders and eight recent assistant replies. See [known issues](KNOWN_ISSUES.md) for deployment and recovery considerations. Stop for Rithesh Shetty’s review before Phase 6. Live model use and deployment require separate authorization.
