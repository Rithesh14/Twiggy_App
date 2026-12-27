# Known issues and open decisions

## Current hosted status (25 December 2026)

Resolved since Phase 8 local baseline:
- **Hosted HTTPS, Auth, DB & SSE:** deployed on Railway EU West (Amsterdam) + Supabase (`eu-west-1`, `twiggy_app` RLS role). Passed `release_smoke.py --exercise-orders --wait-delivery`, **34/34** M1–M5 prod checks, Auth/cookie/logout/re-login, 2-account Group orders, and `150s` SSE (`5/5` events, `0` errors).
- **MCP Inspector & Claude Code interoperability:** fixed lookahead regex (`f3e3fde8…`, **11/11** live `@modelcontextprotocol/inspector` v2.20.0 checks) and flattened `inputSchema` (`allOf`/`if`/`then`/`else` moved to `_check_rules()` in `wire.py`, digest `2c93d8cb…`) so Claude Code loads all **8/8** tools instead of dropping `search_restaurants`, `get_menu`, and `add_to_cart`.
- **Cross-region latency:** moving Railway from `US East` to **EU West (Amsterdam)** reduced `view_cart` `2,937 → 648 ms`, `search_restaurants` `3,205 → 701 ms`, and `409` retries `10 → 0`.
- **Live Gemini evals:** measured on `gemini-3.5-flash-lite` free tier (`19/40 → 32/40` supplied, `3/4 → 4/4` supplemental, `0` violations).

Still open / honest limitations:
- **Email OTP on free tier:** Supabase `Confirm email` is **OFF** on the free hosted demo (custom SMTP required to edit templates for `{{ .Token }}`). OTP UI remains implemented and tested locally.
- **Physical Voice hardware:** `Voice.tsx` uses browser vendor speech (`processLocally = false`); real microphone capture and speaker playback still require manual verification on your device.
- **Free-tier operational limits:** Railway Free sleeps when idle (cold start on first request); Gemini free tier can emit `http_429` on bursts (falls back gracefully to deterministic local parsing with `0` errors).
- **Minor UI/ops polish:** `TWIGGY_TRUSTED_PROXY` is unset on Railway (per-peer limits use Railway's edge IP); weather suggestions are not implemented (brief asks for time of day *or* weather). Inline SVG favicon (`#c83e1b`), `GET`/`HEAD /favicon.ico` `204`, nav bar `Orders` modal with labeled 5-segment progress track, warm culinary UI + compositor motion polish, and direct `PATCH /api/cart` basket controls are live on Railway (`9d1171d3-5314-4a4d-ac8e-999216474906`).
- **Verification & release gates:** Public GitHub repo `https://github.com/Rithesh14/Twiggy_App` is pushed and GitHub Actions CI run `51771524990` (`8e7785c`) passed. Post-patch verification passed `369` unit, `30` web, `178/178` private-catalogue integration, `12/12` Playwright E2E, and local `40/40` + `4/4` evals (`local-739af159fb`). Live Gemini evals (`live-efc46e7d18`) were not re-run post-patch. Local `twiggy-demo-api-1` is currently stopped (next `up --build` picks up the new `8b3ea542…` release ZIP).

**Historical Phase 0–8 table below:**

No failing local foundation check remains. These items limit what can be claimed or implemented in later phases.

| ID | Priority and owner | Evidence, consequence and next action |
| --- | --- | --- |
| 01 | Release blocker · project owner | No separate organizer brief, authoritative unlock instant, timezone, deadline, distribution permission or hosting budget was supplied. The original 21-page PDF predates data inspection. The v2 Markdown plan supersedes it. Check the real terms before publication, cloud setup or claiming complete official coverage. |
| 02 | Medium · evaluation contract | The endpoint now requires a budget, six supported cities and an explicit food profile. For the 39 source cases without a budget, the evaluation adapter applies ₹500 and records its origin. Confirm official additions before release. |
| 03 | Medium · client integration | MCP checks numeric precision, personal cart UUIDs and decimal cursors. Server-side checks such as alias membership and swap identity go beyond the generated schemas. History requests using `prefer_usual: true` require explicit opt-in. |
| 04 | Resolved locally · checkout | Chromium verified two distinct approvals across a reload for a ₹2,176 basket. HTTP tests cover the ₹2,000 boundary, rotation, duplicate and stale messages. Recheck the event stream behind the intended proxy. |
| 05 | Resolved for Genie · discovery | The delegated menu call simulates replacement against the full basket. A cheaper or milder swap is rechecked under lock. Public REST and external MCP menu requests continue to simulate additions. |
| 06 | Medium · recovery | The owner can look up a committed order with `track_order` and `request:<final request_id>`. The draft left this selector open. Verify compatibility with external hosts. An omitted key cannot recover a lost receipt. A missing lookup may also mean the first request is in flight. Never blindly retry. |
| 07 | High · external consent | Genie uses session-bound approvals and distinct user turns. External bearer clients still cannot prove human consent. Public OAuth compatibility remains unverified. |
| 08 | Medium · Phase 6 evidence | [The independent audit](DATASET_AUDIT.md) found eight raw zero-match requests and six classified unavailable. Two additional refusals lack local items. The supplied set has no eggetarian examples. The [local report](PHASE_6_REPORT.md) lists all unexercised expectations and two separate eggetarian checks. |
| 09 | Medium · operations | Availability defaults to current IST and uses 19:00 in local tests, expiry uses the database clock, and delivery uses an accelerated 150-second schedule. The worker processes up to 100 due rows per batch. Benchmark backlog recovery and pool capacity on the intended host. |
| 10 | Medium · tooling | Inspector 2.20.0 and both SDK negotiation modes passed through a loopback TLS proxy on Node 24.24.0. Use the pinned Node and OpenSSL for this suite. Repeat on the actual ingress with its host and forwarding policy before external use. |
| 11 | Medium · CI and integration | Local PostgreSQL, Supabase Auth and Inspector passed. GitHub-hosted Linux CI, hosted Supabase gateway and email delivery, a public Inspector run, model access and hosted SSE remain unexecuted. |
| 12 | Low · dependency upkeep | pnpm recorded a narrow same-day release-age exception for Vite 8.4.5. Remove it when eligible and repeat a frozen install and audit. Browser runs emitted a harmless NO_COLOR/FORCE_COLOR environment warning. |
| 13 | Medium · release auth | The local Auth stack autoconfirms signups. Configure the hosted OTP email template and verify arrival and redemption before release. Short application sessions expire independently of upstream sign-out. Add provider revocation synchronization if required by release policy. |
| 14 | Medium · operations | Rate limits apply per peer IP in process memory. Chat submissions also have a per-actor limit. Before enabling a proxy, configure trusted proxy bounds and verify shared-client capacity. Decide retention for expired evaluation identities and session records. |
| 15 | Medium · delivery location | Real-user coordinates come from the user and pass numeric bounds. Later delivery features must define verification and city/address consistency rules before relying on location-sensitive promises. |
| 16 | Resolved · dependency upkeep | The TypeScript database package, Drizzle Kit and its esbuild override have been removed. Alembic owns migrations. |
| 17 | Medium · operations | Successful cart receipts persist with the actor. Decide retention and a safe retry horizon before deployment. Reads currently serialize per cart. Cursor offsets assume the same filters, profile, basket and catalogue. Restart paging after a change. |
| 18 | Medium · data retention | Active previews can remain stored after expiry until accessed or replaced. Order snapshots include private delivery details. Define retention for expired quotes, orders, events and request digests before hosting. Verify the restricted database functions under the hosted migration role. |
| 19 | Resolved locally · migration | Python is the only backend. The archived Fastify source requires separate extraction. See [cleanup evidence](PHASE_4_5_CLEANUP.md) and issue 11 for hosted verification. |
| 20 | Medium · migration | Only the disposable PostgreSQL and Auth stack has been exercised. A fresh Alembic database has no Drizzle journal. Never bootstrap the same database twice. Verify hosted role permissions, schema drift, recovery and delivery of email codes separately. |
| 21 | Medium · local topology | Delegations and rate windows live in one process. Keep one API process per loopback port. Test routing, event retention, long-lived connections and capacity before hosting. |
| 22 | Medium · language | Local parsing covers bounded English, Roman Hindi and Devanagari requests. Google phrase extraction has mock coverage only. Free-form language quality, live latency, cost and provider availability are unmeasured. |
| 23 | Medium · continuity | Chat displays the five most recently accessed orders and eight recent assistant replies. A server crash may leave the thread busy for up to 45 seconds. Reconnect and reconcile uncertain placement by request key. |
| 24 | Medium · measurement | The supplied set contains only 13 distinct request texts. General parser fixes followed a development run. The [additional controls](PHASE_7_5_ABC_REPORT.md) exercise missing branches separately. Strict coverage on the supplied data remains limited. No public score or model quality follows from these checks. |
| 25 | Medium · reproducibility | Phase 8 uses local artifact hashes and a private Git baseline. Repeat the frozen checks on the authorized target and record the release revision before publishing metrics. |
| 26 | Release gate · operations | The [local container](PHASE_8_REPORT.md) uses automatic confirmation and synthetic credentials. Never expose it publicly. Verify hosted Auth, database restore, origin and proxy settings, network capacity and durable retention policy before promotion. |
| 27 | Medium · readiness | A ready response checks the local worker, database access, schema and inventory shape. It does not certify hosted Auth, model access, sufficient quotas or ingest provenance. Verify each separately. |

## Phase 8 hands-on review

- The [third review](PHASE_8_ROUND_THREE.md) addresses specific Hinglish combinations and adds negative tests for ambiguous actions. Supported words and constructions are finite. The review does not establish complete coverage of Hindi, Hinglish or English.
- After a supplied point beyond 100 km is replaced on save, the response identifies the adjustment. Later reads can only establish that the city estimate is in use. The original remote point is not stored for that purpose.
- Refusal scoring recognizes bounded English and Hinglish forms and checks actual search evidence. Unsupported paraphrases may receive no credit. Keep this regression metric separate from live model quality.

- The [second review](PHASE_8_ROUND_TWO.md) records the revised local evidence. Four options at a time remain selectable. Searches that cannot be completed within the tool budget request a narrower search. Chat remembers declared restrictions until reset. These declarations do not edit account settings.
- The profile and checkout now share the same ETA source. Points from 40 through 100 km away retain the supplied coordinates with a warning. A city-based ETA is approximate. An explicit point exactly at the median has the same visible source as a computed estimate because the current schema cannot distinguish them.

- The [external audit review](PHASE_8_AUDIT.md) distinguishes actionable regressions, historical behavior, contract choices and unverified model claims. The revised refusal check is a post-review measurement change on known inputs. Seventeen of the 40 supplied cases still have unobserved flags. Typed word order and unsupported Hindi wording can still affect matching. Sorting uses the received eligible city results. The screen shows four choices at a time and stores at most 40.
- A transient refresh failure leaves the last visible basket on screen and blocks actions until refresh. A turn error normally releases its own lease. Process termination or a database outage can require the 45-second lease timeout. Single-process limits and delegation remain unsuitable for uncoordinated horizontal scaling.

- [Dialogue replay](PHASE_8_HANDS_ON.md#dialogue-replay) uses local, rule-based search. Greetings and common follow-ups have bounded English and Hinglish coverage. Unknown phrasing can still need clarification. “Filling” ranks meal names first. The catalogue has no nutrition or portion weight data.
- Treat independent shopping scenarios as separate baskets. An existing basket restricts the kitchen, diet, allergens, delivery time and spending. A new search resets dish preferences. Explicit food exclusions and declared diets remain in chat until “reset search”. Put persistent dietary restrictions in the profile. Keep the same basket to check refusals and quantity changes. Profile edits and a menu format change invalidate old choices. Earlier replies can still appear in history.
- Price bands refer to the prospective basket total. Both ends are inclusive. “Under” is strict. The server checks the upper limit and the controller filters the lower bound before showing options. A lower bound is a search preference. Editing the basket later can reduce its value. An existing basket cap still applies.
- Run integration tests and browser tests sequentially. Integration fixtures temporarily change the number of restaurants in a city. Browser profile estimation requires a complete city catalogue and can return a temporary error while those fixtures are active.

- A new web profile uses the median latitude and longitude of the 20 restaurants in the selected city. Saved and legacy address points more than 100 km away use the same estimate for profile, personal basket and group delivery calculations. Nearby supplied coordinates can still produce long travel times. This is a simulator heuristic. Reads leave saved data untouched. An incomplete city catalogue prevents a new estimate. Street geocoding and real road travel times remain unavailable.
- Local speech availability and installation depend on browser support and policy. Opening voice input checks local support where possible. Only a user action requests a pack download. A separate action starts listening. Pack installation and microphone accuracy have only simulated browser coverage.
- Chat keeps up to eight question and reply pairs in memory in the current tab. Reloading or receiving another tab’s revision clears the local pairs. Up to eight assistant replies and their available redacted tool summaries are restored. Earlier versions stored no summaries. A provider HTTP failure can return local matches through MCP. It cannot add an item, retry an approval or bypass a failed MCP connection.

## Phase 7 and 7.5 limits

- Voice needs a local recognition pack for the chosen input language. Readback needs a matching local English or Hindi voice. Automated tests use simulated speech, so microphone permissions, device accuracy and real playback still require verification. The text composer remains available.
- Hindi input uses a limited set of Roman and Devanagari words. Group searches assume one identical portion per person. Unrecognized wording can need rephrasing. Meal ranking uses name matches. No general translation or nutritional inference is claimed.
- Shared carts refresh on authenticated change signals, focus and a 12-second fallback timer. A disconnected or suspended tab can show stale data. The server validates every approval under lock. An account has one active review across personal and shared baskets. A superseded review must be refreshed.
- The [device check](PHASE_7_5_DEFG_REPORT.md) confirmed audible Windows playback. The user spoke, but the offline engine returned no phrase. Browser recognition and application readback remain unverified. The free-only model check awaits local configuration. The [security review](../security_best_practices_report.md) lists remaining release risks.

## Resolved during intake

- Generic numeric coercion accepted exponent and whitespace port forms. Validate the input syntax before numerical bounds.
- Vite initially allowed local access to private workspace files. Limit filesystem access and assert a repository-root request fails. Do not expose a development server publicly.
- The Git metadata initially belonged to the sandbox account. Reinitialized the empty repository under the workspace owner. No global trust settings, existing history or remotes were changed.
