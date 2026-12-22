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

## Explain a genuine development failure

During the [first development replay](PHASE_6_REPORT.md#development-failures-and-verification), 11 of 40 IDs missed the preliminary outcome. One cause arose before the search call. The parser passed conversational delivery wording and dietary self-descriptions into the dish query. The search then looked for irrelevant words. The fix extracts delivery time, diet and budget into distinct filters. Open `test_general_food_phrasing` in [the language tests](../tests/python/test_language.py) and show the expected fields. The evaluator was tightened separately. The original run used an earlier scorer, so avoid presenting the difference as an independent benchmark gain. The [current replay](PHASE_8_REPORT.md) reports both outcomes and unobserved expectations.
