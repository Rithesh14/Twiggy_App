# Phase 4.5D–F · Python commerce, MCP and checkout

Local verification on 21 December 2026. Rithesh Shetty authorized D, E and F together. The next decision is the separate 4.5G cutover. The TypeScript backend remains available and `pnpm dev` still starts Fastify.

## 4.5D · Catalogue and commerce

- The [maintenance loader](../apps/api/seed.py) checks four source digests and reconciles CSV with JSON. It checks source IDs, distribution and food labels, then upserts the catalogue and quarantined descriptions under an exclusive advisory lock. Runtime catalogue reads exclude descriptions.
- [Policy and cart code](../apps/api/commerce/cart.py) evaluates the same dish for all filters and simulates adding it to the actual basket. The database holds integer paise and an actor-scoped cart. The policy combines the strictest diet, excluded labels, total cap and ETA limit. Search and menu use the existing simulated 19:00 IST clock.
- The [transaction service](../apps/api/service.py) runs REST and MCP calls under the same lock and policy. A matching receipt takes precedence over an old expected revision. Conflicting reuse is denied. Removing a blocked line stays possible.
- The private comparison used identical profiles on both servers and compared complete search results in all six cities. It covered all 111 open restaurants. Repeated import produced 120 restaurants, 120 quarantined descriptions and 3,000 dishes. Nine restaurants were closed and 430 items had spice level zero.

## 4.5E · MCP

The [Python endpoint](../apps/api/mcp.py) uses the official MCP SDK, stateless Streamable HTTP and one verified bearer per request. It rejects invalid hosts and origins, cookie-only authentication, query parameters, batches, oversized bodies and unsafe numeric precision. The [public tool snapshot](mcp-tools.json) supplies all eight names and sixteen schemas. Calls return matching structured and text results. Unknown tools produce a protocol error. The client never receives internal exceptions.

The official Node client negotiated 2026-07-28 and 2025-11-25 with the Python server. The Inspector CLI used a temporary trusted certificate on loopback HTTPS. The private run exercised search, menu, cart edit and readback, preview, placement, tracking and cancellation. No public endpoint was used.

## 4.5F · Checkout and order processing

- A five-minute preview binds the actor, revision, prices, labels, restrictions, profile, location and item facts. Another preview supersedes it. Placement checks the database clock after locking. Stale or expired challenges are discarded even when the business result is a refusal.
- ₹2,000 requires one confirmation. At ₹2,000.01 the first confirmation rotates the handle without extending the expiry or writing an order. Stage keys are distinct. Only a final key supports receipt recovery.
- Four competing submissions produced one order. An injected database failure on the final attempt write rolled back the order and cart changes. Restoring an edited dish name after a stale denial did not reactivate the quote.
- The [worker](../apps/api/worker.py) starts with the configured FastAPI lifespan. PostgreSQL holds the deadlines and performs each transition under lock. A Python-only restart test checked event offsets of 0, 15, 45, 90 and 150 seconds on a backdated fixture without any tracking calls.

### Real-time restart check

A separate local run used a freshly issued evaluation bearer and the Python MCP endpoint. It placed a simulated ₹343 order, stopped the only API process after acceptance and restarted it after the preparation deadline. A database observer read the events without calling the tracking endpoint until delivery. No fixture timestamps were changed.

| Stage | Stored offset in seconds | First observed in seconds |
| --- | ---: | ---: |
| PLACED | 0 | 0.1 |
| ACCEPTED | 15 | 15.8 |
| PREPARING | 45 | 49.2 |
| OUT_FOR_DELIVERY | 90 | 90.5 |
| DELIVERED | 150 | 150.4 |

The database had exactly five events. The final request key recovered the delivered order and a subsequent cancellation returned `TOO_LATE_TO_CANCEL`. This one-off run is separate from the automated pytest count.

## Verification history

| Command or check | Local outcome |
| --- | --- |
| `pnpm check` | Lint, format, types, builds and 49 tests passed |
| `TWIGGY_MCP_HTTPS=1` and `pnpm test:integration` | 74 passed and 8 private checks skipped on a clean stack. Adding the original `CATALOGUE_DIR` and `MCP_KIT_DIR` gave 82 passed |
| `uv run --frozen python -m apps.api.seed` | Imported 120 restaurants and 3,000 dishes into the disposable database |
| `uv lock --check` and `uv sync --frozen --offline` | 60 packages resolved and 58 checked on Windows |
| `uv run --frozen ruff check apps/api tests/python migrations`, `uv run --frozen ruff format --check apps/api tests/python migrations`, `uv run --frozen basedpyright` | Ruff passed, 39 files correctly formatted, 0 type errors, 0 warnings and 0 notes |
| `TWIGGY_PY_INTEGRATION=1`, `TWIGGY_MCP_HTTPS=1` and `python -m pytest -q -W error --tb=short` | Clean database before the final quantity regression test was added, 124 passed and 2 private checks skipped |
| Same flags plus the original catalogue and `uv run --frozen python -m pytest -q --tb=short -W error -o cache_dir=.local/pytest-uv-cache` | 126 passed before the quantity correction. Final run with the additional regression test passed all 127 in 40.80 seconds |
| `pnpm test:e2e` with `TWIGGY_ACCOUNT_E2E=1` and the private catalogue | Four Chromium tests passed against Fastify. With `TWIGGY_PYTHON_E2E=1`, the same four passed against FastAPI |
| Source recovery and integrity | All 115 archived and restored files matched the original manifest. Reference application code, package manifests, SQL migrations, pnpm lock and discovery snapshot matched the baseline |

The first tests exposed missing REST routes, MCP discovery, checkout operations and worker processing. Later cross-runtime tests found a false stale-quote denial at a latitude of 0.000001. The Python serializer now reproduces the reference numeric spelling in the digest. Both preview directions passed after the correction. An additional policy test caught rejection of an integer quantity decoded as `1.0` by the SDK. It now normalizes to an integer after the precision check. Strict type checks also caught untyped collections and validator boundaries during implementation.

## Reproduction and limits

Follow the [run and test instructions](../README.md#verify) with the disposable stack. The default Python port is 8000. The original TypeScript application and tests remain intact. An opt-in Playwright setting switches only the browser test server. Dependencies for the official Python SDK, protocol models and JSON Schema validation are pinned. The updated `uv.lock` SHA-256 is `e9ee14f6bf6453758e8eacfce76592cea1159e44022626cad4229f9465d3d858`.

Hosted CI, public Inspector, hosted Supabase permissions and real email delivery remain unverified. The default runtime has not changed. No deployment, live model calls or Phase 5 work occurred. Local checks cover the tested scenarios and cannot establish absence of all defects.
