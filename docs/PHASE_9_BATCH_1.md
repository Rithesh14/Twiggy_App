# Phase 9 · Batch 1 · local verification

27 December 2026. Reviewed against local base `d8bbc8b`. This batch covers 9A, 9B and 9C. The checkout concurrency and simulator work remains in Batch 2.

## Implemented behaviour

| Area | Result |
| --- | --- |
| Delivery profile | The profile offers a one-time browser position after an address and city are present. The user must confirm and save. Changing the destination invalidates an outstanding request. Permission failure and poor accuracy leave the city estimate available. The profile can revert to a city estimate without editing the address. |
| Estimate | The shared Python calculation uses full-precision Haversine kilometres, rounds travel up at 18 km/h and adds the longest dish prep once. A profile change rechecks basket ETA limits. A single dish's preparation is insufficient to display the travel component when other items may take longer. |
| Availability | The parser handles overnight periods, opening inclusive and closing exclusive. A hard source closure always wins. Ambiguous intervals fail validation. Chat discloses the server clock, removes expired menu choices and can report the next scheduled opening through authenticated HTTP MCP. |
| Compatibility | No new dependency, SQL migration or public MCP schema change. No maps, traffic or geocoding provider. No changes to the evaluation identity or quote and order clocks. |

## Evidence

The local test stack used `docker compose -p twiggy-batch1-test -f tests/integration/compose.yml up -d --wait --pull never`. Only the disposable loopback PostgreSQL and Auth fixtures were used. Verification used the frozen Python environment, installed project tools and the original catalogue, with `GENIE_LIVE=false`.

| Command | Observed result |
| --- | --- |
| `pnpm.cmd check` | Passed. Ruff and strict type checks passed. 381 Python unit and 37 web tests passed. Both archives built. |
| `pnpm.cmd test:integration` | 181 passed in 255.97 seconds against the disposable stack, including location changes, REST, authenticated MCP, shared state, preview invalidation and worker tests. |
| `pnpm.cmd test:e2e --workers=2` | 12 passed in 35.9 seconds. The profile and chat scenarios include consent, saved location removal, poor accuracy, denied access, late callbacks, timeout, 360 px layout and checking all displayed ETAs against a deadline. |
| `pnpm.cmd exec playwright test -c .local/phase9/playwright.config.ts` | One additional local-only browser check passed. With an empty clock override the API matched the independently formatted Asia/Kolkata time. Inspected the confirmation flow, 1280 px chat and 360 px mobile view using a synthetic delivery point. This temporary configuration and its screenshots are outside Git. |
| `uv run --frozen python -m pytest -q --tb=short --integration -W error tests/python/test_delivery.py tests/python/test_policy.py` | 38 passed including a 2.99 to 3.01 km move that preserved the basket, changed its ETA from 30 to 31 minutes and invalidated its earlier approval. Two processes on the same database also verified menu expiry at 02:00 IST. |
| `docker compose -f deploy/demo.yml config --format json` with local test environment files | The resolved API clock was 19:00 when unset, 02:00 with an explicit override and empty in current-time mode. Only the clock field was inspected. |
| `git diff --check` | No whitespace errors. |

An independent in-memory Python check read the pinned JSON and CSV and used the spherical law of cosines to verify ETA results against the application. At 19:00 IST with empty, unrestricted baskets and city medians, all 120 menus and 3,000 single-dish proposals agreed. There were 2,775 eligible previews and 225 denials for closed kitchens. 248 options qualified within 25 minutes and 537 within 30 minutes. A modular-time check agreed with all 172,800 restaurant and minute combinations. These are local policy checks, not live model evidence.

## Corrections during verification

- Initial tests reproduced the missing location control, the disabled response policy, the rejected city reset, the absent clock and unsafe handling of malformed or equal-endpoint hours.
- Static checks caught insufficient typing for cached offers and an MCP argument name collision. Four Python regressions used older responses without display metadata. The presenter now tolerates missing labels while commerce continues to require valid schedules.
- An initial browser run had 13 passes and two failures. The old ETA matcher expected the previous wording. The expanded suite also exceeded the number of registrations supported per minute and a group signup timed out. Delivery steps now reuse authenticated test sessions, and the deadline assertion checks every visible offer. No application rate limits were changed.
- The local Playwright CLI did not accept the optional screenshot flag. Browser verification used the project command without that flag.
- The sandbox could not access the Docker socket, some tool caches or the built archive. The local checks were rerun with approved access. PowerShell used the installed `pnpm.cmd` entry point. Playwright printed a Node colour-setting warning. After verification, `docker compose -p twiggy-batch1-test -f tests/integration/compose.yml down` removed the two dedicated fixture containers and their network.

## Package and limits

The release archive is `dist/twiggy-release.zip` with SHA-256 `07d46393ef3192693fafad784801d1ec8fca1ba3a266782ee36d4b2535ea9456`. A separate archive read verified its integrity, the new availability module and six original SQL sources. The unchanged public MCP schema has SHA-256 `2c93d8cb6583349ba1e66e1d43ce804efae3a8b914a24d4f59a9fc5e189a2130`.

**Not executed** — physical GPS, microphone use, live inference, paid requests, remote database tests or deployment. Browser coordinates were simulated. Address-to-coordinate lookup and traffic estimates are unavailable. See [known issues](KNOWN_ISSUES.md).
