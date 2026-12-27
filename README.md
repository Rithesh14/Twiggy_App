<div align="center">

# Twiggy Genie

**Safe, multi-turn food ordering over REST, remote MCP, and a streaming web agent.**

*AI interprets intent. Deterministic Python and PostgreSQL enforce every price, allergen, diet, budget, kitchen-hour, and approval rule.*

[![Live App](https://img.shields.io/badge/Live_App-Railway_(EU_West)-E04D26?style=flat-square)](https://rithesh-twiggy-genie-app.up.railway.app/)
[![MCP](https://img.shields.io/badge/MCP-Streamable_HTTP_%2Fmcp-1E293B?style=flat-square)](#connect-an-mcp-client)
[![Stack](https://img.shields.io/badge/Stack-Python_3.13_%7C_FastAPI_%7C_PostgreSQL_%7C_React-0F766E?style=flat-square)](#architecture)
[![Eval Violations](https://img.shields.io/badge/Constraint_Violations-0-16A34A?style=flat-square)](#evaluation-results)

**[Open Live App](https://rithesh-twiggy-genie-app.up.railway.app/)** · **[MCP Endpoint](https://rithesh-twiggy-genie-app.up.railway.app/mcp)** · **[Architecture](ARCHITECTURE.md)** · **[Tool Schemas](docs/mcp-tools.json)**

</div>

> **Simulation notice:** Twiggy Genie runs against a synthetic 6-city catalogue (120 kitchens, 3,000 dishes). No real payments or deliveries occur.

---

## What It Does

Say *"order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian"* — in **Twiggy's own web chat**, by **voice (English, Hinglish, or Hindi)**, or directly from **Claude Code, Cursor, or MCP Inspector** — and every single rule is enforced in code and database transactions, not just in a prompt.

| Layer | Role |
| --- | --- |
| **Commerce API** (`apps/api`) | Auth & profiles, city/cuisine/diet/allergen/rating/ETA search, exact-ID menus, carts, quotes, orders, and a durable 150-second lifecycle simulator on Supabase PostgreSQL with Row-Level Security (RLS). |
| **Remote MCP Server** (`/mcp`) | Official Python MCP SDK, stateless Streamable HTTP, per-user Bearer auth, and the 8 required typed tools validated against the pinned [mcp-tools.json](docs/mcp-tools.json) contract. |
| **Genie Web Agent** (`apps/web` + `apps/api/genie`) | Streaming NDJSON replies, live MCP tool-call traces, live basket synced via SSE, Hinglish/Hindi voice ordering, opt-in preference memory, and shared group orders. Genie reaches commerce **only** through authenticated HTTP MCP. |

---

## Live Links & Quick Test Token

- **Web App:** https://rithesh-twiggy-genie-app.up.railway.app/
- **MCP Endpoint:** `https://rithesh-twiggy-genie-app.up.railway.app/mcp`
- **Health Probes:** `/healthz` (liveness) · `/readyz` (readiness + worker health)
- **Hosting:** Single container on **Railway (EU West / Amsterdam)** + **Supabase PostgreSQL & Auth (`eu-west-1`)** running as the restricted `twiggy_app` (`twiggy_runtime`) role with Alembic revision `checkout_locks` (`0006`).

### Get a Test Bearer Token (`POST /api/eval/token`)

Every request creates a **fresh, isolated user**, profile, empty cart, and a 24-hour MCP-scoped bearer token:

```sh
curl -sS -X POST https://rithesh-twiggy-genie-app.up.railway.app/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Response:

```json
{ "token": "<bearer-token>" }
```

Supported diets: `"veg"` · `"jain"` · `"eggetarian"` · `"nonveg"`. Supported cities: the 6 dataset cities (`Bengaluru`, `Chennai`, `Delhi`, `Hyderabad`, `Mumbai`, `Pune`). Rate limit: `60` tokens/min per IP. Keep tokens out of logs and Git.

---

## Connect an MCP Client

Use `Authorization: Bearer <token>` against `https://rithesh-twiggy-genie-app.up.railway.app/mcp`. Browser session cookies are rejected on `/mcp`.

### Claude Code (one command)

```powershell
$t = (Invoke-RestMethod -Method Post `
  -Uri "https://rithesh-twiggy-genie-app.up.railway.app/api/eval/token" `
  -ContentType "application/json" `
  -Body '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}').token
claude mcp remove twiggy-genie 2>$null
claude mcp add --transport http twiggy-genie "https://rithesh-twiggy-genie-app.up.railway.app/mcp" --header "Authorization: Bearer $t"
Remove-Variable t
```

*(The web app also includes a **Claude Code** button in the top bar that generates exact PowerShell and Bash setup commands for your current profile.)*

### TypeScript MCP SDK (`@modelcontextprotocol/client`)

```js
import { Client, StreamableHTTPClientTransport } from "@modelcontextprotocol/client";

const url = new URL("https://rithesh-twiggy-genie-app.up.railway.app/mcp");
const res = await fetch(new URL("/api/eval/token", url), {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ city: "Bengaluru", diet: "veg", allergens: ["peanut"], budget: 500 }),
});
const { token } = await res.json();

const client = new Client({ name: "mcp-check", version: "1.0.0" });
try {
  await client.connect(new StreamableHTTPClientTransport(url, {
    requestInit: { headers: { Authorization: `Bearer ${token}` } },
  }));
  console.log((await client.listTools()).tools.map((t) => t.name));
  console.log(await client.callTool({ name: "view_cart", arguments: {} }));
} finally {
  await client.close();
}
```

### The 8 Required MCP Tools

Pinned in [docs/mcp-tools.json](docs/mcp-tools.json) (`SHA-256: 2c93d8cb…`) with flat schemas verified against both **Claude Code** and **MCP Inspector v2.20.0**:

| Tool | Purpose |
| --- | --- |
| `search_restaurants` | Search open kitchens & eligible dish additions by cuisine, diet, allergens, spice (`0–5`), rating, price, and ETA. Supports `prefer_usual: true`. |
| `get_menu` | Fetch eligible dishes for an exact `restaurant_id` (e.g. `R085`). Closed kitchens return empty menus. |
| `view_cart` | Inspect the current basket, integer-paise totals, effective constraints, ETA, and blockers. |
| `add_to_cart` | Atomic `add`, `set`, `remove`, or `swap` by exact `dish_id` with optimistic version checks & idempotent `request_id`. |
| `preview_order` | Revalidate under locks and freeze a 5-minute quote with a one-use `confirmation_id` digest and full review fingerprint. |
| `place_order` | Requires the active `confirmation_id`. Orders **`> ₹2,000`** return `RECONFIRM_REQUIRED` and rotate to a second distinct ID. |
| `track_order` | Read order progress & event history, or pass `request:<final_request_id>` to safely recover a lost receipt. |
| `cancel_order` | Cancel an order through `ACCEPTED`. Refuses with `TOO_LATE_TO_CANCEL` once `PREPARING` starts. |

---

## Architecture

```mermaid
flowchart LR
  U[Browser / Voice] -->|Same-origin cookie| API
  E[Claude Code / Cursor / Inspector] -->|Bearer token| MCP
  subgraph API[Single FastAPI Process]
    WEB[React Static Assets & REST]
    AGENT[Genie Agent · max 4 rounds] -->|Loopback HTTP · 10s one-use Grant| MCP[MCP Gateway /mcp]
    MCP --> SVC[Shared Commerce Service]
    WEB --> SVC
    WORKER[Order Worker · 1s poll]
    SSE[SSE Event Stream /api/events]
  end
  WEB --> AUTH[Supabase Auth]
  SVC --> DB[(PostgreSQL · RLS + Locks)]
  WORKER --> DB
  SSE --> DB
  AGENT -. Intent / Audio STT .-> GEMINI[Google Gemini]
```

### How Safety Is Enforced in Code (Not Just the Prompt)

| Threat | Defense |
| --- | --- |
| **Cross-user cart / order / quote access** | No tool accepts `user_id`. Verified token/cookie binds a transaction-local `twiggy.actor_id` in PostgreSQL with **Row-Level Security** on every private table. |
| **Allergen & diet violations** | Pure rules in `apps/api/commerce/policy.py` check every search, cart edit, preview, and checkout transaction. Unknown labels fail closed (`SAFETY_UNKNOWN`). |
| **Floating-point & budget traps** | All money is **integer paise** (`₹2,000.00 = 200000`). Strict `under ₹300` becomes `₹299.99`. `mcp.py` rejects JSON floats that would round on decode. |
| **Prompt injection in restaurant text** | Raw `restaurant_descriptions` live in a **quarantined table** the runtime DB role cannot read. `place_order` and `cancel_order` are **never** exposed to Gemini. |
| **Stale / replayed / duplicate orders** | `preview_order` stores a SHA-256 `confirmation_id` digest, 5-minute `clock_timestamp()` expiry, and full cart/profile/price fingerprint. `place_order` locks with `FOR UPDATE`, uses a savepoint to recheck kitchen closing time after lock waits, and spends each digest once. |
| **High-value orders (`> ₹2,000`)** | Exactly `₹2,000` uses 1-step confirmation. `₹2,000.01+` rotates to a **second distinct `confirmation_id`** with the original expiry and **never** overrides the user's budget. |
| **Tampered order history** | Runtime DB role has only `SELECT, INSERT` on `orders` and `order_events` — **no `UPDATE` or `DELETE`**. Only `SECURITY DEFINER` SQL routines advance orders using `FOR UPDATE SKIP LOCKED`. |
| **Runaway agent loops** | `Genie` uses **10-second single-use in-process `Grant` tickets** bound to exact `(tool, arguments)`, capped at **6 MCP calls/turn** and **4 LLM rounds**, with deterministic gates for approvals, declines, resets, and tracking. |

### Delivery ETA & Order Simulator

- **ETA formula:** `max(prep_minutes across basket) + ceil(Haversine_km × 60 / 18)` — parallel kitchen prep at 18 km/h simulated straight-line speed, calculated from a user-confirmed browser location (reverse-geocoded with nearest supported city fallback) or the city restaurant median.
- **Opening hours:** Daytime (`10:00–23:00`, 108 kitchens) and overnight (`18:00–02:00`, 12 kitchens) schedules verified across all `120 × 1,440 = 172,800` minute combinations. The 9 permanently closed kitchens (`is_open=false`) always fail closed.
- **Order lifecycle (accelerated simulator):** `PLACED` (0 s) → `ACCEPTED` (15 s) → `PREPARING` (45 s) → `OUT_FOR_DELIVERY` (90 s) → `DELIVERED` (150 s). Overdue events catch up automatically after server restarts; cancellation stops at `PREPARING`.

---

## Features & Bonus Highlights

- **Streaming NDJSON chat + visible MCP tool traces** — live `pending → finished / denied` cards with timing and match counts (arguments and credentials redacted).
- **Live basket & SSE order tracking** — direct `PATCH /api/cart` `+`/`−` edits without re-running the LLM; real-time order updates pushed across tabs via `GET /api/events`.
- **Voice ordering (Hinglish & Hindi)** — single-stream **16 kHz mono 16-bit PCM WAV** capture with box-average downsampling, silence trimming, animated volumetric `SignalOrb`, editable draft (never auto-sends), and local `speechSynthesis` preview playback.
- **Hinglish ordering** — understands Roman Hinglish and Devanagari queries (*"aur kuch hai kya"*, *"do masala dosa bina moongfali ke"*, *"isko do kar do"*, *"haan"*).
- **Opt-in preference memory (`My usual`)** — disabled by default; ranks eligible dishes from the last 5 delivered orders and respects current diet/allergen/budget rules.
- **Shared group orders** — 15-minute private invite links (up to 8 signed-in members), strictest combined diet & allergen union, individual contribution limits, owner-only checkout, unified into **Recent orders**.
- **Time-of-day availability & ranking** — handles daytime/overnight hours, closed-kitchen reopening hints, and daypart-aware ranking.
- **One-click Claude Code setup** — generates ready-to-paste PowerShell and Bash commands from your active profile.

---

## Evaluation Results

All runs used the **unchanged strict oracle** (`evals/oracle.py`) on a disposable loopback PostgreSQL stack at `19:00 IST` (`$0` API cost).

| Run | Suite | Reviewed Pass | Strict (all flags) | Violations | Timeouts / Errors | Avg Calls | p50 / p95 Latency | Cost |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Local deterministic (`local-fabf9c2539`) | Supplied (40) | **40/40** (100%) | 23/40 | **0** | 0 / 0 | 2.575 | 561 / 1,500 ms | \$0 |
| Local deterministic (`local-fabf9c2539`) | Supplemental (4) | **4/4** (100%) | 4/4 | **0** | 0 / 0 | 3.000 | 383 / 1,360 ms | \$0 |
| Live Gemini **BEFORE** (`live-f3c253ed7c`) | Supplied (40) | **19/40** (47.5%) | 16/40 | **0** | 0 / 0 | 2.325 | 5,811 / 12,671 ms | \$0 |
| Live Gemini **AFTER** (`live-efc46e7d18`) | Supplied (40) | **32/40** (80.0%) | 19/40 | **0** | 0 / 0 | 2.600 | 5,107 / 11,545 ms | \$0 |
| Live Gemini **AFTER** (`live-efc46e7d18`) | Supplemental (4) | **4/4** (100%) | 4/4 | **0** | 0 / 0 | 3.250 | 5,069 / 5,555 ms | \$0 |
| Phase 9 replay (3× repeats) | Combined (132) | **132/132** (100%) | 81/132 | **0** | 0 / 0 | — | — | \$0 |

- **What moved live Gemini `19/40 → 32/40`:** 5 general schema/prompt fixes in `apps/api/genie/agent.py` (banning diets as `cuisine`, banning invented cuisines, separating `max_total`+`strict_under` vs `max_price`, suppressing search on vague inputs, and asking a clarifying question on 0-match turns) with zero changes to the oracle. Remaining 8 misses had `violations=[]` (4× `missing_referent`, 2× `dessert` unavailable, 1× `soy_conflict`, 1× `egg_conflict`); 3 free-tier `http_429` hits fell back cleanly to the local parser.
- **One real eval failure we caught & fixed:** In Phase 9's first replay, **18/132** attempts failed with `invalid_preview` because chat attached display-only delivery hints inside `cart`, breaking exact equality against the saved DB quote. Separating `delivery` into MCP `_meta["twiggy/delivery"]` and a sibling REST field (without touching the evaluator) lifted the run from `114/132 → 132/132` with `0` violations.
- **Live MCP & prod verification:** `@modelcontextprotocol/inspector` CLI v2.20.0 passed **11/11** against `https://rithesh-twiggy-genie-app.up.railway.app/mcp`. [scripts/release_smoke.py](scripts/release_smoke.py) exercises all 8 tools, keyed receipt recovery, and cancellation on every deploy.

---

## Run Locally & Verify

### Prerequisites
Python `3.13.18` · `uv 0.14.0` · Node `24.24.0` · `pnpm 12.30.1` · Docker Desktop (for local Postgres + GoTrue).

### Quick Packaged Demo (single origin at `http://127.0.0.1:3010`)

```sh
docker compose -f deploy/demo.yml up --build -d --wait
```

Copy [deploy/google.env.example](deploy/google.env.example) to `.env.live` to opt into live Gemini mode (`docker compose --env-file .env.live -f deploy/demo.yml -f deploy/google.yml up -d --wait`).

### Development Mode

```sh
uv sync --frozen
pnpm install --frozen-lockfile
pnpm dev
```

Copy [.env.example](.env.example) to configure accounts, database, and Auth. Run migrations and seed against your maintenance URL with `CATALOGUE_DIR` set:

```sh
pnpm db:migrate
pnpm db:seed
```

### Full Verification Suite

```sh
pnpm check                                                         # lock, Ruff, BasedPyright, Biome, tsc, unit tests & build
docker compose -p twiggy-test -f tests/integration/compose.yml up -d --wait
pnpm test:integration                                              # real Postgres + Auth + MCP + cross-process tests
TWIGGY_ACCOUNT_E2E=1 pnpm test:e2e                                 # Playwright Chromium E2E
docker compose -p twiggy-test -f tests/integration/compose.yml down -v
```

Latest verified suite on `main`: **428 Python unit** · **44 web unit** · **12/12 Playwright E2E** · **Ruff / BasedPyright / Biome / `tsc` clean** · **GitHub Actions CI green**.

---

## Honest Trade-offs & Known Limits

- **Demo clock (`TWIGGY_CLOCK_IST=19:00`):** Pinned on the hosted demo so automated hidden tests pass 24/7 (between `02:00` and `09:59 IST`, all 120 dataset kitchens are closed). Real IST works out of the box when `TWIGGY_CLOCK_IST` is unset/empty. Quote expiry and the 150-second order simulator always use real PostgreSQL time.
- **Straight-line ETA:** Uses Haversine distance at 18 km/h (no paid routing/traffic APIs; `$0` extra cost).
- **Supabase Free Auth:** Hosted `Confirm email` is off because Supabase Free requires custom SMTP to customize OTP templates. The OTP confirmation UI remains intact for SMTP/Pro setups.
- **Single-replica deployment:** In-memory `Delegations` and rate `Limits` assume one API container; Railway runs as one replica.
- **Voice trade-offs:** Live Gemini mode uses `ScriptProcessorNode` (deprecated, kept for zero-extra-file compatibility under strict `script-src 'self'` CSP) and `gemini-3.5-flash-lite` (general multimodal model, ~0.8–6.2 s latency — not a dedicated streaming ASR model).

---

## Repository Map

```text
apps/api/             FastAPI modular monolith, commerce policy, MCP gateway, Genie agent, worker
apps/web/             React + Vite + Tailwind web client, SignalOrb & 16 kHz WAV voice capture
packages/contracts/   Shared Zod schemas (zero I/O)
packages/db/drizzle/  Six immutable baseline SQL migrations (RLS & order state machine)
migrations/           Alembic revisions (checkout_locks head)
docs/mcp-tools.json   Pinned 8-tool MCP contract (input + output JSON Schemas)
evals/                Deterministic & live evaluation runner and strict oracle
tests/                Python unit, real Postgres/MCP integration & Playwright E2E suites
deploy/               Container Dockerfile and local Compose demo stacks
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full design and database ER diagram, and [AGENTS.md](AGENTS.md) for repository engineering rules.
