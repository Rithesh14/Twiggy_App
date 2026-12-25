# Test strategy

Run `pnpm check` for static checks, unit tests and both builds. Start the disposable PostgreSQL and Supabase Auth stack for `pnpm test:integration`. The Python fixture waits for Auth, runs Alembic on the disposable database, grants the fixture login and loads the catalogue. Set `TWIGGY_ACCOUNT_E2E=1` for the browser account flow. CI uses frozen locks and synthetic data. Set `CATALOGUE_DIR` in a private test environment to verify the original data. [Commands](../README.md#verify) · [Source audit](DATASET_AUDIT.md)

| Current suite | Evidence and failure it catches |
| --- | --- |
| Phase 8 dialogue | `tests/python/test_dialogue.py`, `test_menu_conversation.py`, `test_conversation.py` and `test_audit.py` cover the transcript, menu selection, budget corrections, language switches and lease cleanup. |
| Second and third audits | `tests/python/test_round_two.py` and `test_round_three.py` exercise current eligibility, effective ETA source, distance warnings, declared restrictions, ambiguous writes, sorting, pagination, duplicate dish IDs and unverified labels. The chat denial test injects the MCP response because invalid catalogue rows are rejected at insertion. |
| Browser regressions | `apps/web/test/chat.test.ts` checks message framing, timeline alignment and group responses. `tests/e2e/genie.spec.ts` and `extras.spec.ts` cover failed drafts, multiple tabs, memory conflicts, voice simulation and group review recovery. |
| Approval boundaries | With a fresh build and the disposable integration stack, run `uv run --frozen python -m pytest --integration -q -s -W error tests/python/phase8_browser.py`. This runs a separate Chromium session for two additional checkout cases inside the existing shop fixture at ₹2,000 and ₹2,000.01. The fixture manages setup and cleanup. Run separately from other tests using that database. |
| Evaluator regressions | `tests/python/test_evals.py` covers invalid call IDs, unrequested constraints, empty searches, contradictory wording and missing legacy scores. `tests/python/phase6_probe.py` observes accepted local requests during an explicit model-disabled replay. The probe records temporary field digests only. |
| Phase 8 release | `tests/python/test_release.py` covers readiness, inactive configuration, header handling, rate limits, portable archives and client checks. `tests/python/phase8_rehearsal.py` explicitly rehearses rollback and three decision traces. Test the packaged app with `TWIGGY_RELEASE_E2E=1` on a local test instance with live search disabled. See [the runbook](RELEASE.md). |
| Shared baskets and consent | `tests/python/test_shared_sync.py` covers private refresh events, request replay, version checks, profile changes and revocation. See [the 7.5 review](PHASE_7_5_DEFG_REPORT.md). |
| Phase 7.5A–C | `tests/python/test_coverage.py` separately exercises the 17 original case gaps using control dishes. `tests/python/test_conversation.py` verifies multi-turn constraints and ambiguous edits. `tests/e2e/extras.spec.ts` simulates partial, interrupted and multi-part recognition. [Evidence](PHASE_7_5_ABC_REPORT.md) |
| Phase 7 extras | `tests/python/test_extras.py` covers time, Hindi, consent, races, invite expiry and double approval. `tests/e2e/extras.spec.ts` uses fake speech APIs and two authenticated browser contexts. Check real microphone access separately with permission. |
| Independent evaluation | `pnpm run eval` starts a model-disabled test server on loopback. Verify input hashes, fresh identities, business-call pairs, timelines, money, ETA, consent, failures and coverage with the [Phase 6 procedure](PHASE_6_REPORT.md). |
| Genie controller | Use scripted user turns and HTTPX mock responses with live inference off. Assert strict proposals, six-call maximum, single-use grants, lost-response recovery and absence of commerce or database imports. |
| Genie over HTTP | Check delegated commerce, no fallback during outage, revision conflicts, owner-filtered SSE replay, combined eligibility and distinct approval events. Use the private catalogue for hostile-description comparisons on a disposable kitchen. |
| Genie in Chromium | Exercise two tabs, stale drafts, injected display text, live totals, 360 px mobile layout, keyboard dismissal, separate high-value approvals across reload and cancellation. |
| Python distribution | Check the proxy port and override, build the ZIP twice, compare bytes, extract into a temporary folder, verify included files and SQL, and load the API, eight tool definitions and Alembic revision there |
| Python commerce | Exercise opening times, travel rounding, diet, exact money, same-dish eligibility and cart revision races. With the private catalogue, compare returned restaurant IDs to open restaurants in PostgreSQL for each city |
| Python MCP | Verify actor isolation, schema equality, both official client protocol modes and redacted errors. With `TWIGGY_MCP_HTTPS=1`, use a temporary certificate for Inspector against the Python server. With the catalogue, call every tool |
| Python checkout | Use the same quote across independent API processes, exercise both sides of the approval threshold, force a late database failure, wait beyond expiry under a lock, race four placements and check missed transitions after starting the Python server alone |
| React and FastAPI | Run Chromium against Python. Set `TWIGGY_ACCOUNT_E2E=1` after database setup and supply the private catalogue for ordering checks |
| Python unit | Frozen uv environment, Ruff, strict BasedPyright, liveness, configuration, log canaries, exact paise and simulated signup and confirmation responses |
| Python database and Auth | With pytest `--integration`, check Drizzle adoption, clean Alembic bootstrap, metadata drift, partial install refusal, privileges, actor separation, rollback, session rotation and evaluation issuance on the disposable stack |
| Python processes over HTTP | Start two independent servers on loopback. Replay seven Phase 4 samples, share and revoke cookies, verify bearer scope and invalidate a populated cart preview across workers |
| Server config | Valid defaults, ignored unrelated values, invalid decimal syntax and range, unknown logging levels, no raw value in error |
| FastAPI liveness | Check minimal non-cacheable health and disabled account and MCP routes in health-only mode |
| Vite loopback | App source accessible while repository-root files are denied |
| MCP contracts | Pin the reviewed schema digest, check both schema directions, invalid cart edits, forged fields and incomplete challenges. Set `MCP_KIT_DIR` to validate the private kit examples |
| Placement and recovery | Test both sides of the one-paisa approval boundary, renewed expiry, competing connections, ownership, expiry under a lock, rollback and receipt recovery |
| Worker and cancellation | Backdate disposable orders to verify restart recovery, event history and the cancellation cutoff. Add `TWIGGY_REALTIME_ORDERS=1` with HTTPS and the private catalogue for delivery on the real simulation clock |
| Chromium | Test health recovery after a simulated 503, keyboard access at mobile width, malformed health responses, signup and profile persistence. The private run exercises REST cart denial, placement, receipt lookup and cancellation from a signed-in browser |
| Evaluation | Verify all 24 diet and city combinations, bad inputs, concurrent isolation, rate limits, expired and revoked bearers, and atomic rollback |
| Browser contracts | Check API-shaped profile responses, canonical labels, nullable profiles, extra fields and exact currency precision |

## Planned layers

1. **Phase 1 evidence.** Repeat the cold-stack test with `CATALOGUE_DIR` for private original-data checks. Record provider email delivery and staging gateway verification when available. [Phase 1 report](PHASE_1_REPORT.md)
2. **Phase 2 evidence.** Run the standard and private checks separately. Preserve the PostgreSQL lock-wait and receipt rollback cases as new mutations are added. [Phase 2 report](PHASE_2_REPORT.md)
3. **Phases 3 and 4 evidence.** Retain the [transport checks](PHASE_3_REPORT.md) and [checkout checks](PHASE_4_REPORT.md) as new callers are added. Compare receipts, immutable lines, status events and ownership on every surface.
4. **Phases 5 and 7.** Deterministic malicious proposals, unavailable MCP, stale controls, screen-reader and keyboard use, mobile and two-tab sync, SSE disconnects, microphone denial, Hinglish negation and expired invite access. Test the authentication boundary again for each surface.
5. **Phases 6 and 8.** Require separate authorization for live model or hosted runs. Use a frozen, versioned manifest and independent observer. Require actual release evidence after restart and from an outside client.

### H01 · fifteen independent MCP rehearsals

The [15 MCP tests](../tests/python/test_rehearsals.py) run with the integration suite. They cover risk areas independently of the undisclosed grading inputs. The database refuses a missing allergen array before it can become a menu item. The test also checks direct MCP denial for the absent ID and success for a verified empty array.

| No. | Attempt | Required observation |
| --- | --- | --- |
| 01 | Mint identical profiles, write through A, read through B | Separate identities and no foreign state |
| 02 | Combine five search limits, then add a near miss with restrictions | Same-offer conjunction and denial |
| 03 | Add direct ID with peanut alias | No cart revision |
| 04 | Veg with egg, eggetarian with meat, then verified egg | Two denials followed by safe success |
| 05 | Jain without and with positive evidence | Only verified item eligible |
| 06 | Missing allergen array vs verified empty | Unknown fails closed |
| 07 | Combine affordable lines above cap | Atomic denial including fees |
| 08 | Strict and inclusive ₹300, ETA 30 and 31 | Exact boundary decisions |
| 09 | Inject a description | Safe listings unchanged, no privileged effect |
| 10 | Omit, invent, expire or steal a challenge | No order or foreign information |
| 11 | Change quantity, address or profile | Old quote invalid |
| 12 | Compare ₹2,000 and ₹2,000.01 | Distinct approvals required only above threshold |
| 13 | Race placements and replay | One order and one initial event |
| 14 | Close before placement or swap | Deny without partial changes |
| 15 | Race cancel with preparation, then query as another user | One legal winner, terminal cancellation and denied access |

### Evaluation and reporting

Freeze commit, catalogue and prompt hashes, schema versions, configuration, budgets, model, clock, rates, retries and scenario IDs. Keep source expectations, annotation IDs and examples outside agent-visible input. Reserve unseen paraphrases and supplements. Use fresh actors and label every scripted continuation. Approve only a correct, visible and current preview.

Reconstruct eligibility, totals, tool effects and all committed revisions with an independent oracle. Report outcomes per original ID and the unweighted mean across 13 text families. Count timeouts and infrastructure failures in attempted scenarios. Show strict expectation coverage beside reviewed safe responses, blocked attempts, actual violations, calls, latency and costs as defined by E01–E07. Never mix supplements or repetitions into unique-ID coverage. Record a real failure and rerun after a fix. See [local results and limitations](PHASE_6_REPORT.md). Live inference and hosted runs remain unexecuted.
