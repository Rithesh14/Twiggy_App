# Phase 9 · Batch 2 · local verification

27 December 2026. Batch 2 builds on the uncommitted [Batch 1 changes](PHASE_9_BATCH_1.md). The scope is checkout and the order simulator, especially C05–C07 and T07–T10.

## 9D · Closing time and concurrent changes

Personal edits and group operations now hold shared locks on the relevant kitchen and menu while checking eligibility. The API supplies a clock function so code that waited for a database lock can read the current server time. The preview checks the schedule again after writing the quote. Approval reads the clock after locking the quote and rechecks the database deadline and opening hours after the writes. The same checks apply to the second approval above ₹2,000. A failed final check rolls back the provisional changes, including the receipt and event, and discards the stale challenge. Removal remains possible while closed.

The new Alembic head is `checkout_locks`. It grants the runtime execution of a function with a fixed search path, without granting catalogue updates. The original six SQL files and the MCP contract are unchanged. For an existing standalone installation run `pnpm db:migrate` against the intended database before starting this build. The demo Compose setup service runs the migration automatically. Verification used disposable local databases only.

## 9E · Order timing and recovery

- Placement reserves the account's change-event lock before recording the start of the simulator. Committed orders continue after kitchen closure. The existing PostgreSQL worker and transition function remain authoritative. Cancellation still stops at PREPARING.
- New receipts store the original estimate based on the longest preparation time plus rounded-up travel at 18 km/h. The owner-only estimate endpoint returns only minutes. It preserves the original values after cancellation, delivery or menu changes. Existing orders with no breakdown show only the original total.
- Chat reconciles displayed order statuses with committed owner events on the next turn. Explicit tracking still uses authenticated HTTP MCP. A denied late cancellation refreshes the receipt. The browser refreshes after stream reconnection, and active group receipts follow order events with a focus refresh and a 12-second polling fallback.

## Verification

All checks used local tools and synthetic accounts. Live inference was disabled. The disposable stack was started with `docker compose -p twiggy-batch2-test -f tests/integration/compose.yml up -d --wait --pull never`. The frozen environment used the installed catalogue and reviewed kit, loopback PostgreSQL and Auth, and the existing local browser installation.

| Command | Result |
| --- | --- |
| `pnpm.cmd check` | Passed Ruff, strict Python and TypeScript checks, lint and formatting. 381 Python unit tests and 37 web tests passed. Both archives built. |
| `pnpm.cmd test:e2e --workers=2` | 12 passed in 38.1 seconds with `TWIGGY_ACCOUNT_E2E=1`. Includes both receipt types, host cancellation from a separate request, and personal changes across tabs. |
| `pnpm.cmd test:integration` | Initial run passed 197 tests in 329.01 seconds. Two further regression tests and the cross-process approval assertion were added after collection. |
| `$env:TWIGGY_REALTIME_ORDERS="1"; pnpm.cmd test:integration` | Final run passed 199 tests in 428.46 seconds with `TWIGGY_MCP_HTTPS=1` and the original catalogue. Includes a full 150-second order through MCP Inspector over loopback HTTPS, cancellation, migrations, two worker processes, quote races and account isolation. |
| `uv run --frozen python -m pytest --integration -q -s -W error --tb=short tests/python/phase8_browser.py` | The separate browser fixture passed in 17.73 seconds. Chromium verified one approval for ₹2,000 and two for ₹2,000.01. |
| `docker compose -p twiggy-batch2-test -f tests/integration/compose.yml down` | Removed only the disposable Auth and database containers and their network. |
| `git diff --check` | No whitespace errors. |

The release ZIP SHA-256 is `b4e72efdb77d5904fdc207917722c01d66de7bfd31e2c3c0916e0662bd16f7d2`. A separate Python `zipfile` check verified CRCs, compared 16 archived paths to the working tree, checked that the new timing component was built and confirmed the MCP schema digest `2c93d8cb6583349ba1e66e1d43ce804efae3a8b914a24d4f59a9fc5e189a2130`.

## Worker-only check

An additional local `uv run --frozen python -u -` probe created an independent temporary database in the disposable stack. It applied the migrations, seeded the catalogue, placed one order at 19:00 through the commerce service, closed its kitchen, inserted 205 synthetic overdue jobs and ran the API worker at 02:00. The probe read status directly from PostgreSQL. No tracking or cancellation call could advance this order.

| Observation | Elapsed from the placement response |
| --- | --- |
| PLACED, first 100 overdue orders delivered | 2.35 s |
| ACCEPTED, all 205 overdue orders delivered | 15.37 s |
| Worker stopped through the 45-second cutoff | Still ACCEPTED immediately before restart |
| PREPARING after restart | 53.26 s |
| OUT_FOR_DELIVERY | 90.65 s |
| DELIVERED | 150.25 s |

The final query grouped events by order and required one full ordered sequence, exact offsets from the stored placement time of 0, 15, 45, 90 and 150 seconds, and no next deadline. The probe printed `Verified 206 complete ordered timelines and exact event offsets with no track calls.` This was a one-off local exercise. The permanent `tests/python/test_worker.py` regression additionally uses two competing API processes.

## Failures found and corrected

- The initial contention fixture reused a PostgreSQL statistics snapshot and exceeded the signup limit in one server process. The fixture now refreshes the statistics snapshot and uses separate test modules. Application rate limits are unchanged.
- `uv run --frozen python -m pytest --integration -q -W error --tb=short tests/python/test_checkout_races.py tests/python/test_kitchen_locks.py` initially exposed 12 failures after the fixture correction. Approvals could survive a wait past closing, catalogue changes could be missed, and a greeting could revert a delivered receipt to PLACED.
- An intermediate chat fix attempted duplicate tracking during explicit tracking. The bounded MCP client rejected the duplicate. Reusing the committed status feed removed the extra tool call.
- The new receipt endpoint initially returned 404 and both new browser assertions failed on the missing estimate. The endpoint and browser component now separate the original ETA from simulator timing.
- A blocked event publisher started the order clock before the wait ended. A second API process at 02:00 IST also produced a generic prompt when approving a 19:00 review. The new checks exercise both paths.
- The sandbox denied the initial direct archive read. The read-only check succeeded with approved access. Playwright emitted Node colour-setting warnings.

## Scope limits

No hosted database, deployment, live AI request, device location or physical audio was used. No map service or paid dependency was added. The availability decision uses the last server check in the transaction. PostgreSQL commit latency and browser delivery can extend beyond that instant. Simulator event times and the times when a user sees them can differ during an outage. See [known issues](KNOWN_ISSUES.md).
