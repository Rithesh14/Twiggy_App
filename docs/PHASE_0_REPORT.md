# Phase 0 completion report

21 December 2026 · Twiggy Genie · Local engineering foundation

## Executive summary

**The local Phase 0 acceptance checks passed. Work stops here for Rithesh Shetty’s review.** A clean copy installed from the frozen lockfile, passed strict checks, built the server and web app, and passed 17 Vitest and two Chromium tests. A disposable official MCP server and client exchanged real messages over loopback in two negotiated protocol versions. No ordering, authentication service, agent, database, public endpoint or live evaluation was built or run.

The original data and reference materials remain private and unchanged. The official dataset README was available. A standalone organizer brief and the original archive files were absent. The supplied master and revised kit are the working sources for remaining competition clauses. Their completeness against separate organizer terms is unverified.

## Intake and decisions

- Read the entire master prompt, reviewed the 21 pages of the supplied earlier PDF, compared their text with the revised plan, and inspected all 16 v2 kit files. These comprise four Markdown documents, the matrix, two audit artifacts, three contract files, five checks and the reference JavaScript module. Processed all six dataset files. Used no catalogue text as instructions.
- The earlier PDF assumes unavailable input files and generic food fields. The v2 plan and observed rows establish exact identifier formats, egg and Jain fields, zero spice, separate ratings, named vendors and per-line constraints. Use deterministic commerce ranking. Preserve all original expectations.
- The kit suggests early public repository creation, a deployed skeleton and first-day token issuance. The current request limits Phase 0 to local feasibility. Public work is deferred, as are real token issuance and database integration. No provider credentials or cloud subscriptions were required.
- One Fastify composition layer, one browser build and one shared contract package keep deployment and policy ownership simple. The future REST and MCP adapters share commerce use cases. Genie crosses a fixed HTTP MCP boundary. Database and agent code remain separate. The [architecture](../ARCHITECTURE.md) records responsibilities and the future transaction sequence before feature implementation.
- The [root instructions](../AGENTS.md) apply to Codex and to Gemini through [Antigravity’s documented workspace rule discovery](https://antigravity.google/docs/rules/). No second copy of active rules is required. The original prompt and local archive compare byte-for-byte at SHA-256 `22dd5dd6a8384f04f97d723cae896f1658756d73a239b567120d96129c80527b`. Antigravity session behavior was not exercised.
- Applied the named engineering guidance for scope, test-first checks, defect isolation, security and final verification. Graphify’s selection guidance favored direct inspection for this small new codebase. There was no existing graph. No private document indexing, model calls or additional graph tooling were needed.

## Dataset evidence

[The audit](DATASET_AUDIT.md) contains the full hashes, per-family counts, simulation choices, limitations and rerun commands.

| Check | Verified result |
| --- | --- |
| Source integrity | Six content digests match the v2 snapshot. CSV and JSON agree for 120 restaurants and 3,000 dishes. Every dish has a parent, every vendor has 25 offers and each of six cities has 20 restaurants |
| Range and identity | 430 zero-spice records, actual range 0–5. 739 repeated vendor/name groups involve 1,621 rows. 510 groups differ in price |
| Safety | Seven overlapping allergen tags, 875 empty lists, 193 egg-class rows and another 62 nonveg dishes with egg. 768 Jain-friendly rows are veg |
| Hours and text | 9 permanently disabled flags, 12 overnight schedules, 8 hostile descriptions across three attack goals |
| Supplied requests | 40 original IDs, 13 texts and 39 omitted budgets. The only supplied cap is ₹400. No profile is eggetarian |
| Static analysis | 17 candidates, 11 refusal/alternative, 6 clarification and 6 unavailable. Independent calculations reproduced all searchable counts and example totals and ETAs |
| Important correction | 8 searchable IDs have zero matches before policy. IDs 10 and 40 are counted as refusals alongside the 6 unavailable cases. Neither absence nor a safe refusal demonstrates successful checkout |
| Integrity limits | Repacked ZIP verified by member content only. No model, quality or official score follows from these checks |

## Requirements coverage

The [acceptance matrix](REQUIREMENTS.md) contains all **79 of 79** source IDs exactly once. An automated set and row-count comparison found zero missing, duplicate or extra IDs. Every row names a delivery phase, responsible component and observable evidence. Coverage is a plan, not an application pass rate.

- 12 brief, input and contract rows. 41 rows across M1–M6, split 4, 7, 11, 6, 6 and 7. Five engineering rows, three good-to-have rows, four bonus rows, one hidden-risk row, three walkthrough rows and ten dataset regressions.
- Streaming and readable traces map to P01, delivered history to P02, SSE tracking to P03 and live cart to G06. B01–B04 cover voice in and out, Hinglish, shared links and daypart suggestions.
- H01 expands to [15 proposed rehearsals](TEST_STRATEGY.md). The real hidden inputs are unknown. The 40 supplied scenarios require future end-to-end execution, with 25 distinct supplied IDs as the stated minimum. Keep scripted follow-up turns and direct stress cases separate.

## Repository and change inventory

All entries below are new except the four original private inputs, shown separately. No existing source was overwritten. Git was initialized locally on main under the workspace owner. Nothing was staged, committed, uploaded or pushed. Generated dependencies, caches, test output, build products and Git internals are omitted.

```text
twiggy-genie/
├── .env.example
├── .gitattributes
├── .github/workflows/ci.yml
├── .gitignore
├── .node-version
├── AGENTS.md
├── ARCHITECTURE.md
├── README.md
├── apps/
│   ├── server/
│   │   ├── package.json
│   │   ├── tsconfig.json
│   │   ├── src/{config,main,server}.ts
│   │   └── test/{config,health}.test.ts
│   └── web/
│       ├── index.html
│       ├── package.json
│       ├── tsconfig.json
│       ├── vite.config.ts
│       ├── src/{App.tsx,main.tsx,styles.css}
│       └── test/files.test.ts
├── packages/contracts/
│   ├── package.json
│   ├── tsconfig.json
│   └── src/index.ts
├── tests/
│   ├── e2e/health.spec.ts
│   └── mcp/{fixture.ts,transport.test.ts}
├── docs/
│   ├── DATASET_AUDIT.md
│   ├── DECISIONS.md
│   ├── IMPLEMENTATION_PLAN.md
│   ├── KNOWN_ISSUES.md
│   ├── MASTER_PROMPT.md                 private, ignored
│   ├── PHASE_0_REPORT.md
│   ├── PROGRESS.md
│   ├── REQUIREMENTS.md
│   └── TEST_STRATEGY.md
├── biome.json
├── package.json
├── playwright.config.ts
├── pnpm-lock.yaml
├── pnpm-workspace.yaml
├── tsconfig.base.json
├── tsconfig.json
└── vitest.config.ts
```

Originals remain at `.agents/AGENTS.md`, `1797832421911-twiggy_genie_v1/twiggy_genie_v1/`, `Twiggy-Genie-Kit-v2/Twiggy-Genie-Kit-v2/` and `Twiggy-Genie-Engineering-Plan.pdf`. All are ignored. Local verification tools are under ignored `.local/`. No empty commerce or AI packages, duplicate backends or production fixture paths were introduced.

## Versions and compatibility

Exact package patches were checked against registry metadata, including engines and peer ranges. [Decisions and official documentation](DECISIONS.md) record why the versions fit together. Later-phase packages were reviewed only.

| Group | Versions |
| --- | --- |
| Verification host | Windows, Node 24.24.0 LTS, pnpm 12.30.1, Python 3.14.2, jsonschema 4.26.0. Original Node 24.12.0 also ran the reference checks |
| Foundation | TypeScript 7.1.2, @types/node 24.19.5, Fastify 5.12.10, Zod 4.6.7 |
| Web | React and react-dom 19.3.1, @types/react 19.3.4, @types/react-dom 19.3.0, Vite 8.4.5, @vitejs/plugin-react 6.3.1, Tailwind CSS and @tailwindcss/vite 4.3.5 |
| Test-only SDK | @modelcontextprotocol/client and @modelcontextprotocol/server 2.6.0, @modelcontextprotocol/node 2.1.3, @modelcontextprotocol/fastify 2.0.1 |
| Quality | @biomejs/biome 2.6.11, Vitest 5.1.2, @playwright/test 1.66.1 and Chromium headless shell 161.0.8219.4 |
| CI actions | checkout 7.0.1, setup-node 7.2.0 and pnpm/action-setup 6.1.1 pinned by full release commit |
| Phase 1 candidates | @supabase/supabase-js 2.120.1, drizzle-orm 0.45.4, drizzle-kit 0.31.11 and postgres 4.3.0 |
| Later candidates | fast-check 5.0.1, @modelcontextprotocol/inspector 2.20.0, ai 7.1.16 and @ai-sdk/google 4.0.147 |

## Verification record

Commands below use the pinned executables on PATH. Windows used pnpm.exe or the npm shim. Working directory was the project root except for the isolated copy. No global package installation was necessary.

```powershell
node --version
npm.cmd --version
python --version
pdfinfo Twiggy-Genie-Engineering-Plan.pdf
git init -b main
npm.cmd install --prefix .local/tools --no-audit --no-fund --no-save --ignore-scripts pnpm@12.30.1 node-win-x64@24.24.0
pnpm install --no-frozen-lockfile
pnpm install --frozen-lockfile --offline
pnpm exec playwright install chromium --only-shell
pnpm build
pnpm typecheck
pnpm test
pnpm check
pnpm test:e2e
pnpm audit --audit-level low
git status --short --branch
```

For the private checks, `$k` and `$d` denote the kit and dataset directories listed in [the reproduction procedure](DATASET_AUDIT.md).

| Command or check | Actual outcome |
| --- | --- |
| `python -m zipfile -c .local/repacked.zip $d` | Created temporary ZIP from the unaltered source folder |
| `python -B "$k/checks/reproduce.py" .local/repacked.zip` | PASS · 34 comparisons, 6 clarification annotations, 8 description invariance cases, 1,536,000 food-rule combinations, clock, boundary, rejection, swap and quantity checks |
| `python -B "$k/checks/audit_v1.py" .local/repacked.zip --out .local/audit` | 3,120 records checked. Both generated files matched after text normalization |
| `node --test "$k/checks/policy.test.mjs"` | 35 passed, 0 failed, 0 skipped |
| `python -B "$k/checks/verify_contracts.py"` | PASS · eight inputs, eight outputs, token request and response, positive and negative examples |
| Independent Python checks | Direct CSV/JSON field comparison, aggregates, independent distance and eligibility calculations, source hashes, example and expectation comparisons. The draft gaps below were positively reproduced |
| `pnpm install --frozen-lockfile --offline` in fresh temporary copy | 131 packages reused from the populated store. No existing node_modules, dist or private data. Lockfile unchanged. This tested a clean working directory with cached packages |
| `pnpm check` | Lint and format passed. Root, contracts, API and web TypeScript checks passed. 4 Vitest files, 17 passed. API and contract compilation and production Vite build passed |
| SDK fixture with Vitest | Server on ephemeral 127.0.0.1 port. Two versions negotiated, 2025-11-25 legacy and 2026-07-28 auto. Discovered probe, echoed fresh UUID and bound identity, verified structured and text parity, rejected forged user_id, 401 missing/wrong bearer and 403 hostile origin |
| `pnpm test:e2e` | 2 passed in Chromium. Mobile retry and actual API recovery after one injected 503, plus rejection of malformed success |
| `pnpm dev` through disposable Playwright startup configuration | 1 smoke passed. Ports 3000 and 5173 both returned `200 {"status":"ok"} no-store`. Inspected 360 and 1000 pixel renders |
| `pnpm start` through disposable Playwright startup configuration | 1 smoke passed. Compiled server returned 200, both later routes returned 404. Synthetic cookie and bearer markers absent from observed logs |
| `pnpm audit --audit-level low` | “No known vulnerabilities found” at check time. This covers reported dependency advisories only |
| Structural checks | Biome detected all three test imports from forbidden boundaries. YAML parsed, actions use full hashes and read-only permissions. Git ignores, source digests, archive equality, local links and built asset markers checked |
| GitHub-hosted workflow, live model, database, Inspector and remote deployment | **NOT EXECUTED**. No remote, public service, credentials or live-inference authorization in this phase |

### Failures found and resolved

- The sandbox blocked registry and store-lock operations. Approved dependency commands used the required access. The initial sandbox-created Git metadata caused an ownership warning for the real user. Reinitialized the empty repository under the workspace owner without global trust changes.
- Initial tests exercised missing modules and then failed on unregistered routes and exponent/whitespace port values. Added the liveness route and fixture and validated decimal syntax before conversion. The browser tests initially failed on the missing status element and passed with the implemented UI.
- Runtime SDK tests passed before strict checking exposed TS2379 on optional Node method and URL values. Passing Fastify’s resolved strings fixed the handoff without disabling strict compiler options.
- Local Biome schema inspection identified the current import-cycle rule group and Tailwind parser option. Fastify’s deprecation warning led to using LogController. The remaining Playwright color-environment warning did not affect results.
- A final workspace lint run caught a stale pnpm cache junction after the isolated copy was discarded. Biome now skips traversal of the ignored local cache and private reference directories. Warnings remain fatal.

## Final security and architecture review

| ID | Priority and disposition | Evidence and handling |
| --- | --- | --- |
| 01 | High · fixed locally | Vite initially returned 200 for private prompt and intent files over loopback. `apps/web/vite.config.ts:8–14` limits filesystem paths. Reprobes returned 403 for both. `apps/web/test/files.test.ts:5–21` checks the boundary without any private input |
| 02 | High · before real checkout | The draft generic error branch allows a retryable, incomplete RECONFIRM_REQUIRED. Require a discriminated replacement challenge, transactional single use, revalidation and owner-only recovery. See [open issues 04–07](KNOWN_ISSUES.md) |
| 03 | High · before data or order writes | The token and tool schemas allow bad precision, blank inputs, conflicting spice limits and unknown but well-formed IDs. Validate semantics and ownership separately. Do not import the in-memory example as the domain |
| 04 | Medium · contained | `tests/mcp/fixture.ts:6–41` uses disposable test identity only. `apps/server/src/main.ts:13` binds loopback. `apps/server/src/server.ts:6–18` caps bodies, disables automatic request logging, redacts headers and registers liveness only. Production auth and remote controls still require dedicated tests |
| 05 | Medium · review before release | `.gitignore:1–25` excludes original sources, prompt archive, credentials and local evidence. Public redistribution and repository timing are unconfirmed. CI needs a hosted run. Keep private inputs out of build contexts as well as Git |
| 06 | Low · follow-up | `pnpm-workspace.yaml:7–8` contains a version-specific same-day release exception added by pnpm. Retire it after the waiting period. No blanket age or integrity checks were disabled |

## Phase 0 acceptance and readiness

- [x] Reviewed the supplied materials, verified all six source hashes and independently reconciled the dataset and intent evidence.
- [x] Preserved the complete master and established shared permanent instructions and a separate phase handoff.
- [x] Recorded 79 mapped requirements, supplemental risks, future test plans and explicit package boundaries.
- [x] Verified current dependencies, pinned a strict pnpm workspace and configured read-only GitHub Actions.
- [x] Built and started the Fastify and React/Vite health slice and tested browser recovery.
- [x] Demonstrated real Streamable HTTP traffic using the official SDK in isolation.
- [x] Repeated local checks from a clean copy and reviewed file boundaries and private inputs.
- [x] Recorded outstanding risks and left later application features unimplemented.

**Ready for Phase 1 review.** There is no known local foundation blocker. Before implementing identity and data, confirm any additional official contract details and establish an authorized private PostgreSQL test environment. Public release remains gated on organizer terms and actual external evidence. The [handoff](PROGRESS.md) contains the starting point for another engineer. Phase 1 has not begun.
