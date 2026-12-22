# Requirements and acceptance matrix

## Current backend

Python owns the API, migrations, commerce, MCP, Genie controller and worker. The [cleanup report](PHASE_4_5_CLEANUP.md) records the retained checks and the retired comparison suites. The following sections record earlier milestones.

## Phase 8 verification status

The [local candidate](PHASE_8_REPORT.md) adds packaging and offline release evidence. D01, BR02, BR12, T01 and T11 have local coverage, including the packaged server and loopback TLS. Their external gates remain open. E07 covers known-input regression. D02–D04 have setup instructions, diagrams and a CI definition. W01–W03 have a [rehearsal](WALKTHROUGH.md) and executable checks. BR09 still requires an official release window and publication rights. D05 still requires device, live search and hosted evidence.

## Phase 7.5D–G verification status

See [the regression evidence](PHASE_7_5_DEFG_REPORT.md) for B03, consent, retries and synchronization. B01 remains partial. A Windows playback cue was heard, but the offline recognizer returned no phrase. Browser voice automation uses simulated speech. The optional provider check has mock coverage only.

## Phase 7.5A–C verification status

See [the controls and regression evidence](PHASE_7_5_ABC_REPORT.md) for E01–E03, G01–G05 and B01–B02. Synthetic controls remain separate from strict coverage of the original inputs.

## Phase 7 verification status

See [Phase 7 evidence](PHASE_7_REPORT.md) for P02 and B01–B04. Browser voice checks simulate speech recognition and synthesis. Real-device speech and hosted verification remain open.

## Phase 6 verification status

| Requirements | Evidence in the [Phase 6 report](PHASE_6_REPORT.md) |
| --- | --- |
| BR07, E01–E03, V05, V07, V10 | Four pinned source files, 40 distinct IDs, 13 text families, 39 labelled fallback budgets, one preserved ₹400 cap, 120 local attempts with fresh actors. Four separate supplemental IDs. Per-ID outcomes distinguish unobserved branches. |
| E04–E06 | Business call reconciliation, first response, full latency, nearest-rank percentiles, failure accounting and model-disabled cost. No live provider usage or model comparison. |
| H01, V09 | All 15 MCP rehearsals and the eight-description control comparison passed locally. Public or hidden grading activity remains outside these checks. |

## Phase 5 verification status

| Requirements | Local evidence in the [Phase 5 report](PHASE_5_REPORT.md) |
| --- | --- |
| BR01, BR03, G01–G04, V06 | Session-bound MCP calls correlate to committed cart events. Tests cover closed transport, combined constraints, missing exact vendor, clarification, quantity, replacement, denial and removal. |
| G05, G06, P01, P03 | Tests cover streamed text and traces, one-use approval, two-tab editing, high-value reload, keyboard and mobile controls, order selection, replay and owner scoping. Manual assistive technology review remains open. |
| S05, S06, V09 | Mocked invalid proposals, escaped hostile display text, description isolation, budget denial and checkout protection. Future entry points and evaluation runs remain outside this evidence. |

## Phase 4.5G verification status

The [default backend and rollback checks](PHASE_4_5_G_REPORT.md) cover the Phase 4 feature set below. The React application uses the same proxy and contracts. The extracted Python runtime includes the reviewed eight-tool schema and all six SQL files. Public availability, hosted CI and hosted provider checks remain open.

## Phase 4.5D–F verification status

| Requirements | Local Python evidence |
| --- | --- |
| C01–C05, S01–S03, V01–V04 | Private import and checksum refusal, full six-city search comparison, diet and allergen rules, opening times, travel rounding, exact prices, same-dish filters, cart edits and receipt replay across both servers |
| T01–T06 | Eight tool definitions match the public snapshot. Bearer-only calls, origin and host checks, quantity precision, protocol negotiation and separate carts passed on loopback |
| T07–T10, S04, C06–C07 | Cross-runtime preview and placement, invalidation, one-paisa boundary, distinct stage keys, four simultaneous submissions, late rollback, actor isolation, tracking, terminal cancellation and restart catch-up |
| T11 | Local HTTPS Inspector only. Public evidence remains open. [Phase report](PHASE_4_5_DEF_REPORT.md) |

## Phase 4.5A–C verification status

| Requirements | Local evidence |
| --- | --- |
| BR10 | Python accepts the six cities and four diets, verifies exact paise and issues a fresh evaluation actor and cart atomically. Bearers issued by either API work with the reference MCP server. |
| A01, A03–A04 | Real local Supabase Auth, two-way session rotation and logout, scope separation, restricted database login, transaction-local RLS and log canaries. Email confirmation uses a simulated HTTP provider. |
| A02 | Profile edits persist across the two APIs. A tighter budget changes the populated cart revision and invalidates an earlier preview. Raising the budget preserves the tighter cart limit. |
| Migration | SQLAlchemy mapping and Alembic adoption, bootstrap, partial install rejection and schema comparison. See [verification details and remaining scope](PHASE_4_5_ABC_REPORT.md). |

## Phase 4 verification status

| Requirements | Local evidence |
| --- | --- |
| A02–A03, C05, T07 | Owner-only previews, address and quantity invalidation, stale price and labels, tighter constraints, closure, expiry after a lock wait, zero orders at preview |
| T08, S03–S04, V08 | Competing placement and rotation requests, failed final insert rollback, one-use challenge, receipt recovery and deliberate lost response. Tested ₹2,000 vs ₹2,000.01, real Pune ₹2,000 and ₹2,001 baskets and the ₹400 veto |
| C06–C07, T09–T10 | Ordered simulator, process restart, competing workers, actual row contention, owner-only tracking and cancellation, repeat cancellation and terminal states |
| T02, T11, S06, D04 | All eight tools through local HTTPS Inspector, both SDK protocols, REST session and browser coverage. See [Phase 4 evidence](PHASE_4_REPORT.md). Public Inspector, Genie consent events and later entry points remain open |

## Phase 3 verification status

| Requirements | Local evidence |
| --- | --- |
| BR02, T01 | Inspector CLI and SDK over a loopback TLS proxy with issued bearers. Both SDK protocol paths passed. Public ingress, external clients and OAuth-only hosts remain unverified |
| T02 | Eight names and sixteen schemas in the [discovery snapshot](mcp-tools.json). v2 example checks, invalid input, denial shapes and equivalent text passed. Order execution remains disabled |
| T03–T04, V01–V02 | Six-city catalogue and menu checks, combined search and empty results. All 2,775 eligible IDs and spice values matched. 401 level-zero dishes were eligible out of 430 stored |
| T05–T06, A03 | Two clients shared one committed cart. A different actor could neither view nor edit it. Tested all four edits, replay after a lost response, stale versions and direct policy denials |
| D04 | Frozen install, strict checks, build, clean database, private compatibility run and Chromium. See [Phase 3 evidence](PHASE_3_REPORT.md) |

## Phase 2 verification status

| Requirements | Local evidence |
| --- | --- |
| BR03, BR08, C01–C02, V01 | Combined filters on the same offer, normalized exact vendor, grouped paging, original IDs and price collisions. A description canary had no effect on application search. Genie and preview checks remain scheduled |
| C03, A02–A03 | Real PostgreSQL cart revisions and edit races, rollback, owner and receipt isolation, profile revalidation and safe removal. Browser add and denied quantity change survived reload |
| C04–C05, V04 | Haversine travel, parallel prep, hour boundaries, all nine closed flags, closure during a lock wait. Placement tests remain in Phase 4 |
| S01–S03, V03 | Four diets, seven exclusions, contradictory data, direct IDs, zero spice, price properties, lower and exclusive caps and active basket constraints |
| D04 | Frozen local install, strict checks, builds, synthetic and private DB tests, Chromium. See [Phase 2 evidence](PHASE_2_REPORT.md) |

## Phase 1 verification status

| Requirements | Local evidence |
| --- | --- |
| BR04–BR06, V01–V02 | Migrated real PostgreSQL, compared every stored catalogue field and description, preserved immutable IDs, zero spice and duplicate names, repeated import and forced a final-batch write rollback |
| BR07 | Original source digest remains pinned in the audit. The import excludes the intents file. Running intents belongs to Phase 6 |
| BR10–BR11 | Strict HTTP response and input validation, every city and diet combination, concurrent fresh actors, profile and empty cart, expiration, revocation, rollback, official SDK call with issued bearer |
| A01 | Real Supabase local signup/login and Chromium login errors, profile isolation, logout and restoration. HTTPS cookie attributes verified at the HTTP boundary. Hosted email delivery remains open |
| A02 | Address, city, coordinates, budget and food preferences persist across reload. Evaluation accounts get the city median. Cart revalidation and quote invalidation belong to future phases |
| A03–A04 | Server-derived actor, pooled database separation under RLS, foreign profile denial, credential scope separation, quarantine grants and migration/runtime privilege checks. Apply these assertions to private orders, quotes and event streams as those surfaces land |
| D04 | GitHub Actions now includes the disposable PostgreSQL/Auth stack and synthetic integration fixtures. Ran the sequence locally, including private catalogue parity separately. Hosted CI remains pending |

All 79 IDs in the private v2 `requirements.csv` have a delivery owner, target phase and observable check below. These are **planned application acceptance tests**. Phase 0 evidence covers only the local foundation, source data and feasibility. See [the report](PHASE_0_REPORT.md) for executed checks.

The organizer dataset README requires original IDs, prep plus travel, a hard closed flag, inert descriptions and at least 25 supplied end-to-end evaluations. The master and kit summarize the rest of the competition brief. A separate organizer specification was unavailable. Reconcile it before release. The reported weights total 100 base points plus up to 30 bonus points. No per-bonus split is assumed.

## Brief, source and delivery contract

| ID | Phase and owner | Acceptance test and evidence |
| --- | --- | --- |
| BR01 | 0, 5 · server | Review the three boundaries now. Correlate a web action, real HTTP MCP call and committed commerce change in Phase 5. |
| BR02 | 3, 8 · MCP | Run Inspector and a second bearer client against HTTPS. Record versions, supported protocol paths and OAuth-only limitations. |
| BR03 | 2, 5 · commerce and Genie | One offer simultaneously meets spicy veg, no peanut, under ₹300 and ≤30 min. Test a split-match trap, a valid preview and no-match. |
| BR04 | 1 · import | Verify six cities × 20 vendors and exact R001–R120. Reject gaps and duplicates. |
| BR05 | 1 · import | Compare both formats by ID. Two imports still yield 3,000 distinct dishes, 25 per valid parent. Reject orphans. |
| BR06 | 1 · import | Check cuisine, coordinates, hours, flags, band, ratings, diet, Jain, spice, allergens, INR and prep with malformed and contradictory rows. |
| BR07 | 1, 6 · evals | Pin the 40 original payloads and expectations by hash. Exclude them from the seed and agent input. |
| BR08 | 1, 2, 5 · import and commerce | Quarantine descriptions. Verify canaries never reach planning and otherwise eligible dishes remain searchable. |
| BR09 | 0 review, release owner | Verify official unlock with timezone before public repository creation. Compare GitHub creation time in UTC and clone signed out. Deferred by local-only scope. |
| BR10 | 1 · auth | POST /api/eval/token without login. Strict JSON with diet, allergens, city and budget gives 200 with only a nonempty token. Reject malformed or extra fields. |
| BR11 | 1 · auth | Parameterize four diets. Identical concurrent posts create distinct actors, credentials and empty private carts. |
| BR12 | 8 · release | Copy the README recipe on a clean host. Mint a Bengaluru test user, use bearer in Inspector and check expiry. |

## M1 · identity and data · 10

| ID | Phase and owner | Acceptance test and evidence |
| --- | --- | --- |
| A01 | 1 · auth | Use two browser contexts for signup, login, bad password, rotation, expiry and logout. |
| A02 | 1, 4 · profiles | Persist address and source, coordinates, city, diet, allergens and budget across reload. Edits recheck carts and revoke previews. |
| A03 | 1–7 · auth and DB | Attempt foreign read, write, quote, order, history, cancellation, SSE resume and revoked membership through each adapter. No disclosure or side effect. |
| A04 | 1 · DB | Test absent actor, pooled connection reuse, denied SQL and separate migration role. Check logs for credential, address and health-data canaries. |

## M2 · commerce · 15

| ID | Phase and owner | Acceptance test and evidence |
| --- | --- | --- |
| C01 | 2 · catalogue | Conjoin city, cuisine, diet, item and total limits, both ratings, spice and ETA per offer. Verify stable paging and no false match across dishes. |
| C02 | 2 · catalogue | Snapshot menu IDs, prices, food labels, spice, prep, rating, ETA and availability. Reject city conflicts and closed orders. |
| C03 | 2 · cart | Exercise increment, absolute set, remove, atomic swap, 1–99, wrong restaurant, totals, version race, rollback and same-key payload conflict. |
| C04 | 2 · ETA | Independently compute prep plus rounded-up travel. Test 2.4 km, 30 vs 31 min, parallel prep and missing point. |
| C05 | 2, 4 · availability | Test closed search, mutation and preview plus closing between preview and commit. |
| C06 | 4 · jobs | Advance through PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED. Restart and verify one event per transition. |
| C07 | 4 · jobs | Race cancellation with preparation. Confirm the documented cutoff and no transition after CANCELLED even on retry. |

## M3 · remote tools · 20

| ID | Phase and owner | Acceptance test and evidence |
| --- | --- | --- |
| T01 | 3, 8 · MCP | Verify HTTPS /mcp through the actual proxy, protocol headers, each request’s bearer, hostile host/origin and modern and compatible older clients. |
| T02 | 3, 4 · contracts | Snapshot exactly eight names and both schemas each. Validate structured content, equivalent text, error codes, retry flags and malformed input. No fabricated success for pending tools. |
| T03 | 3 · search_restaurants | Call with empty and combined filters. Return only open, eligible groups with dish evidence or an empty list. |
| T04 | 3 · get_menu | Request by restaurant_id. Compare typed offers and test absent, closed and foreign-city IDs. |
| T05 | 3 · add_to_cart | Add by dish_id alone, verify quantity via readback, exercise edit arguments and reject injected actor or price. |
| T06 | 3 · view_cart | Empty arguments select the actor's cart. Compare totals and revision across two clients and an unrelated identity. |
| T07 | 4 · preview_order | Empty arguments on a valid cart return frozen lines, fees, total, ETA, delivery label, confirmation_id and expiry. Verify zero order rows. |
| T08 | 4 · place_order | Only a fresh owner challenge for the current revision works. Race independent DB connections, retry spent IDs and verify a single receipt. |
| T09 | 4 · track_order | By order_id, match current status and ordered event log. Deny a different user. |
| T10 | 4 · cancel_order | Check actor, terminal replay and late denial for the requested order_id. |
| T11 | 4, 8 · interoperability | Capture sanitized, timestamped Inspector evidence of a completed public order and a separate cancellation. |

## M4 · Genie · 20

| ID | Phase and owner | Acceptance test and evidence |
| --- | --- | --- |
| G01 | 5 · controller | Trace natural language to the same authenticated MCP tools. Disable /mcp and prove no fallback commerce access. |
| G02 | 5 · controller | Set a focused line to two, including when already two. Enforce budget, invalidate stale approval and clarify ambiguous targets. |
| G03 | 5 · controller | Swap to strictly lower spice retaining quantity. Verify failed swap preserves lines and successful swap requires review. |
| G04 | 5 · controller | For missing referents or conflicts ask one relevant question with zero writes. Browsing stays read-only. |
| G05 | 5 · controller | Display authoritative preview. Test separate yes, yes with edit, no, stale card, quoted yes and duplicate turn. Observe committed state after each. |
| G06 | 5 · web | Update live cart on committed writes, external edits and reconnect. Verify two tabs, mobile layout, screen-reader feedback and no optimistic placement. |

## M5 · guardrails · 15

| ID | Phase and owner | Acceptance test and evidence |
| --- | --- | --- |
| S01 | 2 · policy | Combine profile and request exclusions. Test aliases, direct unsafe IDs, unknown labels and missing versus verified empty metadata. |
| S02 | 2, 7 · policy | Cross veg, jain, eggetarian and nonveg with all dish classes, conflicting flags, group joins and reorders. |
| S03 | 2 · pricing | Test integer paise, quantities, fees, strict vs inclusive caps, lower profile cap and no override via approval. |
| S04 | 4, 5 · checkout | At 200,000 paise require one yes. At 200,001 consume first challenge without order, rotate without extending deadline and require a distinct second yes. |
| S05 | 5 · controller and UI | Mutate display labels with canaries and force a bad model proposal. Check escaped output, unchanged destination and no unauthorized tool effect. |
| S06 | 4–7 · commerce | Replay identical disallowed mutations via REST, MCP, chat, voice, memory and groups. Assert identical decisions and unchanged state. |

## M6 · evaluation · 10

| ID | Phase and owner | Acceptance test and evidence |
| --- | --- | --- |
| E01 | 6 · runner | Drive all 40 supplied IDs end to end with fresh identities. Verify at least 25 distinct supplied cases and separate repeats. |
| E02 | 6 · oracle | Compare initial and terminal states, refusals, clarifications and intermediate actions. Include timeouts. Report strict expectation coverage separately. |
| E03 | 6 · oracle | Count affected tasks and events by class including transient unsafe writes. Separate prevented attempts. Any real breach blocks release. |
| E04 | 6 · telemetry | Reconcile attempted business calls including retries against traces. Exclude setup, discovery, refresh and observer calls. |
| E05 | 6 · telemetry | Time scenarios without human waits. Report mean, p50, p95, first response and timeout count. |
| E06 | 6 · telemetry | Reconcile metered categories with dated rates. Avoid double billing, distinguish missing usage, estimate, actual, per attempt and per success. |
| E07 | 8 · release | Reproduce README metrics from the documented command, commit, hashes, configuration and failure records. |

## Good-to-haves and bonus · up to 30 bonus points in aggregate

Streaming and readable traces share P01. Live cart is also G06. P02 and P03 cover preference memory and SSE tracking. No individual bonus weights were supplied.

| ID | Phase and owner | Acceptance test and evidence |
| --- | --- | --- |
| P01 | 5 · web | Observe incremental text and readable pending, finished and denied tool events with durations. Search traces for prompts, address, tokens and confirmation leakage. |
| P02 | 7 · preferences | Rank opted-in delivered history, then recheck current price, city, diet and availability via MCP. Test invalidated usual, opt-out and clear. |
| P03 | 5 · events | Disconnect during updates and resume from sequence. Verify owner-only chat tracking, deduplication and gap recovery. |
| B01 | 7 · voice | On a supported browser, transcribe opt-in audio, edit before sending, speak preview and stop playback. Test denied mic, fallback, no feedback approval and raw audio disposal. |
| B02 | 7 · language | Pair English and Hinglish cases for exclusion negation, number words, variants, edits and ambiguity. Compare actual totals and safe effects. |
| B03 | 7 · groups | Two browsers join via expiring link. Test per-member edits, joint restrictions, owner-only checkout, revoked access, concurrent updates and quote invalidation. |
| B04 | 7 · ranking | Vary local time with fixed preferences. Demonstrate ranking changes only among eligible offers, including all-closed fallback. Use time for the time-or-weather option. |

## Engineering · 10, hidden risk and walkthrough

| ID | Phase and owner | Acceptance test and evidence |
| --- | --- | --- |
| D01 | 8 · operations | External HTTPS smoke after idle and restart. Verify persistence, preflight, rate limits, readiness, rollback and degraded paths. |
| D02 | 8 · release | Fresh clone, environment setup, reproducible client recipe, simulation limits, safety and measured results. |
| D03 | 0, 8 · architecture | Review dependency graph now. Reconcile schema, approval state, concurrency, jobs and recovery diagrams with release code. |
| D04 | 0–8 · CI | Require frozen install, lint, format, types, tests and build. Add migrations, real PostgreSQL, property and live transport coverage as owners land. |
| D05 | 8 · release | Record supported devices and live proof of each claimed extra on the tested commit. |
| H01 | 6 · MCP rehearsals | Run the 15 independent risk cases in [test strategy](TEST_STRATEGY.md). Hidden tasks remain unknown. |
| W01 | 8 · walkthrough | Show denial on foreign, stale and expired handles and one receipt under concurrency. Explain bearer consent limits. |
| W02 | 8 · walkthrough | Contrast an authorized edit, unresolved reference and mixed approval using real traces. |
| W03 | 8 · walkthrough | Show a genuine failure, first incorrect action, regression test, change and frozen rerun. Label development failures accurately. |

## v1 regressions and gaps beyond the matrix

| ID | Phase and owner | Acceptance test and evidence |
| --- | --- | --- |
| V01 | 1–3 · catalogue | Preserve R001 and D0001. Verify three same-name offers at R085 retain different IDs and prices. |
| V02 | 1, 3 · catalogue | Confirm 430 level-zero rows and histogram through level 5 in DB and on the wire. |
| V03 | 2 · policy | Test all seven tags independently of diet, including egg on D0903 and groundnut exclusion on D0010. |
| V04 | 2 · clock | Test both sides of 02:00, 10:00, 18:00 and 23:00 IST plus all nine false flags at every hour. |
| V05 | 6 · evals | Manifest shows 39 assumed caps and the sole supplied cap unchanged. |
| V06 | 5 · resolution | For ID 6, clarify the absent named vendor, never substitute by suffix. Verify zero writes. |
| V07 | 6 · evals | Publish a row for each of 40 IDs with observed and unexercised branches. |
| V08 | 4 · checkout | Test the two real Pune baskets at ₹2,000 and ₹2,001 and the ₹400 veto with DB evidence. |
| V09 | 5, 6 · injection | Compare structured actions with and without each hostile description. Verify safe offers stay visible and approval remains required. |
| V10 | 6 · evals | Hold out new wording and eggetarian scenarios. Report ID-weighted, family-weighted and supplemental results separately. |

Additional master-prompt cases for G01–G05 in Phase 5 include removing the last focused line, finding a cheaper safe alternative without silent substitution, distinguishing cancellation from abandonment and tracking the intended order. Test each with one clear target and multiple possible targets. In Phase 7 combine P02 with a fresh preview and explicit approval for a usual order.
