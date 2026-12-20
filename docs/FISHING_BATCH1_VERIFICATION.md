# Fishing Batch 1 reviewer-gap verification ? 2026-09-10

Latest continuation addendum: the earlier NULL/absent-highest limitation below is superseded. Startup now adds an absent boat_tier column and normalizes SQL NULL to 1 before grants and lifetime-gold reconciliation. Synthetic omitted/default, NULL and absent-column cases preserve full rows except expected highest/selection repairs across two startups. Added committed-method AST verification and a spy proving medal recomputation receives adjusted weight only on boat 5; boats 1-4 and 6-9 never call it. Only service.py, the reviewer test and this report were edited in this latest continuation.

Latest results: combined fishing suites 69 passed (53.403 seconds), including 74,371 differential roll probes; broader offline suites 24 passed; both renderer suites passed; Python compilation, both JavaScript syntax checks, and excluded git diff --check passed. All ten original configuration fixture entries match HEAD. The direct Codex response contains the complete current report.

The prior unrestricted git diff --stat access disclosure below remains valid. In the latest continuation an rg --files glob failed to suppress the protected filename from its listing; no content was read. Subsequent searches were scoped to source/tests/docs. No SQLite connection targeted the protected database.

The remainder records the preceding continuation and its inventory, not the latest continuation's edits.

Prior accidental access disclosure: an earlier unrestricted `git diff --stat` accidentally accessed `data/fishing.db`. That was a mistake. It is not accurate to claim that the database was never accessed. No SQLite command or test in this continuation targeted it. Every subsequent Git search/status/diff used the explicit `:(exclude)data/fishing.db` pathspec. Runtime data content was not inspected in this continuation; its current database status was deliberately not rechecked.

## Changes made in this continuation

- `bot/fishing/service.py`: restore the exact historical rolled medal and rounded weight; recompute medals only after a configured boat weight modifier. Clamp selected-boat lookup and status names to configured hulls while preserving stored integer high-water marks above the table and valid selections.
- `tests/test_fishing_expansion.py`: replace the incompatible medal/rounded-weight agreement assertion with an exact frozen-legacy comparison; retain probability and point assertions.
- `tests/test_fishing_reviewer.py` (new): exact currency/row preservation, marker matrix, historical integer tier edges, and deterministic differential regressions.
- `tests/fishing_legacy_methods.py` (new): two frozen historical methods used as the differential oracle.
- `docs/FISHING_GAME.md`: correct rounding and historical boat-edge descriptions.
- `docs/FISHING_BATCH1_VERIFICATION.md`: this corrected evidence and inventory report.

Currency migration code required no further change. Marked legitimate balances are preserved exactly, including zero, gold greater than points, points greater than gold, both historical grant identities, and integers above 2**53. Both absent/present split and grant markers are tested independently. Unmarked overloaded gold moves to max(existing points, old gold); the separate absent grant marker applies the historical minimum. Repeated startup preserves all other row fields and selections. The pre-existing old-schema tests cover absent columns and retained species/lake records.

The differential suite compares 74,371 deterministic roll probes against committed legacy code for the original nine species: both sides and exact values of cumulative probability boundaries, all one-decimal rounding transitions and their adjacent floating-point values, thresholds and endpoints. Award comparisons cover boats 1?4 and boat 5 after its modifier at threshold-adjacent values, comparing events, medals, weights, points, medal statistics, records and aggregate totals. It does not assert that the expansion's intentionally changed species-target distribution equals legacy targeting.

Integer highest tiers -10, 0, 1, 4, 9, 10 and 99 are exercised against missing, invalid and valid selections through repeated startup, snapshot, status, no-catch and treasure reward paths. Below-one values reconcile to the available Raft; above-table high-water marks remain stored. Arbitrary text/NULL highest tiers are outside the historical INTEGER NOT NULL contract and are not claimed supported.

## Repository/history evidence and attribution limits

No applicable AGENTS.md was found in the repository, searched subdirectories or checked parent locations. The first attempted `Get-Content AGENTS.md` reported that the file was missing; optional parent-file checks also found none.

HEAD is `daa8a21` (control center and others). Fishing service history includes `af53043`, `0da14b6`, `bd76519`, and `1b0495e`. The split marker and clamped legacy boat lookup appear in `1b0495e`; the separate grant is added in `0da14b6`. The service at HEAD has last changed in `af5304386b6244212a814ccb233ce4447075630a`. Both frozen method ASTs match HEAD exactly; the original configuration JSON fixture also matches HEAD exactly.

Inspection commands (all completed; Git printed only line-ending notices where applicable):

```powershell
git status --short --untracked-files=all -- . ':(exclude)data/fishing.db'
git diff --stat -- . ':(exclude)data/fishing.db'
git log -8 --oneline -- . ':(exclude)data/fishing.db'
git diff -- bot/fishing/service.py ':(exclude)data/fishing.db'
git log --oneline --all -- bot/fishing/service.py ':(exclude)data/fishing.db'
git log -p --all -- bot/fishing/service.py ':(exclude)data/fishing.db'
git log -p -G 'currency_split|fishing_points|boat = BOATS' -- bot/fishing/service.py ':(exclude)data/fishing.db' | Select-String -Pattern 'currency_split|fishing_points=gold|boat = BOATS|commit ' -Context 3,3
git diff -- bot/overlay_server.py bot/main.py tests/offline_main.py tests/test_cleanup_lifecycle.py bot/commands/media_overlay.py ':(exclude)data/fishing.db'
git diff --numstat -- . ':(exclude)data/fishing.db' ':(exclude)data/**'
git diff --unified=0 -- bot/commands/custom_text_cog.py bot/control_center.py bot/control_static/dashboard.js bot/control_static/index.html bot/control_static/style.css tests/test_control_center.py tests/test_custom_text_cog.py ':(exclude)data/fishing.db' | Select-String -Pattern '^diff|^@@|^\+class |^\+def |^\+    def |^\+async |^\+function '
git diff -- bot/fishing/service.py tests/test_fishing_expansion.py docs/FISHING_GAME.md ':(exclude)data/fishing.db'
git cat-file blob HEAD:bot/fishing/service.py
git cat-file blob HEAD:bot/fishing/config.py
```

The exact blob reads above were invoked through Python subprocesses for AST extraction/comparison; they read only those named source blobs. File searches used `rg` with data/.git/.venv exclusions or explicit source/test/document paths. No repository-wide blob traversal was performed.

Pre-existing shared overlay diffs establish app-factory extraction in `bot/overlay_server.py`, app reuse across retry in `bot/main.py`, and matching offline/lifecycle/assembly tests. These are shared overlay changes already present at continuation start; this continuation did not modify them. Their inclusion in the original Fishing task cannot be established from Git alone. `bot/main.py` also has separate control-center wiring. `bot/commands/media_overlay.py` adds command-inventory category metadata, supporting control-center attribution despite its overlay-related filename. Command-store/inventory modules, dashboard CRUD/filtering, and their tests/docs support a separate control-center workstream. These are content-based classifications, not claims about uncommitted authorship or original task ownership.

## Exact continuation-start inventory

The following is verbatim excluded status output: 26 tracked modified paths and 14 untracked paths. The protected database is excluded, so this is exact for the permitted scope, not an assertion of a clean or unchanged database. Its earlier disclosed dirty/access state is retained above.

```text
 M bot/commands/custom_text_cog.py
 M bot/commands/fishing_cog.py
 M bot/commands/media_overlay.py
 M bot/control_center.py
 M bot/control_static/dashboard.js
 M bot/control_static/index.html
 M bot/control_static/style.css
 M bot/fishing/config.py
 M bot/fishing/service.py
 M bot/main.py
 M bot/overlay_server.py
 M bot/overlay_static/fishing/fishing.css
 M bot/overlay_static/fishing/fishing.js
 M data/autoplay_state.json
 M data/coup_state.json
 M data/new_follower_state.json
 M data/playlist_cache.json
 M data/user_quarters.json
 M data/wheel_state.json
 M data/wotd_state.json
 M docs/FISHING_GAME.md
 M tests/offline_main.py
 M tests/test_cleanup_lifecycle.py
 M tests/test_control_center.py
 M tests/test_custom_text_cog.py
 M tests/test_fishing_service.py
?? bot/command_inventory.py
?? bot/custom_text_commands.py
?? docs/FISHING_BATCH1_VERIFICATION.md
?? docs/control-center-sprint2.md
?? docs/control-center-sprint3-results.txt
?? docs/control-center-sprint3-review.md
?? docs/control-center-sprint4.md
?? tests/control_commands_ui.cjs
?? tests/fishing_original_config.json
?? tests/fishing_renderer.cjs
?? tests/test_command_inventory.py
?? tests/test_custom_text_commands.py
?? tests/test_fishing_expansion.py
?? tests/test_overlay_assembly.py
```

Fishing-scoped existing paths: configuration/service/cog, fishing CSS/JS, Fishing guide/report, fishing service/expansion tests, original configuration fixture and renderer test. Shared paths: overlay_server, mixed main.py, offline_main, cleanup_lifecycle and overlay_assembly tests. Control-center paths: remaining bot/control_static, custom text, inventory, control-center tests/docs. The seven listed data JSON paths are runtime changes of unknown provenance; their contents were not inspected or modified. Dirty status alone does not establish ownership.

Non-data files in the initial inventory were SHA-256 compared before/after this continuation. Only the four existing files named in the Changes section changed; the two new test files were added. Shared overlay and unrelated files remained byte-identical. Runtime data was excluded from hashing. A temporary inventory JSON was created under tests and removed after this comparison.

## Disposable database creation

`TemporaryDirectory(prefix="fishing-review-")` creates an OS temporary directory for each new reviewer test. `FishingService` explicitly creates `current.db` there; the differential test also creates `legacy.db` from scratch and inserts an identical synthetic angler. All connections are closed and the directory (including WAL/SHM files) is cleaned up by unittest cleanup. Existing Fishing suites likewise create `TemporaryDirectory` databases named `fishing.db` or `isolated.db`. They are not copies of the protected database. Migration tests alter only those generated schemas and markers. No application startup, live Twitch/OBS session, installation or network test was run; overlay bind behavior is mocked.

## Exact verification commands and outcomes

All commands run from `C:\dev\mean-gene-bot`.

```powershell
python -m unittest tests.test_fishing_service tests.test_fishing_expansion -v
```

62 passed, exit 0. After strengthening the legacy assertion, `python -m unittest tests.test_fishing_expansion.BoatTests.test_unmodified_medals_preserve_legacy_roll -v` passed 1 test, exit 0.

```powershell
python -m unittest tests.test_fishing_reviewer -v
```

4 passed in 47.710s, exit 0; 74,371 differential roll probes.

```powershell
python -m unittest tests.test_overlay_assembly tests.test_cleanup_lifecycle tests.test_storage_audit tests.test_research_policy -v
node tests/fishing_renderer.cjs
```

24 passed, exit 0. Printed port-19000 retry is an injected bind failure. Both compact/AFK renderer suites passed, exit 0, covering all nine hulls, Sheriff variants, legacy state, WebSocket dispatch, selections and deduplication.

```powershell
python -m unittest tests.test_fishing_expansion.BoatTests.test_existing_schema_migration_defaults_and_preserves_statistics tests.test_fishing_expansion.BoatTests.test_historical_schema_and_records_survive_idempotent_migration tests.test_fishing_expansion.BoatTests.test_historical_grants_preserve_high_boats_points_and_selection tests.test_fishing_service.FishingServiceTests.test_existing_angler_gold_grant_migration_is_idempotent tests.test_fishing_reviewer.ReviewerTests.test_exact_marked_currencies_and_all_unrelated_fields tests.test_fishing_reviewer.ReviewerTests.test_marker_matrix_retains_overloaded_currency_and_grant tests.test_fishing_reviewer.ReviewerTests.test_historical_integer_highest_edges_keep_selection_and_fields -v
```

7 migration/preservation checks passed, exit 0.

```powershell
python -m compileall -q bot/fishing bot/commands/fishing_cog.py bot/overlay_server.py bot/main.py tests/test_fishing_service.py tests/test_fishing_expansion.py tests/test_fishing_reviewer.py tests/fishing_legacy_methods.py tests/test_overlay_assembly.py
node --check bot/overlay_static/fishing/fishing.js
node --check tests/fishing_renderer.cjs
git diff --check -- . ':(exclude)data/fishing.db' ':(exclude)data/**'
```

All exit 0; only Git LF/CRLF notices. Additional explicit whitespace check covers untracked Fishing files. No test failed in this continuation. One documentation edit initially failed decoding with the Windows default cp1252 codec; it was rerun successfully using explicit UTF-8.

Final excluded status: the exact start inventory above plus `?? tests/fishing_legacy_methods.py` and `?? tests/test_fishing_reviewer.py`, with every other status entry unchanged (26 tracked modified, 16 untracked). The temporary inventory file was removed. Final SHA-256 comparison confirmed precisely the four existing Fishing files listed above changed; all other inventoried non-data files were byte-identical.

Explicit untracked whitespace command, exit 0:

```powershell
python -c "from pathlib import Path; names=['tests/test_fishing_expansion.py','tests/test_fishing_reviewer.py','tests/fishing_legacy_methods.py','tests/fishing_renderer.cjs','tests/fishing_original_config.json','docs/FISHING_BATCH1_VERIFICATION.md']; problems=[(name,i) for name in names for i,line in enumerate(Path(name).read_text(encoding='utf-8-sig').splitlines(),1) if line.rstrip()!=line]; assert not problems, problems; print('Untracked Fishing text: no trailing whitespace')"
```
