# Twiggy Genie architecture

## Scope and layout

The backend is a Python modular monolith. FastAPI serves liveness, accounts and profiles, evaluation identity and commerce through REST and MCP. Simulated checkout, order events and cancellation are active. Genie uses the authenticated HTTP MCP endpoint for all commerce and publishes committed updates through the web event stream.

`pnpm dev` runs Uvicorn on loopback port 3000 and React through Vite on 5173. The browser uses its same-origin proxy. MCP clients connect directly to the API. Each configured API process runs the order worker. Each process uses PostgreSQL for shared credentials, cart receipts, quotes and order transitions.

`pnpm build` produces the standalone API, the Vite client and a [combined release](scripts/build_release.py). [The API builder](scripts/build_api.py) packages Python sources, the uv lock and configuration, the MCP snapshot, Alembic and six verified SQL files. The combined archive includes an entry point and the hashed JS and CSS it references. [FastAPI](apps/api/web.py) loads these assets at startup and serves only those names. The single-origin image starts one process with a read-only application tree. The delivery database, Auth credentials, catalogue input and the optional language key stay outside the build context. See [the release runbook](docs/RELEASE.md).

```mermaid
flowchart LR
  B[Browser] -->|Same origin, session| API
  E[External MCP client] -->|Bearer| MCP
  subgraph API[Single FastAPI process]
    UI[Static files and REST]
    C[Genie controller] -->|HTTP on loopback, one-use grant| MCP[MCP gateway]
    MCP --> S[Commerce service]
    UI --> S
    W[Order worker]
    U[Session event stream]
  end
  UI --> A[Supabase Auth]
  S --> DB[(PostgreSQL with RLS)]
  W --> DB
  U --> DB
  C -. Bounded tool-calling .-> G[Google Gemini]
  M[Separate migration and seed job] --> DB
```

The liveness route answers without I/O. Readiness checks for a recent successful worker poll and verifies the runtime role's view of private tables, row security, routines and the catalogue. It returns a generic 503 on failure. Monitor Auth separately. Keep the listener on loopback outside container mode. If a single trusted ingress replaces forwarding headers, its exact IP can be configured. The server generates a new request ID for every response. Logs use allowlisted route names and omit bodies, cookies and raw URLs.

| Location | Owns | Allowed dependencies |
| --- | --- | --- |
| `apps/api` | FastAPI composition, settings, bounded JSON parsing, Supabase verification and account routes | Pydantic contracts, Auth SDK, storage, request logging |
| `apps/api/commerce` | Input and output contracts, availability, food labels, pricing, catalogue, cart simulation and review facts | Python contracts, reviewed tool snapshot, JSON Schema validation |
| `apps/api/service.py` | Shared transaction and dispatch for REST and MCP | Pure commerce policy and PostgreSQL repositories |
| `apps/api/db` | SQLAlchemy Core mappings, role and actor context, profiles, cart locks, receipts, quote and order persistence | Psycopg, SQLAlchemy, contracts and policy |
| `apps/api/rest.py` and `apps/api/mcp.py` | Browser and bearer adapters | FastAPI, official Python MCP SDK, shared service and credential resolver |
| `apps/api/seed.py` and `apps/api/worker.py` | Maintenance-only catalogue import and runtime order polling respectively | SQLAlchemy, source checks, restricted SQL transition routine |
| `migrations` | Alembic adoption and bootstrap, maintenance connection only | Versioned SQL, SQLAlchemy metadata |
| `tests/python` | Unit, disposable PostgreSQL, local Auth and two-server HTTP tests | Independent FastAPI processes, SDK client and Inspector |
| `apps/web/src` | React presentation, accessible controls, same-origin fetch | Contracts, browser libraries |
| `packages/contracts` | Browser response schemas for health, sessions, profiles, chat snapshots, NDJSON events, carts, options and orders | Zod only, no I/O |
| `tests/e2e` | Black-box browser tests | Playwright, HTTP |
| `packages/db/drizzle` | Six immutable historical SQL files | Alembic verifies and executes them |
| `apps/api/genie` | Bounded Gemini tool-calling agent (`agent.py`), deterministic controller, conversation/Hinglish parsers (`language.py`, `hinglish.py`, `conversation.py`), and Streamable HTTP MCP client (`client.py`). No `place_order`/`cancel_order` tools exposed to LLM; no commerce or DB imports | Contracts, delegation, HTTP clients and MCP SDK |
| `apps/api/chat.py`, `apps/api/delegation.py` and `apps/api/db/threads.py` | Authenticated web routes, grant registry, actor-scoped turn persistence, owner `genie_events` order-status lookup (`Threads.order_statuses`) and SSE replay | Session resolver, SQLAlchemy, controller and event log |
| `evals` | Private input validation, independent eligibility and timeline checks, telemetry and deterministic HTTP driver | Standard library, HTTPX, SQLAlchemy. No service imports or hosted target |
| `tests/python/phase6_local.py` | Opt-in run against disposable PostgreSQL with a fresh Python process per repetition | Test setup, local evaluation runner and private fixtures |

Use pnpm workspace dependencies and public package exports. Keep the graph acyclic. The server injects storage into consumers. Transaction boundaries belong to use cases. No DB locks across HTTP, model calls or human input. Keep tests and private inputs out of release artifacts.

## Storage and browser sessions

Only the server composition root opens the runtime pool. Application records use a dedicated PostgreSQL schema. The migration connection holds DDL and catalogue write privileges. Runtime role grants and row-level security constrain access to the verified actor or the digest being authenticated.

The browser exchanges verified Supabase sign-in for a random application cookie. REST uses session scope and MCP uses the separate evaluation bearer scope. Both store only digests. The public evaluation endpoint bootstraps user, profile, empty cart and token in one transaction.

### Current database relationships

```mermaid
erDiagram
    users ||--o| profiles : owns
    users ||--|| carts : owns
    carts ||--o{ cart_lines : contains
    carts ||--o{ cart_receipts : records
    dishes ||--o{ cart_lines : identifies
    users ||--o{ credentials : holds
    users ||--o| quotes : previews
    users ||--o{ orders : places
    users ||--o{ placement_attempts : authorizes
    users ||--o| genie_threads : resumes
    users ||--o{ genie_turns : submits
    users ||--o{ genie_events : observes
    users ||--o| memory_settings : controls
    users ||--o{ shared_carts : hosts
    restaurants ||--o{ shared_carts : serves
    shared_carts o|--o| orders : completes
    orders ||--|{ order_items : freezes
    orders ||--|{ order_events : records
    orders o|--o| placement_attempts : resolves
    restaurants ||--|{ dishes : lists
    restaurants ||--|| restaurant_descriptions : quarantines
```

A verified Supabase user ID becomes the UUID of a web user. A separate random UUID identifies an evaluation user. Profile and empty personal cart use owner UUID keys. Credentials carry scope, expiry and revocation status. A request binds a verified digest or actor using a transaction-local setting. Queries are parameterized. User, profile, cart and credential policies fail closed when the setting is absent. The runtime can read operational catalogue rows with separate ratings and source IDs. The migration owner alone handles raw descriptions and catalogue writes.

Browser writes check the configured origin. HTTPS adds a Secure host-only cookie. Session restoration consults the database, and session replacement and predecessor revocation commit together. The profile form requests a one-time browser position only on demand. The user must confirm the destination and save. The server accepts a validated coordinate pair or an explicit city estimate. Evaluation accounts always use the city median. Addresses are not geocoded.

### Delivery estimates and availability

The commerce policy builds a delivery estimate from the effective profile point, the restaurant and the basket's preparation times. Only travel is rounded up. Search simulates the resulting basket, including existing slow items. The chat presenter can separate travel from preparation for an empty basket by subtracting dish prep from the exact quoted ETA. It never reconstructs travel from rounded display kilometres.

The shared IST schedule parser handles both daytime and overnight hours. The importer rejects ambiguous schedules. A malformed or disabled kitchen fails closed at runtime. The web client shows the server clock and refreshes visible current-time sessions every minute and on tab return. A scheduled closure invalidates the cached result set without renumbering the customer's choices. Commerce still evaluates each new request independently. The server clock setting has no effect on quote expiry or lifecycle progression.

For a delegated cart or menu operation the server derives delivery details from the same commerce snapshot and returns them in MCP result metadata under `twiggy/delivery`. The internal HTTP client validates the metadata before passing it to the controller. The browser response puts delivery details beside the cart. This preserves exact cart equality with the database quote on both approval stages. Direct basket edits drop the previous breakdown until the next authenticated snapshot. The chat adapter can show an effective prep time for a populated basket when it knows the same kitchen's travel minutes. The group adapter shares the calculation and exposes the breakdown only to the owner. External MCP callers receive the existing eight contracts.

Delivery questions run through a deterministic read-only path in both chat modes. The controller checks the current basket, rechecks a displayed option via `get_menu` or tracks an existing order via `track_order`. Ambiguous option references need clarification. Stale results cannot silently change the meaning of an ordinal.

## Current MCP boundary

FastAPI mounts `/mcp` only when configured. The Host allowlist contains loopback names and the configured site hostname. A present Origin must match the site exactly. Before parsing a body, the server resolves a single Authorization header against the current bearer digest, scope, expiry and revocation. The Python adapter binds the verified actor into a request-scoped SDK handler. Cookies, tool arguments and protocol session IDs confer no authority.

REST and MCP share the 16 KiB JSON limit and raw numeric precision checks. Batch calls and query strings are refused. The sessionless transport needs no mapping from a protocol connection to a cart.

The Python adapter bounds the body, checks its original numeric precision and supplies those bytes to the official stateless Streamable HTTP transport. It reads [the discovery snapshot](docs/mcp-tools.json) for schemas (using RE2/ECMA-262-compatible `pattern` + `not.const` instead of regex lookaheads for MCP Inspector v2.20.0, and flat `inputSchema` objects with zero `allOf`/`if`/`then`/`else` so Claude Code loads all 8 tools), normalizes aliases, checks cross-field dependencies in `apps/api/commerce/wire.py` (`_check_rules`) and validates results before commit. [Schema tests](tests/python/test_tool_schemas.py) pin the reviewed digest (`2c93d8cb…`) and check both directions.

All eight tools dispatch to the same commerce service as REST. Unknown tools use a protocol error. A successful result or tool-level refusal contains structured data and equivalent JSON text. Database exceptions yield a fixed message. Only read failures may be retried automatically.

## Current commerce transaction

The server injects a PostgreSQL implementation of the commerce repository. A verified session or bearer determines the actor. The transaction sets local actor context, locks the personal cart and takes the shared counterpart of the importer's exclusive advisory lock. It reads the profile, lines and relevant dishes with restaurants. Raw descriptions remain in a separate table with no runtime grant. A client-visible random cart UUID is distinct from the owner key.

Search and menu simulate adding each candidate in memory against this snapshot. The same policy checks an actual edit. A profile change serializes membership changes, locks active groups in stable order, then locks the personal cart, writes the new profile and revalidates populated carts in the same transaction. Incompatible lines remain visible with blockers and can be removed. The last removal clears personal order-specific constraints.

For an edit with a request ID, an actor-scoped receipt lookup precedes the version check. A matching fingerprint returns the original result. A different payload fails. New edits commit the revision, constraints, line snapshots and optional receipt together. Reads recompute pricing, ETA and blockers from current catalogue rows. The seed advisory lock assumes all catalogue writers follow the maintenance protocol.

## Current checkout and order lifecycle

```mermaid
stateDiagram-v2
    [*] --> Editing
    Editing --> Review: Eligible basket
    Review --> Editing: Expired or invalidated
    Review --> Reconfirm: Above INR 2000, rotate approval
    Reconfirm --> Editing: Expired or invalidated
    Review --> PLACED: Valid approval up to INR 2000
    Reconfirm --> PLACED: Second distinct approval
    PLACED --> ACCEPTED: 15 seconds
    PLACED --> CANCELLED
    ACCEPTED --> CANCELLED
    ACCEPTED --> PREPARING: 45 seconds
    PREPARING --> OUT_FOR_DELIVERY: 90 seconds
    OUT_FOR_DELIVERY --> DELIVERED: 150 seconds
    DELIVERED --> [*]
    CANCELLED --> [*]
```

New orders store the original preparation, travel, distance, location source and total estimate in their private delivery snapshot. The session-only estimate route returns minutes for the verified owner. The eight MCP tools retain the original contract. Terminal tracking reports zero minutes on delivery or null on cancellation. The browser labels the accelerated simulation separately from the food estimate.

Times are measured from placement. Before cancellation, tracking or worker advancement, PostgreSQL locks the order and applies all overdue transitions. A lost response is reconciled using the final request key. If the receipt is still absent, keep the outcome unresolved and refresh. A client must never infer permission to submit another approval from a missing response.

The [checkout service](apps/api/commerce/checkout.py) uses the existing owner cart lock, maintenance lock and policy. The repository also locks the profile and selected catalogue rows for shared reads. A restricted SQL function provides the catalogue locks without granting the runtime permission to edit dishes. Placement then locks the actor’s quote and checks the database clock. The server never holds a lock while awaiting approval.

The quote row stores the reviewed cart and label, extra constraints, stage, family, revision, expiry, a digest of the challenge and a fingerprint of reviewed facts. The fingerprint covers the profile, restaurant and selected dishes, quantities, line restrictions and recomputed cart. A successful new preview replaces the active row. Rechecking a changed revision, a blocked basket, a changed fingerprint or an expired quote discards that challenge. Foreign and invented IDs reveal no quote details.

Personal additions and group snapshots acquire shared row locks on the kitchen and its dishes through the restricted `lock_kitchen` function in Alembic revision `checkout_locks`. Personal checkout retains `lock_checkout_items`. The server reads IST again after waiting for the quote. Both approval stages use a savepoint and recheck expiry and hours after provisional writes. If the check fails the outer transaction only invalidates the quote. These locks last for one operation. The customer never holds a database transaction open while deciding.

At stage one above 200,000 paise the transaction records the spent digest, rotates the challenge and keeps the deadline. Final placement commits an order, immutable line copies, the first event, the next due timestamp, the keyed receipt when supplied, challenge consumption and a new empty cart revision together. PostgreSQL enforces unique quote families, unique cart revisions per cart, and owner-scoped request keys. Recovery reads the order by the digest of a final-stage key. The cancellation route accepts only an actual order ID.

The order row is also the durable job. The worker scans up to 100 due rows using `FOR UPDATE SKIP LOCKED`. Tracking and cancellation block on the specific owner’s order instead. All three call the same [transition routine](packages/db/drizzle/0005_order_access.sql) under the lock. It appends missed events in sequence at the scheduled times before checking cancellation. Terminal orders have no next deadline. The runtime cannot update or delete order history directly. The migration owner supplies narrowly scoped SQL functions with a fixed search path. The background call accepts no input and returns no order data.

## Genie turn lifecycle

One thread per web actor keeps a revision, focused line, filters and candidate page, pending question, public card reference, recent replies and up to five recent order receipts. A new turn consumes a unique ID, claims a 45-second lease and retires the visible card. The controller has 32 seconds and at most six distinct business calls. It reloads the cart using MCP. A snapshot rejects a concurrent or changed thread so the client can safely retry the read.

Each call uses a fresh, short-lived bearer stored inside the API process. The gateway resolves the live web session, matches the actor, tool and arguments, and consumes the grant once. The SDK connects to a fixed loopback port. One API process must own that port. A load-balanced pool sharing a port would require a different grant store or routing strategy. Replacement discovery uses grant metadata to simulate the swap through the same policy as the final write.

The browser sees a random public card UUID. The actual approval value is derived from the server session and card, with a separate digest namespace from REST and external MCP. An affirmative turn must present the current card at the current revision. The final request key is checkpointed before placement so an interrupted response can be reconciled via `track_order`. High-value rotation preserves expiry and requires another event.

PostgreSQL triggers append minimal cart, order and thread changes in the originating transaction. An actor-scoped lock orders event allocation for that owner through commit. The SSE route verifies the session on each poll and replays from the last event ID. IDs are global, so missing numbers are normal. The browser ignores repeated IDs and refreshes authoritative state on changes. Tool arguments, credentials and raw approvals stay out of traces.

### Follow-up requests and voice

The parser handles bounded English, Roman Hindi and Devanagari inputs. With `GENIE_LIVE=true`, `apps/api/genie/agent.py` runs a bounded conversational Gemini loop (max 4 rounds) over authenticated HTTP MCP, keeping `approve`, `decline`, `reset`, and explicit UUID `cancel`/`track` button actions deterministic, enforcing truthful `My usual` and budget/add grounding, stripping generic query fillers (`khana`, `food`, etc.), and falling back locally on provider errors or `429` limits. `Threads.order_statuses` reads only the owner's committed `twiggy.genie_events` feed so `My usual` accurately detects in-transit REST/MCP orders. The browser `Voice.tsx` uses the Web Speech API with `processLocally = false` (audio goes to the browser vendor, disclosed in the composer) to populate the editable input, and local-only `speechSynthesis` for `Read preview`/`Mute`. No audio endpoint or stored audio is used.

## Hosted topology (Railway + Supabase)

Production runs as **one container** on **Railway EU West (Amsterdam)** (`TWIGGY_CLOCK_IST=19:00`, `GENIE_LIVE=true`) connected over TLS to **Supabase PostgreSQL & Auth (`eu-west-1`)** using the restricted `twiggy_app` (`twiggy_runtime`) role. Migrations run `0001_phase4` → `0002_genie` → `0003_extras` → `0004_optional_budget` → `0005_user_names`. `Confirm email` is disabled on Supabase Free without custom SMTP; `AccountPanel.tsx` retains the OTP confirmation UI for SMTP/Pro deployments. `TWIGGY_TRUSTED_PROXY` is unset on Railway, so per-peer rate limits use Railway's edge IP. Single-replica execution preserves in-memory `Delegations` and `Limits`.

## Preferences and group orders

The Python commerce service reads the current IST minute after acquiring the cart snapshot for searches and checkout. Server configuration can pin the availability clock for local regression tests. Daypart affects eligible search results only. Quote expiry and job progression retain their database clocks.

The browser reads and updates consent through session-scoped `GET /api/memory` and `PUT /api/memory` with action `enable`, `disable` or `clear`. The `memory_settings` row holds a flag and a cutoff. A delegated MCP search with `prefer_usual` derives candidates from delivered order lines under the actor’s row policies. No separate transcript or audio archive is required. Speech input populates the same editable composer, and Roman Hindi passes through the same parser and approval rules.

Session-scoped `POST /api/groups` handles list, create, inspect, join, read, invite, leave, revoke and close. Active membership or a short-lived invite digest grants row visibility. The owner shares the URL fragment privately. The app consumes it on opening the group. Inspect returns aggregate food rules, kitchen and seat count. Each seat stores an opaque identifier, limit and lines. The server locks the group row, reads only members’ profiles in stable UUID order with transaction-local identity, and restores the caller. Leaving writes the authorized removal under the owner because the departing user loses row access.

Group edits and previews require `cart_id` and `expected_version`. A keyed edit locks the actor and request key before the cart, then verifies current access before checking a receipt bound to the seat. Profile saves serialize with joins and creation, lock active baskets by ID before writing the profile and advance each group revision. Membership, item and invite changes also advance the revision. The combined basket uses the owner’s delivery point and total cap, the strictest diet, union of exclusions and individual contribution limits. Checkout fingerprints include member profile versions. Only the owner may preview and place the order. Placement closes the group and preserves the personal basket. Order receipts remain owner-scoped.

With `groups=1`, the authenticated event stream compares current memberships, revisions and the caller’s active review family and stage. On initial connection or change, the server sends an empty named `groups` event without advancing the personal replay cursor. The open dialog fetches fresh authorized state, rechecks on focus and every 12 seconds, and never automatically resubmits a write. An owner can include the review token in the read body to check whether that review is still active. No approval or invite travels in the event URL.

## Evaluation boundary

The [local evaluation](docs/PHASE_6_REPORT.md) uses a test-only bridge to provision a new web actor and short-lived session per attempt on the disposable PostgreSQL stack. Only the profile and city median enter the account record. Only the original utterance and the normal client fields enter chat. Follow-ups are labelled selections or approvals based on the returned state. The API receives no expected flags, sample IDs, audit decisions or examples. The local harness cannot select a remote target or enable a model.

After each response a separate read-only transaction checks cart revisions, edit receipts, current lines, preview, order items and destination. Scoring uses catalogue inputs read outside the application. The observer keeps credentials and payloads out of the measurement files. The API bundle omits the runner, private data, test bridge and tests.

## Runtime and trust boundaries

```mermaid
flowchart LR
    Browser -->|session + CSRF| Web[Profile, chat and event routes]
    Web --> Controller[Genie controller]
    Controller -->|language only| Model[Optional Google language adapter]
    Controller -->|fixed URL, delegated bearer| MCP[Streamable HTTP /mcp]
    External[External assistant] -->|bearer| MCP
    Client[API client] --> REST[REST]
    MCP --> Domain[Commerce use cases]
    REST --> Domain
    Domain --> DB[(PostgreSQL)]
    Web -->|identity, threads, authorized events| DB
    Worker[Durable job worker] --> Domain
    DB -->|committed changes| Web
```

Serve UI and APIs on one HTTPS origin eventually. Development uses a Vite loopback proxy. Liveness means the process answered. Liveness alone does not establish dependency readiness. Never let the browser hold service credentials or let Genie query commerce data through a side channel. If MCP fails, report the outage and reconcile uncertain writes by actor and request ID.

- Resolve the actor on every request. Use Supabase Auth for real identities, rotated server sessions and Secure, HttpOnly, SameSite cookies with CSRF protection. Scope bearer digests to service, actor, expiry, permissions and revocation. Eval identities cannot access paid chat or real payments.
- Issue each evaluation user, profile, simulated address, credential and empty cart atomically. Use separate migration, job and non-owner runtime roles. Apply row-level security with transaction-local actor context. Test absent actors and pool reuse.
- Accept only typed arguments. Forward authenticated context and already parsed JSON to the official MCP adapter. Validate Host and Origin, cap bodies and preserve protocol headers. Distinguish HTTP 401/403, protocol failures and structured domain denials. Provide equivalent text for older clients.
- Model outputs are proposals. Store thread, selection, constraints, revision, pending question and protected quote handle. Serialize turns, cap calls, reconcile ambiguous references and require a later standalone user approval for the visible quote. An edit invalidates approval. Keep approval dispatch outside model control. External bearer clients cannot prove human consent.
- Search and writes apply the same actor-scoped policy. Intersect diets, union exclusions, limit the entire payable basket, check per-line spice and require every relevant condition on the same candidate. Quarantine descriptions. Persist restrictions across edits. See [decisions](docs/DECISIONS.md) for units and clocks.

## Target transaction and failure model

1. Lock the current actor-owned cart and relevant rows in a consistent order. Check the expected revision, membership, profile, city, catalogue and prices. Apply a proposed edit atomically. Reject unsafe changes without partial writes. Reuse a mutation receipt only for the same actor, key and payload.
2. A preview freezes items, fees, totals, ETA, destination and all relevant revisions. Return a random one-use challenge, store its digest and supersede older previews. Check the actual DB clock after lock waits. Expired, stale, foreign or spent challenges cannot place.
3. Recompute policy at placement. Above 200,000 paise consume stage one, issue a replacement under the original deadline and create zero orders. After the final approval create the immutable order and lines, first event and next job, consume the quote and close the revision in one transaction. Uniqueness on quote family and cart revision prevents duplicates.
4. Recover lost responses through an authorized receipt lookup. Never replay placement blindly. Workers and cancellation lock the same order. Advance only legal states, catch up after restart and keep terminal states closed. Use an ordered durable event log and resume authenticated SSE by sequence. Recheck audience on delivery and reconnect. Refresh missing state via MCP.
5. Use deterministic SQL at this catalogue size. Prefer small in-process modules and durable PostgreSQL jobs over separate services. An outage of the language provider must leave authenticated direct commerce usable.
