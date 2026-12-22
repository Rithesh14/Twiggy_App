# Phase 4.5A–C · Python migration

Verified locally on 21 December 2026. The next review gate is 4.5D. The TypeScript reference remains the default backend for the React application. No hosting or model calls were involved.

## A · Restore point and compatibility

The repository had no commit to tag. Before editing, the local snapshot captured the 115 non-ignored files listed by `git ls-files -co --exclude-standard`. Every archived file and every extracted file matched the corresponding SHA-256 digest in `.local/phase4-baseline/sha256.json`. The existing server, web app, packages, six SQL sources, TypeScript tests, package manifests, pnpm lock and MCP discovery snapshot retain their original bytes.

| Artifact | SHA-256 |
| --- | --- |
| `.local/phase4-baseline/phase4.zip` | `b33f75ee2a1da786e65158294c847fae796efa12fbf1a8b52c39c6801293cfa4` |
| `pnpm-lock.yaml` | `e00ee6e2ae72146881d35f9ea0b09b3f5385d41748951626696f275a344f637d` |
| `docs/mcp-tools.json` | `1b45aa9e8f94ae5d144855aa731fb201845ccfe1870293cd9bdf378144f3eb9d` |
| New `uv.lock` | `f1818513b0e23a7259265abd3f2ac1e507d905ad09de068256498affe58807d6` |

The archive and manifest are local and ignored by Git. For source recovery, verify the archive digest above, extract into a new empty directory, compare against the manifest and run `pnpm install --frozen-lockfile` followed by `pnpm check` there. Keep the current workspace intact. Database content, credentials, private inputs, compiled outputs and installed dependencies are outside the archive. Database recovery requires its own verified backup. No default route changed, so the original server remains available with `pnpm dev`.

Seven [HTTP samples](../tests/python/phase4.json) check public status codes and JSON. [Interoperability tests](../tests/python/test_interop.py) launch both real HTTP servers, exchange sessions in both directions, rotate and revoke cookies, verify evaluation tokens against the reference MCP endpoint, reject web credentials as bearers and invalidate an older preview through a profile edit. They exercise local fixtures only.

## B · Foundation

[Run instructions](../README.md#python-api-during-migration) cover the separate loopback entry point. Python 3.13.18 and uv 0.14.0 use the pinned project dependencies and frozen lock. Configuration enables health alone or all account settings together. Request logs allow only recognized methods, recognized routes, status and elapsed time plus a fixed event name. Uvicorn access logging and forwarded headers are disabled. The [CI workflow](../.github/workflows/ci.yml) builds the reference first and runs Python interoperability checks after the disposable integration setup.

## C · Database and accounts

- SQLAlchemy Core maps all 14 tables. The baseline requires the six pinned migration file hashes. On adoption it requires matching Drizzle history in order and checks the table count, 11 RLS-enabled tables, 13 policies and three named routines. A separate Alembic metadata comparison checks mapped structures. These checks do not prove arbitrary policy or function bodies are unchanged.
- A maintenance connection runs `uv run --frozen alembic upgrade head` and `uv run --frozen alembic check`. The tests use the equivalent Alembic Python commands. Adoption preserves existing tables and rows. A fresh Python database replays the original SQL and records only the Alembic revision. Keep the reference database on its original Drizzle history. Downgrading the baseline is intentionally blocked.
- The runtime rejects privileged roles. Transaction-local actor and digest context isolates pooled requests. Authentication verifies the provider access token before creating a web session. Only the opaque application token leaves the API. Sessions expire within one hour and never after the provider deadline. Evaluation credentials last 24 hours, with a fresh city-median profile and cart.
- Profile writes lock the cart, preserve stricter restrictions and increment a populated cart's revision. The reference refused a stale challenge after Python lowered and then raised the profile budget. Full commerce, MCP and order processing remain in TypeScript.

## Local verification

The suites ran in sequence against loopback PostgreSQL 17 and Supabase Auth. The [test instructions](../README.md#verify) describe optional environment variables and required build steps.

| Command or check | Observed outcome |
| --- | --- |
| `uv lock --check`, `uv sync --frozen --offline` | 49 packages resolved, 47 checked on Windows |
| `uv run --frozen ruff check apps/api tests/python migrations` and `uv run --frozen ruff format --check apps/api tests/python migrations` | All checks passed, 20 files formatted correctly |
| `uv run --frozen basedpyright` | 0 errors, 0 warnings, 0 notes |
| `TWIGGY_PY_INTEGRATION=1` and `uv run --frozen python -m pytest -q --tb=short -W error -o cache_dir=.local/pytest-uv-cache` | 81 passed including the five cross-runtime tests |
| `pnpm check` | 49 passed, lint, format, types and builds passed |
| `pnpm test:integration` with local HTTPS enabled | 74 passed and 8 private checks skipped with synthetic data. With the private catalogue and kit, 82 passed |
| `pnpm test:e2e` with account checks and private catalogue | 4 passed in Chromium on the reference server |
| `pnpm exec playwright test --config .local/phase45-ui/playwright.config.ts` | 1 additional local Chromium check on FastAPI using the React client. Signup, profile save and reload, isolated second account, logout, bad password and login passed. This local adaptation excludes commerce and is outside CI |

### Issues caught and resolved

- Alembic comparison found an incorrect cart receipt foreign key in the new mapping. Corrected the target to the cart table and repeated the comparison.
- An expired provider session could leave a web actor behind. The store checks expiry before writing, uses an absolute deadline and rolls back if time runs out while waiting.
- Compatibility tests exposed differences in login length, email validation, public-key validation, HTTPS origin normalization, address length and the logout body limit. Added regression coverage and corrected the Python handlers.
- Strict type checks identified enum typing and fixture annotations. A Windows pytest cache permission warning was resolved by using a separate writable cache for the frozen run. Node emitted a terminal color preference warning during the browser run.

### Still open

Hosted CI, public ingress, hosted Supabase permissions and actual email delivery were not exercised. The disposable provider auto-confirms users. Mock HTTP responses cover pending signup, code redemption, provider verification and denial. The Python server has no catalogue loader, cart or order routes, MCP endpoint or worker yet. The Python tests establish the covered compatibility cases only. See [known issues](KNOWN_ISSUES.md) and the [review gate](PROGRESS.md).
