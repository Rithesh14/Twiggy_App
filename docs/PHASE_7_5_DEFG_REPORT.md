# Phase 7.5D–G · Shared orders, privacy and local verification

22 December 2026 · Twiggy Genie · Review before Phase 8

## D · Shared baskets

The owner and guests see the member count and can increase, decrease or remove only their own portions. The owner alone can review and place the order. A shared review requires the current version. A second preview can replace the first even when the total is unchanged. The client now drops the old approval and explains why. A closed group clears the guest's view. A returning owner can recover the receipt.

The signed-in browser opts into empty group events on the existing session stream. The database checks membership and review changes on the server. After a signal the open dialog requests current state. It also refreshes on focus and every 12 seconds. A missed signal may delay display. Writes and approvals still require server checks. The client never automatically repeats a write.

The same actor and request key serialize across personal and shared baskets. Replaying the same edit for the same seat returns its original receipt while access remains valid. Different input conflicts. Revocation blocks the old request. Profile changes advance group revisions and preserve tighter restrictions even after a member leaves. A guest’s budget applies to their own lines. The group cap follows the owner's budget and earlier tighter limits.

## E · Consent, security and reliability

The [review](../security_best_practices_report.md) records risks and code locations. JSON requests reject duplicate keys and ambiguous content types. Group actions validate their own fields. A live chat lease still prevents conflicting history edits. An expired lease no longer blocks clearing history or withdrawing consent. Added response headers cover the local API and Vite. Static hosting requires its own configuration.

The [two-account browser test](../tests/e2e/extras.spec.ts) covers a change from ₹272 to ₹544, quantity changes, replacement of a review at the same version, owner approval and removal of the closed basket from the guest view. The [database tests](../tests/python/test_shared_sync.py) cover concurrent edits, seat revocation, profile restrictions, stale reviews, empty notifications and invalid inputs.

## F · Device and optional provider checks

| Check | Observed result |
| --- | --- |
| Device inventory | Windows reported two present audio endpoints with status OK. Offline Windows recognizers included en-US and en-GB. |
| Headless browser preflight | Chromium 161 and Edge 159 exposed a local processing property, an audio input and eight local English voices. Microphone permission was at prompt. Edge reported en-IN, hi-IN, en-US and en-GB recognition unavailable. The separate Chromium pack query was inconclusive. No packs were installed. |
| One authorized local audio check | Windows System.Speech played a cue and attempted recognition with an en-US grammar for “show dosa”. The user confirmed hearing the cue and speaking. The recognizer returned `No phrase recognized`. The check did not save or upload audio. The result does not establish whether the microphone captured intelligible speech. No second attempt was made. |
| Application speech | Browser tests use speech doubles. Real browser transcription and spoken checkout remain unverified. Text input remains available. |
| Google | **NOT EXECUTED.** One free request was authorized only after configuration. No model or key was configured and no charge was authorized. Five mocked checks covered both consent switches, one synthetic request, failure handling and redacted output. |

For a later authorized check, use a billing-disabled project with a verified free model. Export `GENIE_GOOGLE_KEY` and `GENIE_GOOGLE_MODEL` privately to the check process. Set `GENIE_LIVE=true` only for that process. The command `uv run --frozen python -m scripts.provider_check --authorized-one-request` uses a fixed synthetic search, no accounts or checkout, and no automatic retries. The command cannot verify billing status. Keep the application and regression environment at `GENIE_LIVE=false`. Never paste credentials into chat or logs.

## G · Regression and readiness

### Failures observed during development

- The first five shared tests failed on retry behavior, profile revision, setting a missing line, absent group events and duplicate consent. The browser check also reproduced the missing member indicator.
- The second pass exposed a 503 on cross-basket request-key contention and a rejected opt-out after lease expiry. Moving the key lock before either cart lock avoided the lock conflict. Separating the history case into the relevant test module kept fixture signups within the existing rate limit.
- Strict typing caught an untyped empty set and concurrency callbacks. The first unit run then included the database-only withdrawal test, which collided with an integration fixture. Adding its integration marker kept the suites separate. The initial private run selected 134 integration tests. The corrected run selected 135.
- A repeated browser run received 200 when the test read the cart immediately after clicking sign out. The test now awaits the logout response and sign-in screen before asserting 401. The [cross-process checks](../tests/python/test_interop.py) independently verify that a revoked session cannot be reused.

### Commands and observed outputs

Use the [local tool setup](PROGRESS.md#pinned-local-windows-tools) and [fixture instructions](../README.md#verify). The disposable Compose project was `twiggy-phase75dg` with `tests/integration/compose.yml`. The private suite used the original local catalogue and kit, loopback TLS and test accounts. Live models were disabled.

| Command | Final result |
| --- | --- |
| `docker compose -p twiggy-phase75dg -f tests/integration/compose.yml up -d` | Loopback PostgreSQL and Auth started. |
| `uv run --frozen python -m pytest --integration -q --tb=short -W error tests/python/test_shared_sync.py tests/python/test_extras.py` | 14 passed in the focused run. |
| `uv run --frozen python -m scripts.provider_check` | `Skipped. Explicit approval required.` Exit 2 as designed, without an outbound call. |
| `pnpm check` | Frozen lock, Ruff, Biome and TypeScript passed. BasedPyright reported `0 errors, 0 warnings, 0 notes`. Python reported `134 passed, 135 deselected`. All 13 web tests and both builds passed. |
| `pnpm test:integration` | `135 passed, 134 deselected in 138.08s` with the private inputs and HTTPS. |
| `pnpm test:e2e` | `8 passed (17.7s)` after awaiting sign out. |
| `pnpm run eval --target local --suite all --repeats 1` | `supplied 40 / 40` and `supplemental 4 / 4` in 31.10 seconds. |
| `uv run --frozen python -m pytest --integration -q -W error -m integration tests/python/test_shared_sync.py tests/python/test_extras.py` | Fresh synthetic database without private inputs. 11 passed, one private check skipped, two unit tests deselected. |
| `pnpm test:e2e tests/e2e/extras.spec.ts tests/e2e/accounts.spec.ts` | Synthetic stack. Three passed including logout, two private scenarios skipped. All skipped checks passed with the original local inputs. |
| `docker compose -p twiggy-phase75dg -f tests/integration/compose.yml down` followed by `docker compose -p twiggy-phase75dg -f tests/integration/compose.yml ps` | No services remained in the disposable project. |

Private run `local-f837d58203` matched the service and evaluator hashes. The recomputed summary accounted for all 44 measurements, with no reported violations or errors. Strict coverage remained **23 of 40 supplied** and **four of four supplemental**. The 20 unobserved expectations across 17 supplied cases matched the [independent controls](PHASE_7_5_ABC_REPORT.md). Those controls have a separate denominator.

The release archive contained 51 entries matching their sources. The original six SQL files and MCP contract matched the baseline. The archive excluded test and evaluation inputs. ZIP SHA-256 `393001786d8a718d3cda6fb322483cfed5c2df1de922f63e71c3d7f702ebe85a`.

### Review gate

The local build is ready for review. Real browser speech input and playback, live provider behavior, hosted infrastructure, public checkout and deployment remain unverified. No deployment or paid request was made. Phase 8 has not started.
