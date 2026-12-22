# Phase 4.5G · Python becomes the default backend

Verified locally on Windows on 21 December 2026. [Startup, build and rollback instructions](../README.md#run-locally) supersede the earlier phase reports for current commands. The local switch preserved the browser, its proxy, the eight MCP tool definitions and the PostgreSQL schema.

## Runtime and recovery

- `pnpm dev` starts FastAPI on port 3000 and Vite on 5173. `pnpm start` runs the Python API alone. The [workspace launcher](../apps/api/package.json) delegates to uv. The only change to the pnpm lock is the empty workspace entry for this launcher.
- `pnpm build` produces a React build and a separate [Python source archive](../scripts/build_api.py). The archive has 39 entries, including the frozen Python environment specification, the reviewed tool snapshot, Alembic and the six original SQL files. A runtime install needs Python and uv. Private data, installed dependencies, credentials and Node packages stay outside the bundle.
- Only the maintenance commands use the migration login. Alembic can adopt the original complete Drizzle history or initialize a fresh database. A fresh Alembic database has no Drizzle journal. Keep Drizzle migration commands away from it.
- To roll back locally, stop the Python server and worker, retain the same runtime configuration and start `pnpm dev:reference`. For the compiled Fastify API use `pnpm build:reference` then `pnpm start:reference`. Check health, session recovery and cart readback. A server switch requires no schema reversal or catalogue reload. See [source recovery](PHASE_4_5_ABC_REPORT.md) for the original archive. It contains no database backup.

## Local verification

Used Python 3.13.18, uv 0.14.0, Node 24.24.0 and pnpm 12.30.1. The [test instructions](../README.md#verify) describe the loopback PostgreSQL and Supabase Auth stack and optional variables. The [workflow](../.github/workflows/ci.yml) runs the synthetic checks with the reference first for database initialization, followed by Python integration tests and then browser checks on both servers.

| Command or check | Observed result |
| --- | --- |
| `pnpm install --frozen-lockfile --offline` and `uv sync --offline --frozen` | Frozen installation passed. pnpm left the listed package approval settings unchanged. uv checked 58 packages |
| `pnpm check` | Lock check passed. Ruff reported 41 formatted files. BasedPyright reported 0 errors, 0 warnings and 0 notes. Biome, TypeScript, both builds and all 58 Python and 49 TypeScript unit tests passed |
| `docker compose -p twiggy-phase45 -f tests/integration/compose.yml up -d` then `pnpm test:integration` with `TWIGGY_MCP_HTTPS=1` | Synthetic fixtures passed 74 reference and 69 Python tests. Eight reference and two Python private checks skipped |
| Same integration command with `CATALOGUE_DIR` and `MCP_KIT_DIR` | Final run passed 82 reference and 71 Python integration tests. Includes migration adoption and bootstrap, account isolation, cross-server credentials, commerce, checkout, recovery, the official SDK and local HTTPS Inspector |
| `pnpm db:migrate` and `pnpm db:seed` on the disposable database | `No new upgrade operations detected.` and `Imported 120 restaurants and 3000 dishes` |
| `TWIGGY_ACCOUNT_E2E=1` and `pnpm test:e2e` with the private catalogue | Four Chromium tests passed with Python and four passed after setting `TWIGGY_REFERENCE_E2E=1`. The signed-in test used the REST API for cart denial, placement, recovery and cancellation |
| Fresh disposable stack after the fixture change, same HTTPS integration and account browser commands without private inputs | 74 reference and 69 Python integration tests passed again, with 10 private checks skipped. Chromium passed three tests per server and skipped the private catalogue test on each |
| `pnpm exec playwright test --config .local/phase45g-smoke/playwright.config.ts` | An additional local smoke test passed once for `pnpm dev` and once for `pnpm dev:reference`. It checked the backend response, Vite proxy and visible React status. This local harness is outside CI |

### Standalone API check

The [distribution tests](../tests/python/test_distribution.py) built the archive twice with identical bytes, extracted it into a temporary directory, compared its inputs and loaded the app, all eight tools and the Alembic revision. A separate check extracted the final ZIP into a fresh directory and ran `uv sync --frozen --no-dev --offline` there. uv installed 48 runtime packages. Imports resolved inside the extraction, pytest was absent and `uv run --frozen --no-dev --offline alembic heads` returned `phase4 (head)`.

Using the extracted interpreter, a local harness ran `python -E -m alembic upgrade head`, `python -E -m alembic check` and `python -E -m apps.api.seed` against a new temporary database. After importing 120 restaurants and 3,000 dishes it launched `python -E -m apps.api` with a restricted login and no maintenance settings. Health, isolated token issuance, eight-tool discovery and an empty cart passed. The harness stopped the process and dropped its temporary database. All 39 entries in the rebuilt ZIP matched the tested extraction and source bytes.

### Failures investigated

- The initial distribution tests exposed the old port 8000 and missing builder. The default now matches Vite on 3000 and still accepts an explicit port override.
- Windows denied access to the pnpm store lock during the first offline lock update and to a generated pytest cache during lint. The pinned installer completed the update. Biome now excludes generated caches and the virtual environment. Pytest uses a separate ignored cache. The Playwright config also needed a formatting correction.
- The first private run passed all 82 reference checks but four Python MCP tests failed during shared Fastify startup. The four passed in isolation and eight repeated Fastify starts took 1.12–1.27 seconds each. The original delay could not be reproduced. The pytest setup plan exposed an unnecessary reference dependency for these tests. [The fixtures](../tests/python/conftest.py) now use Python alone for these cases and start both servers for interoperability. Setup failures distinguish a process exit from a health timeout. The complete private run then passed.

## Integrity and limits

All 115 archived files and their restored copies matched the original manifest. The reference server, browser application, shared packages, SQL and MCP snapshot match the Phase 4 baseline. The browser health test title now describes either API. Its assertions are unchanged. All 94 local file links in the reviewed documents resolved. Git ignores the private inputs, local cache, rollback archive and build outputs.

| Artifact | SHA-256 |
| --- | --- |
| `.local/phase4-baseline/phase4.zip` | `b33f75ee2a1da786e65158294c847fae796efa12fbf1a8b52c39c6801293cfa4` |
| `docs/mcp-tools.json` | `1b45aa9e8f94ae5d144855aa731fb201845ccfe1870293cd9bdf378144f3eb9d` |
| `uv.lock` | `e9ee14f6bf6453758e8eacfce76592cea1159e44022626cad4229f9465d3d858` |
| `pnpm-lock.yaml` | `8d411bc38b9c28b7754978380e139dc98776026c0144f94665940083dcc38929` |
| `dist/twiggy-api.zip` | `c330c8865c9b33cf9a8edb29a509d32bf6b41b3f275243d136bf40fb3d22aa50` |

Hosted CI, public ingress, hosted Supabase and real email delivery were not executed. No deployment or live model calls occurred. The [next gate](PROGRESS.md) is review before Phase 5.
