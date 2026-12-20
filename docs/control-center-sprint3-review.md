> Follow-up audit: the numbered map below consolidates the incoming document's
> 30 rows into 28 coverage groups (category and creation-order expansions merged).
> No separate original 28-item specification was present; these numbers are local
> audit references, not claimed original requirement IDs. Historical verification
> below is retained; the follow-up evidence at the end supersedes it for this run.

# Sprint 3 coverage review — 2026-09-08

Inspected the current tracked code/assets/test diff and untracked inventory,
store, tests, UI harness, and Sprint 2 record. The index was empty. Preserved all
incoming work, including the unrelated coup JSON and fishing database changes.
No repository or ancestor AGENTS.md was found. No application services started.

The named concerns mostly already had coverage. Added one category matrix test,
strengthened the existing successful creation test at the publish boundary,
extended the guarded import test to the inventory module, and added one named
JavaScript regression for editing after loading the combined inventory. These
checks exposed no implementation defect; production files were not changed by
this review.

## Requirement-to-test map

Python names below are exact `module.Class.method` identifiers, relative to
`tests`. Existing coverage was retained rather than duplicated.

| # | Requirement | Specific test coverage |
| --- | --- | --- |
| 1 | Invalid/missing/null Origin on creation; absent/bad CSRF; unauthenticated, pre-login and expired sessions | `test_command_inventory.CreationTests.test_security_and_unavailable` |
| 2 | Invalid edit Origin including wrong port, localhost and trailing slash | `test_control_center.HTTPTests.test_mutation_security_matrix` |
| 3 | Duplicate Origin and expired session cannot reach mutation | `test_control_center.HTTPTests.test_duplicate_origin_and_expired_session_cannot_mutate` |
| 4 | Reserved baron/cmd/customcmd, duplicate custom name, builtin canonical name and alias collisions | `test_command_inventory.CreationTests.test_rejections_and_conflicts` |
| 5 | Real TwitchIO canonical/alias resolver rejects collision before saving or publishing | `test_command_inventory.CreationTests.test_real_alias_collision_uses_shared_resolver` |
| 6 | Cog owner metadata and callback-module/null fallback | `test_command_inventory.InventoryTests.test_registry_metadata`; `test_command_inventory.InventoryTests.test_real_registry_contract_without_client_construction` |
| 7 | Songs/Media and Other fallback; Every recognized media module, bot.main/__main__ yt, unrelated main command and unknown module/name fallback | `test_command_inventory.InventoryTests.test_registry_metadata`; `test_command_inventory.InventoryTests.test_all_media_modules_and_main_yt_with_other_fallback` |
| 8 | Deterministic sorting, duplicate references, alias deduplication, missing owner/category fallback | `test_command_inventory.InventoryTests.test_order_independent_duplicate_references` |
| 9 | Exclude custom callbacks from builtin projection; builtin readonly flags; registry absent versus empty; name/alias/owner/category search | `test_command_inventory.InventoryTests.test_registry_metadata` |
| 10 | API inventory search and failed create never publishes | `test_command_inventory.CreationTests.test_inventory_search_and_failed_create_does_not_publish` |
| 11 | Normalized creation, same state owner, custom inventory classification, revision change and subsequent edit; Successful disk persistence before live publication and registration | `test_command_inventory.CreationTests.test_create_shared_path_and_persist_before_register`; `test_command_inventory.CreationTests.test_create_shared_path_and_persist_before_register` now checks old live/registry state after the real save, disk/live equality inside publish, and exact persisted/published event order |
| 12 | Existing edit persistence order and new revision | `test_custom_text_commands.CommandStoreTests.test_persist_candidate_before_publish_and_fresh_revision` |
| 13 | Creation invalid name/response/payload, stale revision, readonly builtin edit and sanitized persistence failure | `test_command_inventory.CreationTests.test_rejections_and_conflicts` |
| 14 | Shared API edit, search, persisted result | `test_control_center.HTTPTests.test_command_list_search_and_shared_edit` |
| 15 | Browser edit reaches existing Twitch callback | `test_control_center.HTTPTests.test_browser_edit_reaches_registered_twitch_callback` |
| 16 | Edit validation, stale revision, missing command, no create/rename through edit and failed save | `test_control_center.HTTPTests.test_command_invalid_payloads_stale_revision_and_save_failure` |
| 17 | Twitch edit invalidates browser revision | `test_control_center.HTTPTests.test_twitch_edit_invalidates_browser_revision` |
| 18 | Oversized request leaves state unchanged | `test_control_center.HTTPTests.test_oversized_command_payload_preserves_state` |
| 19 | Atomic mkdir/tempfile/fsync/replace failures preserve disk/live state for add/edit/remove | `test_custom_text_commands.CommandStoreTests.test_real_atomic_writer_failure_preserves_disk_and_live` |
| 20 | Partial temporary write failure | `test_custom_text_commands.CommandStoreTests.test_partial_temporary_write_failure_preserves_disk` |
| 21 | Full candidate validation and invalid edit never saves | `test_custom_text_commands.CommandStoreTests.test_full_candidate_validation`; `test_custom_text_commands.CommandStoreTests.test_invalid_edits_never_save` |
| 22 | Capacity and 400-character boundary | `test_custom_text_commands.CommandStoreTests.test_existing_capacity_and_response_boundary_rules` |
| 23 | Revision validation, defensive/read-only snapshots, load failure closed | `test_custom_text_commands.CommandStoreTests.test_stale_and_invalid_revisions_never_save`; `test_custom_text_commands.CommandStoreTests.test_list_search_and_snapshots_are_read_only`; `test_custom_text_commands.CommandStoreTests.test_unreadable_or_invalid_store_fails_closed` |
| 24 | Twitch authorization, shared operation, registration and failure semantics | `test_custom_text_cog.TwitchMutationTests.test_shared_operation_and_failure_semantics`; `test_custom_text_cog.TwitchMutationTests.test_add_remove_registration_and_authorization` |
| 25 | No duplicate cog/store | `test_custom_text_cog.CustomTextCogTests.test_prepare_does_not_construct_duplicate_cog_or_store` |
| 26 | Import safety including new inventory module | **Extended:** `test_custom_text_commands.ImportTests.test_changed_reusable_modules_have_no_runtime_import_effects` |
| 27 | Existing owner injection and cleanup | `test_control_center.LifecycleTests.test_composition_root_executes_owned_injection_and_cleanup`; `test_control_center.LifecycleTests.test_composition_root_cleans_center_after_later_startup_failure` |
| 28 | Provider unavailable and overlay isolation | `test_control_center.HTTPTests.test_command_provider_unavailable_and_overlay_separate` |

JavaScript coverage lives in `tests/control_commands_ui.cjs`. Its existing
sequential assertions cover safe text rendering, response search, edit request
body/CSRF/revision, successful edit, conflict reload/review, 400/401/403/503 errors,
pending refresh controls, failed conflict reload and recovery, canonical/alias
search, type/category filtering, builtin read-only enforcement, creation request,
draft retention on errors/conflicts, and disabled creation without registry data.
Those existing blocks are unnamed; no invented test identifiers are assigned.
The added exact function name is `test_existing_edit_with_inventory`, covering
the successful existing custom-command edit with the combined inventory loaded.

## Verification

- Focused: `python -m unittest tests.test_command_inventory tests.test_custom_text_commands tests.test_custom_text_cog tests.test_control_center -q` — 63 passed (9 inventory, 11 store/import, 8 Twitch, 35 Control Center).
- JavaScript: `node tests/control_commands_ui.cjs` — all assertions passed, including `test_existing_edit_with_inventory`.
- Broader: all 45 `tests/test_*.py` modules, each in a fresh process with `python -B .review_offline.py tests.test_NAME` — 532 passed, zero failures/errors/skips or forbidden-resource attempts. Totals overlap the focused run.
- Reused the exact disposable offline guard documented in `control-center-sprint2.md`: blocks real data/log/secret access, external sockets, non-ephemeral listeners and unapproved subprocesses; redirects test telemetry. Removed the temporary guard afterward.
- `python -m compileall -q bot tests` passed.
- `node --check` passed for `bot/control_static/dashboard.js`, `bot/control_static/login.js`, and `tests/control_commands_ui.cjs`.
- `git diff --check` passed; Git emitted only line-ending conversion notices.

No live smoke test, application startup, provider call, or browser layout test
was performed. Existing single-process persistence and power-loss limitations
remain as documented in Sprint 2.

Unrelated file SHA-256 comparison:

- `data/coup_state.json`: `736F64EA00B9D0F5D8BF6F8740516CD58E321E65B98E0549C0B0C3F520286157`
- `data/fishing.db` before: `2ECC504BC7347C055B3BFA14F2CF051B7ABC391A1B1B39AD70E72095DBD84E75`
- `data/fishing.db` after: `5AA65B995636FFD40CDE64CD26ECF94C756B4611CFAC6616D2AA320C668B7F25`

The fishing database changed during this review. The guarded broader tests
reported no forbidden-resource access; the focused tests use disposable command
files. The writer was not identified. No restore or overwrite was attempted;
the current database was preserved. The coup JSON hash remained unchanged.

## Follow-up audit results

Only `tests/test_control_center.py` was changed in this follow-up: existing
`HTTPTests.test_command_invalid_payloads_stale_revision_and_save_failure` now
rejects forged `actor`, `updated_by`, and `updated_at` fields without saving;
`HTTPTests.test_command_provider_unavailable_and_overlay_separate` now checks
POST edit returns 503 without mutation when the provider is absent. Both pass.
No production defect was exposed. All other incoming code/test/data changes
were preserved. The category matrix, publish-boundary assertions and named UI
edit case were already present on arrival; they were not added again.

The map above accounts for all incoming rows. Existing-edit backend coverage
also includes `test_control_center.HTTPTests.test_protected_content_and_mutations`
(unauthenticated edit), `test_custom_text_commands.CommandStoreTests.test_add_remove_rules_and_persistence`
(shared store operations), and `test_control_center.HTTPTests.test_command_ui_contract`
(HTML/JS integration anchors). The edit route uses the same security middleware
as creation and other mutations. Validation tests assert unchanged disk/live state,
and the oversized and stale-edit tests assert mutation/save is never called.

Exact JavaScript cases in `tests/control_commands_ui.cjs` (unnamed sequential
blocks are identified by source lines and trigger, not invented function names):

| Source lines | Case |
| --- | --- |
| 56-67 | literal script response and WORLD response search |
| 70-77 | successful edit URL, CSRF, exact response/revision body and refreshed value |
| 78-83 | 409 reloads once and requires review |
| 84-89 | 400/401/403/503 retain edit draft and show mapped errors |
| 90-102 | pending refresh locks controls, including queued selection |
| 103-113 | failed conflict reload disables editing; refresh recovers |
| 114-121 | combined inventory categories and SONG/NP search |
| 122-129 | builtin metadata and readonly submit cannot POST |
| 131-143 | builtin/custom and category filter matrix |
| 145-157 | `test_existing_edit_with_inventory` |
| 158-168 | creation URL, CSRF, exact body, cleared successful draft |
| 169-177 | creation 400/401/403/503/409 preserve draft |
| 178-183 | unavailable registry prevents creation POST |

### Database investigation (hashes only)

No database contents, rows, schema, SQLite metadata or copies were inspected.
`FishingService.__init__` defaults to repository data and initializes SQLite;
`get_fishing_service` constructs it lazily. Fishing tests explicitly pass paths
inside `TemporaryDirectory`, including restart and rarity tests. FishingCog tests
call static formatting helpers, not its constructor. Importing FishingCog imports
the overlay module but does not construct the fishing singleton. Overlay fishing
state requests and main ticker callbacks can construct the default service at
runtime; inspected offline paths do not execute those branches. Control Center
fixtures use temporary JSON files. Child import probes substitute runtime
boundaries; their guards are narrower than the parent guard (notably SQLite
is not explicitly intercepted in `isolated_probe`), so guard success alone is
not universal proof that arbitrary child code is safe.

The exact eight Python suite commands, test results and before/after SHA-256
values are in [control-center-sprint3-results.txt](control-center-sprint3-results.txt).
All 143 tests passed, with zero failures/errors/skips/parent-guard violations.
Totals: inventory 9, store/import 11, cog 8, Control Center 35, fishing 33,
wheel 32, audio/import 4, cleanup 11. The first four total 63 focused tests.
The JavaScript harness passed and its hash was unchanged.

Hashes changed across fishing and audio suites, but also while **no suite was
running**. The exact independent observation command was:

```powershell
Get-FileHash -LiteralPath data/fishing.db -Algorithm SHA256
Get-CimInstance Win32_Process -Filter "Name = 'python.exe' OR Name = 'pythonw.exe'" | Select-Object ProcessId,ParentProcessId,Name
Start-Sleep -Seconds 5
Get-FileHash -LiteralPath data/fishing.db -Algorithm SHA256
```

Before: `44AC90E1FCBCC77476DE6CC757A9BA24A3BB9AE6337926B58100AE5855B72C57`.
After: `56CB18551BEC5BDD686AAD3FE016E107835E60B0CB81D7DB57A3A36E50145EBF`.
Process query: Windows Access denied (HRESULT 0x80041003); no process command
lines or credentials were requested. This establishes changes independent of
suite execution, consistent with an already-running external writer, but does
not identify that writer. No test repository-data write was found, so no fixture
redirection was needed. Do not attribute the historical hash change to tests
solely from elapsed-time correlation. No restore/overwrite or service control
was attempted. No application services were started; existing ephemeral aiohttp
listeners and temporary fishing simulation tasks were confined to test fixtures.

### Exact verification commands

The disposable `.review_offline.py` was extracted verbatim from the Python
fenced block in Sprint 2's reproducible guard section (no production imports),
then removed after verification. Its full implementation remains in that doc.
The following PowerShell loop generated the per-suite evidence file:

```powershell
$env:PYTHONUTF8='1'
$modules = @('test_command_inventory','test_custom_text_commands','test_custom_text_cog','test_control_center','test_fishing_service','test_wheel_operations','test_audio_dependencies','test_cleanup_lifecycle')
$report = foreach ($module in $modules) {
  $before = (Get-FileHash -LiteralPath data/fishing.db -Algorithm SHA256).Hash
  $output = & python -B .review_offline.py "tests.$module" 2>&1
  $resultCode = $LASTEXITCODE
  $after = (Get-FileHash -LiteralPath data/fishing.db -Algorithm SHA256).Hash
  "COMMAND: python -B .review_offline.py tests.$module"
  "BEFORE: $before"
  $output | ForEach-Object { "$_" }
  "EXIT: $resultCode"
  "AFTER: $after"
  "UNCHANGED: $($before -eq $after)"
}
$report | Set-Content -LiteralPath docs/control-center-sprint3-results.txt
$report
```

PowerShell rendered empty stderr separators as `System.Management.Automation.RemoteException`
in captured output; unittest reported OK and every Python process exited 0.
These are not test exceptions. Additional exact commands:

```powershell
$before = (Get-FileHash -LiteralPath data/fishing.db -Algorithm SHA256).Hash
$output = & node tests/control_commands_ui.cjs 2>&1
$code = $LASTEXITCODE
$after = (Get-FileHash -LiteralPath data/fishing.db -Algorithm SHA256).Hash
@('COMMAND: node tests/control_commands_ui.cjs', "BEFORE: $before", $output, "EXIT: $code", "AFTER: $after", "UNCHANGED: $($before -eq $after)") | Tee-Object -FilePath docs/control-center-sprint3-results.txt -Append
python -m compileall -q bot tests
node --check bot/control_static/dashboard.js
node --check bot/control_static/login.js
node --check tests/control_commands_ui.cjs
Remove-Item -LiteralPath C:/dev/mean-gene-bot/.review_offline.py
git diff --check
git status --short
git diff --stat
```

Compileall and each Node syntax check exited 0 with no diagnostic output.
The temporary guard removal succeeded. Full discovery was not rerun: the eight
relevant suites cover the changed contracts and identified data/import paths.
No browser layout, live provider or deployment verification was performed.

### File-level summary

Incoming tracked diff: `bot/commands/custom_text_cog.py` delegates state to the
shared store; `bot/control_center.py` adds inventory/create/edit and retains
security/error contracts; `bot/control_static/dashboard.js` adds browse/filter/
create/edit UI; `index.html` adds forms; `style.css` adds form styles; `bot/main.py`
injects existing owners; `tests/test_custom_text_cog.py` adds shared mutation
contracts; `tests/test_control_center.py` adds API/security/lifecycle contracts
(and the two follow-up assertions above). `data/coup_state.json` and
`data/fishing.db` are unrelated incoming changes and were not edited by this work.
Incoming untracked files: `bot/command_inventory.py` projects registry metadata;
`bot/custom_text_commands.py` owns validation/atomic persistence/revisions;
`tests/test_command_inventory.py`, `tests/test_custom_text_commands.py`, and
`tests/control_commands_ui.cjs` supply the mapped tests; Sprint 2 documentation
records prior work. This follow-up updates this review and adds the raw results
file. No other files were intentionally changed.

Final whitespace check: `git diff --check` exited 0; only Git LF-to-CRLF
conversion notices were emitted. Tracked diff summary: 10 files changed,
495 insertions, 92 deletions; fishing.db remains 45,056 bytes. Untracked files
are listed below and are not included in Git's tracked diff statistics.

Final `git status --short`:

```text
 M bot/commands/custom_text_cog.py
 M bot/control_center.py
 M bot/control_static/dashboard.js
 M bot/control_static/index.html
 M bot/control_static/style.css
 M bot/main.py
 M data/coup_state.json
 M data/fishing.db
 M tests/test_control_center.py
 M tests/test_custom_text_cog.py
?? bot/command_inventory.py
?? bot/custom_text_commands.py
?? docs/control-center-sprint2.md
?? docs/control-center-sprint3-results.txt
?? docs/control-center-sprint3-review.md
?? tests/control_commands_ui.cjs
?? tests/test_command_inventory.py
?? tests/test_custom_text_commands.py
```
