# Twiggy Genie

Twiggy Genie is a local food ordering simulation. The [Python API](docs/PHASE_4_5_CLEANUP.md) serves accounts, delivery profiles, restaurant search, menus, persistent carts, checkout, tracking, cancellation and eight authenticated MCP tools. After you save a delivery profile, [Genie](docs/PHASE_5_REPORT.md) provides chat, a live basket, a review step and order tracking in React. No payments or real deliveries occur.

## Try the packaged app

The [Phase 8 release candidate](docs/PHASE_8_REPORT.md) runs on a single origin. The quickest path on this Windows workstation uses Docker Desktop, the existing `dist/twiggy-release.zip` and the original catalogue. Run from the project root. For a new checkout, [build first](#build-and-rollback) and set `CATALOGUE_DIR` to the absolute folder containing the original restaurant and dish files.

```powershell
docker compose -f deploy/demo.yml up --build -d --wait
```

Open [Twiggy Genie](http://127.0.0.1:3010). Create a **test account** with a made-up email and a unique test password of at least 12 characters. The local Auth service automatically confirms it. Use a fictional address, Bengaluru, latitude `12.97`, longitude `77.59`, vegetarian diet and ₹3,000. Save the profile and try “show Mysore Masala Dosa from Sweet Corner 85”. Add D2114, then say “make it two”. Review the ₹544 total. Approval and cancellation affect the simulator only.

The demo fixes availability at 19:00 IST. PostgreSQL keeps its own Docker volume across restarts. No provider key is needed for **Local search**. Stop the demo without deleting accounts or orders with `docker compose -f deploy/demo.yml down`. Keep this loopback-only setup separate from hosting and the disposable test database.

### Optional Google search

Keep the key out of chat, browser code, Git and terminal history. Copy [the blank template](deploy/google.env.example) to `.env.live` at the repository root and fill in `GENIE_GOOGLE_MODEL` and `GENIE_GOOGLE_KEY` in your editor. Use an approved model and check the project's billing limits first. Only the explicit overlay enables Google. Each eligible search may send a short phrase and incur usage. Leave personal information out of messages. The model can narrow search wording. It cannot approve purchases or replace the deterministic commerce rules.

```powershell
docker compose --env-file .env.live -f deploy/demo.yml -f deploy/google.yml up -d --wait
```

The signed-in screen will show **Google-assisted search** when configured. That label describes the selected mode. A successful search is still needed to verify provider access. Keep Docker inspection output private, as local administrators can see container environment variables. Return to local mode by running the first command again. The application never sends a request merely because the key file exists.

See the [release runbook](docs/RELEASE.md) for the independent client, rollback and hosted gates, and the [five-minute walkthrough](docs/WALKTHROUGH.md) for a demonstration.

## Run locally

Use Python 3.13.18, uv 0.14.0, Node 24.24.0 and pnpm 12.30.1. The workspace pins Python in `.python-version` and Node in `.node-version`. Start at the repository root. For the cached Windows tools see [local paths](docs/PROGRESS.md#pinned-local-windows-tools).

```sh
uv python install 3.13.18
uv sync --frozen
pnpm install --frozen-lockfile
pnpm dev
```

Open [the status page](http://127.0.0.1:5173). Vite proxies `/healthz` and `/api` to FastAPI on port 3000. Press **Check again** to retry. Check [the API directly](http://127.0.0.1:3000/healthz) in a second terminal.

```sh
curl -i http://127.0.0.1:3000/healthz
```

Expect HTTP 200, `Cache-Control: no-store` and `{"status":"ok"}`. This checks process liveness. Without credentials the API serves probes only and `/readyz` returns 503. Export all four account settings in [.env.example](.env.example) to enable accounts, profiles, evaluation credentials, commerce, checkout, the order worker and MCP. Use the exact browser origin for `WEB_ORIGIN`. See [Verify](#verify) for local test credentials.

The servers bind to loopback. Keep port 3000 for the Vite proxy. Stop development with Ctrl+C before running Playwright. Restart after Python changes and run `pnpm build:contracts` after editing the shared browser schemas. To run the API alone, use `pnpm start` or `uv run --frozen python -m apps.api`.

## Build and rollback

Install the pinned tools and dependencies as above. Run `pnpm check` to verify and build, or `pnpm build` for just the artifacts. The combined ZIP at `dist/twiggy-release.zip` includes the API, immutable SQL sources, locked dependencies manifest, browser entry point and hashed assets. Keep its printed SHA-256 with the release record. Build a container with `docker build -f deploy/Dockerfile -t twiggy-genie:local dist`. The image expects runtime settings and an initialized database. See [the runbook](docs/RELEASE.md) before using another environment.

`pnpm build` writes the Python source bundle to `dist/twiggy-api.zip` and the React build to `apps/web/dist`. For the API alone run `pnpm build:api`. Extract the ZIP into a new directory and run the following there with Python and uv. The API runs without Node. The archive includes the dependency lock, MCP schema snapshot, Alembic files and six SQL sources. Supply configuration through the environment and provide the catalogue separately for imports.

```sh
uv sync --frozen --no-dev
uv run --frozen --no-dev python -m apps.api
```

Python is the only backend in this workspace. TypeScript remains for React, browser response validation and browser tooling. The earlier Fastify source can be recovered separately from the local [Phase 4 archive](docs/PHASE_4_5_ABC_REPORT.md). Verify the archive and extract it outside this checkout. Keep migrations under Alembic.

## Database and Auth

In a maintenance terminal export `MIGRATION_DATABASE_URL` for a dedicated owner or migration role with permission to create the schema and the `twiggy_runtime` group. Set `CATALOGUE_DIR` to the absolute path of the extracted private catalogue for the seed step.

```sh
pnpm db:migrate
pnpm db:seed
```

The migration command runs Alembic upgrade and checks for schema drift. On first use the baseline verifies the six SQL sources, then adopts a complete Drizzle history or initializes a fresh database. A fresh Alembic installation has no Drizzle journal. Never run Drizzle migrations on it. The `genie` revision adds three owner-scoped tables and committed change events after `phase4`. The `extras` revision adds opt-in memory and group baskets. Run `pnpm db:migrate` before using a previous development database. The API never migrates on startup. Review [maintenance and recovery](docs/PHASE_4_5_ABC_REPORT.md) before modifying an existing database.

The Python seed checks all four source digests, reconciles CSV and JSON and imports 120 restaurants and 3,000 dishes in one transaction. In the extracted bundle the equivalent commands are `uv run --frozen --no-dev alembic upgrade head`, `uv run --frozen --no-dev alembic check` and `uv run --frozen --no-dev python -m apps.api.seed`.

Use a separate restricted runtime login. For a private development database, run these commands in psql as a role administrator after migration. The password prompt keeps the secret out of SQL command history.

```sql
CREATE ROLE twiggy_app LOGIN;
\password twiggy_app
GRANT twiggy_runtime TO twiggy_app;
```

For the application, use the runtime connection in `DATABASE_URL` and a Supabase public key in `SUPABASE_PUBLIC_KEY`. Set `SUPABASE_AUTH_URL` to the trusted Auth API, typically your project URL followed by `/auth/v1`. Configure signup email confirmation with a template that includes the one-time code `{{ .Token }}`. The web form accepts that code. The disposable local stack uses automatic confirmation and a synthetic public-key value. The application keeps provider credentials server-side during the Supabase exchange and retains only its own session digest. Browser sessions last up to one hour and logout revokes the application credential.

### Evaluation credentials

With a seeded catalogue and the configured API running, `POST /api/eval/token` accepts JSON such as `{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}`. It returns HTTP 200 and an object containing only `token`. Each successful request creates a separate profile and empty cart. The API requires a budget in INR with up to two significant decimal places and one of the six dataset cities. With no address in the contract, the delivery point is the city median. Bearers expire after 24 hours and only authenticate MCP scope. The route accepts at most 60 requests per minute per peer IP on a single server. Keep tokens out of terminal captures and logs.

## MCP access

Use the configured API at `http://127.0.0.1:3000/mcp` with an evaluation bearer on every request. A browser session cookie cannot access this endpoint. The API accepts one JSON-RPC operation per POST, up to 16 KiB and 240 POSTs per minute per peer IP. Omit query parameters. A supplied Origin must equal `WEB_ORIGIN`. Use a client that can send an Authorization header directly. OAuth discovery is unavailable.

To try the installed SDK, start the configured and seeded server. From the repository root run `node --input-type=module` with the following script as standard input, or save it locally as an `.mjs` file in the root and run it with Node. It creates a fresh evaluation profile and prints only tool names and the empty cart total.

```js
import { Client, StreamableHTTPClientTransport } from "@modelcontextprotocol/client";

const url = new URL("http://127.0.0.1:3000/mcp");
const response = await fetch(new URL("/api/eval/token", url), {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ city: "Bengaluru", diet: "veg", allergens: [], budget: 500 }),
});
if (!response.ok) throw new Error(`Token request failed (${response.status})`);
const { token } = await response.json();
const client = new Client({ name: "local-check", version: "1.0.0" }, {
  versionNegotiation: { mode: "auto" },
});
try {
  await client.connect(new StreamableHTTPClientTransport(url, {
    requestInit: { headers: { Authorization: `Bearer ${token}` } },
  }));
  console.log((await client.listTools()).tools.map(tool => tool.name));
  const result = await client.callTool({ name: "view_cart", arguments: {} });
  if (result.isError) throw new Error(result.structuredContent.code);
  console.log(result.structuredContent.cart.total);
} finally {
  await client.close();
}
```

| Tool | Current behavior |
| --- | --- |
| `search_restaurants` | Pass the REST filters below as JSON values. Empty arguments browse the profile city. `prefer_usual: true` requires opt-in and ranks eligible deliveries |
| `get_menu` | Supply `restaurant_id` and optional filters. Use exact dish IDs |
| `view_cart` | Send `{}` for the personal cart. An explicit `cart_id` must match its UUID |
| `add_to_cart` | Send `dish_id` to add one, or use the same edit JSON, version and retry rules as REST |
| `preview_order` | Send `{}` for the personal cart, or supply `cart_id`, `expected_version` and tighter `constraints`. Review the five-minute quote |
| `place_order` | Send the latest `confirmation_id` after explicit approval. Include a distinct `request_id` for each stage so a lost receipt can be recovered |
| `track_order` | Use the returned `order_id`. For recovery only, pass `request:<final request_id>` as the selector |
| `cancel_order` | Supply the actual `order_id` after cancellation intent. Cancellation is available through ACCEPTED |

Read the [discovery snapshot](docs/mcp-tools.json) for all eight input and output schemas. Known tool errors set `isError` and include `ok: false`, `code`, `message` and `retryable` in `structuredContent`. The text block contains equivalent JSON. After an uncertain edit, read the cart before taking further action. Reuse the original key and arguments to recover a successful receipt. Keep bearer values out of URLs, command arguments and logs.

## Commerce API

Sign in through the web app and save a delivery profile first. Requests use the HttpOnly session cookie. Browser writes require the configured Origin and JSON. The service uses current IST, a single kitchen per cart and zero fees. For a reproducible local demo, set server variable `TWIGGY_CLOCK_IST=19:00` before startup. Source closures override hours. Delivery uses the profile point or the evaluation city median. Travel takes `ceil(unrounded Haversine km × 60 / 18)` minutes, plus the longest preparation time. The service uses integer paise internally and INR on the wire.

| Request | Behavior |
| --- | --- |
| `GET /api/restaurants?query=dosa&min_spice_level=4&max_total=300&strict_under=true` | Returns eligible groups, dish evidence, fastest qualifying ETA per group, location source and next cursor |
| `GET /api/restaurants/R085/menu?max_price=300&limit=10` | Returns availability and eligible dishes with the exact IDs and prices. A closed restaurant has an empty menu |
| `GET /api/cart` | Returns the personal cart with current prices, quantities, total, version, effective constraints, ETA and blockers. `can_preview` indicates eligibility only |
| `PATCH /api/cart` | Applies one atomic edit. Success returns the cart. A denial leaves it unchanged |

Both catalogue reads evaluate a proposed **addition** to the current cart. Use `quantity`, `cuisine`, `query`, `min_rating` for the restaurant, `min_dish_rating`, `max_price` per unit and the ordering constraints below. Search also accepts `city` and exact normalized `restaurant_name`. Repeat `exclude_allergens` for multiple exclusions. Page with `limit` (1–50, default 10) and the returned `next_cursor` as `cursor`. Keep the same filters and restart paging after edits.

For an empty Bengaluru veg cart with a ₹500 budget and peanut excluded, this example adds one ₹272 dish in the original catalogue. Send the version returned by the preceding read and a fresh request ID for each logical change.

```json
{
  "dish_id": "D2114",
  "expected_version": 0,
  "request_id": "dosa-add-1",
  "constraints": { "max_total": 300, "strict_under": true, "exclude_allergens": ["groundnut"] }
}
```

The default `add` increments by one. Use `operation: "set"` with an absolute quantity, `"remove"` with the selected ID alone or `"swap"` with a new `dish_id` and the old `replace_dish_id`. A swap keeps the old quantity unless supplied. Each line holds 1–99 portions. A repeated successful request ID with the same normalized arguments returns its original result. Read the cart again for current state. Omitting the key forfeits retry protection. Omitting the version applies the edit to the latest locked state.

Search never changes order constraints. Copy active limits into the write. Cart-wide restrictions include `diet`, `veg_only`, `exclude_allergens`, `max_eta_minutes`, `max_total` and optional `strict_under`. Strict ₹300 becomes an inclusive ₹299.99. These restrictions can tighten until the last line is removed. The profile always applies. Line-specific `min_spice_level` and `max_spice_level` accept 0–5. A swap with explicit bounds replaces that line’s spice preference. For a milder substitute, set the upper bound to the previous level minus one. No level is milder than zero.

HTTP 400 means invalid input, 401 missing authentication, 403 origin refusal, 404 absent or inaccessible resource, 409 profile, cart or retry conflict, 422 policy denial, 429 rate limit and 503 service failure. Domain denials include a machine-readable `code`. For example, setting the example line to two returns `BUDGET_EXCEEDED` and preserves its version.

## Shop with Genie

With the API, Auth and seeded database configured, sign in and save your delivery profile. The browser and API use the same origin through Vite. Keep the API on its configured loopback port with a single application process per port.

- Try “Show spicy veg food without peanuts under ₹300 and within 30 minutes”. Choose a displayed dish, then try “make it two”, “swap for less spicy” or “find a cheaper alternative”. A search alone leaves the basket unchanged.
- “Order something spicy” delegates the selection. Genie checks the top result and stops at review. Inspect quantities, total, ETA and destination. Select **Edit**, **No** or **Yes**, or send a separate “yes” or “haan”. Above ₹2,000, review and approve again before the original expiry. Budget and food restrictions still apply.
- Use the basket panel or mobile basket button to adjust quantities. Use the tracking and cancellation controls for a specific recent order. If disconnected, refresh and check the receipt before making another request.

`GET /api/chat` reads the latest thread and basket. A session and matching Origin are required for `POST /api/chat`, which accepts `text`, a fresh UUID `turn_id`, the displayed `revision`, `cart_version` and optional `card_id`. It streams newline-delimited tool activity, text and a final view or an error. A conflict requires a fresh read. Do not replay writes. `GET /api/events?after=<cursor>` resumes committed changes with server-sent events. Reconnects use `Last-Event-ID`.

The built-in parser supports a limited set of English requests and “haan”. The optional Google adapter is disabled by default. It can extract a food phrase from a search. Free text can contain personal information. Keep `GENIE_LIVE=false` unless live use has been explicitly authorized and the model, costs and privacy implications have been reviewed. Keep provider credentials server-side.

### Preferences, voice and group orders

- **My usual** starts off. Enable suggestions, then choose **Show my usual**. Genie ranks dishes from the five most recent deliveries by frequency and recency and checks them against current restrictions and prices. Choose an item to get a fresh review. Clearing history or disabling suggestions excludes earlier deliveries from recommendations and keeps order receipts.
- **Voice input** requires an empty draft. Choose English (India, US or UK) or Hindi (India), then **Start listening**. A local language pack is required. Listening stops after ten seconds. Wait for the full draft, check quantities and exclusions, then edit or send it. **Stop listening** discards pending speech. **Read preview** uses a local English voice. **Mute** stops playback. If audio is unavailable, type and use the visible review. Twiggy stores no audio.
- Try “Do pani puri chahiye, moongfali bilkul nahi, teen sau se kam.” or “दो पानी पूरी चाहिए, मूंगफली नहीं, तीन सौ से कम।” in Mumbai. For an existing line, try “isko do kar do”. Only a limited Hindi vocabulary is supported.
- After a search try “also without soy”, “aur bina doodh ke” or “under 300”. These follow-ups narrow current choices. Start a fresh search with “show”. Type a direct instruction to edit the basket.
- For one dish shared by a party, try “We are four people, two are Jain and one is allergic to peanuts, under ₹1,200”. The search assumes four identical portions, applies everyone’s restrictions and shows unit prices. Check the combined total before ordering. Use **Group order** for separate contributions.
- **Group order** creates a basket separate from your own. Choose an open kitchen, set a contribution limit and send the link privately. Guests sign in, save a profile, open the link and consent to sharing restrictions and items. A link lasts 15 minutes and a group holds eight people including the owner. New links replace old ones. Removing a guest or leaving revokes the link.
- Use **+**, **−** or **Remove mine** to change your own quantities. The total and member count update across signed-in browsers. Shared exclusions and the strictest diet stay in force after departures. Everyone sees the group cap. Only the owner can review delivery, approve, track or cancel. Reopen **Group order** for active baskets or the last five group receipts. A new review supersedes any previous personal or group review. If a change interrupts checkout, check the latest total before reviewing again.
- Time of day affects ranking among eligible dishes. Closed kitchens stay unavailable. See [Phase 7 checks and limits](docs/PHASE_7_REPORT.md).

## Simulated checkout

The four MCP tools and the following web API calls use the same commerce transactions. For REST, POST a JSON body with the signed-in browser's cookie and configured Origin. Every request is scoped to its own user. Keep the checkout response and confirmation IDs out of logs.

1. **Review.** POST `/api/orders/preview` with `{}`. Show the exact items, fees, total, ETA, delivery label and expiry. A new successful preview replaces the previous one. The review itself creates no order. Cart and profile changes invalidate it.
2. **Confirm.** Wait for explicit approval. POST `/api/orders/place` with the current `confirmation_id` and a fresh `request_id`. Above ₹2,000, the first approval returns `ok: false` and `RECONFIRM_REQUIRED` with a replacement preview. Show it, obtain a separate approval and use the replacement ID and a new key before the original deadline. ₹2,000 exactly needs one approval. No approval overrides the budget. A successful placement clears the cart and advances its revision.
3. **Track or recover.** POST `/api/orders/track` with `{"order_id":"<returned UUID>"}`. If the final placement response was lost, use `{"order_id":"request:<final request_id>"}`. A missing receipt does not prove a concurrent request has finished. Recheck the receipt and cart before considering a fresh preview. Never replay placement automatically. An unkeyed placement has no recovery selector.
4. **Cancel.** POST `/api/orders/cancel` with the actual order UUID in `order_id`. A second cancellation returns the cancelled order. Once preparation starts, the response is `TOO_LATE_TO_CANCEL`.

The simulator records PLACED immediately, ACCEPTED at 15 seconds, PREPARING at 45, OUT_FOR_DELIVERY at 90 and DELIVERED at 150. These times are separate from the food ETA and fixed availability clock. The configured API starts the worker automatically. It reads due jobs from PostgreSQL on startup and polls again one second after each batch. Tracking and cancellation also process overdue transitions under the order lock.

This is a local simulation. An external bearer client is responsible for asking the person before submitting each confirmation. A valid credential and challenge alone cannot establish that a person saw or approved the preview.

## Verify

| Command | Purpose |
| --- | --- |
| `pnpm check` | Check the uv lock, Python and TypeScript lint, formatting and strict types, run both unit suites and build the API bundle and React app |
| `pnpm check:python` | Verify the lock, Ruff checks, formatting and strict BasedPyright |
| `pnpm test` | Run both unit suites. Use `pnpm test:python` or `pnpm test:web` for one suite |
| `pnpm test:integration` | Prepare the disposable database with Alembic and run Python database, Auth, commerce, MCP and cross-process tests |
| `pnpm exec playwright install chromium --only-shell` | Install the headless browser once. On Linux add `--with-deps` if needed |
| `pnpm test:e2e` | Run Chromium against FastAPI and Vite preview |
| `pnpm lint`, `pnpm format:check`, `pnpm typecheck` | Individual TypeScript workspace checks |

Run these commands in sequence from the project root. Use only the disposable stack. The tests create databases, change fixture records and use local Auth. The first integration run creates the restricted runtime login. Without private inputs the suite uses synthetic rows and skips the private checks.

```sh
pnpm check
docker compose -p twiggy-phase45 -f tests/integration/compose.yml up -d
pnpm test:integration
TWIGGY_ACCOUNT_E2E=1 pnpm test:e2e
docker compose -p twiggy-phase45 -f tests/integration/compose.yml down
```

In PowerShell set `$env:TWIGGY_ACCOUNT_E2E="1"` before the browser run. The Python integration fixture uses the disposable loopback settings, including a dedicated runtime login. To check the API schemas alone, run `uv run --frozen python -m pytest tests/python/test_tool_schemas.py -m "not integration"` after a reviewed change to `docs/mcp-tools.json`.

Set these optional variables in the test terminal before running the relevant commands.

- Set `CATALOGUE_DIR` to the absolute extracted private catalogue directory before integration and browser testing to enable the original-data checks.
- Set `TWIGGY_MCP_HTTPS=1` before integration testing to run Inspector CLI and SDK against FastAPI over loopback HTTPS. Install OpenSSL on PATH. The test creates a temporary certificate and client config, checks discovery and cart readback, then removes the files. With `CATALOGUE_DIR` it exercises all eight tools including placement and cancellation. Add `TWIGGY_REALTIME_ORDERS=1` for a second order that runs the full 150-second simulator.
- Set `MCP_KIT_DIR` to the private v2 `contracts` directory containing `tools-list.json` and `illustrative-examples.json` for draft compatibility checks.
- Set `TWIGGY_ACCOUNT_E2E=1` before `pnpm test:e2e` to exercise signup, login and profiles. Keep `CATALOGUE_DIR` set after private integration testing to exercise an authenticated cart edit and denial through the browser.

For manual browser review, keep the disposable stack running after the integration tests. In a PowerShell session, use its fixture values and run `pnpm dev`, then open the status page. Shut down the disposable stack after review.

```powershell
$env:DATABASE_URL = "postgres://twiggy_test_app:twiggy-test-runtime@127.0.0.1:55432/postgres"
$env:SUPABASE_AUTH_URL = "http://127.0.0.1:59999"
$env:SUPABASE_PUBLIC_KEY = "standalone-local-auth"
$env:WEB_ORIGIN = "http://127.0.0.1:5173"
pnpm dev
```

## Local evaluation

The [Phase 8 candidate](docs/PHASE_8_REPORT.md) reached the reviewed outcome on **40/40 supplied IDs** in a single local regression pass. **23/40** exercised every expected check. The 17 other cases left 20 expectations unobserved. All four supplemental cases passed separately. The supplied run made 103 business calls and recorded no violations, timeouts or infrastructure errors. Median elapsed time was 449 ms and p95 was 1,359 ms. Live inference was disabled. These figures measure known inputs on a local server.

With the [private inputs and disposable stack](docs/PHASE_6_REPORT.md#how-to-reproduce) available, run `pnpm run eval --target local --suite supplied --limit 40`. Use `--suite all --repeats 3` with the private supplemental file to reproduce the complete run. Each attempt uses a fresh session. Live model requests are disabled. The local driver writes its manifest and report beneath the ignored `evals/private` directory.

[Phase 7.5A–C](docs/PHASE_7_5_ABC_REPORT.md) adds separate controls for all 20 previously unobserved expectations. The original evaluation and supplemental tests are reported separately.

[Phase 7.5D–G](docs/PHASE_7_5_DEFG_REPORT.md) covers shared basket updates, consent, device checks and local regression results. See the [security review](security_best_practices_report.md) before considering external access.

For [Phase 7](docs/PHASE_7_REPORT.md), one local regression pass reached the reviewed outcomes on 40 supplied and four supplemental cases. Of those, 23 supplied and all four supplemental cases exercised every expected check.

In Phase 6 on 22 December 2026 the deterministic application reached the reviewed outcome on 40 of 40 known IDs across three repetitions. **23 of the 40 IDs exercised every expected branch.** No committed violations or timeouts were observed in 120 attempts. The mean was 2.575 business calls and 499 ms per attempt, with p50 of 431 ms and p95 of 1,150 ms. Model charges were $0. The initial development run exposed 11 failures. See the [method, fixes, per-ID results and limits](docs/PHASE_6_REPORT.md) before interpreting these figures.

## Project guide

- [Architecture](ARCHITECTURE.md) and [decision record](docs/DECISIONS.md)
- [Requirements](docs/REQUIREMENTS.md) and [implementation phases](docs/IMPLEMENTATION_PLAN.md)
- [Dataset audit](docs/DATASET_AUDIT.md) and [test strategy](docs/TEST_STRATEGY.md)
- [Current handoff](docs/PROGRESS.md), [open issues](docs/KNOWN_ISSUES.md) and [Phase 4 report](docs/PHASE_4_REPORT.md)
- Python migration reports for [4.5A–C](docs/PHASE_4_5_ABC_REPORT.md), [4.5D–F](docs/PHASE_4_5_DEF_REPORT.md), [4.5G](docs/PHASE_4_5_G_REPORT.md) and [backend cleanup](docs/PHASE_4_5_CLEANUP.md)
- Previous reports for [Phase 0](docs/PHASE_0_REPORT.md), [Phase 1](docs/PHASE_1_REPORT.md), [Phase 2](docs/PHASE_2_REPORT.md) and [Phase 3](docs/PHASE_3_REPORT.md)

The root [AGENTS.md](AGENTS.md) is the shared project rule for Codex and Gemini in Antigravity. [Antigravity’s workspace rules](https://antigravity.google/docs/rules/) automatically load this file. Open this repository root and check **Customizations → Rules** in the IDE. Keep temporary assignments in progress notes. Private reference folders and the exact master prompt archive are deliberately excluded from Git.
