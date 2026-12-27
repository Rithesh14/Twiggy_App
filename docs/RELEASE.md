# Release and recovery runbook

This is a local release candidate for simulated orders. Keep the [public gates](#before-external-use) open until the owner authorizes a hosting target and confirms the distribution terms. The local Docker Compose file uses known test passwords and automatic signup confirmation. Never deploy that file publicly.

## Prepare an artifact

1. Start with a clean local checkout. Record `git rev-parse HEAD` and verify `git status --short` is empty. Use the [pinned setup](../README.md#run-locally). Resolve dependencies with `uv sync --frozen` and `pnpm install --frozen-lockfile`.
2. Run `pnpm check` and the [isolated PostgreSQL and browser suites](../README.md#verify). Enable `TWIGGY_MCP_HTTPS=1` for the certificate-verified Inspector and SDK paths. The complete private replay needs the original inputs outside Git. Preserve the earlier release ZIP and image digest before promotion.
3. Compare the printed release hash with `Get-FileHash dist/twiggy-release.zip -Algorithm SHA256` in PowerShell. Record it alongside the build revision. Build from `dist` using `docker build -f deploy/Dockerfile -t twiggy-genie:local dist`. Only `twiggy-release.zip` is copied. The image installs frozen Python runtime dependencies, runs under UID 10001 and contains neither the private source data nor test tools.
4. For a local rehearsal, use [the demo](../README.md#try-the-packaged-app). For a separate test project add `-p twiggy-phase8demo` after `docker compose` on every command. Only one demo may bind port 3010. Check `docker compose -f deploy/demo.yml ps -a`. The setup job exits successfully after migration, schema drift check and verified seed. The API shares a private loopback with Auth. PostgreSQL is reachable only on the Compose network. Persistent demo data is separate from the temporary integration database.

The Phase 9 candidate requires Alembic revision `checkout_locks`. Apply migrations using the maintenance role and verify `alembic check` before switching the API. Preserve the database revision and do not downgrade during a code rollback. The local [verification report](PHASE_9_BATCH_4.md) distinguishes the tested package from the previously hosted release.

## Check service behavior

| Path or symptom | Expected result and response |
| --- | --- |
| `GET /healthz` | HTTP 200 and `{"status":"ok"}` while the process is alive. Check this separately from ordering availability. |
| `GET /readyz` | HTTP 200 and `{"status":"ready"}` after the worker succeeds, required private tables enforce row security and the catalogue contains 120 restaurants in six cities with 25 dishes each. Missing configuration, an unhealthy worker or an unavailable database gives 503. A readiness probe does not verify remote Auth, model access or catalogue provenance. |
| Startup failure | Verify restricted role membership, configured origin, mounted release, migrations, dependency lock and database availability. Run the separate seed job if inventory is incomplete. Never grant the application owner access to make startup pass. |
| HTTP 429 or 503 | Use the server-generated `X-Request-ID` and status to find the request. Honor `Retry-After` for reads. Do not automatically repeat a checkout or mutation. Refresh state and recover a final order using its request key. |
| Browser session unavailable | Check Auth health, public key, email settings and database. Retry the account panel. A cross-origin browser preflight does not grant access. Keep the API and web origin identical. |
| Unavailable Google extraction | No model-controlled writes. Direct MCP commerce and deterministic controls remain independent. Restore the local configuration and restart the API. Recheck search mode before using test accounts. |
| Delayed or disconnected events | Check ingress buffering, request timeouts and limits. Verify the session, reconnect the stream and refresh. Check current prices, restrictions, revision and review before approval. |

### Independent client

The Python SDK client is in the checkout, separate from the runtime image. Use `uv run --frozen python -m scripts.release_smoke` for probes and anonymous MCP denial at the local origin. To exercise orders on a local **simulation**, use the following explicit command.

```sh
uv run --frozen python -m scripts.release_smoke --exercise-orders --wait-delivery
```

This creates a new Bengaluru evaluation identity, checks eight tools and an empty cart, validates the D0001 menu and ₹343 preview, places and recovers one simulated order, then cancels and reads it back. The delivery flag approves a second identical simulation and waits for all five events. The fixture expects the original catalogue at 19:00 IST. The client prints fixed milestones and UTC times. It never prints the bearer, challenge or receipt identifier. For an authorized external rehearsal supply the exact HTTPS origin with `--origin`. The origin must exclude paths, credentials and query strings. Never use this script to place real orders.

### Worker-only stream check

On a fresh disposable loopback demo at 127.0.0.1 port 3010 with the original catalogue, local mode, automatic signup and fixed 19:00 IST, run `uv run --frozen python -m scripts.verify_delivery_stream`. It creates a synthetic account and a simulated order. It reads the committed event stream, disconnects after ACCEPTED and resumes with the last event ID after 35 seconds. Tracking starts only after the worker delivers. It checks scheduled event offsets and the original receipt estimate. Allow around three minutes.

### Browser, stream and recovery rehearsal

Use an isolated local demo with Google disabled and temporary test identities. With the private catalogue available, set `TWIGGY_ACCOUNT_E2E=1`, `TWIGGY_RELEASE_E2E=1` and `CATALOGUE_DIR` in the test shell before `pnpm test:e2e`. This uses the server at 127.0.0.1:3010 directly. Unset the release switch to return to Vite. The tests create accounts and simulated orders. They never require a microphone.

Run the following from the checkout against the separate, disposable integration stack with the original catalogue loaded. The rollback test needs the verified 7.5 API archive at the ignored path `.local/phase8/previous.zip`. The [rehearsal](../tests/python/phase8_rehearsal.py) pins that archive's digest. Never substitute an unverified ZIP. If the archive is unavailable, use `-k three_decisions` for the trace portion only.

```sh
uv run --frozen python -m pytest --integration -q -s -W error tests/python/phase8_rehearsal.py
```

The current build creates a basket. The previous API must read the same basket, submit the reviewed order and cancel it. The current build must then recover that same receipt with an empty cart. This checks API rollback while keeping the test database at the current schema revision. It does not restore a database backup or test rollback of a hosted deployment.

## Before external use

- Confirm the organizer's unlock, visibility and redistribution rules. Obtain approval for the hosting account, budget, external tests and any live model traffic. Verify the intended client can supply a bearer on each call. An external host is responsible for displaying each review and requesting a distinct approval.
- Provision a backed-up PostgreSQL database and Supabase Auth with the intended email policy. Verify a restore on a separate database. Use [maintenance credentials](../README.md#database-and-auth) for the single migration and seed job. Give the application only the restricted runtime connection and public Auth key. Set the exact HTTPS `WEB_ORIGIN`. Leave the demo clock and Google unset unless separately approved.
- Deploy the built image behind an HTTPS ingress. Preserve Host, Authorization and event IDs. Disable response buffering and caching for API and MCP. Allow streaming connections with idle timeouts comfortably above the 12-second heartbeat. Prevent direct access to the application port. If the ingress overwrites forwarding headers, configure its exact IP as `TWIGGY_TRUSTED_PROXY`. Without it rate limits use the direct peer address. Route one process per container and check aggregate capacity before scaling. Keep logs free of bodies, query strings and authorization headers.
- Verify from a separate network after idle time and again after a controlled restart. Check health, readiness, login and email, SSE replay, header forwarding, rate limits, both MCP clients, an expired token, a completed order and a separate cancellation. Rehearse the supported devices and extras on that exact revision. Record only sanitized observations and hashes.
- Hold promotion on any safety, isolation, duplicate-order or stale-approval failure. For a compatible rollback drain new traffic, return to the previous verified image, verify readiness and reconcile pending receipt keys. Preserve database state and allow workers to catch up. For an incompatible schema stop writes and follow the approved backup restoration plan on an isolated target. Do not run destructive downgrades.

The [security review](../security_best_practices_report.md) tracks external consent, retention and distributed rate limits. Deployment and publication remain separate decisions.
