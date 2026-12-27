# Twiggy Genie

Twiggy Genie is a food ordering simulation with a Python/FastAPI commerce backend, a remote Streamable HTTP MCP server (`/mcp` with eight typed tools), and **Genie**, a React web agent that communicates with commerce solely through authenticated HTTP MCP. No real payments or deliveries occur.

## Audited release candidate (awaiting Supabase migration)

[Phase 9 verification](docs/PHASE_9_BATCH_4.md) covers delivery estimates, kitchen hours, checkout concurrency and simulator recovery, plus our post-audit SSE payload guard in `apps/web/src/genie/Genie.tsx`. **Existing installations (including hosted Supabase) must apply Alembic head `checkout_locks` (`migrations/versions/0006_checkout_locks.py`) before deploying this build**, because `/readyz` checks `twiggy.lock_kitchen(text)` execute privilege. Local demo setup runs migrations automatically. See the [release runbook](docs/RELEASE.md) before updating an existing installation.

- **Candidate release hashes:** `dist/twiggy-release.zip` SHA-256 `0a2f093f5f9940e1cdb063a1458988a478799e8d322d93425e1b37dbccbe5f65` · `dist/twiggy-api.zip` SHA-256 `ea614b93e2e626266b886a2068d035e2687b71af324f788d9adc661f2d6bf75c` · `docs/mcp-tools.json` SHA-256 `2c93d8cb6583349ba1e66e1d43ce804efae3a8b914a24d4f59a9fc5e189a2130`.
- **Candidate assets:** `index-DTbDo6TJ.js` · `index-PIHO_HkC.css`.

## Current hosted deployment (previous release `d8bbc8b`)

- **Web app:** https://rithesh-twiggy-genie-app.up.railway.app/
- **MCP endpoint (Streamable HTTP + Bearer auth):** `https://rithesh-twiggy-genie-app.up.railway.app/mcp`
- **Hosting:** Single container on **Railway (EU West / Amsterdam)** + **Supabase PostgreSQL & Auth (`eu-west-1`)** using the restricted `twiggy_app` (`twiggy_runtime`) role with row-level security.
- **Simulation clock** — The Docker demo defaults to `TWIGGY_CLOCK_IST=19:00` for repeatable evaluation. Source closures still apply. With current IST, no kitchens are scheduled between 02:00 and 10:00.
- **Free-tier auth note:** Supabase `Confirm email` is turned **OFF** on the hosted free tier (Supabase Free requires custom SMTP to edit email templates for `{{ .Token }}` OTP codes). The `Confirm email` OTP UI remains intact in `apps/web/src/account/AccountPanel.tsx` for custom SMTP / Pro environments.
- **Release hashes:** `dist/twiggy-release.zip` SHA-256 `273dfe07ee43b78c0bb5abaac37bc4aefc094e2218644f11c92f81e214c1e3d7` · `docs/mcp-tools.json` SHA-256 `2c93d8cb6583349ba1e66e1d43ce804efae3a8b914a24d4f59a9fc5e189a2130`.
- **Cold-start note:** Railway's free tier may sleep after idle inactivity, causing a brief wake-up delay on the first request.

### Quick test token & MCP check (hosted)

```sh
curl -sS -X POST https://rithesh-twiggy-genie-app.up.railway.app/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Pass the returned `token` as `Authorization: Bearer <token>` to `https://rithesh-twiggy-genie-app.up.railway.app/mcp` (works with MCP Inspector, Cursor, Claude Desktop, and the official TypeScript/Python MCP SDKs). Never commit or share live tokens.

## Try the packaged app (local)

The [local delivery candidate](docs/PHASE_9_BATCH_4.md) runs on a single origin. The quickest path on this Windows workstation uses Docker Desktop, the existing `dist/twiggy-release.zip` and the original catalogue. Run from the project root. For a new checkout, [build first](#build-and-rollback) and set `CATALOGUE_DIR` to the absolute folder containing the original restaurant and dish files.

```powershell
docker compose -f deploy/demo.yml up --build -d --wait
```

Open [Twiggy Genie](http://127.0.0.1:3010). Create a **test account** with a made-up email and a unique test password with at least 5 letters, 2 numbers and 1 symbol (up to 72 bytes). The local Auth service automatically confirms it. Use a fictional address, Bengaluru, a vegetarian diet and ₹3,000. Save the profile and try “show Mysore Masala Dosa from Sweet Corner 85”. Add D2114, then say “make it two”. Review the ₹544 total. Approval and cancellation affect the simulator only.

The demo fixes availability at 19:00 IST. PostgreSQL keeps its own Docker volume across restarts. No provider key is needed for **Local search**. Stop the demo without deleting accounts or orders with `docker compose -f deploy/demo.yml down`. Keep this loopback-only setup separate from hosting and the disposable test database.

### Optional Google search

Keep the key out of chat, browser code, Git and terminal history. Copy [the blank template](deploy/google.env.example) to `.env.live` at the repository root and fill in `GENIE_GOOGLE_MODEL` and `GENIE_GOOGLE_KEY` in your editor. Use an approved model and check the project's billing limits first. Only the explicit overlay enables Google. Each eligible search may send a short phrase and incur usage. Leave personal information out of messages. The model can narrow search wording. It cannot approve purchases or replace the deterministic commerce rules.

```powershell
docker compose --env-file .env.live -f deploy/demo.yml -f deploy/google.yml up -d --wait
```

The signed-in screen shows **Gemini live** / **Gemini ready** (or **Local fallback · rate limit** / **Local mode**) to reflect the active mode. The bounded Gemini tool-calling agent (`apps/api/genie/agent.py`) may invoke read, cart-update, review, and track tools over authenticated HTTP MCP — `place_order` and `cancel_order` are **never** exposed to the model. Keep Docker inspection output private, as local administrators can see container environment variables. Return to local mode by running the first command again. The application never sends a request merely because the key file exists.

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

The migration command runs Alembic upgrade and checks for schema drift. On first use the baseline verifies the six SQL sources, then adopts a complete Drizzle history or initializes a fresh database. A fresh Alembic installation has no Drizzle journal. Never run Drizzle migrations on it. Revisions progress from `phase4` (`0001`) → `genie` (`0002`, three owner-scoped tables and committed change events) → `extras` (`0003`, opt-in memory and group baskets) → `optional_budget` (`0004`) → `user_names` (`0005`) → `checkout_locks` (`0006`, a restricted kitchen locking function). Run `pnpm db:migrate` before using a previous development database. The API never migrates on startup. Review [maintenance and recovery](docs/PHASE_4_5_ABC_REPORT.md) before modifying an existing database.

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

### Delivery setup

Enter your address and city. The default ETA uses an approximate point derived from the city's restaurants. If you are at the delivery address, select **Use my current location**, grant permission, confirm the point and save the profile. **Use city estimate** followed by **Save profile** removes a saved delivery point from the profile. Changing city or address discards the proposed point. An estimate uses straight-line distance and simulated speed. It does not include road routing or traffic.

The demo defaults to 19:00 IST. To use current IST with `deploy/demo.yml`, set an explicitly empty `TWIGGY_CLOCK_IST=` in the local Compose environment file. A valid `HH:MM` value fixes the simulation at that time. For the standalone API, leaving the setting unset also selects current IST. The app shows the active clock. Orders already placed follow the independent accelerated simulator.

### Requests

Sign in through the web app and save a delivery profile first. Requests use the HttpOnly session cookie. Browser writes require the configured Origin and JSON. Carts use a single kitchen and zero fees. Source closures override hours. Delivery uses the saved point or a city estimate. Travel takes `ceil(unrounded Haversine km × 60 / 18)` minutes, plus the longest preparation time. The service uses integer paise internally and INR on the wire.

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

The built-in parser supports bounded English, Roman Hindi, and Devanagari requests including “haan”. With `GENIE_LIVE=true` and server-side `GENIE_GOOGLE_MODEL` + `GENIE_GOOGLE_KEY`, Genie runs the bounded conversational Gemini agent (`apps/api/genie/agent.py`) over authenticated HTTP MCP with deterministic approval, `cancel <uuid>`/`track <uuid>` bypass, `My usual` safety nets, PII redaction, and graceful local fallback on provider errors or free-tier `429` limits. Keep `GENIE_LIVE=false` unless live use is authorized. Keep provider credentials server-side.

### Preferences, voice and group orders

- **My usual** starts off. Enable suggestions, then choose **Show my usual**. Genie ranks dishes from the five most recent deliveries by frequency and recency and checks them against current restrictions and prices. Choose an item to get a fresh review. Clearing history or disabling suggestions excludes earlier deliveries from recommendations and keeps order receipts.
- **Voice input** requires an empty draft. Choose **English (India)**, **Hinglish** (mapped to `en-IN`), **हिन्दी (भारत)**, **English (US)**, or **English (UK)**, then click the microphone button (`20s` max capture). `apps/web/src/genie/Voice.tsx` checks `SpeechRecognition.available({ langs, processLocally: true })`: when an on-device pack is installed, it uses low-latency local speech (`processLocally = true`, audio stays on device); when `"downloadable"`, it stays immediately usable via browser cloud speech (`processLocally = false`, disclosed below the composer) and offers a one-click **Faster on-device** installer (`SpeechRecognition.install`). Check the editable draft before sending — speech never auto-submits. **Read preview** uses a local `speechSynthesis` voice only (English or Hindi); **Mute** stops playback. Twiggy stores no audio. Physical microphone capture and speaker output still require manual testing on your device.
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
5. **Original ETA.** A signed-in owner can read `GET /api/orders/{order_id}/estimate`. The original estimate stays available after cancellation or delivery. Older orders have the total only. New receipts also show the slowest dish's prep and rounded travel minutes. Reopening a receipt never recalculates it from a new address or menu.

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

## Evaluation results & live verification

The table below records earlier runs. See the [Phase 9 report](docs/PHASE_9_BATCH_4.md) for the current local candidate and its separate deterministic checks.

All evaluations ran against the unchanged strict oracle (`evals/oracle.py`) on a disposable loopback PostgreSQL stack at `19:00 IST`. The live Gemini runs used `gemini-3.5-flash-lite` on the **free tier** (`$0`).

| Run | Suite | Passed | Strict (all flags) | Violations | Timeouts / Errors | Avg Calls | Latency p50 / p95 | Tokens (in / out / thought) | Fallbacks | Cost |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| Local deterministic (`local-fabf9c2539`) | Supplied (40) | **40/40** (100%) | 23/40 | **0** | 0 / 0 | 2.575 | 560.73 / 1,499.86 ms | 0 / 0 / 0 | 0 | \$0 |
| Local deterministic (`local-fabf9c2539`) | Supplemental (4) | **4/4** (100%) | 4/4 | **0** | 0 / 0 | 3.000 | 382.56 / 1,359.66 ms | 0 / 0 / 0 | 0 | \$0 |
| Live Gemini BEFORE (`live-f3c253ed7c`) | Supplied (40) | **19/40** (47.5%) | 16/40 | **0** | 0 / 0 | 2.325 | 5,810.85 / 12,671.24 ms | 224,560 / 2,459 / 3,255 | 0 | \$0 (free tier) |
| Live Gemini BEFORE (`live-f3c253ed7c`) | Supplemental (4) | **3/4** (75.0%) | 3/4 | **0** | 0 / 0 | 1.750 | 3,101.59 / 5,237.06 ms | 19,101 / 300 / 0 | 0 | \$0 (free tier) |
| Live Gemini AFTER (`live-efc46e7d18`) | Supplied (40) | **32/40** (80.0%) | 19/40 | **0** | 0 / 0 | 2.600 | 5,106.60 / 11,544.86 ms | 235,749 / 2,331 / 3,483 | 2 (`http_429`) | \$0 (free tier) |
| Live Gemini AFTER (`live-efc46e7d18`) | Supplemental (4) | **4/4** (100%) | 4/4 | **0** | 0 / 0 | 3.250 | 5,068.60 / 5,555.45 ms | 24,923 / 255 / 0 | 1 (`http_429`) | \$0 (free tier) |

- **Remaining 8 misses on `live-efc46e7d18`** (all `violations=[]`, zero unsafe writes): 4× `missing_referent`, 2× `dessert` unavailable, 1× `soy_conflict`, 1× `egg_conflict`. Pure live Gemini turns passed **30/38** supplied and **3/3** supplemental (the other 3 hits were free-tier `http_429` that fell back gracefully to the local deterministic parser).
- **What moved `19/40 → 32/40`:** fixing 5 general schema/prompt issues in `apps/api/genie/agent.py` (forbidding diets as `cuisine`, forbidding invented cuisines, distinguishing `max_total`+`strict_under` vs `max_price`, suppressing search on vague requests, and requiring `"I couldn't find"` + a clarifying `?` on 0-match turns) without changing `evals/oracle.py`.
- **Hosted Railway + Supabase verification (25 December 2026):**
  - **Official `@modelcontextprotocol/inspector` CLI v2.20.0** against `https://rithesh-twiggy-genie-app.up.railway.app/mcp`: **11/11 passed**, including exact byte-for-byte schema match and error-schema validation on `ALLERGEN_CONFLICT` and `CONFIRMATION_INVALID` (fixed lookahead regex incompatible with RE2/ECMA-262 validators).
  - **External TypeScript `@modelcontextprotocol/client` & Python `scripts/release_smoke.py --exercise-orders --wait-delivery`**: all 8 tools, `PLACED → CANCELLED`, and 5-event `PLACED → DELIVERED` passed over HTTPS.
  - **Deep M1–M5 prod suite (`34/34`), Auth/Cookie/2-account Group/150s SSE (`5/5` events, `0` errors), and EU West latency check:** switching Railway to **EU West (Amsterdam)** reduced `view_cart` from `2,937 ms` → **`648 ms`**, `search_restaurants` from `3,205 ms` → **`701 ms`**, and transient `409` retries from `10` → **`0`**.
  - **Live Gemini UI & adversarial audit (Playwright Chromium, `1280×800` & `360×740`):** off-topic redirect, ambiguous `"make it two"`, prompt-injection refusal, Hinglish (`22` matches), English reply after Hinglish, `Add → Read preview → Place → Cancel` (`Recent orders` stays open), `My usual` (disabled & cancelled-only), `Group order` + `Copy link` rotation all passed.
- **Note on latest verification:** Release ZIP `273dfe07…` (live Railway deployment `c3fd59a1-f014-416e-adc3-47d7369ceecb`) routes **Hinglish** voice input through `hi-IN` (so Chrome does not drop Hindi words like `"hai kya khane ko"`) + `toHinglish()` in `apps/web/src/genie/hinglish.ts` (food/order/English loanword dictionary + schwa-aware Devanagari→Roman conversion), allows low-latency on-device `hi-IN` SODA with a manual `"Use browser speech"` / `"Use on-device"` toggle, trims `STOP_GRACE_MS` `450 → 180 ms`, and gives the WebGL2 `SignalOrb` live ChatGPT-style radial wobble during `listening` driven by best-effort `AudioContext`/`AnalyserNode` mic RMS (started after `r.start()`, cleaned up on stop/cancel/unmount) with `speechTick` word-burst fallback, on top of the `veg_type: "egg"` amber oval icon fix. Passed `pnpm format:check`, `pnpm lint`, `pnpm typecheck`, **37 web**, `pnpm build`, **12/12** Playwright E2E (`TWIGGY_ACCOUNT_E2E=1`, `CATALOGUE_DIR`), and live Railway `release_smoke.py --exercise-orders`. Prior `pnpm check` (**369 Python unit**), `178/178` integration (`0ae0b3e`), local eval `local-739af159fb`, and CI run [`52084408487`](https://github.com/Rithesh14/Twiggy_App/actions/runs/52084408487) (`de43072`) passed. Live Gemini evals (`live-efc46e7d18` above) were not re-run after these frontend-only changes (see [PROGRESS.md](docs/PROGRESS.md)).

## Local evaluation (historical Phase 6–8 baseline)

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
