# Project handoff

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
