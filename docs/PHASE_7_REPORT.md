# Phase 7 · Preferences and ordering options

22 December 2026 · Local verification only · Python API and React browser

## Behavior and evidence

| Requirement | What changed | Check |
| --- | --- | --- |
| P02 · Memory | `prefer_usual` reads the current user’s latest five delivered orders only after opt-in. Frequency wins, with recency breaking ties. The existing MCP path applies current prices, food rules, city, hours and budget. | The scripted shopper saw no suggestion before delivery, then a matching option, a separate review and a new order only after approval. A lowered budget removed eligibility. Clearing excluded prior deliveries and disabling turned suggestions off. |
| B01 · Voice | Start listening explicitly. Only a final transcript becomes an editable draft. A ten-second limit, cancellation on state changes and mutually exclusive playback keep partial or replayed speech out of checkout. | Simulated Chromium input of “yes” sent zero chat requests. The denial and unsupported-engine paths preserved typing. A simulated local voice received the ₹272 total, ETA and confirmation question and could be muted. |
| B02 · Hinglish | Normalize common Roman Hindi quantities, ingredient exclusions, spelling variants and edits. Localize common replies. Ambiguity returns a clarification. | In Mumbai at 19:00, “Do pani puri chahiye, moongfali bilkul nahi, teen sau se kam.” and the paired English search both produced a review of two D1228 portions at ₹272 with peanut excluded. |
| B03 · Shared cart | A separate fixed kitchen, eight seats including the owner, a 15-minute invitation and one version for the whole group. Only the owner can check out. | Two independent accounts exercised contribution limits, restrictions, simultaneous edits, stale review rejection, guest removal, leave, expired invites and private receipts. A ₹2,000.01 group required two separate approvals. |
| B04 · Time | Current IST by default. `TWIGGY_CLOCK_IST` accepts a server-only HH:mm override. Menu and search prefer relevant food families after eligibility. Replacement ranking stays independent of daypart. | In the fixed menu, Idli led at 10:30, Biryani at 19:00 and nothing was offered at 03:00. A peanut-containing item was excluded throughout. |

## Design boundaries

Voice recognition requires local processing and an installed English language pack. The optional [browser capability](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition/processLocally) has limited availability. This implementation keeps microphone audio on the device instead of using the proposed server transcription path. The application never receives raw audio. Sending the corrected text uses ordinary chat. Playback requires a local English voice and omits the address. Typing remains available.

See [decisions](DECISIONS.md) for defaults and [architecture](../ARCHITECTURE.md) for authorization and transactions. Only the invite digest is stored server-side. The browser consumes the invite from the URL fragment. The owner budget becomes the visible group cap. The group combines food restrictions and watches contributions with a two-second poll while open. Checkout rechecks under lock. One active review per user means opening a new review can invalidate another tab’s previous approval. Members can only change their own quantities. Ending membership removes its items and revokes the link. The group keeps restrictions already applied.

## Failures found during development

- Initial tests lacked the new modules and controls. Follow-up checks caught ambiguous “do ya teen”, an incomplete clock fixture and unsafe input typing. A consent action now has to match one complete request.
- A guest leaving could lose the ability to persist their own removal under row security. The server authorizes self-removal under the group lock, then applies that removal as the owner. A tightened contribution budget blocks checkout while preserving access to remove items.
- Reloading history settings could interrupt the event connection and leave approval disabled. Refresh now preserves the connection. Type checks also caught optional invite handling and incompatible mock syntax.
- The first complete private integration run passed 103 tests and failed `test_chat_flow`. Daypart weighting had changed a milder swap from ₹200 to ₹572. The fix excludes replacements from daypart ranking. The original assertion remains unchanged.

## Verification

Use the [local tools](PROGRESS.md#pinned-local-windows-tools) and [fixture setup](../README.md#verify). The only database used for these checks was the disposable local stack. Apply `pnpm db:migrate` before upgrading an existing development database. The new revision is `extras` after `genie`. The API does not migrate on startup.

| Command | Observed local result |
| --- | --- |
| `pnpm check` | 90 Python and 13 browser unit tests passed. Ruff, BasedPyright, Biome, TypeScript and both builds passed. |
| `pnpm test:integration` with private catalogue, kit contracts and `TWIGGY_MCP_HTTPS=1` | 104 passed in 124.10 s on the corrected code. |
| `pnpm test:e2e` with `TWIGGY_ACCOUNT_E2E=1` and private catalogue | 7 passed in 16.4 s. The guest changed the basket from ₹272 to ₹544. The owner saw both totals, lost the old approval control and reviewed again before placement. |
| `pnpm run eval --target local --suite all --repeats 1` | The existing model-disabled regression script reported `supplied 40 / 40` and `supplemental 4 / 4` in 31.67 s. |
| `pnpm test:integration` and `pnpm test:e2e` after recreating the database without private inputs | 99 integration tests passed and 5 skipped in 94.66 s. Chromium passed 4 and skipped 3 in 9.7 s. The private run covered the skipped tests. |

After the synthetic run, `docker compose -p twiggy-phase7 -f tests/integration/compose.yml down` removed the two disposable containers and network. The corresponding `ps` command listed no running services.

The private run `local-cbd245631b` reconciled with the service and evaluator hashes and all 44 measurements. Of the 40 supplied cases, 23 exercised all expected checks. The other 17 had unobserved conditions, including some allergen, injection and confirmation checks. All four supplemental cases exercised their expectations. No timeouts or committed safety violations were reported. The supplied cases averaged 2.575 business calls and 517 ms each, with a 448 ms median and 1,227 ms p95. Provider cost was $0. See the [evaluation method and limitations](PHASE_6_REPORT.md). One repeat cannot establish reliability on new requests.

The release bundle contains 51 files. A byte comparison against the private baseline verified all six original SQL sources and the public MCP schema. Release files matched their workspace sources and excluded tests, private inputs and evaluation code. API ZIP SHA-256 `97120b5e906a9e4aff70fa90340c5a4e39070e8ab3de42f3b99f16fced295c17`.

## Still unverified

**NOT EXECUTED** · Actual microphone capture, real recognition and playback on the demo device, live model calls, hosted services, external invitations, production migrations and deployment. Device testing should verify recognition of quantities and negation, permission denial, mute and recovery by typing. No scores or production guarantees follow from these checks.
