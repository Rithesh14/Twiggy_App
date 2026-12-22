# Phase 8 · Local release candidate

22 December 2026 · Windows host, Linux containers, Python 3.13.18, uv 0.14.0, Node 24.24.0 and pnpm 12.30.1

**Decision for the local build** · Ready for hands-on review. The production release gate remains open. The [demo](../README.md#try-the-packaged-app) runs entirely on loopback with simulated orders, test Auth, persistent PostgreSQL and local search. See [operations and recovery](RELEASE.md), [architecture](../ARCHITECTURE.md) and the [walkthrough](WALKTHROUGH.md).

## What changed

- Packaged the Vite UI with the FastAPI service at one origin. Serve only the built entry point and its referenced, hashed assets. Cache those assets, keep API responses and HTML private, and enforce resource, frame, referrer and microphone policies. The image runs as UID 10001 with pinned Python and uv image digests. The demo drops capabilities and makes its runtime filesystem read-only.
- Added `/readyz`, a worker heartbeat, bounded readiness SQL, request IDs, retry hints and explicit proxy configuration. Browser issuance checks the Origin header. An account outage offers a visible retry and the app shows its simulation and search mode.
- Isolated the optional provider in a separate Compose overlay. No key, dataset, evaluation file, account information or maintenance variable is required in the build context. A separate setup job mounts the original catalogue read-only and verifies migration and seed state.
- Added a standalone smoke client and a rollback rehearsal. CI now builds the same container as the local release. No existing SQL migration, public tool schema, commerce threshold or evaluation input changed.

## Checks performed

Use the [tool environment](PROGRESS.md#pinned-local-windows-tools) and [verification instructions](../README.md#verify). The disposable integration project was `twiggy-phase8`. The separate single-origin rehearsal used `twiggy-phase8demo` on 127.0.0.1:3010. The latter retained its isolated named volume on shutdown.

| Command or check | Observed result |
| --- | --- |
| `pnpm check` | Frozen lock, lint, format, Python strict checks, TypeScript and builds passed. `142 passed, 140 deselected` for Python unit tests and `13 passed` for web unit tests. After adding the explicit rehearsal, `pnpm check:python` reported 79 files formatted and zero errors, warnings or notes. |
| `pnpm test:integration` | With the original catalogue, MCP kit and `TWIGGY_MCP_HTTPS=1`, `140 passed, 142 deselected in 174.63s`. Includes the independent SDK, Inspector, cross-process checkout, 15 direct rehearsals and the coverage controls. |
| `docker compose -p twiggy-phase8demo -f deploy/demo.yml up --build -d --wait` | Setup exited successfully. Auth health returned 200. API readiness passed. No catalogue, migration or Google key variables were present in the API container. |
| `pnpm test:e2e` | Private catalogue, `TWIGGY_ACCOUNT_E2E=1` and packaged switch on, `9 passed (18.8s)`. With Vite, `9 passed (20.6s)`. Includes 360 px checks and simulated speech. |
| Stop only the rehearsal database, request liveness, readiness and token issuance, then start it again | Observed 200, 503, 503. The unavailable responses were generic. Readiness recovered without restarting the API. |
| `uv run --frozen python -m scripts.release_smoke --exercise-orders --wait-delivery` | The packaged API denied anonymous access. The client discovered eight tools, recovered a placed order and confirmed cancellation. A separate order placed at 12:01:33 UTC reached DELIVERED with all five ordered events at 12:04:04 UTC. |
| `uv run --frozen python -m pytest --integration -q -s -W error tests/python/phase8_rehearsal.py` | `2 passed in 15.92s`. The previous API read the candidate's ₹343 basket, placed and cancelled it. The restored candidate recovered the same receipt and empty basket. No schema downgrade occurred. |
| `uv run --frozen python -m pytest --integration -W error -q -s tests/python/test_inspector.py` | With `TWIGGY_REALTIME_ORDERS=1` and loopback TLS, `1 passed in 173.14s`. Inspector verified both cancellation and all five delivery events. The independent Python client also checked the certificate and cancellation. |
| `pnpm run eval --target local --suite all --repeats 1` | `supplied 40 / 40`, `supplemental 4 / 4`, 33.68 seconds. See the coverage limits below. |

### Walkthrough trace

The local script recorded these tool sequences from authenticated chat responses. A displayed test dish priced at ₹130.25 was selected before the second row. No approval handle or raw message log is included.

| Turn | Calls in order | Basket | Active review |
| --- | --- | ---: | --- |
| “make it two” on an empty basket | view_cart | ₹0 | No |
| “make it two” with a selected dish | view_cart, add_to_cart, preview_order | ₹260.50 | Yes |
| “yes, but add a drink” | view_cart | ₹260.50 | No |

### Measurement scope

Private pre-freeze run `local-9523d00fca` used the disposable service at 19:00 IST with no retries or model calls. It covered 40 known IDs in 13 families. The original payloads lacked budgets on 39 IDs, for which the adapter applies ₹500. One explicit ₹400 budget remained intact. The run recorded 103 business calls, mean 542.42 ms, p50 449.20 ms, p95 1,359.37 ms, zero reported violations, timeouts or infrastructure errors and no model charges. This is a regression on known inputs, with earlier development failures documented in [Phase 6](PHASE_6_REPORT.md#development-failures-and-verification).

Strict coverage was **23 of 40 supplied IDs** and **four of four supplemental cases**. Seventeen supplied cases left 20 expectations unobserved. Their mapping agreed with the [separate controls](PHASE_7_5_ABC_REPORT.md). All 44 records reconciled with the scorer, input assumptions and source fingerprints. The pre-freeze manifest has no commit field value. A run after the baseline commit records the revision automatically.

| Verified content | SHA-256 |
| --- | --- |
| Combined ZIP, 55 entries | `1a5e74b27184cde9359811165f677037601afb3e8066d56073fdc8249060942a` |
| Standalone API, 52 entries | `d51e442883490a561f678a55311f69f7b2ca771e4df6ef9160b37b0e4ebf3bfc` |
| Service | `2e63be17535b3e0440cc5136a3bf62a33c587f3ec2062542ccf4c3620fe3dff8` |
| Evaluator | `15b104f0efb5359d30687f929b2bbac59f9adee89d518084faaaeaee3b8cd281` |

## Development failures and limits

The first ten release checks failed on missing readiness, correlation, validation, cross-origin rejection and the absent combined bundle. The browser also silently omitted the account panel during session failure. Both paths have regression coverage. A later run exposed the missing search mode and missing independent client. All 13 focused release checks then passed. The first walkthrough asked to add an undisplayed ID. The controller correctly kept the basket empty. The revised rehearsal asserts that denial and displays the menu before selecting. A temporary automatic approval review outage delayed the standard check. The subsequent authorized command passed.

**NOT EXECUTED** · External deployment, public repository publication, hosted CI, external network tests, hosted Supabase email delivery, managed backup restoration, live inference, new audio capture or device validation. Chromium doubles do not establish microphone accuracy. See [the previous device result](PHASE_7_5_DEFG_REPORT.md), [security review](../security_best_practices_report.md) and [open gates](KNOWN_ISSUES.md).
