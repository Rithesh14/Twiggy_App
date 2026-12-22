# Phase 2 · Commerce

21 December 2026 · Local acceptance passed. Awaiting Rithesh Shetty’s review.

## Delivered

The signed-in REST API now serves restaurant search, menus, personal cart reads and atomic add, set, remove and swap operations. [README examples](../README.md#commerce-api) cover filters, edits, retry keys and HTTP responses. The account UI remains available. The cart flow currently runs through the API.

- [Shared contracts](../packages/contracts/src/commerce.ts) validate IDs, restrictions, quantities, paging, edit combinations and returned records. The Fastify parser checks raw monetary and integer precision.
- [Commerce](../packages/commerce/src/index.ts) applies one basket check to prospective additions and accepted writes. This includes city, hours, diet intersection, union of exclusions, line spice bounds, ETA and total. Grouped search retains distinct dish IDs, both ratings and the fastest eligible ETA. No description enters the query.
- [PostgreSQL repository](../packages/db/src/repositories/commerce.ts) uses transaction-local identity, a cart lock and a shared maintenance lock. Migrations `0002_personal_cart` and `0003_cart_access` extend existing carts with a random public UUID, active restrictions, line snapshots and owner-scoped receipts. A profile change revalidates populated carts and advances their revision. Removal can resolve blocked carts.
- The application assumes a single restaurant per cart, fixed 19:00 IST, parallel preparation, 18 km/h travel and zero fees. Search and menus show additions to the current basket. Review [decisions](DECISIONS.md) and [open issues](KNOWN_ISSUES.md) for the implications.

## Observed behavior

| Check | Evidence |
| --- | --- |
| Eligibility | Generated offers and synthetic near misses exercise conjunction on a single dish. The diet matrix covers all profile and requested diet pairs. Allergen tests distinguish unknown metadata from verified empty lists and egg tags from food classification |
| Catalogue | At 19:00 the six city searches covered 111 open vendors. All nine disabled flags were checked every hour. A random replacement description left search output unchanged. R085 kept three distinct same-name dishes at ₹272, ₹341 and ₹409 |
| Guardrails | Direct D0010 failed for groundnut. D0903 failed for an eggetarian and separately for a nonveg customer excluding egg. A browser added D2114 at ₹272, received HTTP 422 when setting two under a strict ₹300 cap, and read back one at version 1 after reload |
| ETA | Both schedules were tested for every minute. Travel at 2.4 km was eight minutes and just above it was nine. The Pune replacement kept two portions, changed ₹686 to ₹456 and took 61 minutes. A 60-minute restriction denied it without altering the cart |
| Concurrency | Two edits at one expected revision returned 200 and 409. Concurrent identical keyed edits applied once. A different payload with the same key conflicted. A PostgreSQL blocking check established that a waiting writer saw closure after locking |
| Atomicity and isolation | A receipt insert trigger forced failure after line and revision changes. The prior cart survived exactly and the request key remained usable. Foreign cart IDs failed and row policies hid other actors’ lines and receipts |

## Commands and results

The workspace used Node 24.24.0 and pnpm 12.30.1. Docker Compose ran PostgreSQL 17 and Supabase Auth on loopback. The existing Phase 1 database passed 44 checks before changes, with the private case skipped. Testing covered upgrading the existing schema and applying all migrations from an empty database.

| Command | Actual result |
| --- | --- |
| `pnpm add -Dw fast-check@5.0.1` | Added the pinned development dependency |
| `pnpm --filter @twiggy/db exec drizzle-kit generate --name personal_cart` and `pnpm --filter @twiggy/db exec drizzle-kit generate --custom --name cart_access` | Two new migrations. A later `pnpm --filter @twiggy/db generate` found no schema changes |
| `pnpm install --offline --frozen-lockfile` | Lockfile and supply-chain checks passed |
| `pnpm check` | Lint, format, strict types and production builds passed. Vitest reported 46 passed across six files |
| `docker compose -p twiggy-phase2 -f tests/integration/compose.yml up -d` then `pnpm test:integration` | Fresh local stack. 54 passed, five private checks skipped |
| `pnpm test:integration` with `CATALOGUE_DIR` set to the original extracted v1 directory | 59 passed across four files, zero skipped. Includes the synthetic suite |
| `pnpm test:e2e` with `TWIGGY_ACCOUNT_E2E=1` and `CATALOGUE_DIR` | Four Chromium tests passed. Node warned about the color environment settings |
| `pnpm audit --audit-level low` | No known vulnerabilities reported. Existing Drizzle loader deprecations remain |
| `Get-FileHash` on the original dataset, master and local archive | All six data hashes match [the audit](DATASET_AUDIT.md). Both master copies match the recorded Phase 0 hash |
| `docker compose -p twiggy-phase2 -f tests/integration/compose.yml down` | Removed the disposable containers and network |

## Failures and fixes

The initial seven REST tests failed on missing routes and the first policy suite lacked its module. The initial frozen offline install rejected the changed workspace links. Regenerating with `pnpm install --offline --no-frozen-lockfile` restored a consistent lockfile. A default fast-check import yielded two failures. The namespace import fixed them. Early checks also caught an unused test variable, an assertion callback and a control character regex.

Two further regression tests reproduced a false retry conflict from reordered fields and acceptance of a fractional quantity rounded to one by JavaScript. The shared edit boundary now normalizes the payload before fingerprinting. JSON and query parsing check exact integer fields before rounding. The focused suite then passed all ten REST cases. The full clean results above include both fixes.

## Review gate

The production MCP adapter, checkout, orders and Genie remain scheduled for later phases. Hosted CI, external Supabase, live inference, evaluation trajectories and deployment were **NOT EXECUTED**. Existing SDK evidence uses the isolated fixture. The local database was disposable. No commit or push was made.
