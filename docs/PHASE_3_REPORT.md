# Phase 3 · Authenticated MCP

21 December 2026 · Local acceptance passed. Awaiting Rithesh Shetty’s review.

The configured Fastify application now serves Streamable HTTP at `/mcp`. A client can obtain a bearer, discover eight tools, find eligible dishes, edit its own cart and read the result from a second client. **Checkout remains disabled.** [Local setup and SDK example](../README.md#mcp-access) · [Discovery snapshot](mcp-tools.json)

## Implementation and boundaries

- [Contracts](../packages/contracts/src/mcp.ts) build on the REST commerce schemas. The snapshot contains eight names and sixteen schemas. The private compatibility test compared each name, top-level input field set and required input list with the v2 draft. All eight illustrative input and result pairs passed runtime and generated-schema validation. The draft examples are fixtures, including its order examples.
- [Transport](../apps/server/src/mcp/http.ts) uses the official Fastify, Node and server packages. It checks Host, a present Origin, one current bearer and the exact route. [API composition](../apps/server/src/server.ts) applies shared parsing, precision guards and body limits. Neither a cookie nor an MCP session ID grants access.
- [Handlers](../apps/server/src/mcp/tools.ts) map search, menu, edit and view to the existing injected commerce service. Clients receive structured results plus equivalent JSON text. Known errors use fixed messages. The isolated transport probe is absent from discovery and calling it produced protocol error `-32602`.
- No new tables, migrations or alternative commerce logic were needed. The [decision record](DECISIONS.md#adopted-in-phase-3) explains differences from the draft, including cart selectors, paging, history and the stricter challenge response. See [architecture](../ARCHITECTURE.md#current-mcp-boundary) for the trust boundary.

## Observed behavior

| Area | Local evidence |
| --- | --- |
| Discovery and HTTPS | Inspector CLI 2.20.0 and SDK client 2.6.0 saw the same schemas through a loopback TLS proxy. Negotiation covered `2026-07-28` and `2025-11-25`. The proxy observed version headers and the newer method and name headers |
| Cart readback | Inspector read R001, added D0001 by ID and read one portion at ₹343, version 1. Both SDK modes returned the identical cart. Another actor could neither read nor edit a foreign cart |
| Catalogue | At 19:00 IST six city searches matched all 2,775 eligible dish IDs and spice values. Levels 0–5 had counts 401, 498, 606, 633, 468 and 169. The database retains 430 level-zero dishes including closed vendors. R013 had an empty closed menu. R085 returned D2111 at ₹409, D2114 at ₹272 and D2120 at ₹341 |
| Authentication and transport | Missing, wrong-scope, expired and revoked credentials were rejected. Hostile host and origin returned 403. Query parameters, batches, malformed JSON, hostile keys, unsupported protocol versions, excessive precision and oversized bodies were rejected |
| Mutations | Add, set, swap and removal passed. Denied changes included stale versions, a reused key with changed arguments, diet, allergen and strict-cap violations. The denied edits preserved state |
| Uncertain results | A test injected a failure after an actual PostgreSQL commit. The edit returned a redacted non-retryable error. A subsequent injected read failure was retryable. Readback and replay with the same key confirmed one portion at version 1 |
| Reserved operations | Valid calls to preview, place, track and cancel returned `CHECKOUT_UNAVAILABLE` and no mutation. Forged arguments returned `INVALID_ARGUMENTS`. Incomplete or retryable reconfirmations failed contract checks |

## Commands and results

Windows, Node 24.24.0 and pnpm 12.30.1. Tests used loopback only with disposable PostgreSQL 17 and Supabase Auth. Each integration count includes the shared tests. The private and synthetic totals overlap.

| Command | Actual result |
| --- | --- |
| `pnpm install --offline --frozen-lockfile` | Lockfile and supply-chain policy checks passed. pnpm recorded a pending optional Inspector skills notice. The packaged CLI ran with its install hook disabled |
| `pnpm mcp:schemas` | Rebuilt the contracts and generated [mcp-tools.json](mcp-tools.json). The snapshot assertion passed |
| `pnpm format` and `pnpm check` | Lint, formatting, strict type checks and all production builds passed. Vitest reported `49 passed (49)` across seven files |
| `docker compose -p twiggy-phase3 -f tests/integration/compose.yml up -d` | Fresh database healthy, Auth started. The integration setup applied the migrations |
| `pnpm test:integration` with `TWIGGY_MCP_HTTPS=1` | Clean synthetic run reported `62 passed \| 7 skipped (69)`. Only private checks skipped |
| `pnpm test:integration` with HTTPS enabled plus `CATALOGUE_DIR` and `MCP_KIT_DIR` | `69 passed (69)` across seven files. Includes the real catalogue and v2 examples |
| `pnpm test:e2e` with `TWIGGY_ACCOUNT_E2E=1` and `CATALOGUE_DIR` | Final run reported `4 passed (5.7s)` in Chromium. Node warned about conflicting color flags |
| `node --input-type=module` with the compiled API and README example | Printed the eight tool names and an empty cart total of 0 |
| `pnpm audit --audit-level low` | No known vulnerabilities reported. The existing Drizzle loader deprecations remain |
| `Get-FileHash` on the six original files and two master copies | All source digests matched [the audit](DATASET_AUDIT.md). Both master copies matched the [Phase 0 record](PHASE_0_REPORT.md) |
| `docker compose -p twiggy-phase3 -f tests/integration/compose.yml down` followed by `docker compose -p twiggy-phase3 -f tests/integration/compose.yml ps` | Removed the two disposable containers and network. No test services remained |

## Failures and fixes

- The initial contract checks lacked the new export and snapshot. The first six application MCP tests returned 404 before route registration. Type checking caught incompatible JSON Schema type declarations. The generator now checks the root object and exposes the object shape the SDK requires.
- The parser returned HTTP 400 for a representable sub-paise amount. Ordinary invalid arguments now reach tool validation. A number that would round into an allowed amount or quantity is rejected before dispatch.
- A regression test showed the legacy transport accepted a batch with HTTP 200. The route now rejects the array before invoking a handler. The test confirms the cart is still empty. The generated schema also accepted inverted spice ranges. Conditional rules for levels 1–5 brought those checks into agreement with Zod.
- pnpm flagged the Inspector install hook. It remains disabled. OpenSSL initially lacked a usable default configuration, so the HTTPS test creates a minimal temporary one. The client configuration and keys are deleted at teardown.
- The first Chromium run left its two servers running during sandbox cleanup. Stopping only those verified processes allowed Playwright to finish. A repeat run with Windows process access passed and shut down normally.

## Review gate

Phase 4 needs a decision on recovering a committed placement when the response is lost, without reusing a spent challenge. A third-party bearer establishes identity only. Define the external consent boundary before enabling placement. [Open issues](KNOWN_ISSUES.md) also track replacement discovery when a cart is already near its budget.

Public ingress, hosted CI, hosted Supabase and email delivery, OAuth-only client interoperability, order execution, live inference, evaluation trajectories and deployment were **NOT EXECUTED**. No commit, push or publication was made. Phase 4 has not started.
