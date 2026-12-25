# Phase 8 hands-on fixes

These changes follow user testing of the local release. They leave the SQL migrations, eight MCP tool schemas, original catalogue and baseline commit unchanged.

## Reproduction and fixes

- The old API returned 400 for an address with no coordinates. Chromium found two required coordinate inputs. Profile setup now needs only an address, city, diet, budget and optional allergen choices. Changing the city or address refreshes the distance estimate. Edit profile opens a dialog.
- The local parser classified “what?” as a search. New help responses offer examples. A mocked timeout previously returned no results. The controller now makes a read-only local search with the parsed filters. A test caught an early implementation that masked the provider failure in a separate diagnostic. The parser retains the unavailable status and only the controller recovers.
- At 360 × 740 the floating basket covered the input. The mobile basket now follows the composer in the layout. The browser test checks their bounding boxes. A new result starts at the answer and first dish. Earlier exchanges in this tab retain both sides.
- The speech selector checks pack availability on supporting browsers and offers a download separately from listening. Simulated tests cover unsupported languages, denied permission, partial and late results, playback and editable drafts. Sign-in replaces private chat on an expired session.

## Verification

Run from the project root with the frozen environment and disposable database described in the [README](../README.md). Live inference was off.

- `pnpm test:integration` with the local catalogue, kit contracts and `TWIGGY_MCP_HTTPS=1` returned `141 passed, 144 deselected`. [Inspector](../tests/python/test_inspector.py) compared discovery and exercised all eight tools over local HTTPS. [Genie tests](../tests/python/test_genie.py) verified authenticated chat calls and failure with MCP offline.
- `pnpm check` passed lint, formatting, strict types, 144 Python unit tests, 13 web tests and the production build. The SHA-256 of `dist/twiggy-release.zip` was `04a4f38b2e4999595eafdd661c13511bac8589b5f8423838647dd6aa6bd100a8`.
- `pnpm test:e2e` with `TWIGGY_ACCOUNT_E2E=1` against the local API and Vite preview returned `11 passed (20.1s)`.
- An extra temporary screenshot case exhausted the ten-signup limit during one run. The temporary case was removed after visual inspection. Rate limits were unchanged.

Live provider requests, real microphone capture, actual speech pack installation and hosted deployment were not executed. See [remaining limits](KNOWN_ISSUES.md).

## Menu replay

The first replay reproduced the range and follow-up failures. The local parser treated “I mean” as a dish, and it rejected both price ranges before menu discovery. The catalogue compared the typed size against punctuation in the stored label. Matching now keeps the size words while ignoring parentheses. Ambiguous matches require an explicit choice. The MCP schemas did not change.

The isolated test used a Mumbai eggetarian profile, no excluded allergens, a ₹2,000 budget, an empty basket and 19:00 IST. The Hinglish request returned three eligible dosa choices at ₹409 each. Repeated large egg biryani requests returned a choice of kitchens with no automatic basket write. Selecting the first item produced a review without placement. See [conversation tests](../tests/python/test_menu_conversation.py).

- The [parser matrix](../tests/python/test_language.py) exercises 1,200 combinations of dish, lead-in, endpoints and currency phrasing. A separate scan checked text matching for all 2,318 catalogue rows containing parentheses. Matching a label does not guarantee eligibility or restaurant availability.
- The local-only command `.venv/Scripts/python.exe .local/menu_matrix.py` with the project root on PYTHONPATH and the original CATALOGUE_DIR returned `864 menu combinations, 40926 matches verified`. This in-memory check covered all six cities, four diets, three allergen profiles, three caps and four queries. Counts include repeated dishes across checks.
- Four initial integration setups were rate-limited. The new cases now use a separate module-scoped test server with unchanged limits. The isolated run of `uv run --frozen python -m pytest --integration tests/python/test_menu_conversation.py -q --tb=short` returned `5 passed`.
- Running the suites concurrently caused one Chromium profile setup to return a city menu error while the integration fixtures were active. Keep these suites sequential.
- Model requests were disabled. Mocked provider responses exercise the application boundary only. The service status and model output in the reported session are unknown.

### Final verification for the menu replay

- `pnpm check` passed formatting, lint, strict types, 192 Python unit tests, 13 web tests and the production build.
- `pnpm test:integration` with the private catalogue, contracts and loopback HTTPS Inspector returned `146 passed, 192 deselected in 167.37s`.
- After integration teardown, `pnpm test:e2e` with local test accounts and Vite preview returned `11 passed (19.7s)`.
- `Get-FileHash dist/twiggy-release.zip` confirmed SHA-256 `b1dbdcdbdad2298795f144f5efeef649c565d1a37b271e44619b8ee882dc7195`. The running demo was left untouched.

## Dialogue replay

The [conversation regression suite](../tests/python/test_dialogue.py) exercises chat through the API and authenticated MCP on disposable services. It includes a long English and Hinglish shopping conversation, the egg and mildness sequence, a pizza-to-dosa switch, selection by position, quantity edits and profile changes. The local demo uses deterministic parsing. The optional model adapter has authority only to suggest a search phrase. No live inference was run during this review.

- **Delivery.** An aggregate check found a legacy profile point about 7,538 km from its city centre. Travel at the simulator's 18 km/h accounts for roughly 25,127 minutes before preparation. Address points over 100 km from the city median now use the same estimate as new signups. This threshold is a local engineering choice. The original six restaurant clusters fit within 14 km of their respective medians. No saved addresses were rewritten and no delivery times were clipped.
- **Conversation.** The parser mistook question wording, descriptive words and ordinal selections for dish names. A past Hinglish message also affected later English replies. The controller now handles greetings, budget answers, time limits, changes of dish, spice refinements and the current numbered menu. It asks about unclear preferences and reports basket quantities, totals and refusals. It cannot infer nutrition from menu names.
- **Enforcement.** Typing a dish name and resolving a spice conflict could lose earlier exclusions. A previous replacement could survive a new budget. Regression checks cover both failures, stale options after profile edits, upper limits on quantity changes and invalidated previews. Fresh explicit searches keep profile and active basket policy. The restaurant must match the current basket. An added item still needs a fresh review and approval for checkout.

For an empty Mumbai eggetarian basket, no saved exclusions, ₹2,000 and 19:00 IST, the local in-memory check `.venv/Scripts/python.exe .local/eta_replay.py` with the project on PYTHONPATH found 14 matches within 20 minutes and 26 within 25 minutes. The first four of 16 vegetarian Chinese matches under ₹500 took 48, 48, 36 and 36 simulated minutes. No eligible pizza or dessert appeared. With a strict ₹400 cap, the first mild egg choice was ₹286. Two cost ₹572, so the second portion must be refused. These are catalogue examples at a fixed time. The private input and temporary diagnostic script are excluded from the release.

### Verification for the dialogue replay

- The initial isolated parser run had 15 failures. Integration replays exposed incorrect offers, missing exclusions and stale selections. The first full integration run returned `1 failed, 155 passed`. A repeated order with an explicit 30-minute allowance was stuck on a previous 19-minute search with zero matches. After correcting this, `uv run --frozen python -m pytest --integration tests/python/test_dialogue.py tests/python/test_genie.py -m integration -q --tb=short` returned `19 passed, 30 deselected`.
- Further cases reproduced a bare currency answer failure and lost exclusions after a spice conflict. The replacement test initially used the cheapest item. With a higher-priced starting item it reproduced the stale replacement after a budget cut. After fixes, `uv run --frozen python -m pytest --integration tests/python/test_dialogue.py -m integration -k "ingredient or pending or pivot" -q --tb=short` returned `3 passed, 37 deselected`.
- `pnpm check` passed the lock, lint, format, type and build checks, 222 Python unit tests and 13 web tests. `Get-FileHash -LiteralPath dist/twiggy-release.zip` confirmed SHA-256 `eedc25ea777a298bb70408b79fbdb6fe980fb06cbb410a4618d400000b8dd702`.
- `pnpm test:integration` with the original local catalogue, kit contracts and `TWIGGY_MCP_HTTPS=1` returned `156 passed, 222 deselected in 218.35s`. `pnpm test:e2e` with disposable accounts after integration teardown returned `11 passed (20.3s)`. The browser tests used Vite preview and simulated speech. The disposable stack was stopped after these checks.
- `docker compose -f deploy/demo.yml build setup` built the local image. `docker compose -f deploy/demo.yml up --no-deps -d --force-recreate --wait api` returned `Container twiggy-demo-api-1 Healthy`. The database and Auth containers remained running. No seed or migration was run on the demo. `Invoke-WebRequest` returned HTTP 200 for `/`, `/healthz` and `/readyz`. The served JavaScript matched the build by SHA-256. Container hashes of the controller, conversation, language and identity modules matched the working tree.
- Live model calls, real microphone input and public deployment were not executed. The tests do not establish unrestricted conversational accuracy or a live model score.
