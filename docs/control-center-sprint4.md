# Auditable completion pass ? 2026-09-09

This pass supersedes historical test totals below. All 25 incoming changed paths
were inventoried; tracked textual diffs and untracked source/tests/reports were
reviewed. The binary fishing database was identified by Git size/diff and hashed,
not opened as a live database. No separate Sprint 4 baseline exists; sprint
attribution below follows implementation content and incoming reports, not commits.
No workspace/ancestor AGENTS.md or JavaScript package runner was found.

This pass edits only command_inventory.py, test_command_inventory.py, and this
report. Added a 36-case precedence/name matrix (one unittest method), including
custom exclusion and exact output keys. It exposed four subtest errors:
an unhashable category marker crashed inventory. A string type check now ignores
invalid markers before continuing the existing classification fallback. Valid
metadata classification is unchanged. No other defect was found in this pass.

## Exact backend contract and precedence

GET /control/api/commands returns revision (SHA-256 hexadecimal store revision),
commands (name/response custom rows), inventory, registry_available (boolean),
and csrf (session token). Custom inventory rows have name, response, aliases=[],
owner=null, category="Custom Text", kind="custom", editable=true. Built-in rows
have exactly name, aliases, owner, category, kind="builtin", editable=false;
no response, playback paths, closure contents or callback objects are serialized.
The legacy commands array searches name/response; inventory searches name,
aliases, owner, category and response using casefold substring matching.

Central classification lives in bot/command_inventory.py, not the UI:

1. Require bot.commands Mapping; unavailable returns None, empty returns [].
   Deduplicate command object references; exclude _custom_text_command before
   classification; skip non-string names. Normalize aliases to unique sorted
   strings excluding the canonical name.
2. Normalize _callback through MethodType.__func__ and __wrapped__; cycles yield
   unknown. Display owner is string cog.name, else string callback.__module__,
   else null. A cog display name alone is not proof of category ownership.
3. Verified modules bot.commands.song_cog, bot.commands.song_request_simple and
   bot.commands.tts_cog classify Songs/Media, regardless of names/aliases/markers.
   bot.main or __main__ requires exact __qualname__ Bot.yt_command.
4. Within bot.commands.media_overlay only: exact MediaOverlayCog.randomsfx,
   .sfxcount, .sfx_help, .syncsfx, .sfx_volume identities win as SFX; next accept
   string _inventory_category equal to SFX or Songs/Media; next the exact identity
   MediaOverlayCog._register_media_command.<locals>.media_player reads its own
   captured entry Mapping: presence of sfx wins even with image, absence means
   Songs/Media, unusable entry means Other. Remaining media controls are Songs/Media.
5. Other modules/missing identity classify Other even with convincing public
   names, cog labels or an SFX marker. Sort by name, owner-or-empty, category,
   sorted aliases. Registry traversal order does not determine classification.

Registration markers derive from the actual captured playback entry. Initial
scan, watcher additions/replacements and manual scan use the same registration
method. Existing-registration early return preserves the old callback/entry;
newer scan data cannot relabel it. Reserved/routed triggers create no invented
rows; canonical/alias collision winners retain their actual callback ownership.
Transparent wrappers, bound methods and equivalent reloaded callbacks work;
opaque wrappers with discarded metadata cannot be reconstructed reliably.

## Required-scenario coverage inspected

Names below are methods in tests/test_command_inventory.py unless noted.

| Scenario | Evidence |
| --- | --- |
| Misleading names, owner display versus module authority, conflicting/invalid markers, custom exclusion, exact built-in keys | new test_classification_precedence_and_misleading_names |
| Every media module, both main identities, unknown/missing fallback | test_all_media_modules_and_main_yt_with_other_fallback |
| Five audio scan subtypes, image-only, combined image/audio, reserved/routed and canonical/alias collisions | test_actual_scan_shapes_and_registration_collisions |
| Marked/legacy entries, wraps, binding, stale scan, early return, replacement/re-execution, reversed order | test_actual_media_registration_metadata_without_runtime_import |
| All static media controls survive renaming | test_static_media_callback_identities_survive_public_renaming |
| Wrapper normalization and cycle fallback | test_transparent_wrappers_bound_methods_and_cycles |
| Missing legacy entry | test_unmarked_generated_callback_without_entry_is_not_assumed_media |
| Actual TwitchIO owner/aliases, deduplication, sorting, readonly flags, unavailable/empty registry, metadata search | test_real_registry_contract_without_client_construction; test_order_independent_duplicate_references; test_registry_metadata |
| Custom schema/create/edit, persist-before-publish, alias resolver, failed creation, auth/CSRF/revision errors | all five CreationTests methods |
| Atomic failure/partial write/fsync/replace, candidate validation, boundaries, revisions, isolated imports | all 11 test_custom_text_commands tests |
| Shared Twitch/browser store, permissions, registration, failed mutations | all 8 test_custom_text_cog tests; test_control_center shared-edit tests |
| Host/Origin/session/CSRF, exact payloads, Unicode/size, sanitized failure, lifecycle and composition | all 35 test_control_center tests |
| 5,003 rows, maximum 50 options, last page of 3, clamp/reset, total counts, composed filters/search, reversed tie sort, selection clearing, readonly no POST, edit/create payloads, drafts/conflicts, loading/failure/recovery copy | tests/control_commands_ui.cjs |

The UI classifies no names: it consumes backend categories. Search/type/category
filter before deterministic UTF-16 sorting and slicing. Full transfer and memory
remain unbounded; only DOM options are bounded. Browser layout and provider
behavior were not tested. No full Python discovery or separate JS suite ran.

## Fresh commands and outcomes

PowerShell, C:/dev/mean-gene-bot. Set $env:PYTHONUTF8='1'. Temporary
.review_offline.py was extracted verbatim from the Python fence in
control-center-sprint2.md. It blocks data/log/secret access and external I/O;
existing ephemeral loopback test fixtures are allowed, not application services.
Each Python module ran in a fresh process. Every final run had zero failures,
errors, skips and blocked attempts.

| Exact command | Outcome |
| --- | --- |
| python -B .review_offline.py tests.test_command_inventory | Initial exit 1: 15 tests, four subtest TypeErrors; after fix exit 0, 15 passed |
| python -B .review_offline.py tests.test_custom_text_commands | exit 0; 11 passed; expected invalid-store log messages |
| python -B .review_offline.py tests.test_custom_text_cog | exit 0; 8 passed |
| python -B .review_offline.py tests.test_control_center | exit 0; 35 passed; mocked composition diagnostics |
| python -B .review_offline.py tests.test_audio_dependencies | exit 0; 4 passed |
| python -B .review_offline.py tests.test_cleanup_lifecycle | exit 0; 11 passed |
| python -B .review_offline.py tests.test_twitch_watchdog | exit 0; 5 passed |
| python -B .review_offline.py tests.test_wom_overlay | exit 0; 8 passed |
| python -B .review_offline.py tests.test_raffle_state_ownership | exit 0; 12 passed |
| node tests/control_commands_ui.cjs | exit 0; all three success messages; rerun to capture individual exit code also passed |
| node --check bot/control_static/dashboard.js | exit 0; silent |
| node --check bot/control_static/login.js | exit 0; silent |
| node --check tests/control_commands_ui.cjs | exit 0; silent |
| python -m compileall -q bot/command_inventory.py bot/custom_text_commands.py bot/commands/custom_text_cog.py bot/commands/media_overlay.py bot/control_center.py bot/main.py tests/test_command_inventory.py tests/test_custom_text_commands.py tests/test_custom_text_cog.py tests/test_control_center.py | exit 0; silent |
| git diff --check | exit 0; LF/CRLF notices only |
| git diff --cached --stat | exit 0; empty index |
| git diff --stat | exit 0; 16 tracked files, +849/-326; binary 45056 to 53248 bytes |
| git status --short | exit 0; final path inventory below |

Final Python total: 69 focused + 40 broader = 109 passed. Syntax/compile checks
were repeated once to explicitly capture each exit code after the first grouped
run. Temporary guard/hash files were removed. SHA-256 comparison before writing
this report showed only the intended classifier/test edits; all other incoming
files, including all seven data files, matched the pre-edit baseline.

## Complete changed-file inventory

M means tracked modification, ?? means untracked. All paths existed as changes
on arrival; none were staged. This pass introduced no additional final path.

| Status/path | Attribution and content |
| --- | --- |
| M bot/commands/custom_text_cog.py | inherited Sprint 2/3 shared store delegation |
| M bot/commands/media_overlay.py | inherited Sprint 4 playback-derived marker only |
| M bot/control_center.py | inherited Sprint 2/3 API, security handling, diagnostics |
| M bot/control_static/dashboard.js | inherited mixed Sprint 2?4 browse/create/edit/pagination/session UI |
| M bot/control_static/index.html | inherited mixed Sprint 2?4 forms, navigation and paging markup |
| M bot/control_static/style.css | inherited command form styling |
| M bot/main.py | inherited shared providers and configuration diagnostics |
| M data/autoplay_state.json | unrelated inherited recent history/cooldowns/shuffle state |
| M data/coup_state.json | unrelated inherited support/rallies/news/milestones |
| M data/fishing.db | unrelated inherited binary runtime state |
| M data/new_follower_state.json | unrelated inherited follower IDs/variant |
| M data/playlist_cache.json | unrelated inherited play counts/timestamps |
| M data/user_quarters.json | unrelated inherited balance changes |
| M data/wotd_state.json | unrelated inherited word/prize/history state |
| M tests/test_control_center.py | inherited API/security/composition coverage |
| M tests/test_custom_text_cog.py | inherited shared-state/mutation coverage |
| ?? bot/command_inventory.py | inherited Sprint 3/4 projection; this pass adds marker type guard |
| ?? bot/custom_text_commands.py | inherited atomic store/validation/revisions |
| ?? docs/control-center-sprint2.md | inherited historical review and offline guard |
| ?? docs/control-center-sprint3-results.txt | inherited historical results; mixed encoding retained |
| ?? docs/control-center-sprint3-review.md | inherited historical coverage review |
| ?? docs/control-center-sprint4.md | inherited reports; this pass prepends current audit |
| ?? tests/control_commands_ui.cjs | inherited Sprint 2?4 offline UI suite |
| ?? tests/test_command_inventory.py | inherited registry/API tests; this pass adds precedence matrix |
| ?? tests/test_custom_text_commands.py | inherited store/import tests |

No services were started; no protected files, runtime data, routing, dependencies,
configuration, credentials or USER.md were modified. No installs, commits,
pushes or deployment. Historical results below are retained as history.

---

# Control Center Commands Sprint 4

## Latest evidence review - 2026-09-09

This section supersedes earlier wrapper guarantees and test totals below.
Reviewed the complete seven-file Sprint 4 scope listed below, tracked supporting
Sprint 2/3 diffs, and incoming untracked implementation/tests/documentation.
There is no separate Sprint 4 Git baseline: its files are mixed with earlier
uncommitted work. The complete final status is reproduced below and inline in
the accompanying response; the index is empty.

Found and fixed a real legacy-discovery gap in `bot/command_inventory.py`:
`functools.wraps` copies identity but not the original entry closure, and a bound
method is not a FunctionType. `inventory_callback` now follows `__wrapped__`
and unwraps MethodType via `__func__` before reading module, qualified identity
or closure. A repeated object in the chain returns unknown rather than hanging.
No callback is executed and no media runtime is imported.

Authoritative code paths and metadata:

| Discovery path | Source and authority |
| --- | --- |
| Composition and registry | `main.py:1065` loader imports command modules and calls prepare; their prepare calls add_cog. TwitchIO Command stores func in _callback; Cog loading sets cog/_instance and adds the command. Request-time control_center.get_commands calls registered_inventory on the current bot.commands Mapping. |
| Song controls | Every registered callback from bot.commands.song_cog (SongCog) and bot.commands.song_request_simple (SongRequestCog) is Songs/Media, including queue/cache/moderation helpers. This is module ownership, not keyword guessing. |
| TTS and YouTube | bot.commands.tts_cog is Songs/Media; Bot.yt_command requires that exact __qualname__ and module bot.main or __main__. Public name/aliases are irrelevant. |
| Static SFX | In bot.commands.media_overlay, exact qualified identities MediaOverlayCog.randomsfx, .sfxcount, .sfx_help, .syncsfx, .sfx_volume classify SFX. |
| Other static media | MediaOverlayCog.play, .mediascan and .ytmode fall through to Songs/Media under the verified media module. |
| Scan shapes | _scan_media_commands_impl recursively discovers images, including heart-folder names; audio root files yield flat or modfolderfile, subfolder files yield file or modfile, non-mod folders yield folder entries. Image/audio collisions combine both keys. All audio types have the sfx key. |
| Initial scan and watcher additions | _watch_media_folders passes each snapshot entry to _register_media_command. The Command's _inventory_category is SFX iff the captured playback entry contains sfx; otherwise Songs/Media. Paths, extensions, public names and sfx subtype do not classify rows. |
| Watcher replacements/removal and cog reload | Changed entries unregister and register a fresh callback/marker; deleted entries unregister. cog_unload unregisters generated commands. Each request reads current registered objects without a cached function/class identity or imported module object comparison. |
| Manual mediascan and already-registered objects | mediascan also calls _register_media_command, but its _registered early return retains old playback callbacks. Therefore classification uses that old command's marker/entry, never the newer self.media_commands snapshot. |
| Pre-marker generated callbacks | Exact module bot.commands.media_overlay plus __qualname__ MediaOverlayCog._register_media_command.<locals>.media_player permits reading the entry cell by co_freevars/closure pairing on the normalized function. A Mapping containing sfx is SFX; a Mapping without it is Songs/Media; unusable entry is Other. |
| Reserved and routed triggers | _should_skip_registration checks RESERVED_RPG_COMMANDS/get_media_trigger_set; skipped entries stay in media_commands without a registry row. event_message/direct play_media_command and public-sheet get_registered_media_command_rows are playback/export paths, not additional inventory registries. Existing canonical/alias collisions preserve their registered callback owner. |
| Custom callbacks | Command._custom_text_command excludes a callback from built-ins before classification. The shared store snapshot supplies Custom Text/editable rows. Unknown modules remain Other even with an SFX marker. |

Category precedence inside the media module is static SFX identity, valid command
marker, exact generated-callback entry fallback, then remaining module controls.
Owner is cog.name, else normalized callback module, else null. Output includes
only name, aliases, owner, category, kind and editable; no closure/path leaks.

Transparent wrappers and method binding now preserve classification. Opaque
wrappers that discard implementation metadata cannot be proven equivalent;
arbitrary metadata tampering is not covered by this contract. Reload invariance
means equivalent callback metadata/entry gives the same category, not that
replacing SFX playback with image playback must keep the SFX category.
Registration order can select a different collision winner; classification of
the actual winning callback is independent of registry traversal order.
Command-object identity is used only to deduplicate references. Sorted output
uses name, owner, category and sorted aliases, not callback/bound-object identity.

New/expanded focused evidence in tests/test_command_inventory.py:

- test_actual_scan_shapes_and_registration_collisions executes real AST-extracted
  scan/registration/skip methods on disposable folders; asserts all five SFX
  subtypes, image-only and combined entries, canonical/alias collisions, and no
  invented rows for reserved/routed triggers.
- test_actual_media_registration_metadata_without_runtime_import now checks
  unmarked callbacks through one/two wraps layers and bound original/wrapped
  methods; re-executes registration source and proves old SFX/new image objects
  classify independently after replacement. Reversed registry order is equal.
- test_transparent_wrappers_bound_methods_and_cycles checks every module path,
  static SFX/media, both main identities, wrappers without copied names/modules,
  method binding, renamed public commands, and cyclic-chain Other fallback.
- Existing static callback AST fixture checks every decorated media control;
  real-registry tests check TwitchIO aliases/cog ownership and custom exclusion.

Final run: 14 inventory + 11 store/import + 8 custom cog + 35 Control Center =
68 focused passes. Audio 4 + cleanup 11 + watchdog 5 + WOM 8 + raffle ownership
12 = 40 broader passes. All 108 passed with zero failures/errors/skips and
blocked=[]. One earlier new scan fixture failed for missing _should_skip_registration;
including that actual method and testing its policies corrected the fixture.

Exact final validation commands (PowerShell, repository root):

```powershell
$env:PYTHONUTF8='1'
foreach ($module in @('test_command_inventory','test_custom_text_commands','test_custom_text_cog','test_control_center','test_audio_dependencies','test_cleanup_lifecycle','test_twitch_watchdog','test_wom_overlay','test_raffle_state_ownership')) { python -B .review_offline.py "tests.$module"; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE } }
node tests/control_commands_ui.cjs
python -m compileall -q bot/command_inventory.py bot/custom_text_commands.py bot/commands/custom_text_cog.py bot/commands/media_overlay.py bot/control_center.py bot/main.py tests/test_command_inventory.py tests/test_custom_text_commands.py tests/test_custom_text_cog.py tests/test_control_center.py
node --check bot/control_static/dashboard.js
node --check bot/control_static/login.js
node --check tests/control_commands_ui.cjs
git diff --check
git status --short
```

Every command exited 0. The guard was extracted verbatim from Sprint 2's Python
fence and removed afterward. JS printed test_existing_edit_with_inventory passed,
the Sprint 4 5,003-row pagination/filter/sort/selection/session success line,
and the existing Commands UI scenario success line. Syntax/compile were silent.
The existing suite verifies exact CSRF/payloads, read-only no-POST, conflict/draft
behavior, maximum 50 rendered options, final page of 3, exact composed search
results, empty selection, and reverse-input tie sorting. No further configured
JS suite/build/lint runner was found. No live browser or application startup ran.

Only command_inventory.py, test_command_inventory.py and this document were
edited in this review. Arrival/final SHA-256 comparison preserved all other
incoming files except data/fishing.db, which changed during the review without
being written/restored by this work; no writer was identified. Parent guards
reported no forbidden access. This does not claim the live database stayed
unchanged. No .env, USER.md, secret/credential, overlay routing, dependency or
configuration files were edited. Earlier Sprint 2/3 implementation and unrelated
data changes were preserved. The only media_overlay diff remains its five-line
registration-marker change. Temporary guard/hash files were removed.

## Inspected architecture and changes

Inspected incoming status/diffs, command_inventory.py, control_center.py,
custom_text_commands.py, custom_text_cog.py, main.py, media_overlay.py,
Control Center HTML/JS/CSS, Python tests and the offline JavaScript harness.
No AGENTS.md was found within the workspace. Incoming Sprint 3 implementation,
untracked files and unrelated data changes were retained.

Built-ins remain a projection of bot.commands (TwitchIO Mapping), deduplicated
by command identity. Real socket-free TwitchIO tests verify name, aliases, cog
name and _callback metadata. Custom callbacks carry _custom_text_command and
are excluded; the shared store snapshot supplies Custom Text/editable rows.
Owner remains cog.name, falling back to callback module, then unknown.

MediaOverlayCog._register_media_command builds callbacks from actual playback
entries. Registration now attaches _inventory_category based on presence of
sfx (including combined image/SFX entries). The projection trusts SFX only in
the verified bot.commands.media_overlay callback module. Other known media
modules retain Songs/Media. The main yt exception now uses the verified
Bot.yt_command callback qualified name instead of the public command name.
Unknown metadata falls back to Other. No paths, closures, callback dumps or
new API fields are exposed. No duplicate command-name inventory is maintained.
An AST-isolated test executes the real registration method with real TwitchIO
Commands without importing the media runtime or invoking playback.

The former unbounded select is now a paginated native result view, at most 50
options, showing name/type/category/owner/aliases with native selection state.
Previous/next controls and an announced range distinguish rendered from total
matching results. Search is case-insensitive substring matching across names,
aliases, owner, category and custom response. Both filters compose with search.
Explicit UTF-16 lexical sorting compares lowercased name, original name, kind,
category, owner, sorted aliases, response and editable flag. Equivalent remaining
ties have equivalent serialized inventory data. Pagination follows filtering
and sorting; invalid pages clamp, empty results show zero, and selection clears
when absent from the displayed page. Page actions are guarded while loading or
saving. No dependencies were added.

Built-in selection shows read-only details and hides the custom editor controls.
Custom selection retains the existing response/revision workflow. The separate
Create Custom Text Command form and POST routes are unchanged. Backend checks
remain authoritative: authenticated expiring session, exact Host and Origin,
CSRF, JSON/content-size and exact payload constraints, validation, revision
conflicts and sanitized errors. Store locking, candidate validation and atomic
write/fsync/replace before publish are unchanged; failed saves preserve state.

The unconditional Sign in / check session link was removed; successful protected
command GET displays Signed in / Commands loaded, and failed loads report not
loaded with existing detailed errors. The sidebar now says Control Center.
Unrelated Sprint 1 placeholder text on unimplemented pages is retained.

## Files changed by this sprint

- bot/command_inventory.py
- bot/commands/media_overlay.py (registration metadata only)
- bot/control_static/dashboard.js
- bot/control_static/index.html
- tests/test_command_inventory.py
- tests/control_commands_ui.cjs
- docs/control-center-sprint4.md

## Offline validation

Used the existing disposable guard from control-center-sprint2.md; removed it
after validation. Each Python module ran in a fresh process using:
`python -B .review_offline.py tests.MODULE`.

| MODULE | Passed |
| --- | ---: |
| test_command_inventory | 10 |
| test_custom_text_commands | 11 |
| test_custom_text_cog | 8 |
| test_control_center | 35 |
| test_audio_dependencies | 4 |
| test_cleanup_lifecycle | 11 |
| test_twitch_watchdog | 5 |
| test_wom_overlay | 8 |
| test_raffle_state_ownership | 12 |

64 focused and 40 broader tests passed; no failures, errors, skips or guard
violations in final runs. Initial validation found edit-time encoding defects;
these were corrected and the affected Control Center suite rerun successfully.

`node tests/control_commands_ui.cjs` passed all existing scenarios and new
5,003-row bounded rendering, last-page/filter clamping, exact composed-filter
results, metadata search, empty results, reverse-input sorting with tie-breakers,
read-only/editor separation and authenticated-copy assertions. It is the only
JavaScript test suite found. Initial new-test fixture/expectation issues were
corrected before the passing run.

`python -m compileall -q bot/command_inventory.py bot/commands/media_overlay.py tests/test_command_inventory.py`
passed. `node --check` passed for dashboard.js, login.js and the UI harness.
No additional configured JS build/static tooling was found.
`git diff --check` passed (only pre-existing Git line-ending notices).
Final status and diff review retained incoming changes; no data files were
written or reverted by this work.

## Limits and approvals

The full inventory is still transferred and held in memory; DOM rendering is
bounded. Native option presentation and long-label readability were not checked
in a real browser. No application/provider smoke test or deployment was run.
The unmarked-object limitation reported in the initial review is resolved by
the follow-up below. No hot reload or service restart was performed. Existing single-process persistence
limitations remain. No approval is required for the completed local work.
No services were started, no secrets inspected or changed, no USER.md changes,
no installs, commits, pushes, deployment or changes outside the workspace.
Existing ephemeral HTTP test fixtures and mocked lifecycle tests are offline
test infrastructure, not application service startup.

## Follow-up verification - 2026-09-09

This section supersedes the initial classification limitation and test counts.
Review edits: `bot/command_inventory.py`, `tests/test_command_inventory.py`,
and this document. All other incoming changes were preserved.

The marker limitation was a real classification defect: an unmarked generated
SFX callback fell through to Songs/Media. The projection now recognizes the
exact module and qualified callback identity and reads its captured playback
entry only when the marker is absent. It never uses a public command name,
callback name prefix, registry position, or the potentially newer cog scan to
classify it. Only the category is serialized; closure contents and paths stay
private. A recognized generated callback without usable entry metadata returns
Other, rather than an unsupported Songs/Media assertion. No registry mutation,
playback, scan, or runtime import is needed during inventory discovery.

Static SFX controls (random playback, count, help, sheet sync, volume) now use
explicit verified module/qualified-callback identities. This also works on
already-registered objects and survives public renaming. These identities are
implementation metadata, not a second list of public command names.

Repository discovery paths reviewed:

| Path | Authoritative classification |
| --- | --- |
| Main module loader imports `bot.commands.*`, then `prepare`/`add_cog` | TwitchIO callback module and qualified identity survive cog registration |
| SongCog, SongRequestCog, TtsCog | Their verified module identifies Songs/Media |
| Bot.yt_command in bot.main or __main__ | Exact qualified callback identity identifies Songs/Media |
| Static MediaOverlayCog controls | Explicit SFX callback identities; remaining media controls are Songs/Media |
| Initial folder scan, watcher additions/replacements, manual mediascan | All call `_register_media_command`; marker derives from the actual captured entry, including combined image/SFX |
| Previously registered generated callbacks, including registration early return | Missing marker resolves from their own captured entry; newer scan data cannot relabel older playback |
| Reserved/overlapping media triggers | Skipped registrations add no invented registry rows; the actual registered owner determines classification |
| Custom callbacks | Excluded from built-ins by `_custom_text_command`; shared-store snapshot supplies editable Custom Text rows |

The existing registration conflict policy can determine which callback owns a
colliding public name. The inventory faithfully classifies that winning callback;
its classification and ordering do not depend on traversal/registration order.
No change to command dispatch or collision policy was made.

Confirmed explicit backend ordering by name, owner, category, sorted aliases;
frontend ordering by lowercase name, original name, kind, category, owner,
sorted aliases, response, editable. Valid projected rows with remaining ties
have equivalent data. Search/type/category compose before sorting and slicing.
Rendering stays at 50 options, out-of-range integer pages clamp directly, empty
results clear selection, and navigation is guarded during loading/saving.
Built-in selection hides/disables editing; custom edit and separate creation
retain exact payloads, revision conflicts, draft/error behavior and CSRF.
Authenticated copy is set after successful protected GET, with failure copy on
failed loads. Rendering uses textContent/value.

Sprint 3 protections remain intact: exact Host/Origin, expiring authenticated
sessions, rotation/logout, scoped HttpOnly/SameSite cookies, CSRF, JSON/size and
exact payload checks, alias collision rejection, revision validation, sanitized
errors, and persistence before publication. Existing tests verify failed writes
leave disk/live state unchanged and browser/Twitch share one store.

Exact commands run in PowerShell from `C:\dev\mean-gene-bot`, using the disposable
guard reproduced verbatim from Sprint 2's documented Python block:

```powershell
$env:PYTHONUTF8='1'
foreach ($module in @('test_command_inventory','test_custom_text_commands','test_custom_text_cog','test_control_center')) { python -B .review_offline.py "tests.$module"; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE } }
node tests/control_commands_ui.cjs
foreach ($module in @('test_audio_dependencies','test_cleanup_lifecycle','test_twitch_watchdog','test_wom_overlay','test_raffle_state_ownership')) { python -B .review_offline.py "tests.$module"; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE } }
python -m compileall -q bot/command_inventory.py bot/custom_text_commands.py bot/commands/custom_text_cog.py bot/commands/media_overlay.py bot/control_center.py bot/main.py tests/test_command_inventory.py tests/test_custom_text_commands.py tests/test_custom_text_cog.py tests/test_control_center.py
node --check bot/control_static/dashboard.js
node --check bot/control_static/login.js
node --check tests/control_commands_ui.cjs
Remove-Item -LiteralPath C:/dev/mean-gene-bot/.review_offline.py
git diff --check
git status --short
```

Focused Python: 12 + 11 + 8 + 35 = **66 passed**. Broader Python:
4 + 11 + 5 + 8 + 12 = **40 passed**. Zero final failures/errors/skips or guard
violations. Initial new fixture runs had two errors (including a listener in the
AST fixture and trying to assign TwitchIO's read-only name property); the fixture
now extracts only command decorators and reconstructs renamed commands. Both
were test-fixture defects, corrected before the passing focused run.

JavaScript: the sole repository JS harness passed all assertions, including
5,003-row pagination, exact composed filtering, reversed-input tie ordering,
read-only selection, authenticated copy and existing create/edit scenarios.
There is no separate broader JS suite or configured build/lint runner.
Python compilation and all three Node syntax checks exited 0. Whitespace check
passed with Git line-ending conversion notices only. Full Python discovery,
browser layout, application startup, provider smoke tests and deployment were
not run. The existing single-process persistence limits remain.

Final changed-file list (git status --short; same path set as arrival):

```text
 M bot/commands/custom_text_cog.py
 M bot/commands/media_overlay.py
 M bot/control_center.py
 M bot/control_static/dashboard.js
 M bot/control_static/index.html
 M bot/control_static/style.css
 M bot/main.py
 M data/autoplay_state.json
 M data/coup_state.json
 M data/fishing.db
 M data/new_follower_state.json
 M data/playlist_cache.json
 M data/user_quarters.json
 M data/wotd_state.json
 M tests/test_control_center.py
 M tests/test_custom_text_cog.py
?? bot/command_inventory.py
?? bot/custom_text_commands.py
?? docs/control-center-sprint2.md
?? docs/control-center-sprint3-results.txt
?? docs/control-center-sprint3-review.md
?? docs/control-center-sprint4.md
?? tests/control_commands_ui.cjs
?? tests/test_command_inventory.py
?? tests/test_custom_text_commands.py
```

Diff review: incoming backend changes provide the shared atomic store, live
registry projection, protected create/edit API and composition-root providers.
Incoming frontend changes provide inventory browsing, bounded pagination and
custom forms; tests cover those contracts. This follow-up adds only legacy
classification recovery and explicit static SFX identities, with regression
coverage. Unrelated data files and prior Sprint 2/3 work were not edited or
reverted. Git's tracked bot/test diff is 9 files, 540 insertions, 90 deletions;
untracked files are additional and listed above.


## Current task completion - 2026-09-09

Arrival already contained the Sprint 4 registry classification, bounded native
select, sidebar cleanup, authenticated copy, and synthetic-inventory tests.
Those incoming changes were preserved. This task changed only dashboard.js,
control_commands_ui.cjs, and this appended report. Status was recorded before
editing; a SHA-256 baseline of every incoming changed/untracked file confirmed
that only the two intended source/test files changed before this report append.
No AGENTS.md was found in the workspace.

Verified targets: inventoryPage already filters/sorts before slicing to 50;
filter event handlers previously retained the old page, counts omitted the
unfiltered total, and refresh retained the previous successful session label
while loading. Filters now reset to page one; both empty and nonempty counts
include total inventory size; each refresh explicitly displays Loading commands.
Selection still clears when absent from the current page. The separate creation
form and custom editor remain unchanged. Added tests assert these transitions,
selection clearing with read-only controls, and failed command GETs for
401/403/503 followed by successful recovery.

Architecture: GET /control/api/commands combines the shared custom store snapshot
with registered_inventory(bot), a deduplicated projection of TwitchIO commands.
Rows expose name, aliases, owner, category, kind and editable; custom rows add
response. The snapshot revision protects POST create/edit. Session authentication,
Host/Origin, CSRF, exact payload validation, conflict handling and atomic
write/fsync/replace-before-publication remain unchanged.

Classification is unchanged from the incoming implementation verified by 14
inventory tests: custom store rows are Custom Text; known song/request/TTS/media
callback modules identify Songs/Media; static SFX callback qualified identities
and generated media playback-entry metadata identify SFX. Legacy generated
callbacks use their own captured entry if the registration marker is absent.
Bot.yt_command has an exact module/qualified-identity rule. Unknown metadata is
Other. Public command names never override ownership. Owner displays cog.name,
then normalized callback module. No duplicate built-in name inventory is added.

The bounded native result view shows all available metadata with at most 50
options. Search uses lowercase substring matching over name, aliases, owner,
category and response. Search/type/category compose before pagination. Sort uses
UTF-16 lexical comparison of lowercase name, original name, kind, category,
owner, sorted aliases, response, and editable flag; remaining ties are equivalent
projected data. Existing case/tie/reversed-input tests were retained.

Exact text targets: index.html sidebar already says Control Center (the HEAD
version says Control Center followed by the Sprint 1 label). The current source
contains no Sign in / check session prompt. command-session in index.html starts
with Loading commands; loadCommands in dashboard.js owns success/failure copy.
The unrelated unimplemented-page Sprint 1 placeholder remains unchanged.

Commands actually run from the repository root (PowerShell):

```powershell
node tests/control_commands_ui.cjs
$env:PYTHONUTF8='1'
foreach ($module in @('test_command_inventory','test_custom_text_commands','test_custom_text_cog','test_control_center')) { python -B .review_offline.py "tests.$module"; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE } }
foreach ($module in @('test_audio_dependencies','test_cleanup_lifecycle','test_twitch_watchdog','test_wom_overlay','test_raffle_state_ownership')) { python -B .review_offline.py "tests.$module"; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE } }
python -m compileall -q bot/command_inventory.py bot/custom_text_commands.py bot/commands/custom_text_cog.py bot/commands/media_overlay.py bot/control_center.py bot/main.py tests/test_command_inventory.py tests/test_custom_text_commands.py tests/test_custom_text_cog.py tests/test_control_center.py
node --check bot/control_static/dashboard.js
node --check bot/control_static/login.js
node --check tests/control_commands_ui.cjs
git diff --check
git diff --stat
git status --short
```

The temporary .review_offline.py was extracted verbatim from the Python fence in
docs/control-center-sprint2.md and removed after testing. It blocks real data,
secret-file access and external connections; tests use mocks and ephemeral
loopback fixtures, not application services. Focused Python: 14+11+8+35=68 passed.
Broader Python: 4+11+5+8+12=40 passed. Zero failures/errors/skips or guard violations.
JavaScript baseline passed; the first modified run failed because the total-count
replacement did not apply. After correction, the full harness passed. All compile
and Node syntax checks passed. git diff --check passed with line-ending notices.

No backend changes were needed in this task. Full Python discovery and real
browser layout/provider testing were not run. No JS build/package configuration
was found. Full inventory transfer and in-memory filtering remain unbounded;
only rendered results are bounded. No services, deployment, commits, installation,
secret access or out-of-workspace writes were performed. No approval is required.
