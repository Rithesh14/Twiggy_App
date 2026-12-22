# Implementation plan

Complete one approved phase at a time. Review the relevant [matrix](REQUIREMENTS.md) rows, update [progress](PROGRESS.md), record failures and stop for review at each exit. Use the [architecture](../ARCHITECTURE.md) for package placement. The table defines future gates, not an execution grant.

| Phase | Deliverable | Evidence required to exit |
| --- | --- | --- |
| 0 · Foundation | Inspect originals, reproduce offline checks, validate stack, outline modules, configure CI, build local status slice and separate transport fixture | Frozen clean install, lint, format, strict checks, tests, build, startup, private file checks and phase report |
| 1 · Identity and data | Versioned Drizzle migrations, verified private catalogue import, Supabase Auth, profiles, session and bearer boundaries, isolated evaluation issuance | Local real PostgreSQL and Auth checks passed. Two seeds matched, pooled actor denial and signup/logout passed, and all city and diet payloads and concurrent issuance passed. CI workflow is configured. Hosted run is pending |
| 2 · Commerce | One policy implementation for search, menu, ETA, costs, revisions, edits and constraints behind REST | [Local checks passed](PHASE_2_REPORT.md) for generated properties, direct REST denials, near misses, exact IDs, rollback, edit races, lock timing and browser readback |
| 3 · MCP | Authenticated Streamable HTTP adapter, eight reviewed contracts, catalogue and cart integrations | [Local checks passed](PHASE_3_REPORT.md) for Inspector and SDK discovery, schemas, bad inputs, per-request authentication, origin and cart readback |
| 4 · Checkout | Previews, challenge rotation, transactional placement and recovery, ordered jobs, tracking and cancellation | [Local checks passed](PHASE_4_REPORT.md) for PostgreSQL races, stale and high-value denials, terminal cancellation, restart recovery and all eight tools in Inspector |
| 4.5A · Baseline | Preserve Phase 4 source, SQL, dependency locks and public contracts | Restore the local archive in isolation, verify hashes and replay HTTP samples |
| 4.5B · Python foundation | Separate FastAPI entry point, health, settings, structured logs and frozen tooling | Ruff, strict Pyright checks, pytest and a CI workflow |
| 4.5C · Database and identity | Map the schema, adopt or initialize it safely, port browser and evaluation identity and profiles | [Migration and interoperability evidence](PHASE_4_5_ABC_REPORT.md) including Auth, RLS, session rotation, MCP scope and stale previews |
| 4.5D · Commerce | Python import, restaurant and menu search, pricing, policy and persistent carts | Verify source integrity, all six cities, atomic edits, version races and receipts across both APIs |
| 4.5E · MCP | Official Python SDK, same eight tools, request-scoped bearer access | Check the full discovery snapshot, both negotiated protocols, Inspector, invalid inputs and actor isolation |
| 4.5F · Checkout | Approval rotation, atomic order placement, recovery, lifecycle and cancellation | [Local evidence](PHASE_4_5_DEF_REPORT.md) for cross-server approvals, races, late failures, restart and browser scenarios |
| 4.5G · Python backend | FastAPI, Alembic maintenance, standalone source bundle and CI. Retire the TypeScript backend after verification | [Cutover](PHASE_4_5_G_REPORT.md) and [cleanup](PHASE_4_5_CLEANUP.md) cover the extracted runtime, database, cross-process behavior and Chromium. Stop before Phase 5 |
| 5 · Genie | Persisted controller, Google provider, actual delegated MCP client, accessible chat, streaming, trace, cart and SSE | [Local Genie evidence](PHASE_5_REPORT.md) covers edits, clarification, timeout recovery, hostile input, consent, outage and two-tab behavior. Live inference remains separately gated |
| 6 · Evals | Independent harness and measured results on authorized staging, supplemental and adversarial suites | [Local results](PHASE_6_REPORT.md) cover 40 IDs, four separate supplements, 15 MCP rehearsals, unobserved expectations, safety, calls, latency and model-disabled costs. Hosted staging and model comparisons remain subject to separate authorization |
| 7 · Extras | Delivered history, voice, Hinglish, shared carts and daypart ranking | [Phase 7 evidence](PHASE_7_REPORT.md) covers opt-out, fallback and permissions, group concurrency, language parity and time-sensitive eligibility. Real-device speech remains pending |
| 7.5A–C · Coverage, conversation and voice | Separate coverage controls, contextual search, Hinglish and voice fallback | [Local evidence](PHASE_7_5_ABC_REPORT.md) |
| 7.5D–G · Synchronization and verification | Group updates, retry and consent safeguards, device checks and regression | [Local evidence](PHASE_7_5_DEFG_REPORT.md). Audio recognition and live Google remain unverified |
| 8 · Release | Harden, package, verify and rehearse the single-origin service | [Local candidate](PHASE_8_REPORT.md), [operations](RELEASE.md) and [five-minute rehearsal](WALKTHROUGH.md). External token-to-order and cancellation, live extras and authorized public release remain open |

## Cross-phase gates

- Resolve the organizer unlock, visibility terms and redistribution rights before creating a public repository. Keep local code and privately supplied material separate. No GitHub service, cloud resource or deployment was requested in Phase 0.
- Confirm hosting permissions before any external proof. Track public Inspector and second-client checks separately when only loopback is available. A local pass cannot close a public gate.
- Do not ship a partially implemented registry. During Phase 3 test the exact eight names and schemas in isolation, wire usable calls and fail closed on withheld operations. Phase 4 must demonstrate the entire ordering path before publication.
- Hold participant profiles, credentials, eval artifacts and raw audio outside the repository. Require zero actual safety or ownership breaches before release. Re-run on the frozen commit after changes.
- No verified deadline, model allocation or hosting budget is available. Avoid treating planning estimates as commitments.
