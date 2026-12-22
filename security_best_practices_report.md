# Twiggy Genie security and reliability review

22 December 2026 · Phase 7.5E · Local application and disposable fixtures

The review covered session and invitation handling, shared writes, checkout consent, history preferences, streaming, browser response headers and the optional provider boundary. The local fixes below address reproduced behavior. Hosting, operational controls and real provider handling still require validation. This review does not certify production security.

## Open items in priority order

| ID | Priority | Evidence and impact | Required before the affected use |
| --- | --- | --- | --- |
| 01 | High · external checkout | `apps/api/mcp.py:130`, `apps/api/db/identity.py:166`, `apps/api/db/orders.py:120`. A bearer client can present a valid confirmation. The service cannot establish that an external client showed a human the exact review. | Keep public checkout gated. Review the intended client's consent flow, identity and revocation behavior before enabling external use. |
| 02 | Medium · privacy | `apps/api/db/schema.py:166`, `:175`, `:188`, `:272`. A retry receipt stores basket details. Orders include delivery details, and closed groups retain their records. Access expiry does not erase these records. | Define retention, retry windows, deletion and backup handling. Keep order retention separate from opting out of history recommendations. |
| 03 | Medium · operational limits | `apps/api/accounts.py:18`, `apps/api/delegation.py:34`, `apps/api/chat.py:156`, `apps/api/db/threads.py:20`. Rate limits and delegated grants are process-local. Open event streams recheck sessions and query active memberships. Additional workers and proxies change the behavior and cost of these controls. | Keep one API process per local port. Before hosting, validate routing, forwarded addresses, connection limits, stream buffering and database capacity. |
| 04 | Medium · optional AI | `apps/api/genie/language.py:27` and `:390`. The optional provider receives a user-derived phrase. A short phrase can contain personal text even if the application omits saved profile fields. | Keep live use disabled by default. Confirm data handling and pricing before broader use. The isolated check uses only a fixed food request. No live assurance follows from mock responses. |

## Findings addressed locally

| ID | Priority | Observed behavior and change | Regression evidence |
| --- | --- | --- | --- |
| 05 | High · shared restrictions | A profile change could leave the shared version unchanged. A stricter exclusion could disappear after departure without an intervening edit. Profile writes now serialize with membership creation, lock groups in stable order, preserve restrictions and advance revisions. Guest budgets affect their contributions. See `apps/api/db/identity.py:180` and `apps/api/db/groups.py:210`. | `tests/python/test_shared_sync.py:60` and `tests/python/test_extras.py:138` |
| 06 | High · consent | A duplicate JSON action could enable history. The decoder rejects repeated keys recursively and ambiguous content types. Group requests reject unrelated fields. See `apps/api/accounts.py:38`, `:64` and `apps/api/db/groups.py:39`. | `tests/python/test_shared_sync.py:130` and `:162` |
| 07 | Medium · retries | Duplicate shared requests returned inconsistent responses. A subsequent concurrency test exposed a lock conflict across baskets. The service now locks the actor and request key before cart access, verifies current membership before replay and binds each shared receipt to the seat. See `apps/api/service.py:46`, `apps/api/db/commerce.py:102` and `apps/api/db/groups.py:148`. | `tests/python/test_shared_sync.py:35` and `:148` |
| 08 | Medium · stale approvals | Another review could replace the active one without changing cart version. Shared preview now requires a version. Only the owner can check a review against its token, cart, version and expiry. The event stream sends an empty refresh signal, without the token, member identifiers or basket data. See `apps/api/service.py:63`, `apps/api/db/groups.py:317` and `apps/api/chat.py:166`. | `tests/python/test_shared_sync.py:83`, `:109` and `tests/e2e/extras.spec.ts:178` |
| 09 | Medium · history | An abandoned chat could block consent withdrawal after lease expiry. Disable and clear now retire an expired turn under lock and still reject a live one. See `apps/api/db/memory.py:39`. | `tests/python/test_extras.py:292` |
| 10 | Low · browser hardening | Added MIME sniffing, frame and referrer protections at the API and local Vite servers. Vite also restricts the microphone to the same origin and disables camera and geolocation. See `apps/api/application.py:73` and `apps/web/vite.config.ts:5`. | `tests/python/test_shared_sync.py:162` checks the API. Repeat header checks on the final static host. |

An invitation permits an authenticated holder to see the kitchen, aggregate restrictions and seat count before joining. Treat the link as confidential. A guest's access can be revoked, but previously displayed information cannot be recalled. Review the [phase evidence](docs/PHASE_7_5_DEFG_REPORT.md) and [open decisions](docs/KNOWN_ISSUES.md) before release.
