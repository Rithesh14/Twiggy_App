# Phase 8 · Third audit review

23 December 2026 · Local simulation · Hands-on review

## Findings and corrections

Before changing code, I compared the previous running demo with its archive and source. All 56 files matched. The archive SHA-256 was `e2a3b243a991924c4e5c6a5e0dfa9199980ad726dcf6aabcd01fd6fb97d3306c`. The homepage, both assets, readiness and health returned 200. Unauthenticated MCP returned 401 with a Bearer challenge. These checks support the specific deployment claims. A finite test run cannot establish a complete absence of regressions or schema mismatches.

| Request or condition | Reproduced behavior | Current behavior |
| --- | --- | --- |
| Mujhe soy nahi chalega | Excluded soy but searched for “chalega” | Retains the exclusion and searches without that stray word. A following dish name stays in the request. |
| Main veg hoon, kuch sasta dikhao | Searched for “sasta” | Keeps the diet for subsequent turns, asks for the spend limit and waits for the shopper. |
| Sabse sasta dosa | Searched for the complete phrase | Searches for dosa and sorts eligible results by price. No automatic cart change. |
| Actually I am Jain | Asked for clarification | Accepts the supported diet declaration. Combined action and consent prompts remain guarded. |
| Repeated menu rows | One ID could take several numbered positions | Identical rows collapse. Conflicting rows stop selection and request a fresh search. |
| Offline MCP | The JSON revision lagged the database row. The cart version was missing on some paths. | The failure records the next revision and uses the latest verified cart version if available. Failed cart reads cannot establish a new version. The database revision already governed snapshots. |
| Group session expired | A 401 response could return a second-review body as a result | The client ends response processing on 401. No server-side order bypass was demonstrated. |
| Temporary group refresh outage | The review disappeared | The review stays visible with writes disabled. Reconnection must revalidate the quote, contents and expiry. A changed or inaccessible group invalidates it. |
| Location estimate | Omitted coordinates and a remote supplied point had identical notices | A new response header distinguishes the adjustment on save. The existing estimated source stays intact. Profile metadata is separate from the JSON fields. Tests exercise 39, 41, 99 and 101 km. |

[Language normalization](../apps/api/genie/hinglish.py) also covers localized search reset, order status, service interruption and singular basket wording. The [account panel](../apps/web/src/account/AccountPanel.tsx) retains the typed location notices and puts the heading first. A history update blocked by a concurrent turn now has a specific retry message.

### Qualifications to the audit

- The [probe](../tests/python/phase6_probe.py) imports `Grant` from `apps.api.delegation`. That dependency lets the isolated test process observe accepted requests. The service does not import the evaluator. The probe writes field names and temporary value digests. It stays outside the release ZIP.
- [Digest normalization](../evals/evidence.py) deliberately treats 1 and 1.0 as equal. Direct checks distinguished numeric 1 from the string “1” and boolean true, and rejected NaN and infinity. Missing or mixed legacy scores remain unknown in summaries.
- [Refusal scoring](../evals/oracle.py) now accepts contract-valid page sizes, excludes cursors and requires a direct refusal in supported wording. Tests cover negated and contradictory English phrasing and a Hinglish refusal. A refusal still needs a matching successful search with zero results. This is a limited wording check.
- The review identity is a legitimate polling dependency. The updated group request tracks that ID explicitly. A test confirms that an externally replaced quote becomes unusable.
- The existing single-process grants, per-peer limiter, trusted proxy configuration, pool limits and Host validation reflect the local configuration. There was no evidence for public load tuning or weakening health endpoint checks. Minimum total and sorting remain controller operations on eligible results. The published MCP schema and six migrations are unchanged by this round.
- An AST comparison confirmed the optional Google class is unchanged from `7b65ecf`. It handles a short search fragment with a 256-token output cap. The Python controller owns conversation and invokes authenticated HTTP MCP. No new external history transfer or model tool authority was introduced. Local results cannot establish live provider quality.

## Execution evidence

The initial focused tests produced eight unit failures. HTTP reproductions exposed the budget and location issues and the stale offline revision. A direct database assertion confirmed that an unexpected error already released both active turn and lease. The new group client test reproduced the 401 handling issue. The first combined Chromium run passed twelve tests and timed out in two signup flows before checkout. The snapshot showed the signup rate limit. Isolating the boundary suite and sharing the memory test's account resolved the test setup issue without changing production limits.

| Final command | Observed outcome |
| --- | --- |
| `pnpm check` | Frozen uv and Ruff checks, strict Python types, Biome, TypeScript and builds passed. 297 Python unit tests and 28 web tests passed. |
| `pnpm test:integration` | 172 passed in the full run. One additional HTTP test was added afterward. |
| `uv run --frozen python -m pytest --integration -q -W error --tb=short tests/python/test_round_three.py` | 20 passed, including the additional chat denial test. It injects the actual MCP error message at the client boundary because PostgreSQL rejects inconsistent food labels on insertion. This gives 173 distinct passing integration tests across both runs. |
| `pnpm test:e2e` | 11 Chromium tests passed. Coverage includes a simulated group outage, disabled checkout, successful revalidation and a memory 409. Voice APIs are simulated. |
| `uv run --frozen python -m pytest --integration -q -s -W error --tb=short tests/python/phase8_browser.py` | Two additional Chromium tests passed using the disposable shop fixture. ₹2,000 required one confirmation. At ₹2,000.01 the first approval displayed another review, and only the second completed the simulated order. The launcher itself is excluded from the count. |
| `pnpm run eval --target local --suite all --limit 40` | Supplied 40/40 and supplemental 4/4 reached the reviewed outcome. The original wording metric was 24/40 and 4/4. Strict coverage was 23/40 and 4/4. The report recorded 104 and 12 tool calls respectively, with no recorded violations, timeouts or infrastructure errors. |

**511 distinct passing tests** across the Python, web, integration and Chromium suites. The 44 scenarios are reported separately. Seventeen supplied cases did not exercise every expected behavior. The reviewed metric includes valid refusals. No original cases, expectations or private inputs were edited.

## Local release

The final `dist/twiggy-release.zip` SHA-256 is `a6bdcad2badece9976b668631dc018b5f60bfd9bc9c53cecde83f837d5a86225`. Repeated builds produced this digest. `docker compose -f deploy/demo.yml build setup` built the image. `docker compose -f deploy/demo.yml up --no-deps -d --force-recreate --wait api` replaced the local app only. Database and sign-in IDs were unchanged.

All 56 files matched between the source or web build, ZIP and running container. GET `/`, `/healthz`, `/readyz` and both assets returned 200 with `nosniff` and `DENY`. Unauthenticated POST `/mcp` returned 401 with a Bearer challenge. `docker compose -p twiggy-phase45 -f tests/integration/compose.yml down` removed the disposable services. The [demo](http://127.0.0.1:3010) stayed healthy with live inference disabled and the clock set to 19:00 IST.

**Not executed** — live model inference, physical audio, hosted database work, public deployment, CI, load testing or a Git push.
