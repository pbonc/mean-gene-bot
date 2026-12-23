# Control Center Sprint 2

The original implementation record follows. The independent review dated
2026-09-08 at the end supersedes its test totals and verification limits.

## Inspection findings

Before editing, inspected the working-tree cog, Control Center server/assets,
composition root, overlay routes, Sprint 1 documentation, and offline tests.
No AGENTS.md was found in the repository or its inspected parent directories.
The initial unrelated changes were data/coup_state.json and data/fishing.db.

Custom commands were a cog-owned dictionary persisted in
data/custom_text_commands.json: command names map to objects containing response,
updated_by, and updated_at (legacy response-only entries also work). The only
custom-text mutation paths found were !cmd/!customcmd add, edit, remove, and delete
in CustomTextCog.manage_command. The registered callbacks resolve responses from
the cog at invocation time.

Verified defect: add/edit assigned self.entries before _save; removal unregistered
and deleted before _save. A save failure therefore left live state changed. The
writer already used a same-directory temporary file followed by os.replace, so
the narrow fix retains atomic replacement and supplies a candidate instead of
reading already-mutated live entries. The old handler normally propagated save
errors before its success message; it did not roll back live state.

Sprint 1 supplies authenticated, expiring, rotated sessions; HttpOnly,
SameSite=Strict /control/ cookies; exact Host and single-Origin checks; CSRF checks;
JSON/object validation; no-store responses; and restrictive CSP. These remain
unchanged. Only 127.0.0.1 is accepted, with ports 1–65535 excluding the overlay's
three-port range. Overlay routing/hosting remains separate and unmodified.

Control Center starts before dynamic cog loading. Its injected provider now looks
up the already-owned CustomTextCog.store per request; it never constructs a cog,
store, Twitch client, or other runtime service. A missing cog returns 503.

## Files and behavior

- bot/custom_text_commands.py: transport-independent state owner and mutation
  operation, existing validation constants, deterministic SHA-256 state revision,
  defensive snapshots, and atomic candidate persistence.
- bot/commands/custom_text_cog.py: retains Twitch authorization, parsing,
  registration, cooldowns, and replies; delegates all three mutations to the store.
- bot/control_center.py: authenticated list/search and edit routes; safe error
  mapping; specific configuration errors; successful local URL logging.
- bot/main.py: injects the existing cog's store and logs safe validation reasons.
- bot/control_static/index.html: Commands form and session link.
- bot/control_static/dashboard.js: list/filter/select/edit flow, revision submission,
  save messages, and conflict refresh/review flow, using textContent and form values.
- bot/control_static/style.css: select/textarea presentation.
- tests/test_custom_text_commands.py: disk-backed transaction, validation, revision,
  read isolation, capacity, and guarded fresh-import tests.
- tests/test_custom_text_cog.py: Twitch delegation, failure reporting, registration,
  authorization, and idempotent construction tests.
- tests/test_control_center.py: API/security, shared ownership, UI contract, startup
  logs, and overlay isolation tests, extending existing Sprint 1 tests.
- tests/control_commands_ui.cjs: offline JavaScript DOM/fetch behavior harness.
- docs/control-center-sprint2.md: this implementation/verification record.

The synchronous operation holds a lock across copy, requested mutation, full
candidate validation/serialization, persistence, and live-pointer publication.
Persistence writes/flushes/fsyncs the temporary file, closes it, then replaces the
destination. Validation and stale-token rejection never call the writer. Failed
temporary writes, fsync, or replacement preserve both the old disk bytes and live
state. Cleanup errors cannot misreport a completed replacement as a failed save.
Twitch registration/removal happens only after the shared transaction succeeds.

Existing rules remain: names match [a-z0-9][a-z0-9_]{1,24}; at most 75 commands;
responses are nonblank, at most 400 characters, without existing prohibited control
or direction-changing characters. Invalid UTF-8 surrogate text is additionally
rejected before persistence. Unreadable or non-object persisted files now fail
closed rather than becoming an empty writable store. Invalid candidate entries
block saving; legacy response-only entries remain valid.

GET /control/api/commands accepts optional q for case-insensitive name/response
search and returns only names, responses, the whole-store revision, and session
CSRF. POST /control/api/commands/{name} accepts exactly response and revision.
It edits only existing responses: 400 invalid/extra fields, 404 unknown name,
409 stale revision, 503 unavailable store/save failure. Sprint 1 middleware keeps
401 unauthenticated and 403 CSRF/origin/Host rejection. No creation, renaming, or
deletion is offered by the page/API. Any Twitch mutation invalidates older browser
revisions. On conflict the UI reloads current responses and asks for review before
reapplying the draft; it never silently retries an overwrite.

Startup logs the configured http://127.0.0.1:PORT/control/ URL after successful
listener setup. Disabled configuration messages distinguish bind policy, invalid
port, missing password, invalid password length, whitespace-only password, and
overlay port overlap. No configured secret is interpolated.

## Verification

Final commands run from the repository in PowerShell:

```powershell
$env:PYTHONUTF8='1'
python -m unittest tests.test_custom_text_commands -q
python -m unittest tests.test_custom_text_cog -q
python -m unittest tests.test_control_center -q
python -m unittest tests.test_custom_text_commands tests.test_custom_text_cog tests.test_control_center tests.test_cleanup_lifecycle tests.test_audio_dependencies tests.test_twitch_watchdog tests.test_wom_overlay tests.test_raffle_state_ownership -q
python -m compileall -q bot/custom_text_commands.py bot/commands/custom_text_cog.py bot/control_center.py bot/main.py tests/test_custom_text_commands.py tests/test_custom_text_cog.py tests/test_control_center.py
node --check bot/control_static/dashboard.js
node --check tests/control_commands_ui.cjs
node tests/control_commands_ui.cjs
git diff --check
git status --short
git diff --stat
git diff -- bot/main.py bot/commands/custom_text_cog.py bot/control_center.py
```

Final focused suites: 11 domain/import, 8 Twitch, and 31 Control Center tests pass.
Final broader suite: 90 tests pass, zero failures/skips. JavaScript harness: seven
scenarios pass. Python compile and JavaScript syntax checks pass. Diff whitespace
check passes (Git emits CRLF conversion notices). No additional configured
type-check/lint runner was found; compilation follows Sprint 1's existing checks.

Earlier combined runs passed 49 and then 89 tests before final additions. The first
46-test run had one assertion failure in the new overlay isolation test: scoped
cookies correctly produce 401 outside /control/, rather than the expected 404.
The corrected test also asserts every registered route stays under /control/.

Full discovery, live integration/smoke tests, and browser visual QA were not run:
legacy modules may start services or touch real runtime data. Selected suites use
guarded imports, AST-extracted startup code, fake providers, disposable files, and
ephemeral aiohttp loopback test listeners. Bot startup messages in captured test
output come from the AST-extracted root with mocked constructors. No application
service was started. Success logging is tested with mocked AppRunner/TCPSite.

## Safety and limits

No .env, USER.md, secret, or credential contents were inspected or changed.
No service restart/start, deployment, commit, push, reset, clean, checkout,
restore, installation, global configuration change, or unrelated edit occurred.
The two initial unrelated data changes remain present and were not written by
this work. Tests use disposable repository-local command files and clean them up.
Changed reusable modules pass guarded fresh-interpreter imports; existing main
import/composition guards pass. No duplicate runtime service was introduced.

No approval or implementation blocker remains. Runtime activation and visual
verification were intentionally not performed. Transactions assume the existing
single bot process owns the file; external writers and power-loss recovery are
outside this sprint. A corrupt existing store will need repair before edits can
resume. No actual persisted commands were read during this task.

## Independent review — 2026-09-08

Reviewed all tracked diff paths and all four initial untracked Sprint 2 files.
Read the complete changed Python, JavaScript, HTML, CSS, test, and documentation
files, plus related login assets, overlay routing, runtime composition, and test
isolation helpers. No repository/ancestor AGENTS.md was found. The index has no
staged diff. No secret files, credential values, .env, USER.md, or actual custom
command data were read. No application service was started.

The unrelated coup diff clears rally_until/rally_session_id on two entries.
The unrelated fishing database remains 45,056 bytes; 4096-byte blocks 1, 4, 7, 9,
and 10 differ from HEAD. Read-only inspection of disposable copies reports
quick_check=ok for both versions and the same four tables: anglers, fishing_meta,
lake_records, species_stats. No database rows were printed. Initial in-memory
SQLite deserialization could not open the WAL-format image; immutable read-only
temporary copies resolved that inspection limitation. Neither live data file
was written or restored.

### Evidence and corrections

- `bot/commands/custom_text_cog.py:99,117`: remove/delete and add/edit all call
  `self.store.mutate`; `!customcmd` is an alias of `!cmd`. Moderator/broadcaster
  authorization precedes mutation. Registration/unregistration occurs after
  successful persistence; failure returns without changing registration.
- `bot/main.py:1047`: the request-time provider retrieves the existing
  `CustomTextCog.store`. It creates no second store. `prepare` checks for an
  existing cog. `bot/control_center.py:240` permits only an edit of the URL name,
  requiring exactly response and revision; no identity/actor/action fields.
- `bot/commands/custom_text_cog.py:49`: registered callbacks fetch the current
  entry on invocation. Added an HTTP-to-real-registered-Twitch-callback test;
  the existing reverse-direction test proves Twitch invalidates browser edits.
- `bot/custom_text_commands.py:91`: RLock spans revision check, defensive copy,
  mutation, full candidate validation and serialization, save, and publication.
  The revision is a SHA-256 digest of the entire state, independent of filtering.
  Names, capacity, response length/blankness/control/bidi/Unicode rules run before
  save. Legacy response-only entries remain supported.
- `bot/custom_text_commands.py:74,133`: same-directory temporary write, flush,
  fsync, close, replace, then live-pointer assignment. Expanded temporary-file
  tests to cover mkdir, mkstemp, fsync, and replace failures for add/edit/remove;
  partial-write failure already covered. Assertions compare complete live state
  and exact prior bytes. Candidate validation and stale edits never call save.
  The publication test inspects old live state both before and after real save.
- `bot/control_center.py:149`: exact Host, one exact Origin for POST, authenticated
  session, ASCII constant-time CSRF check, JSON content type/object and size cap.
  Unknown commands are 404, stale revision 409, invalid input 400, absent store
  and persistence failure 503, absent/expired auth 401, security rejection 403.
  Unexpected errors remain sanitized 500. Fixed malformed surrogate login
  passwords returning 500: they now return 400. Preserved aiohttp's oversized-body
  413 instead of flattening it into 400. New tests cover both, duplicate Origin,
  expired-session edits, and unchanged state/bytes for oversized edits.
- Session IDs rotate on login; authenticated lifetime is one hour, pre-login
  lifetime five minutes; logout removes server state. Cookies remain HttpOnly,
  SameSite=Strict, /control/-scoped, HTTP loopback cookies. CSP/no-store and safe
  error messages remain. No authentication bypass was found in the new routes.
- `bot/control_static/dashboard.js:75,118`: 409 fetches current responses and
  requires review/reapplication; no automatic overwrite retry. A pending list
  refresh previously allowed selection to re-enable editing, then overwrite a
  newly entered draft on completion. Added loading-state checks and locked
  selection/search/refresh until completion. Expanded the DOM harness to model
  select values accurately and verify pending refresh and failed conflict reload
  followed by recovery. Rendering uses textContent/value, not HTML interpolation.
- `bot/control_center.py:35,47,270` and `bot/main.py:1038`: literal 127.0.0.1 only,
  valid dedicated port excluding all three overlay fallback ports. Successful
  URL logging follows successful bind; disabled logs expose validation reasons
  without configured values. Startup and cleanup tests use fake runtime owners.
  Control routes remain on their own application; overlay routes are unchanged.
- Reusable changed modules pass fresh-interpreter guarded imports. The existing
  main module itself is not inert: it loads dotenv, checks dependencies, creates
  logging directories/configuration, and prunes logs at import time. It was read
  as source or exercised with existing guarded imports/AST boundaries only.
  Sprint 2 introduces no additional runtime construction on reusable imports.

Review edits are limited to `bot/control_center.py`,
`bot/control_static/dashboard.js`, `tests/test_control_center.py`,
`tests/test_custom_text_commands.py`, `tests/control_commands_ui.cjs`, and this
document. Other implementation changes were preserved as received.

### Commands and results

All commands ran in `C:\dev\mean-gene-bot`; PYTHONUTF8=1 was set for Python tests.

```powershell
git status --short
git diff --stat
git diff --cached --stat
git diff -- bot tests
git diff -- bot/main.py bot/control_static/style.css bot/control_static/index.html
git diff -- tests/test_control_center.py tests/test_custom_text_cog.py
git diff --numstat -- data
git diff -- data/coup_state.json
python -m unittest tests.test_custom_text_commands tests.test_custom_text_cog tests.test_control_center -q
python -m unittest tests.test_custom_text_commands tests.test_custom_text_cog tests.test_control_center tests.test_cleanup_lifecycle tests.test_audio_dependencies tests.test_twitch_watchdog tests.test_wom_overlay tests.test_raffle_state_ownership -q
python -m compileall -q bot tests
node --check bot/control_static/login.js
node --check bot/control_static/dashboard.js
node --check tests/control_commands_ui.cjs
node tests/control_commands_ui.cjs
git diff --check
```

Focused: 54 tests pass (11 store/import, 8 Twitch, 35 Control Center).
Combined lifecycle/import/ownership regression run: 94 tests pass.
Broader: all 44 `tests/test_*.py` modules pass independently, 523 tests total,
zero final failures/errors/skips or forbidden-resource attempts. These totals
overlap; they are not additive. JavaScript: nine scenarios pass. Python compile,
all three JavaScript syntax checks, and whitespace check pass; Git emits only
CRLF conversion notices. No configured additional lint/type-check runner found.

Broader tests were enumerated with `rg --files tests -g 'test_*.py'` and run as
`python -B .review_offline.py tests.test_NAME`, one fresh process per module.
The disposable guard below was removed after review. It clears application
environment settings, blocks real data/log/secret file I/O, non-loopback network,
non-ephemeral binds, and unapproved subprocesses. Existing inspected import-probe
subprocesses retain their own guards. It suppresses legacy import-time mkdir of
the real data/log directories and redirects telemetry to a disposable file only
for lore_capture/lore_ingress. Temporary test servers and fake-backend workers
are test fixtures; no bot, overlay application, provider, or audio device started.

Initial guard runs were intentionally not counted as passes: the guard blocked
Windows platform version probing, legacy mkdir, and attempted telemetry writes.
Its cleared environment also hid user-site packages from child probes. Caching
the OS version before guarding, retaining only Windows profile/package paths,
suppressing the two mkdir targets, and redirecting test telemetry resolved those
test-harness limitations. No production module was changed to accommodate them.
An initial rg invocation using a Windows wildcard path failed; using `-g` fixed it.

Skipped: `tools/connection_smoke_test.py` (loads real credentials, contacts Twitch
and Discord, and starts the real overlay); application startup and browser visual
QA (would require starting services). Unrestricted single-process discovery was
not used because of legacy import/log effects and cross-module caches. Every
test module was instead exercised independently with the listed boundaries.

Remaining limits: single-process file ownership is assumed; no external-writer
coordination or directory-fsync/power-loss durability guarantee. Malformed legacy
entry shapes can make listing fail with a sanitized 500 until repaired, although
candidate validation prevents unsafe persistence. Real browser layout and live
provider behavior remain unverified. Conflict recovery deliberately replaces the
draft with the latest response and asks the operator to reapply it. Existing main
import side effects remain outside this narrowly scoped review's fixes.

### Reproducible disposable guard and per-module results

Save as `.review_offline.py` temporarily to reproduce the guarded commands.

```python
"""Disposable review guard; deny real state and external I/O before importing tests."""
import os
from pathlib import Path
import sys
import unittest
import platform

# Cache Windows version before the subprocess guard; platform uses cmd /c ver.
platform.uname()

ROOT = Path(__file__).resolve().parent
system_paths = {key: os.environ[key] for key in ('APPDATA', 'LOCALAPPDATA', 'USERPROFILE') if key in os.environ}
os.environ.clear()
os.environ.update(SYSTEMROOT=r'C:\Windows', TEMP=str(ROOT), TMP=str(ROOT), PYTHONUTF8='1')
os.environ.update(system_paths)
attempts = []
real_makedirs = os.makedirs
def isolated_makedirs(path, *args, **kwargs):
    if Path(path).resolve() in {ROOT / 'data', ROOT / 'logs'}:
        return  # Suppress legacy import-time directory creation only.
    return real_makedirs(path, *args, **kwargs)
os.makedirs = isolated_makedirs

def audit(event, args):
    blocked = False
    if event in {'open', 'sqlite3.connect', 'os.remove', 'os.rename', 'os.mkdir'}:
        for value in args[:2] if event == 'os.rename' else args[:1]:
            if isinstance(value, (str, bytes)):
                path = Path(os.fsdecode(value)).resolve()
                blocked |= (path.name.lower() in {'.env', 'user.md', 'cookies.txt'}
                            or path.is_relative_to(ROOT / 'data')
                            or path.is_relative_to(ROOT / 'logs'))
    if event == 'socket.connect':
        blocked = args[1][0] not in {'127.0.0.1', '::1'}
    if event == 'socket.bind':
        blocked = args[1][0] not in {'127.0.0.1', '::1'} or args[1][1] != 0
    if event in {'os.system', 'os.startfile'}:
        blocked = True
    if event == 'subprocess.Popen':
        argv = args[1]
        command = argv if isinstance(argv, str) else ' '.join(argv)
        blocked = not (str(sys.executable).lower() in command.lower() and ' -c ' in command and
                       ('from tests.test_audio_dependencies import isolated_probe' in command or
                        'from tests.offline_main import load_main_offline' in command))
    if blocked:
        attempts.append(event)
        raise AssertionError('Review guard blocked real resource access: ' + event)

sys.addaudithook(audit)
if sys.argv[1] in {'tests.test_lore_ingress', 'tests.test_lore_capture'}:
    import tempfile
    from bot import telemetry
    telemetry_directory = tempfile.TemporaryDirectory(dir=ROOT)
    telemetry._TELEMETRY_FILE = str(Path(telemetry_directory.name) / 'telemetry.jsonl')
suite = unittest.defaultTestLoader.loadTestsFromName(sys.argv[1])
result = unittest.TextTestRunner(verbosity=1).run(suite)
print(f'REVIEW {sys.argv[1]}: tests={result.testsRun} failures={len(result.failures)} errors={len(result.errors)} skips={len(result.skipped)} blocked={attempts}')
if 'telemetry_directory' in globals():
    telemetry_directory.cleanup()
sys.exit(0 if result.wasSuccessful() and not attempts else 1)
```

| Module (`tests.` prefix) | Passed |
| --- | ---: |
| test_audio_dependencies | 4 |
| test_bittleships | 27 |
| test_cleanup_lifecycle | 11 |
| test_control_center | 35 |
| test_coup_service | 15 |
| test_custom_text_cog | 8 |
| test_custom_text_commands | 11 |
| test_discord_operator | 26 |
| test_fishing_service | 33 |
| test_gamewatch | 16 |
| test_giveaway | 7 |
| test_hermes_bridge | 35 |
| test_hermes_debug | 13 |
| test_icyhot | 1 |
| test_lore_capture | 22 |
| test_lore_ingress | 2 |
| test_lore_observability | 8 |
| test_lore_store | 19 |
| test_new_followers | 5 |
| test_raffle_state_ownership | 12 |
| test_research_policy | 5 |
| test_research_synthesis | 24 |
| test_rpg_battle_overlay | 4 |
| test_rpg_micro_overlay | 8 |
| test_rpg_v2_contracts | 14 |
| test_rpg_v2_engine | 15 |
| test_rpg_v2_presence | 7 |
| test_sports_evidence | 13 |
| test_storage_audit | 3 |
| test_streamstart | 5 |
| test_temporal_context | 14 |
| test_tts_service | 12 |
| test_twitch_watchdog | 5 |
| test_wheel_operations | 32 |
| test_wom_overlay | 8 |
| test_wot_api | 7 |
| test_wot_auth | 2 |
| test_wot_inventory | 2 |
| test_wot_operations | 2 |
| test_wot_sold | 1 |
| test_wot_stats | 5 |
| test_wot_ticker | 2 |
| test_wotwom_cog | 6 |
| test_wotwom_overlay | 17 |
