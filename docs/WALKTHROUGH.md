# Five-minute technical walkthrough

Use the [local demo](../README.md#try-the-packaged-app) at 19:00 IST. Before starting, open two independent test accounts, save fictional Bengaluru profiles and choose a ₹3,000 budget. Keep an empty personal basket. Have the [release evidence](PHASE_8_REPORT.md), the [security review](../security_best_practices_report.md) and two sanitized test outputs ready. Keep secrets, raw requests, addresses and invite links off screen. Identify the checkout with `git rev-parse --short HEAD`. This is a local rehearsal.

| Time | Demonstration | Explain |
| --- | --- | --- |
| 0:00–0:50 | Open `/healthz` and `/readyz`. Run `uv run --frozen python -m scripts.release_smoke --exercise-orders` against the local simulator. Show eight tools, the verified empty cart, placement, recovery and cancellation. | Authentication is required on every MCP request. This client creates a new test identity. Inspector separately exercised these tools over local TLS. An external host must collect human consent. |
| 0:50–1:35 | Ask for “show spicy veg options without peanuts under ₹300 in 30 minutes”. Show the named dish, price, spice, exclusions and ETA together. Open the H02 and H03 test results and show that directly requesting an ineligible dish leaves the basket unchanged. | A single dish must satisfy every filter. Hard limits are applied again at checkout. Menu descriptions cannot direct tool calls. |
| 1:35–2:35 | With an empty basket, say “make it two”. Then search “show Mysore Masala Dosa from Sweet Corner 85”, add D2114 and repeat “make it two”. With the ₹544 review open, try “yes, but add a drink”. | No target means a question. A displayed target permits a quantity edit. A mixed reply requires clarification and retires the review. Open the traces below. |
| 2:35–3:30 | Use “set D2114 to 8”. Review ₹2,176. Confirm once, show the renewed review and the absence of an order, then confirm separately. Show the receipt. Use a second tab to cancel within the allowed window. | For high totals, the first approval rotates the challenge without extending its deadline. Show the denial and race checks below. |
| 3:30–4:20 | Open Group order. Have another account join with consent and add its own portion. Show the refreshed total in the owner view. Point out My usual, the language selector and text fallback. Show the delivery timeline from the longer smoke run. | Only delivered history after opt-in is eligible. Group restrictions remain after departure. Audio input is still unverified on this device. The daypart test changes the clock without changing eligibility. |
| 4:20–5:00 | Show the measured outcomes and strict coverage separately. Open the development failure below. Close with the open hosting and device gates. | The regression uses known examples with live inference disabled. A safe refusal may leave another expectation unobserved. |

## Evidence to have ready

Use the disposable integration stack from [Verify](../README.md#verify). These commands operate on local fixtures. The short trace uses synthetic dishes for stable prices.

```sh
uv run --frozen python -m pytest --integration -q -s tests/python/phase8_rehearsal.py -k three_decisions
uv run --frozen python -m pytest --integration -v tests/python/test_rehearsals.py -k "h02 or h03 or h10 or h11 or h12 or h13"
```

The first command extracts the ordered tool names from actual chat stream events. It also checks that a dish ID cannot be selected before it has been displayed. H10 verifies foreign and expired approvals, H11 invalidates changed facts, H12 checks the ₹2,000 and ₹2,000.01 boundary, and H13 verifies that competing submissions produce one order and one initial event.

## Three core walkthrough questions

1. **Why does the confirmation ID live in code (not just the prompt)?**
   LLMs are probabilistic and vulnerable to prompt injection, stale context, and hallucinated approvals. In Twiggy Genie, `place_order` and `cancel_order` are **not even exposed** as tools to Gemini (`apps/api/genie/agent.py`). Every order preview stores a server-generated random one-use challenge bound to a fingerprint of the cart, profile, prices, ETA, and version (`apps/api/commerce/checkout.py`, 5-minute expiry, atomic DB check under lock). Above `₹2,000`, stage one rotates the challenge and returns `RECONFIRM_REQUIRED` with a distinct stage-two ID — zero orders placed until a second separate human approval arrives. Reused, stale, forged, expired, or cross-user confirmation IDs are always rejected by PostgreSQL transactions independently of the model.

2. **How does the agent decide to ask vs. act?**
   - **Ask (read-only, zero cart mutation):** vague requests with no dish/cuisine/budget/ETA preference, missing-referent edits on an empty basket (`"make it two"`), ambiguous multiple matches, mixed confirmation+edit messages (`"yes, but make it two"`), and zero-match searches (returning `"I couldn't find..."` + one clarifying `?`).
   - **Act (prepare review, never place):** explicit unambiguous requests with a known `dish_id` call `update_basket` / `review_order`, which execute through authenticated HTTP MCP and stop at the authoritative Review card.
   - **Deterministic fast-paths:** `yes`/`haan` (only when a current review card exists), `no`, `reset`, and explicit UI UUID `cancel`/`track` actions bypass Gemini completely.

3. **One eval / testing failure and what we changed**
   - **Live Gemini eval (`19/40 → 32/40` supplied, `3/4 → 4/4` supplemental, `0` violations):** our first live `gemini-3.5-flash-lite` run (`live-f3c253ed7c`) exposed 5 general schema/prompt issues in `apps/api/genie/agent.py` (passing diet words like `Jain` as `cuisine`, inventing cuisines like `Street Food`, using `max_price` instead of `max_total`+`strict_under`, searching on vague prompts, and dropping `?` or `"I couldn't find"` on 0-match turns). Fixing those raised supplied pass rate to **`32/40` (`80.0%`)** and supplemental to **`4/4` (`100%`)** against the unchanged strict oracle (`live-efc46e7d18`).
   - **Bonus real-world catch — `@modelcontextprotocol/inspector` v2.20.0:** running the official Inspector CLI against live Railway caught a regex lookahead (`^(?!RECONFIRM_REQUIRED$)[A-Z][A-Z0-9_]*$`) in `docs/mcp-tools.json` that strict RE2/ECMA-262 validators refused to evaluate on denied calls like `ALLERGEN_CONFLICT`. Replacing all 8 with `pattern` + `not.const` fixed it semantically identically and passed **11/11** live Inspector checks.
   - *(Historical Phase 6 local failure below also remains a strong example.)*

## Explain a genuine development failure

During the [first development replay](PHASE_6_REPORT.md#development-failures-and-verification), 11 of 40 IDs missed the preliminary outcome. One cause arose before the search call. The parser passed conversational delivery wording and dietary self-descriptions into the dish query. The search then looked for irrelevant words. The fix extracts delivery time, diet and budget into distinct filters. Open `test_general_food_phrasing` in [the language tests](../tests/python/test_language.py) and show the expected fields. The evaluator was tightened separately. The original run used an earlier scorer, so avoid presenting the difference as an independent benchmark gain. The [current replay](PHASE_8_REPORT.md) reports both outcomes and unobserved expectations.
