# Project handoff

**Hinglish/Hindi voice + Claude Code setup modal shipped · 27 December 2026.** Live on **Railway EU West (Amsterdam)** + **Supabase (`eu-west-1`, `twiggy_app`)** at `https://rithesh-twiggy-genie-app.up.railway.app/` (`/mcp` at `https://rithesh-twiggy-genie-app.up.railway.app/mcp`). Release ZIP `dist/twiggy-release.zip` SHA-256 `85d263e19f08e2f12b454040e468a9254163708575efa694d96c1dea61a9917e` (live deployment `df5ef7f9-7292-4b41-974c-d487ee74b9b9`); `docs/mcp-tools.json` SHA-256 `2c93d8cb6583349ba1e66e1d43ce804efae3a8b914a24d4f59a9fc5e189a2130`.

- **Completed in Steps 1–5 (local + hosted):**
  - **M1 Auth & data model:** restored `Confirm email` OTP UI (`AccountPanel.tsx`, `api.ts`), aligned password rule docs, updated head assertions to `user_names` (`0005`), added RLS isolation test for `user_names`.
  - **M4 / Step 4 live fixes:** deterministic UUID `cancel`/`track` button bypass, active-card reuse in `review_order`, tightened `_FALSE_ADDED`, `Orders` strip stays open on `CANCELLED`/`DELIVERED`, `My usual` forced MCP search + truthful disabled/cancelled-only/delivered/external-order replies (`Threads.order_statuses` on `genie_events`), generic filler stripping (`khana`, `food`, etc.), `Group order` one-click `Copy link` button, mobile `360×740` placeholder/header/separator polish.
  - **M6 evals (strict unchanged oracle, `19:00 IST`):** local deterministic `local-fabf9c2539` **40/40** supplied (`23/40` strict, `0` viol) & **4/4** supplemental; live Gemini (`gemini-3.5-flash-lite` free tier) BEFORE `live-f3c253ed7c` **19/40** & **3/4** (`0` viol) → AFTER `live-efc46e7d18` **32/40** supplied (`19/40` strict, `0` viol, `2` `http_429` fallbacks) & **4/4** supplemental (`1` `http_429` fallback).
  - **Step 5 hosted deployment & MCP Inspector fix:** deployed to Railway + Supabase (`alembic upgrade head && alembic check && seed`, `twiggy_app` role, `TWIGGY_CLOCK_IST=19:00`, `Confirm email` off on free tier). Deep hosted audit passed **34/34** M1–M5 guardrails, Auth/Cookie (`__Host-twiggy_session` `Secure`/`HttpOnly`/`SameSite=Strict`), 2-account Group orders, `150s` SSE (`5/5` events, `0` errors), and external TS/Python MCP SDKs. Switching Railway `US East` → **EU West (Amsterdam)** improved `view_cart` `2,937 → 648 ms`, `search_restaurants` `3,205 → 701 ms`, and `409` retries `10 → 0`. Running **`@modelcontextprotocol/inspector` v2.20.0** caught a regex lookahead error on denied tool calls in `docs/mcp-tools.json`; replaced all 8 with `pattern` + `not.const`, redeployed, and passed **11/11** live Inspector checks (including `ALLERGEN_CONFLICT` and `CONFIRMATION_INVALID`).
- **Automated checks current:** Passed `pnpm format:check`, `pnpm lint`, `pnpm typecheck`, **36 web**, `pnpm build`, **12/12** Playwright E2E tests (`TWIGGY_ACCOUNT_E2E=1`, `CATALOGUE_DIR`), desktop (`1280×800`) and mobile (`360×740`) screenshot inspection (balanced 2+2+1 mobile nav with `Orders`, `My usual`, `Group order`, `Claude Code`, `Edit profile`; `Hinglish` default voice selector; `Claude Code` modal generating PowerShell/Bash `POST /api/eval/token` + `claude mcp add` commands; 0 overflow), and live Railway `release_smoke.py --exercise-orders` (`index-BzEMXyls.js` / `index-DWQEaiZ8.css`, `/healthz` `200`, `/readyz` `200`, `/favicon.ico` `204`, `/mcp` `401`). Prior backend verification passed **369 Python unit**, **178/178** private-catalogue integration (`0ae0b3e`), local eval `local-739af159fb` (**40/40** supplied, `23/40` strict, `0` violations), and CI run `52078854688` (`6e7edf7`). Live Gemini evals (`live-efc46e7d18`) were not re-run after these frontend-only changes.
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
