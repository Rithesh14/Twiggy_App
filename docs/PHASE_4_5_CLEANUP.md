# Phase 4.5G follow-up · Retire the TypeScript backend

The [cutover report](PHASE_4_5_G_REPORT.md) records the comparison between Python and Fastify before removal. On 21 December 2026 the project owner requested removal of replaced code. FastAPI is now the only backend. Use the [current commands](../README.md#run-locally).

## What changed

- Verified 59 files against the original archive and restored copy before removing them. These included 46 TypeScript files, the Fastify server, commerce and database packages, backend-only request schemas, Drizzle metadata, the MCP generator, server-specific tests and obsolete configuration. Removed generated server output and stale package links. The historical source remains recoverable separately from the private [115-file backup](PHASE_4_5_ABC_REPORT.md).
- Preserved all six audited SQL files, the discovery snapshot, React application and Python runtime. The 15 remaining TypeScript and TSX files belong to React, browser response validation, Vite, Vitest and Playwright. The official Node MCP client and Inspector remain development tools for independent checks against FastAPI.
- Removed Fastify launch commands and the CI rollback job. Python now [prepares the disposable stack](../tests/python/conftest.py) using Alembic, creates the restricted login, and loads synthetic or private catalogue rows. A separate temporary database covers adoption of a reconstructed legacy journal and refusal of incomplete history.
- Two independent FastAPI processes exercise shared sessions, quotes, carts and receipts. The private catalogue check compares returned IDs with open restaurants in PostgreSQL for each city. The [contract suite](../tests/python/test_tool_schemas.py) checks the reviewed digest, eight tool names, schemas, input conditionals, output refusals and private examples. Changes to the snapshot require explicit review.
- Previous TypeScript-only tests and direct cross-language comparisons are retired. Current counts measure the remaining system and cannot be added to older phase totals.

## Local verification

| Command or check | Outcome |
| --- | --- |
| `pnpm install --lockfile-only --offline --no-frozen-lockfile` followed by `pnpm install --frozen-lockfile --offline` | Frozen installation passed. pnpm reported 115 packages removed and six added from cache. No Fastify, Drizzle or Node PostgreSQL driver remains in the lockfile |
| `pnpm check` | 61 Python and 13 web tests passed. Ruff, Biome and strict types passed. Both builds succeeded |
| `pnpm exec playwright test --config .local/phase45g-smoke/playwright.config.ts` | One additional local smoke test verified `pnpm dev`, Uvicorn on port 3000, the Vite proxy and the visible React health status |
| `pnpm test:integration` with private catalogue, kit, HTTPS and `TWIGGY_REALTIME_ORDERS=1` | 73 passed in 205.16 seconds before adding three more cart regressions. Inspector verified cancellation and all five scheduled events through delivery on a second simulated order |
| Final `pnpm test:integration` with private catalogue, kit and HTTPS | 76 passed in 43.34 seconds. Includes fractional wire inputs, aggregate quantity and budget limits, and receipt failure with rollback and safe retry |
| `TWIGGY_ACCOUNT_E2E=1` and `pnpm test:e2e` with private catalogue | All four Chromium tests passed against FastAPI |
| Fresh Docker stack, `TWIGGY_MCP_HTTPS=1 pnpm test:integration` and `TWIGGY_ACCOUNT_E2E=1 pnpm test:e2e` without private inputs | 73 integration tests and three browser tests passed. Three integration checks and one browser check skipped because they require private data. Compose removed the disposable containers and network |
| Archive and dependency checks | All 115 original files matched the verified archive. All 39 ZIP entries matched the runtime source. The Python bundle SHA-256 remained `c330c8865c9b33cf9a8edb29a509d32bf6b41b3f275243d136bf40fb3d22aa50`. The new pnpm lock SHA-256 is `536c8a7386263f90df5647f8a4ca7b2aa546ff8cff2117c067e87189936a95d8` |

## Issues and limits

The new empty-stack test first encountered a starting database, then demonstrated the missing Alembic version table on the ready stack. It passed after Python took over setup. Strict checking caught a typing issue for the JSON Schema validator. The lockfile initially rejected an obsolete Fastify entry after its existing release-age exception was removed. The original exception was retained for pruning, then removed before the successful frozen install.

All checks used local services. Hosted CI, hosted Supabase, email delivery and public ingress remain unverified. No deployment, live inference or Phase 5 work occurred.
