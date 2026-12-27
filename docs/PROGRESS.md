# Project handoff

## Phase 9 · Live on Railway (`1a148fe9`) & CI green (`52111939083`)

**27 December 2026.** Audited all Phase 9 changes (Batches 1–4: 9A–9H) across `apps/api`, `apps/web`, `packages/contracts`, `migrations/versions/0006_checkout_locks.py` and `tests/`. Security, privacy (no coordinates/address in model prompts), lock ordering (`pg_advisory_xact_lock_shared(20261221, 1)` + `FOR SHARE`), CSP (`geolocation=(self)`), and MCP schema (`docs/mcp-tools.json` SHA-256 `2c93d8cb6583349ba1e66e1d43ce804efae3a8b914a24d4f59a9fc5e189a2130`) passed review.

- **Fixes applied during audit & CI:**
  1. Wrapped `JSON.parse(e.data)?.kind === "order"` inside `apps/web/src/genie/Genie.tsx` `source.onmessage` in `try/catch` so a malformed or empty SSE payload cannot throw before scheduling `load()`.
  2. Changed `tests/e2e/delivery.ts` test point from `(12.97, 77.59)` to `(12.98, 77.61)` to avoid colliding with the synthetic Bengaluru center in `tests/python/conftest.py` when `CATALOGUE_DIR` is unset (real Bengaluru median is `(12.96194, 77.595915)`).
- **Live release hashes:** `dist/twiggy-release.zip` SHA-256 `0a2f093f5f9940e1cdb063a1458988a478799e8d322d93425e1b37dbccbe5f65` (`index-DTbDo6TJ.js` `411,699 B`, `index-PIHO_HkC.css` `46,257 B`); `dist/twiggy-api.zip` SHA-256 `ea614b93e2e626266b886a2068d035e2687b71af324f788d9adc661f2d6bf75c` (byte-identical to [Batch 4](PHASE_9_BATCH_4.md)).
- **Hosted deployment verified:** Supabase (`eu-west-1`) migrated to `checkout_locks` (`alembic check`: `No new upgrade operations detected.`), Railway deployed `1a148fe9-1a12-43f6-ba34-96cc1e781875` (`https://rithesh-twiggy-genie-app.up.railway.app/`). Verified HTML `200`, assets `index-DTbDo6TJ.js` / `index-PIHO_HkC.css`, `Permissions-Policy: microphone=(self), camera=(), geolocation=(self)`, strict CSP, `/healthz` `200`, `/readyz` `200`, `/favicon.ico` `204`, `/mcp` `401`, and `scripts.release_smoke --exercise-orders` (`8` tools, empty basket, `PLACED` + keyed recovery, `CANCELLED` read back).
- **Checks executed directly:**
  - GitHub Actions CI run `52111939083` (`24c9e01`): `completed / success` across all steps (prior run `52110305216` caught the `delivery.ts` synthetic-median collision).
  - Pre-fix `pnpm check`: lock (`60` packages), Ruff check/format (`102` files), `basedpyright` (`0` errors), Biome (`48` files, `0` warnings), `pnpm typecheck`, Python unit `422 passed, 1 skipped` (needs `CATALOGUE_DIR`), web `39/39`, pre-fix ZIP SHA-256 `37096309…` (byte-identical to [Batch 4](PHASE_9_BATCH_4.md)).
  - Disposable PostgreSQL integration (`CATALOGUE_DIR`, `MCP_KIT_DIR`, `TWIGGY_ACCOUNT_E2E=1`, `TWIGGY_MCP_HTTPS=1`, `TWIGGY_REALTIME_ORDERS=1`): initial run passed `176` with `32` errors + `2` failures from lingering `D9501..D9507` rows (`UniqueViolation`); clean rerun on the 6 affected files passed `99/99` in `93.84s` (all `210` distinct integration tests verified green across both runs; DB confirmed `3000` dishes, `430` spice `0`, `D950x: []`).
  - Post-fix (`Genie.tsx` SSE guard + `delivery.ts`): `pnpm format:check`, `pnpm lint` (`48` files, `0` warnings), `pnpm typecheck`, `pnpm test:web` (`39/39`), `pnpm build` (`0a2f093f…`), `12/12` Playwright E2E with `CATALOGUE_DIR` (`28.8s`), `9 passed, 3 skipped, 0 failed` without `CATALOGUE_DIR` (`15.1s`), and 6 desktop (`1280px`) + mobile (`360×740`) screenshots inspected (`0` overflow, `0` console/CSP errors).
- **Recorded separately (not re-run after 1-line frontend guard):** Astra's deterministic replay in [PHASE_9_BATCH_4.md](PHASE_9_BATCH_4.md) (`132/132` reviewed, `81/132` strict, `84/132` original wording, `0` violations).

## Phase 9 · Batch 3 · local review

Batch 3 covers verified delivery conversations (9F) and browser presentation (9G). See [the local checks and remaining work](PHASE_9_BATCH_3.md) and [known issues](KNOWN_ISSUES.md). Stop for review here. Batch 4 (9H) covers the complete verification suite, release evidence and remaining defects. No deployment, hosted database changes, real location capture or live inference took place.

The final local check passed 398 Python unit tests and 38 web tests. The focused Python run passed 110 tests including overlapping unit coverage. Four browser scenarios passed. The local archive passed an integrity check and its SHA-256 starts with `fe410704`. The disposable services were removed.

## Phase 9 · Batch 2 · earlier local review

The 27 December 2026 working tree builds on Batch 1 and covers checkout under contention (9D) and simulator recovery and tracking (9E). See [Batch 2 verification](PHASE_9_BATCH_2.md) and [remaining limits](KNOWN_ISSUES.md). Existing installations require the new Alembic head `checkout_locks`. No hosted database was migrated. No deployment, live inference or device access took place. Batch 3 followed this review.

The final local check passed 381 Python unit tests and 37 web tests. All 199 integration tests, 12 standard browser scenarios and 2 separate browser approval checks passed. A separate worker check verified 206 complete event sequences with a closed kitchen and a restart. The local release ZIP starts with SHA-256 `b4e72efd`.

## Phase 9 · Batch 1 · earlier local review

The 27 December 2026 working tree implements delivery location selection (9A), a shared ETA calculation (9B) and restaurant schedules with server clock disclosure (9C). The local package is separate from the previously deployed build below. See [Batch 1 verification](PHASE_9_BATCH_1.md) and [remaining limits](KNOWN_ISSUES.md). No deployment, live inference or real location capture was performed.

The final local run passed 381 Python unit tests, 37 web tests, 181 integration tests and 12 browser tests. A separate local browser check verified current IST. The earlier Batch 1 ZIP started with SHA-256 `07d46393`. The following deployment record describes the earlier hosted version.

## Previous hosted release

**Live orb wobble + hi-IN Hinglish transliteration shipped · 27 December 2026.** Live on **Railway EU West (Amsterdam)** + **Supabase (`eu-west-1`, `twiggy_app`)** at `https://rithesh-twiggy-genie-app.up.railway.app/` (`/mcp` at `https://rithesh-twiggy-genie-app.up.railway.app/mcp`). Release ZIP `dist/twiggy-release.zip` SHA-256 `273dfe07ee43b78c0bb5abaac37bc4aefc094e2218644f11c92f81e214c1e3d7` (live deployment `c3fd59a1-f014-416e-adc3-47d7369ceecb`); `docs/mcp-tools.json` SHA-256 `2c93d8cb6583349ba1e66e1d43ce804efae3a8b914a24d4f59a9fc5e189a2130`.

- **Completed in Steps 1–5 (local + hosted):**
  - **M1 Auth & data model:** restored `Confirm email` OTP UI (`AccountPanel.tsx`, `api.ts`), aligned password rule docs, updated head assertions to `user_names` (`0005`), added RLS isolation test for `user_names`.
  - **M4 / Step 4 live fixes:** deterministic UUID `cancel`/`track` button bypass, active-card reuse in `review_order`, tightened `_FALSE_ADDED`, `Orders` strip stays open on `CANCELLED`/`DELIVERED`, `My usual` forced MCP search + truthful disabled/cancelled-only/delivered/external-order replies (`Threads.order_statuses` on `genie_events`), generic filler stripping (`khana`, `food`, etc.), `Group order` one-click `Copy link` button, mobile `360×740` placeholder/header/separator polish.
  - **M6 evals (strict unchanged oracle, `19:00 IST`):** local deterministic `local-fabf9c2539` **40/40** supplied (`23/40` strict, `0` viol) & **4/4** supplemental; live Gemini (`gemini-3.5-flash-lite` free tier) BEFORE `live-f3c253ed7c` **19/40** & **3/4** (`0` viol) → AFTER `live-efc46e7d18` **32/40** supplied (`19/40` strict, `0` viol, `2` `http_429` fallbacks) & **4/4** supplemental (`1` `http_429` fallback).
  - **Step 5 hosted deployment & MCP Inspector fix:** deployed to Railway + Supabase (`alembic upgrade head && alembic check && seed`, `twiggy_app` role, `TWIGGY_CLOCK_IST=19:00`, `Confirm email` off on free tier). Deep hosted audit passed **34/34** M1–M5 guardrails, Auth/Cookie (`__Host-twiggy_session` `Secure`/`HttpOnly`/`SameSite=Strict`), 2-account Group orders, `150s` SSE (`5/5` events, `0` errors), and external TS/Python MCP SDKs. Switching Railway `US East` → **EU West (Amsterdam)** improved `view_cart` `2,937 → 648 ms`, `search_restaurants` `3,205 → 701 ms`, and `409` retries `10 → 0`. Running **`@modelcontextprotocol/inspector` v2.20.0** caught a regex lookahead error on denied tool calls in `docs/mcp-tools.json`; replaced all 8 with `pattern` + `not.const`, redeployed, and passed **11/11** live Inspector checks (including `ALLERGEN_CONFLICT` and `CONFIRMATION_INVALID`).
- **Automated checks current:** Passed `pnpm format:check`, `pnpm lint`, `pnpm typecheck`, **37 web** (including `toHinglish("डोसा है क्या खाने को") → "dosa hai kya khane ko"`), `pnpm build`, **12/12** Playwright E2E tests (`TWIGGY_ACCOUNT_E2E=1`, `CATALOGUE_DIR`), and live Railway `release_smoke.py --exercise-orders` (`index-DW87kH7Z.js` / `index-CtkS5KMZ.css`, `/healthz` `200`, `/readyz` `200`, `/favicon.ico` `204`, `/mcp` `401`). Prior backend verification passed **369 Python unit**, **178/178** private-catalogue integration (`0ae0b3e`), local eval `local-739af159fb` (**40/40** supplied, `23/40` strict, `0` violations), and CI run `52084408487` (`de43072`). Live Gemini evals (`live-efc46e7d18`) were not re-run after these frontend-only changes.
- **Remaining manual / owner gates:**
  1. Test physical microphone & speaker playback on `https://rithesh-twiggy-genie-app.up.railway.app/` (`Voice.tsx` uses `processLocally = false`).
  2. Confirm `Rithesh14/Twiggy_App` `created_at` (`2026-12-25T10:18:03Z`) is after the competition brief unlock timestamp.
  3. Turn off `chrome://inspect/#remote-debugging` if still on.
  4. Rehearse the 3 walkthrough questions in [WALKTHROUGH.md](WALKTHROUGH.md#three-core-walkthrough-questions).

**Historical notes below (Phases 0–8 prior to live Gemini and Railway deployment):**

**Phase 8 third audit · 23 December 2026.** The [audit and evidence](PHASE_8_ROUND_THREE.md) cover the refreshed local package, 511 distinct passing tests and 44 local regression scenarios. All expected flags were observed for 23/40 supplied and 4/4 supplemental scenarios. The current gate is hands-on local review. Live provider and physical device results remain unverified.

**Phase 8 second audit · 23 December 2026.** The [second fact check and verification](PHASE_8_ROUND_TWO.md) supersedes the earlier demo package. The rebuilt local demo passed 483 tests across four suites. The deterministic replay reached the reviewed outcome on 40/40 supplied and 4/4 supplemental cases. All expected flags were observed on 23/40 and 4/4 respectively. The current gate is hands-on local review. Live inference, physical audio and public release remain outside this evidence.

**Phase 8 audit follow-up · 23 December 2026.** See the [fact check, changes and verification](PHASE_8_AUDIT.md) and [updated decisions](DECISIONS.md#phase-8-audit-follow-up). The refreshed local demo runs the verified package. All 440 tests passed. The supplied replay scored 24/40 under the original wording rule, 40/40 under the revised evidence check and 23/40 with every expected flag exercised. The scoring change left app behavior unchanged. Local review remains the current gate. Live inference, public deployment and real device testing are outside these results.

**Phase 8 follow-up for manual review.** The [dialogue replay](PHASE_8_HANDS_ON.md#dialogue-replay) covers the reported multi-turn failures, incorrect delivery estimates and stale menu selections. The rebuilt local ZIP supersedes earlier packages. Live inference and real microphone recognition remain unverified.

**Phase 8 conversation regressions.** The earlier [menu replay](PHASE_8_HANDS_ON.md#menu-replay) covers price ranges and spoken variants.

**Phase 8 hands-on fixes.** See [review evidence](PHASE_8_HANDS_ON.md) for the changes after the original release candidate. The previous build hash applies only to the baseline.

**Phase 8 · Local release candidate · 22 December 2026.** Ready for Rithesh Shetty’s hands-on review. Start with the [packaged app](../README.md#try-the-packaged-app), [release evidence](PHASE_8_REPORT.md), [operations guide](RELEASE.md) and [technical walkthrough](WALKTHROUGH.md). Public release, live model and device validation remain open. See [security review](../security_best_practices_report.md) and [known issues](KNOWN_ISSUES.md).

- Run `docker compose -f deploy/demo.yml up --build -d --wait` with the private catalogue and `dist/twiggy-release.zip`. Open http://127.0.0.1:3010. The demo uses local search by default. The optional Google overlay is a separate manual step. Never include a key in chat or commit it.

- Open groups refresh from the session stream with a 12-second fallback. Profile edits advance group revisions. Only the owner may review and place orders. Duplicate keys, revoked access and stale approvals have local regression checks.

- Separate controls exercise the 20 expectations that could not be observed in 17 original requests. The reference catalogue, budgets, evaluator and original results remain unchanged.
- Search can handle party constraints, follow-up limits and a small Hindi vocabulary in two scripts. Voice input waits for the full utterance and supports four local recognition settings. A speech draft always requires a deliberate send.

- Opt-in delivery history, editable on-device speech drafts, spoken previews, bounded Hinglish handling, shared baskets and time-based ranking are available locally. Browser tests simulate speech. One authorized Windows audio check confirmed audible playback but returned no phrase after the user spoke. The free-only Google request remains unused pending configuration.
- Default availability now follows current IST. For repeatable catalogue demonstrations set the API’s `TWIGGY_CLOCK_IST=19:00`. See [the walkthrough](../README.md#preferences-voice-and-group-orders).

- In Phase 6, after the reported parser and evaluator fixes, all 40 supplied cases reached the reviewed outcome in three local repetitions. Fully observed expectations covered 23 of 40 IDs. The four supplemental cases and 15 MCP rehearsals are separate. The run used the real local service with live inference disabled.

- The Python controller uses authenticated HTTP MCP for all commerce. React supports a live basket, streamed chat, review, distinct high-value approvals, recent orders and cancellation. Save a delivery profile to [start shopping](../README.md#shop-with-genie).
- For an existing development database, apply Alembic through `pnpm db:migrate` before running this API. Revision `extras` adds consent and shared carts after `genie`. One process must own each API port for the in-memory delegation registry.
- Keep `GENIE_LIVE=false`. The local suite uses deterministic language handling and mock provider responses. Live model requests, spending, hosted staging and deployment require separate authorization.

## Python backend

- Run `pnpm dev` for FastAPI on 3000 and React on 5173, or `uv run --frozen python -m apps.api` for the API alone. See the [run instructions](../README.md#run-locally).
- `pnpm build` produces `dist/twiggy-api.zip` and `apps/web/dist`. The private catalogue stays separate. Use `pnpm db:migrate` and `pnpm db:seed` only in a maintenance terminal. Alembic uses all six original SQL files.
- The retired TypeScript backend, its dependencies and its launch commands have been removed. The original 115-file Phase 4 source archive is private and ignored. Use [source recovery](PHASE_4_5_ABC_REPORT.md) only in a separate folder.
- Use `pnpm check`, then follow [verification instructions](../README.md#verify). Python now initializes the disposable database. Interoperability tests use two separate FastAPI processes. The browser and client tooling still require Node.
- Local verification passed 142 Python unit tests, 13 web tests, 140 integration tests with private inputs and nine Chromium tests on each of the packaged and Vite paths. The model-disabled replay reached the reviewed outcomes on 40 supplied and four supplemental cases. Strict coverage remained 23 of 40 supplied cases. See [Phase 8](PHASE_8_REPORT.md) and [the independent controls](PHASE_7_5_ABC_REPORT.md).
- [Cleanup evidence](PHASE_4_5_CLEANUP.md) supersedes earlier startup instructions. [4.5A–C](PHASE_4_5_ABC_REPORT.md), [4.5D–F](PHASE_4_5_DEF_REPORT.md) and [4.5G](PHASE_4_5_G_REPORT.md) record historical parity and migration checks.
- Hosted CI, public access, hosted Supabase and email delivery remain unverified.

## Prior Phase 4 evidence

- Frozen install, type checks, formatter, lint and production builds passed. The regular suite passed 49 tests.
- With `TWIGGY_MCP_HTTPS=1`, the clean PostgreSQL and GoTrue suite passed 74 tests and skipped eight private checks. With `CATALOGUE_DIR` and `MCP_KIT_DIR` added, all 82 passed. A separate real-time Inspector run cancelled one order and tracked another through all five simulated stages. An API process restart caught up a missed deadline.
- Four Chromium tests passed. The signed-in browser exercised the REST API for cart denial, review, placement, keyed recovery, cancellation and empty-cart readback.
- Public ingress, hosted CI, hosted Supabase and email delivery remain pending. See [Phase 4 evidence](PHASE_4_REPORT.md) and [known issues](KNOWN_ISSUES.md).

## Next review

Review the shared checkout and remaining release risks. The authorized single microphone attempt has been used. Another requires renewed consent. One free provider check is conditional on a configured free-only project. No paid requests, hosted tests or deployment are authorized.

### Pinned local Windows tools

The pinned Node, pnpm and uv tools are available in this workstation’s ignored workspace cache.

```powershell
$env:Path = "$PWD\.local\tools\node_modules\node-win-x64\bin;$PWD\.local\tools\node_modules\@pnpm\exe.win32-x64;$env:Path"
$env:PNPM_HOME = "$PWD\.local\pnpm"
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.local\browsers"
$env:Path = "$PWD\.local\uv-tool\bin;$env:Path"
$env:UV_CACHE_DIR = "$PWD\.local\uv-cache"
$env:UV_PYTHON_INSTALL_DIR = "$PWD\.local\uv-python"
$env:UV_PYTHON_BIN_DIR = "$PWD\.local\uv-python-bin"
```
