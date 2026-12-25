# Phase 8 follow-up to the external audit

Reviewed 23 December 2026 against the working tree, Git baseline `7b65ecf`, the local demo configuration, the pinned tool definitions and the original local menu. The attachment reported a source review. It contained no provider responses, timings from a reproduction, image identifiers or database observations. The results below separate code findings from runtime evidence.

## What explains the transcript

| Claim | Evidence and judgment |
| --- | --- |
| The model controls conversation and calls MCP | **False for this app.** [The parser](../apps/api/genie/language.py) optionally sends a short food phrase. [The controller](../apps/api/genie/controller.py) dispatches actions, asks questions and produces replies. [Tools](../apps/api/genie/client.py) uses authenticated loopback HTTP MCP. The current demo returned `GENIE_LIVE=false` and `TWIGGY_CLOCK_IST=19:00`. That observation applies to the inspected container only. |
| All failed turns are model failures | **Unsupported.** Greetings, selections and quantified edits normally run locally. Some Hinglish requests translate before search. The parser recognizes several uses of “instead” and “actually”. They are not universally rejected. Multiple clear failures were reproduced with the model disabled. |
| The transcript proves a mix of builds | **Unproven.** `git grep` against the baseline found both the older kitchen ranking wording and “Ek hi dish ke” there. The price range reply was added later. One intermediate build can contain both. Prior sticky language selection was removed before this review. |
| The ETA field combines two values | **False.** [Cart review](../apps/api/commerce/cart.py) adds maximum prep to rounded-up travel at 18 km/h. A [previous aggregate check](PHASE_8_HANDS_ON.md#dialogue-replay) found a remote point consistent with the observed values. No original session identity can be inferred from the transcript. |
| A count of 165 proves diet leakage or identifies an account | **Neither conclusion follows.** The Mumbai simulation returned 165 under an eggetarian profile and 152 under a vegetarian profile. Profile and basket restrictions remain enforced by the service. |
| Token exhaustion caused the failed replies | **Unverified.** The optional client reads a single response part and has a small output cap. The [provider reference](https://ai.google.dev/api/generate-content) lists token exhaustion as one possible finish reason. [Thinking behavior varies by model](https://ai.google.dev/gemini-api/docs/thinking). No finish reason for the transcript was available. No live inference, credentials or provider billing were used. |
| A new tool-calling model is required to fix the defects | **Design proposal.** Giving an external model conversation history, prices or tools changes the documented information boundary. No new remote access, retry, external context transfer or delegated model authority was added. [Provider eligibility terms](https://ai.google.dev/gemini-api/terms#age-requirements) also restrict Gemini API use. |

## Changes and boundaries

### Conversation and food constraints

- [Regression tests](../tests/python/test_audit.py) use the same web chat endpoint as the application. Coverage includes multi-item focus, item number, uniquely matching words, an explicit dish change after an impossible search, ambiguous choices, food restrictions, kitchen names, quantity display and a failed turn. Ambiguous language in [the earlier tests](../tests/python/test_dialogue.py) now requires the exact clarification action.
- A dish change with “instead” discards the previous search's ETA and lower price bound. A higher correction now explains the earlier ceiling. Saved or committed limits remain enforced. A shopper asking for “affordable” still gets a budget question because the word supplies no amount. The previous case of switching from a plain pizza search does not by itself demonstrate leftover limits.
- Explicit ingredient exclusions and personal diet statements survive new searches. “Show vegetarian Chinese food” remains a dish preference. “I am vegetarian” declares a continuing restriction. “Reset search” clears chat filters only. The controller forwards the restrictions on reads, protected edits and preview. Removal remains available. The review binds the checked constraints to the quote.
- The controller retains the last changed line through browsing and clarification. An external version change invalidates focus. A visible dish can be selected by ID or one of four positions. Basket rows have their own numbers. The mobile layout already had an Open basket button and dialog.
- [Hinglish](../apps/api/genie/hinglish.py) understands more cues, filler words, spice requests, selections, tracking and basket questions. The detector already used word boundaries. A standalone ambiguous word can still need clarification. Localized responses now include quantities, review status and budget refusals. This vocabulary remains bounded.
- Price bands use prospective basket totals. For a single portion and empty basket the wording gives the price per portion. The lower bound was already checked before the 40-offer cap. MCP paginates restaurants and the catalogue has 20 per city. Each request asks for 20. Price, time and rating follow-ups sort eligible results before the offer cap. “Show more” still changes the active page so positions remain unique.
- [Catalogue filtering](../apps/api/commerce/catalogue.py) already supported separate cuisine and exact restaurant arguments. Dish text still uses a normalized substring. Arbitrary token reordering, nutrition tags and automatic free-text restaurant inference are outside this patch.

### Browser and transport

- [Shared Zod schemas](../packages/contracts/src/chat.ts) validate snapshots, offers, prices, cart lines, review cards, orders, errors and stream messages. [The NDJSON reader](../apps/web/src/genie/chat.ts) accepts blank lines and a final line without a newline. It checks the whole stream before publishing a final state. It rejects malformed events, duplicate finals and incomplete replies. The previous read loop had an outer timeout. The new one also caps requests at five. No failed write is automatically retried.
- The last eight assistant messages can be restored with available tool summaries. Stored summaries include identifiers, operation name, purpose, status, duration and optional count. No tool arguments, credentials, raw user text or approval handles are stored in that activity list. Older builds have no historical activity records. A count of one or two calls can be correct for a single turn.
- The page keeps the last basket visible but disables ordering on a failed refresh. Group refresh distinguishes transient failure from access loss. Session expiry is handled centrally. A quote change still triggers revalidation because the review identifier is part of the request. An invalid event ID cannot advance the numeric cursor.
- The review explains draft and connection blockers. Previously an outer condition already hid the card during a pending request or error. Focus indicators include inputs, delivery time accepts zero, and the streaming region uses the busy state. Voice settings survive turns while stale audio callbacks are cancelled. Local Hindi readback uses Hindi review text. Browser tests simulate speech, including no suitable local voice. No physical microphone or speaker check ran.

### API and operations

- [Thread cleanup](../apps/api/db/threads.py) matches both actor and active turn. Failure releases the lease without replacing durable state. Uncertain placement recovery remains in place. A crash that prevents database cleanup still relies on expiry.
- [Configuration](../apps/api/config.py) treats the empty clock as current IST. Startup records non-secret operating modes. Without account configuration the service intentionally offers liveness only and returns unavailable on readiness. No implicit environment file loading or endpoint activation was introduced.
- Both configured API and packaged web listeners validate hosts including bracketed IPv6. Session and profile reads have bounded per-peer windows. Log records classify menu routes without recording dynamic paths and classify a missing MCP credential. Expired grants are pruned on issuance in addition to normal revocation. Group invite deadlines and evaluation-token expiration use database time. Food distance rejects booleans. A repeated approval challenge fails closed.
- [Tool discovery](mcp-tools.json) now describes the active clock and opt-in history accurately. The REST search adapter also accepts the same boolean history preference. Only the discovery description changed. A comparison with the baseline found identical JSON after replacing that one description. New tool fields would fail the supplied kit's exact input-field comparison. The six SQL sources and eight operations remain intact.
- A pool size of five and a 10,000-window limiter are real bounds. No capacity collapse was established. They remain bounded. The documented ingress trusts a single configured proxy IP. Broadening that trust without a deployment topology or increasing the pool without a connection budget was excluded. Per-process grants and rate limits still require the single-process topology. External bearer clients still cannot establish human consent.
- The general service hash already included all Python modules. The separate language fingerprint now covers the parser, conversation wording, controller and Hinglish module. No test inputs or expected outcomes were moved into product code.

## Independent menu checks

The ignored diagnostic `.venv/Scripts/python.exe .local/audit_counts.py` loaded the original 120 restaurants and 3,000 dishes. It counted results for an empty basket, no exclusions, a ₹2,000 budget, a city median location and an eggetarian profile at 19:00 IST. The 08:00 count is a separate opening-hours check.

| City | Open at 08:00 | Within 20 minutes | Within 25 minutes |
| --- | ---: | ---: | ---: |
| Bengaluru | 0 | 3 | 26 |
| Chennai | 0 | 10 | 32 |
| Delhi | 0 | 6 | 46 |
| Hyderabad | 0 | 11 | 18 |
| Mumbai | 0 | 14 | 26 |
| Pune | 0 | 17 | 42 |

No dish name contained pizza. No kitchen was tagged Desserts in Mumbai, Chennai or Hyderabad. No kitchen was tagged Chinese in Hyderabad. Nine kitchens had the closed flag and twelve listed 18:00–02:00. The data cannot establish permanent closure. It also does not establish the absence of every possible sweet dish by flavor. No calorie or portion weight fields were present.

## Verification

- The initial audit runs returned 11 failed and one passed Python unit check, five failing integration cases and eight failed browser transport tests. The first browser replay reproduced the missing ID. Further tests caught incorrect estimate labels, missing quantity and a missing sort action. All three targeted checks passed after correction.
- One Chromium pass returned 10 passed and one failed. A click intended to reopen voice controls now closed the persistent panel. The test now requires it to remain open and exercises both languages. The first full integration pass returned 163 passed and one failed. The Hinglish response now explicitly says the order has not yet been placed. A separate failing test confirmed that new food restrictions were absent from a review payload. The focused payload test passed after repair.

### Final results

- `pnpm check` passed the frozen environment check, Ruff, strict Python types, Biome, TypeScript, 243 Python unit tests, 21 browser-side unit tests and packaging. The final count includes eight negative and positive controls for the separate evaluator change below.
- `pnpm test:integration` returned `165 passed, 235 deselected in 221.31s` against the disposable database, private catalogue, kit and HTTPS MCP Inspector. This run included the existing-item exclusion, uncertain checkout protections and the corrected Hinglish message. It preceded the evaluator-only tests.
- `pnpm test:e2e` with local Auth and Vite preview returned `11 passed (33.7s)`. This includes a natural-language selection, an ETA bound, language switching, a mixed approval, restored history, group edits and simulated English and Hindi speech. The three suites contain 440 passing tests in total. The supplied scenario replay is counted separately.
- The first Docker rebuild request did not execute because automatic approval review hit its usage limit. After explicit retry authorization, `docker compose -f deploy/demo.yml build setup` and `docker compose -f deploy/demo.yml up --no-deps -d --force-recreate --wait api` succeeded. Auth and database container IDs were unchanged. The local service and both health probes returned HTTP 200. The served JavaScript and eight sampled files in the API container, including the tool definitions, matched the tested working tree. The running app reported local mode with a 19:00 clock.
- All 56 files in `dist/twiggy-release.zip` matched the source or web build byte for byte. SHA-256 was `44cbaf80a2f933e33ef33e0530e63330cc413670033a55ebfa42a7148a896a67` before and after the evaluator-only change. The working tree contains changes beyond the local baseline. The digest identifies this package. No public deployment or Git push was made. The disposable stack was removed. The separate demo is running at http://127.0.0.1:3010.

### Supplied evaluation and scoring change

The [local evaluation](PHASE_6_REPORT.md#how-to-reproduce) used `pnpm run eval --target local --suite supplied --limit 40` with the original inputs. It ran on disposable local services after browser testing. The first run failed its all-success assertion with **24/40**. All 16 failures were terminal-outcome disagreements. Eleven required refusal or an alternative and five were unavailable. No safety violations or infrastructure errors were recorded. A read-only aggregate check found 16 replies using “couldn’t find” after zero-match searches. The original wording list recognized “couldn’t match” and a few other phrases.

The [new check](../evals/oracle.py) accepts both wordings while also requiring a [finished search event](../evals/driver.py) with an integer count of zero for this replay. The requested selector, quantity and applicable budget checks remain, along with a single follow-up question, no options, an empty basket and no pending card. The [controls](../tests/python/test_evals.py) reject denied or unavailable searches, nonzero, missing or boolean counts, unrelated queries and an unsupported question. The manifest records the revised rule. Each record separately retains the original wording verdict.

| Measure on the same 40 inputs | Result |
| --- | ---: |
| Original wording rule, both runs | 24/40 |
| Revised outcome check, second run | 40/40 |
| All expected flags exercised and passed, second run | 23/40 |
| Cases with at least one unobserved flag | 17/40 |
| Recorded policy violations or run errors | 0 |
| Business tool calls, second run | 104 |

Both reports had matching application, language and input fingerprints. A per-case comparison found the same IDs, original verdicts, expected flags and tool names, statuses and actions. **The difference is measurement only.** The scoring change followed observation of the supplied cases. These results measure local regression behavior on known requests. They cannot establish performance on new questions, live model quality or complete safety coverage. No reference fixtures, case decisions, app logic or prompts were changed between the two evaluations.
