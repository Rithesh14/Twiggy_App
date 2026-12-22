# Phase 1 completion report

21 December 2026 · Twiggy Genie

## Executive summary

Phase 1 passed local acceptance on real PostgreSQL, Supabase Auth and Chromium. The application now provides an account and delivery profile interface and an atomic evaluation token endpoint. The official MCP client authenticated with an issued bearer and called the isolated fixture over HTTP. All 120 restaurants, 3,000 dishes and original IDs were verified in the database. Source digests, private fixtures and evaluation expectations remain intact.

The existing Phase 0 baseline passed before changes. Phase 2 is ready for Rithesh Shetty’s review. Hosted CI, production Auth email delivery and externally reachable MCP remain open. No cloud setup or model inference was needed.

## Architecture and decisions

The Fastify composition layer opens a restricted database connection and injects the identity store into account routes. Supabase Auth handles credential verification. React speaks only the same-origin REST API. Database schemas, repositories, migration runner and seed code live under `packages/db`. Shared Zod contracts are browser-safe. MCP interoperability evidence stays in the test fixture. [Architecture](../ARCHITECTURE.md) · [Decisions](DECISIONS.md)

| Table | Key and relationships |
| --- | --- |
| users | UUID primary key, web or evaluation identity kind and timezone-aware creation |
| profiles | One owner UUID, verified city/diet enums and canonical allergens, nonnegative integer paise, address or city-median point, update timestamp |
| credentials | Unique SHA-256 digest, owner FK and index, session or MCP scope, issued/expiry/revocation times |
| carts | One personal row per user, revision 0 on creation, owner FK. The cart starts without items |
| restaurants | Exact source text ID, city index, independent vendor rating, validated coordinates, hours, flag and price band |
| dishes | Exact source text ID, indexed restaurant FK, independent dish rating, diet flags, bounded spice, allergen enum array, positive paise and prep duration |
| restaurant_descriptions | One source vendor FK per raw description. The runtime role has no table grant |

Drizzle snapshots and migrations are versioned. The runtime role is separate from the privileged migration login. Transactions set local actor or credential-digest context. RLS and explicit grants constrain reads and writes. Seed work validates all four catalogue files before opening the write transaction and serializes imports with a transaction-scoped lock. No user rows are part of the seed transaction.

## Catalogue ingestion

Two manual CLI seed executions each reported 120 restaurants and 3,000 dishes. The private integration test then repeated the import and compared complete snapshots, including existing identity rows. All imported columns matched the original JSON and its normalized CSV companion. The suite verified 430 zero-spice dishes, nine disabled restaurants, duplicate labels with different prices and preserved description text in quarantine. Foreign key violations failed. A tampered file failed before writes. A forced final-dish error rolled back changes to catalogue rows written earlier in the transaction. All six original file SHA-256 hashes and the archived master prompt were checked again. [Dataset audit](DATASET_AUDIT.md)

## Authentication and profile behavior

- Supabase Auth handles password signup and login. Verified identity comes from the provider’s `getUser` API. An email-code confirmation path is provided for deployments with the corresponding email template.
- Twiggy uses separate random browser sessions with server-side digests, short expiry and atomic rotation. HTTPS cookies are Secure, HttpOnly, SameSite Strict and host-only. Mutating browser routes require the configured Origin. Logout revokes the local credential. Web account profiles are private and accept an address and bounded user-provided coordinates.
- Actual local Auth tests used autoconfirmation. The HTTPS cookie attributes were verified by Fastify injection. The Chromium suite used ordinary HTTP loopback. Hosted confirmation email delivery and upstream-to-app revocation propagation remain open.

## Evaluation token verification

The endpoint accepts only diet, allergens, city and explicit numeric budget. It validates raw JSON monetary precision before conversion, normalizes known aliases and rejects unknown or ambiguous labels. Every success creates a fresh UUID, city-median profile, empty personal cart and digest credential in one transaction. The response is HTTP 200 with one `token` field and a no-store header. The 24-hour bearer authenticates only MCP scope. The per-peer limiter admits 60 requests per minute. An injected database failure proved complete rollback, with a successful request after the fault was removed.

Integration tested all 24 diet and city combinations, concurrent identical requests, malformed payloads, missing and foreign access, duplicate user isolation, expiration and revocation. The official MCP SDK discovered and called the probe using a token issued by the API. Browser session tokens and MCP tokens were rejected across scopes. Production MCP tool registration is Phase 3 work.

## Commands and actual outcomes

Commands ran from the workspace root using Node 24.24.0, pnpm 12.30.1 and the ignored local Chromium installation. The disposable Compose project used PostgreSQL 17 Alpine and GoTrue v2.183.0 on loopback.

| Command | Actual outcome |
| --- | --- |
| `pnpm install --offline --frozen-lockfile`, `pnpm check`, `pnpm test:e2e` before edits | Baseline passed. 17 Vitest and two browser tests |
| `docker desktop start --timeout 30` | Established local Docker engine access. Podman had no configured machine |
| `docker pull postgres:17-alpine` and `docker pull supabase/gotrue:v2.183.0` | Both images pulled. Compose pins their observed digests |
| `pnpm install --no-frozen-lockfile` followed by offline lock updates | Installed DB, Auth, Fastify and loader dependencies. Explicitly disabled esbuild install scripts and pinned the patched transitive loader dependency |
| `pnpm --filter @twiggy/db generate` and `pnpm --filter @twiggy/db exec drizzle-kit generate --custom --name runtime_security` | Generated schema and custom security migration. Final generation found no schema changes |
| `docker compose -p twiggy-phase1 -f tests/integration/compose.yml up -d --force-recreate` | Cold DB and Auth started. GoTrue health returned 200 |
| `pnpm build:infra`, `pnpm --filter @twiggy/db migrate`, `pnpm --filter @twiggy/db seed` twice | Migration applied and each import reported 120 restaurants and 3,000 dishes |
| Final `pnpm install --frozen-lockfile --offline` and `pnpm check` | Supply-chain lock checks, lint, format, strict types and production builds passed. 39 Vitest tests passed |
| `pnpm test:integration` with no private input on a fresh DB | 44 passed. One private-data test skipped intentionally |
| `pnpm test:integration` with `CATALOGUE_DIR` | 45 passed. Includes original-data parity, RLS, seed rollback, Supabase Auth, all token variants and SDK calls |
| `TWIGGY_ACCOUNT_E2E=1` with `pnpm test:e2e` | Three passed, including account/signup/login/logout/profile isolation and the Phase 0 liveness regression suite |
| `pnpm audit --audit-level low` | No known vulnerabilities after the esbuild override. Drizzle Kit still reports deprecated transitive loader packages |
| GitHub-hosted CI and hosted Auth/email | Unexecuted. The CI-style sequence ran locally |

Initial failures identified missing schema creation in the Drizzle migration, a standalone GoTrue search-path prerequisite and a server config type error. Each was corrected and rerun. The account code was reviewed for direct DB imports in the web app, token exposure, private source access and route scope. The Vite file allowlist regression remains in the regular suite.

## Files and repository structure

```text
apps/
  server/src/
    auth/{credentials,supabase}.ts
    rest/accounts.ts
    config.ts, main.ts, server.ts
  web/src/
    account/{AccountPanel,ProfileForm}.tsx
    account/api.ts
    App.tsx, styles.css
packages/
  contracts/src/{index,profile}.ts
  contracts/test/profile.test.ts
  db/
    drizzle/  initial schema, runtime security and snapshots
    src/      connection, schema, repositories, migration and seed
tests/
  e2e/        health and account flows
  integration/  Compose, SQL bootstrap, setup and real data/auth suites
  mcp/        existing transport tests and reusable test-only bearer fixture
docs/        architecture, evidence, known issues and handoff
```

Added the DB package, shared profile contracts, Auth and account routes, React account forms, integration fixture stack, integration tests, browser account test and this report. Updated the Fastify composition and config test, Vite proxy and styling, SDK fixture, workspace dependency manifests and lock, TypeScript and Playwright configs, GitHub Actions, environment template and the related documentation. Original dataset, kit, master prompt and Phase 0 report were preserved.

## Security review and open verification

| Finding | Disposition |
| --- | --- |
| Raw descriptions and private profile data cross different trust boundaries | Separate table without a runtime grant. Account responses are owner scoped. Public frontend build contains no DB credentials, Supabase credential store or private data |
| Caller-controlled identity and token reuse | Derive user ID from verified scope, hash tokens, enforce RLS and check expiry and revocation. Tested unauthorized profile reads and writes, same-pool context reset and scope separation |
| CSRF, password and cookie exposure | Exact Origin, host-only cookie, no-store responses and bounded inputs. Logs omit credential/profile payloads. Production proxy trust and multi-instance rate limiting remain release work |
| SQL and migration privileges | Parameterized queries, runtime identity validation and version-controlled migration grants. The deployment operator still needs to configure TLS and separate login credentials |
| Dependency advisory | Scoped development esbuild advisory cleared. Production audit reported no known vulnerabilities |
| Hosted behavior | Confirm email template, provider delivery and proxy behavior on authorized staging. Application expiry and logout are independent of out-of-band provider revocation |

## Acceptance and readiness

- [x] Keep Phase 0 architecture and rerun its regression suite.
- [x] Migrate and seed real PostgreSQL, reimport identically and verify rollback and isolation.
- [x] Verify Supabase signup, login, invalid credentials, session restoration, logout, expiry, revocation and private profile updates.
- [x] Verify all diet and city combinations, exact token response, fresh users, empty carts and bearer validation with the actual MCP SDK.
- [x] Build and exercise React account flows in Chromium.
- [x] Pass frozen install, lint, format, strict TypeScript, tests, build and local security review.
- [x] Update requirements, architecture, setup and handoff documents.
- [ ] Hosted CI run and production confirmation email. Local CI-style verification passed.

**Ready for Phase 2 review.** Commerce can build on the verified catalogue, profile and cart ownership boundaries. See the [handoff](PROGRESS.md) and [open issues](KNOWN_ISSUES.md) for scope and remaining external verification.
