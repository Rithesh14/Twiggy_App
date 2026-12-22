# Phase 4 · Simulated checkout and orders

21 December 2026 · Local acceptance passed. Awaiting Rithesh Shetty’s review before Phase 5.

All eight MCP tools now run against the shared commerce service. Signed-in web clients can also use the four [order endpoints](../README.md#simulated-checkout). Orders and deliveries are simulations. A bearer establishes the caller’s authority over its cart but cannot attest to a person’s consent. The tests provide scripted approval inputs. No live assistant, payment or delivery service participated.

## Implementation

- [Shared checkout policy](../packages/commerce/src/checkout.ts) recomputes eligibility, restrictions, pricing and delivery at review and at each placement stage. The quote lasts five minutes. A replacement after the first high-value confirmation keeps the original deadline.
- [Order persistence](../packages/db/src/repositories/orders.ts) stores only digests of challenge and placement keys. After a lost response, `track_order` accepts `request:<final request_id>` to return the owner’s committed order and events. Clients must use a distinct key per stage. A spent confirmation cannot place another order.
- [Migration 0004](../packages/db/drizzle/0004_checkout.sql) adds quotes, orders, order items, events and placement attempts. [Migration 0005](../packages/db/drizzle/0005_order_access.sql) sets grants and row policies, locks selected catalogue facts, and serializes order progression and cancellation. The pending job is the next due time on the order row.
- The [worker](../apps/server/src/order-worker.ts) starts with the configured API. It processes overdue jobs immediately and polls again after each batch. The [architecture](../ARCHITECTURE.md#current-checkout-and-order-lifecycle) describes the transaction boundaries. The [decision record](DECISIONS.md#adopted-in-phase-4) explains the consent and recovery choices.
- [REST](../apps/server/src/rest/commerce.ts) and [MCP](../apps/server/src/mcp/tools.ts) use the same order service. The [published schemas](mcp-tools.json) retain the eight names. The only new selector is the recovery form of `track_order.order_id`. The browser checkout test uses authenticated HTTP calls from a signed-in page. The shopping UI remains scheduled for Phase 5.

## Acceptance evidence

| Check | Observed result |
| --- | --- |
| Approval boundary | At 200,000 paise two competing placement calls produced one success, one denial, one order, one line and one initial event. At 200,001 paise competing first confirmations produced one rotation, one denial and zero orders. The renewed deadline matched exactly and the original request key could not serve as the second key |
| Original catalogue | The Pune R041 baskets at ₹2,000 and ₹2,001 required one and two confirmations respectively. A ₹400 profile blocked five D1004 portions before preview. Database counts verified the outcomes |
| Staleness | Changing quantity, profile address, price, food labels, spice, preparation time or open status blocked placement. A new preview superseded the old one. Reverting a price after denial did not revive the rejected challenge. A real lock wait crossed the expiry deadline |
| Atomicity | A trigger rejected the final placement-attempt write. The order, items and events rolled back. The previous cart revision and unused challenge remained available. A subsequent successful placement cleared the cart and advanced its version |
| Ownership | Foreign cart, challenge, receipt, tracking and cancellation calls failed. Row-level security hid another actor’s records. The restricted role lacked direct update and delete privileges on order history. Changing catalogue names and prices preserved the order line copy |
| Recovery | The SDK test injected a failure after committing a ₹2,084 order. It recovered the original through `track_order`. Both protocol paths agreed and replaying the spent challenge failed |
| Lifecycle | Concurrent workers produced one event per stage. Repeated cancellation stayed terminal. Cancellation waiting for a locked overdue order lost to preparation. A new compiled API process advanced an overdue PLACED order to ACCEPTED without a tracking request |
| Browser | A signed-in Chromium page verified the ₹272 cart after a denied increase, placed from its reviewed version, recovered the same order, cancelled it and reloaded the empty cart at revision 2 |

### Inspector evidence

Inspector CLI 2.20.0 exercised all eight tools over a **loopback HTTPS proxy**. Two separate D0001 orders at ₹343 used the original catalogue. The first was cancelled at 12:07:33.982 UTC. The second used the real database clock and the running worker. These timestamps are the scheduled events returned by tracking on 21 December 2026. No identifiers or credentials are included.

| Status | UTC | Elapsed |
| --- | --- | --- |
| PLACED | 12:07:37.990 | 0 s |
| ACCEPTED | 12:07:52.990 | 15 s |
| PREPARING | 12:08:22.990 | 45 s |
| OUT_FOR_DELIVERY | 12:09:07.990 | 90 s |
| DELIVERED | 12:10:07.990 | 150 s |

Public ingress and external Inspector proof for T11 remain open.

## Commands and results

The environment used the pinned Node and pnpm tools with PostgreSQL 17 and Supabase Auth on loopback. The synthetic and private test counts overlap.

| Command | Actual result |
| --- | --- |
| `pnpm --filter @twiggy/db exec drizzle-kit generate --name checkout` and `pnpm --filter @twiggy/db exec drizzle-kit generate --custom --name order_access` | Created migrations 0004 and 0005. The later `pnpm --filter @twiggy/db generate` reported 14 tables and no schema changes |
| `pnpm install --offline --frozen-lockfile` | Passed with the existing optional Inspector skills notice |
| `pnpm mcp:schemas`, `pnpm format`, `pnpm check` | Schema regeneration, lint, formatting, strict types, Vitest and production builds passed. Regular suite reported `49 passed (49)` |
| `docker compose -p twiggy-phase4 -f tests/integration/compose.yml up -d` | Disposable stack started. Tested the upgrade from the previous local schema, then recreated the stack and applied all migrations from empty |
| `pnpm test:integration` with `TWIGGY_MCP_HTTPS=1` | Fresh synthetic suite reported `74 passed \| 8 skipped (82)`. Only the private checks were skipped |
| Same integration command with `CATALOGUE_DIR` and `MCP_KIT_DIR` added | `82 passed (82)` across eight files. Includes private catalogue, kit and Inspector checks |
| `pnpm exec vitest run --config vitest.integration.config.ts tests/integration/mcp-https.test.ts` with HTTPS, original catalogue and `TWIGGY_REALTIME_ORDERS=1` | One passed in 171.02 seconds. Separate cancellation and full delivery recorded above |
| `pnpm test:e2e` with `TWIGGY_ACCOUNT_E2E=1` and `CATALOGUE_DIR` | Chromium reported `4 passed (7.9s)`. Node emitted the existing color environment warning |
| `node --input-type=module` with a local process restart check | Started the compiled application on loopback, placed via SDK, stopped through the 15-second deadline and started a new process. Owner queries returned PLACED while stopped and ACCEPTED on restart |
| `Get-FileHash` and `git check-ignore` | Six source files and both master copies matched prior digests. Private inputs and local tooling remained ignored |
| `docker compose -p twiggy-phase4 -f tests/integration/compose.yml down` then `docker compose -p twiggy-phase4 -f tests/integration/compose.yml ps` | Removed both containers and network. No test services remained |

## Development failures and fixes

The first discovery check caught the unavailable descriptions. The checkout tests initially returned missing REST routes and MCP returned `CHECKOUT_UNAVAILABLE`. The background test initially lacked its worker module. Implementing the shared service and worker resolved these failures.

A test patch introduced a stray character. A private assertion also needed the SQL helper import. The SDK tests now parse structured results before reading their fields, which resolved strict typing errors. Drizzle generation initially failed on the sandbox’s Windows account lookup. Running the same CLI with authorized access generated the migrations. All final checks above ran after the relevant fixes.

## Review gate

The Phase 5 Genie controller, protected delegated credentials, verified human-turn handling, shopping UI and event streaming have not started. Hosted CI, hosted Supabase, public deployment, public client verification, live model inference and evaluation trajectories were **NOT EXECUTED**. See [open issues](KNOWN_ISSUES.md) for recovery limits, retention and hosting checks. No commit, push or publication was made.
