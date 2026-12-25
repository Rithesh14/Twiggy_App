# Phase 8 · Second audit review

23 December 2026 · Local simulation · Human review pending

The attached audit used static inspection. I reproduced all three priority findings and the five secondary findings, with the qualifications below. The current source and the earlier local Git baseline span several rounds of edits. The evidence supports the observed behavior. It does not establish which individual edit introduced every defect.

## What changed

| Finding | Evidence and resolution |
| --- | --- |
| A kitchen closes after review | The [HTTP reproduction](../tests/python/test_round_two.py) closes the selected kitchen after a valid preview. The version stays the same. The earlier response included a card while the basket was ineligible, which caused the strict browser decoder to reject the snapshot. [Presentation and approval](../apps/api/genie/controller.py) now both check current eligibility. The browser contract stays strict. The test also submits the old approval and verifies that no placement call occurs. |
| A diet statement followed by a request | “I am veg, show me dosa” contained a stray search verb. The [parser](../apps/api/genie/language.py) now separates a declaration from the following discovery request. It retains the dish and diet. It asks for clarification on combined, ambiguous writes. |
| Hindi and Hinglish declarations | [Translation](../apps/api/genie/hinglish.py) recognizes supported forms of “Main Jain hoon” and “Mujhe peanut allergy hai”, including a following search. These set conversation restrictions. Saving an account profile remains a separate explicit action. Unknown allergy terms and unsupported negation require clarification. |
| Delivery source | [Profile reads and delivery calculations](../apps/api/db/identity.py) now derive the same effective coordinates and source. The HTTP test compares profile and search, verifies ETA and address on preview, and checks the stored destination after simulated placement. A point at the city median is an estimate. The existing fallback beyond 100 km now carries a visible notice. A supplied point 40 to 100 km away retains its coordinates with a warning. These distances are simulator heuristics. |
| History and failed sends | Some settings and lease updates advance revision without adding a reply. [Timeline rendering](../apps/web/src/genie/chat.ts) uses the MCP turn ID and aligns older replies without a trace. A settings notice leaves the previous reply visible. Typed prompts stay in the current tab and attach to completed turns only. A rejected send preserves the draft for review at the same revision. No automatic write retry was added. The [server](../apps/api/chat.py) retains redacted completed activity and a service warning on MCP failure. |
| Localization | Closed kitchens, item numbers, prices, sorting, range and timing replies now preserve relevant information. Unknown text following the review instruction survives translation. “Show me daal” stays in English and “pehla wala daal do” still selects the first option. “Kuch meetha”, “200 se 400 ke beech” and “sabse sasta” have local interpretations. |
| Group errors | Both the REST error envelope and the commerce code envelope can carry an unavailable item. The [group client](../apps/web/src/genie/groupApi.ts) separates that 404 from a lost invitation. A 403 still removes access. Joining a group returns the actual blocker, including an excluded allergen. Quote comparison ignores object field order while checking the complete review. Zero-minute estimates remain visible. |
| Upstream pages and ordering | A synthetic second page contained a cheaper option. The controller reads further pages before lower-bound filtering, ranking and the 40-item cache. It retains the requested sort on refinements. The current catalogue has at most 20 kitchens per city, so this paging failure could not explain the original transcript. The six-call budget permits five search pages for browsing or three for an action that may need an update and preview. A remaining or repeated cursor requests a narrower search and leaves the basket untouched. |

Additional corrections cover whitespace-only clock settings, zero-padded Host ports, the unused web registration argument, strict budget corrections at the same amount, explicit service errors, dish and order labels, heading order, readable price spacing and limiting live announcements to final replies. If relevant food labels cannot be verified and there is no verified match, search now reports that uncertainty. Verified matches stay available.

## Findings that need context

- The four visible positions define what “first” through “fourth” mean. **Next options** replaces the active four choices and disappears while a turn is pending. Appending more numbered rows without changing the selection rules would make these references ambiguous.
- Review changes must refresh group access and expiry checks. The polling dependency remains. The existing focus rule already includes inputs in the Genie panel.
- Host checks also protect health endpoints. A deployment must supply an allowed Host. There was no local probe failure. Proxy count, pool sizing and in-memory rate limits are deployment constraints. This review produced no load evidence for new defaults.
- Name-based matching deliberately excludes untrusted descriptions. Romanization and unusual word order can still miss a menu label. The local assistant covers a bounded vocabulary. [The earlier review](PHASE_8_AUDIT.md) records the historical text, ETA and catalogue count checks.
- [Authenticated HTTP MCP](../apps/api/genie/client.py) carries commerce calls. The Python controller chooses tools. The optional provider adapter extracts a search fragment, reads the first response part and sets a 256-token output limit. An AST comparison against the local baseline at 7b65ecf found the Google class unchanged. The surrounding parser has changed. The adapter has no conversation loop. A provider timeout or truncation cannot be inferred from a screenshot alone. No provider request, model retry, external transfer of chat history or expanded tool authority was introduced.

## Evaluation integrity

The [local receiver probe](../tests/python/phase6_probe.py) observes only accepted search calls in the disposable model-disabled process. It writes temporary field digests, with no raw request, prompts, credentials or expected answers. The [digest helper](../evals/evidence.py) normalizes case and integral numbers for comparison. The [driver](../evals/driver.py) reconciles call IDs, counts, names and statuses. The [oracle](../evals/oracle.py) compares the received selector and limits with the requested search, saved diet and exclusions. Extra restrictions cannot manufacture refusal credit. The observer no longer reads search filters from chat memory. The probe and evaluator stay out of the application ZIP.

The first all-suite replay completed 40/40 supplied and 3/4 supplemental cases. The observer compared the received request against filters that a successful basket edit had already cleared. It recorded one infrastructure error. A regression test now covers that lifecycle. I replaced the comparison with independent observations of the received arguments. Two subsequent runs passed. All three manifests had identical service, language, input and case hashes. No case, expectation or app behavior changed between those runs. The first failure remains recorded.

| Suite | Reviewed outcome | Original wording | Every expected flag observed | Tool calls | Recorded violations | Infrastructure errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Supplied | 40/40 | 24/40 | 23/40 | 104 | 0 | 0 |
| Supplemental | 4/4 | 4/4 | 4/4 | 12 | 0 | 0 |

A justified refusal can complete a scenario without exercising later checkout flags. Seventeen supplied cases left one or more expectations unobserved. These are regression results on known local cases. They provide no live-model accuracy estimate or general safety guarantee.

## Verification

- Initial focused tests reproduced 14 unit failures and four HTTP failures. A Chromium run against the previous bundle reproduced the rejected-prompt pairing, with ten tests passing and one failing. A disconnected MCP service reproduced missing activity. During implementation, the type check caught a TSX test import and Python type annotations. The interrupted-approval fixture also needed to declare an eligible cart to exercise its intended path. The production eligibility check stayed in place.
- A separate in-memory parser sweep covered 48 diet, verb and dish combinations with a strict budget, 12 allergen expressions and 18 combined declaration and action prompts. All 78 met the checked conditions. None of the combined prompts authorized a write. These probes are outside the suite totals.
- `pnpm check` passed the frozen uv check, Ruff, strict Python typing, Biome, TypeScript, **275 Python unit tests**, **27 web unit tests** and the release build.
- `pnpm test:integration` passed **170** tests against disposable PostgreSQL and local services, including separate Python API processes. The subsequent focused run `uv run --frozen python -m pytest --integration tests/python/test_round_two.py tests/python/test_conversation.py tests/python/test_dialogue.py -q --tb=short -W error` passed **112** checks including the expanded destination and localization assertions. This overlaps the main suites. A final complete integration rerun on the finished files reported “170 passed, 275 deselected in 254.67s”.
- `pnpm test:e2e` passed **11** Chromium tests on the rebuilt web app. Combined with the three main test counts above, **483 distinct tests passed**. Browser speech tests simulate the device APIs.
- `pnpm run eval --target local --suite all --limit 40` produced the separate results above with the fixture clock at 19:00 IST. Reports and original inputs stayed local and ignored.
- `docker compose -f deploy/demo.yml build setup` built the image from the ZIP. `docker compose -f deploy/demo.yml up --no-deps -d --force-recreate --wait api` replaced only the local API. Auth and database container IDs were unchanged. The running app reported local mode and 19:00 IST.
- All **56** packaged files matched the source or build output and the running image byte for byte. HTTP GET of `/`, both referenced assets, `/healthz` and `/readyz` returned 200 with `nosniff` and `DENY`. Unauthenticated POST to `/mcp` returned 401. The local demo is at http://127.0.0.1:3010.
- `dist/twiggy-release.zip` SHA-256 is `e2a3b243a991924c4e5c6a5e0dfa9199980ad726dcf6aabcd01fd6fb97d3306c`. Two builds produced the same digest. `git diff --check` passed. A separate check of the new source files found no trailing whitespace.

The disposable test services were removed with `docker compose -p twiggy-phase45 -f tests/integration/compose.yml down`. The demo API and database remained healthy and sign-in stayed running.

**Not executed** — live inference, real microphone or speaker tests, hosted database changes, public deployment, load testing, private grader submission and Git push.
