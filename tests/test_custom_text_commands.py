"""Offline transactions using only disposable command files."""
import json
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest
from unittest.mock import patch

from bot.custom_text_commands import CustomTextCommands, CommandError


class CommandStoreTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "commands.json"
        self.path.write_text(json.dumps({"hello": {"response": "Hello!"}, "other": {"response": "World"}}))
        self.store = CustomTextCommands(self.path)
        self.before = self.path.read_bytes()
        self.live = self.store.entries

    def unchanged(self):
        self.assertEqual(self.live, self.store.entries)
        self.assertEqual(self.before, self.path.read_bytes())

    def test_persist_candidate_before_publish_and_fresh_revision(self):
        revision = self.store.snapshot()["revision"]
        original = self.store._save
        def save(serialized):
            self.unchanged()
            self.assertEqual(json.loads(serialized)["hello"]["response"], "Changed")
            original(serialized)
            self.assertEqual(self.store.entries, self.live)
        with patch.object(self.store, "_save", side_effect=save):
            result = self.store.mutate("edit", "hello", "Changed", revision=revision)
        self.assertNotEqual(result["revision"], revision)
        self.assertEqual(json.loads(self.path.read_text()), self.store.entries)
        self.assertEqual(self.store.entries["hello"]["response"], "Changed")

    def test_invalid_edits_never_save(self):
        with patch.object(self.store, "_save") as save:
            for name, response in [("hello", None), ("hello", 1), ("hello", ""), ("hello", "  "),
                                   ("hello", "x" * 401), ("hello", "a\nb"), ("hello", "a\u202eb"),
                                   ("hello", "\ud800"), ("Bad!", "ok"), ("unknown", "ok")]:
                with self.subTest(name=name, response=repr(response)), self.assertRaises(CommandError):
                    self.store.mutate("edit", name, response)
                self.unchanged()
            save.assert_not_called()

    def test_full_candidate_validation(self):
        self.path.write_text(json.dumps({"hello": {"response": "ok"}, "other": {"response": ""}}))
        store = CustomTextCommands(self.path)
        before = self.path.read_bytes()
        live = store.entries
        with patch.object(store, "_save") as save, self.assertRaises(CommandError):
            store.mutate("edit", "hello", "valid")
        save.assert_not_called()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(store.entries, live)

    def test_real_atomic_writer_failure_preserves_disk_and_live(self):
        for target in ("os.makedirs", "tempfile.mkstemp", "os.replace", "os.fsync"):
            for action, name, response in (("edit", "hello", "Changed"),
                                            ("add", "third", "New"), ("remove", "hello", None)):
                with self.subTest(target=target, action=action), patch("bot.custom_text_commands." + target, side_effect=OSError("private/path")):
                    with self.assertRaises(CommandError) as caught:
                        self.store.mutate(action, name, response)
                    self.assertEqual(caught.exception.code, "persistence")
                    self.assertNotIn("private", str(caught.exception))
                self.unchanged()
                self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_partial_temporary_write_failure_preserves_disk(self):
        import os
        real_fdopen = os.fdopen
        class BrokenWrite:
            def __init__(self, handle): self.handle = handle
            def __enter__(self): return self
            def __exit__(self, *args): self.handle.close()
            def write(self, text):
                self.handle.write(text[:10])
                self.handle.flush()
                raise OSError("disk full")
        with patch("bot.custom_text_commands.os.fdopen", side_effect=lambda *a, **kw: BrokenWrite(real_fdopen(*a, **kw))):
            with self.assertRaises(CommandError):
                self.store.mutate("edit", "hello", "Changed")
        self.unchanged()
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_stale_and_invalid_revisions_never_save(self):
        revision = self.store.snapshot()["revision"]
        self.store.mutate("edit", "other", "New")
        self.before, self.live = self.path.read_bytes(), self.store.entries
        with patch.object(self.store, "_save") as save:
            for token in (revision, "", 12, {}, "z" * 64):
                with self.assertRaises(CommandError) as caught:
                    self.store.mutate("edit", "hello", "Changed", revision=token)
                self.assertEqual(caught.exception.code, "conflict" if token == revision else "invalid")
                self.unchanged()
            save.assert_not_called()

    def test_list_search_and_snapshots_are_read_only(self):
        result = self.store.snapshot("WORLD")
        self.assertEqual(result["commands"], [{"name": "other", "response": "World"}])
        self.assertEqual(self.store.snapshot("HEL")["commands"][0]["name"], "hello")
        self.assertEqual(self.store.snapshot("absent")["commands"], [])
        self.assertEqual(result["revision"], CustomTextCommands(self.path).snapshot()["revision"])
        result["commands"][0]["response"] = "tampered"
        self.store.entries["hello"]["response"] = "tampered"
        self.unchanged()

    def test_add_remove_rules_and_persistence(self):
        for name in ("baron", "cmd", "customcmd"):
            with self.assertRaises(CommandError): self.store.mutate("add", name, "response")
        self.store.mutate("add", "third", "Response")
        self.store.mutate("remove", "hello")
        self.assertEqual(self.store.entries, json.loads(self.path.read_text()))
        self.assertNotIn("hello", self.store.entries)

    def test_existing_capacity_and_response_boundary_rules(self):
        self.path.write_text(json.dumps({f"cmd{i}": {"response": "text"} for i in range(75)}))
        store = CustomTextCommands(self.path, reserved=lambda name: name == "taken")
        with self.assertRaises(CommandError): store.mutate("add", "extra", "text")
        store.mutate("edit", "cmd0", "x" * 400)
        self.assertEqual(len(store.entries), 75)
        store.mutate("remove", "cmd0")
        with self.assertRaises(CommandError): store.mutate("add", "taken", "text")
        store.mutate("add", "extra", "text")
        self.assertEqual(len(store.entries), 75)

    def test_unreadable_or_invalid_store_fails_closed(self):
        for text in ("broken", "[]"):
            self.path.write_text(text)
            with self.assertRaises(CommandError): CustomTextCommands(self.path)
            self.assertEqual(self.path.read_text(), text)


class ImportTests(unittest.TestCase):
    def test_changed_reusable_modules_have_no_runtime_import_effects(self):
        for module in ('bot.custom_text_commands', 'bot.commands.custom_text_cog', 'bot.control_center', 'bot.command_inventory'):
            result = subprocess.run([sys.executable, '-X', 'utf8', '-B', '-c',
                'from tests.test_audio_dependencies import isolated_probe; '
                f'isolated_probe({module!r})'], cwd=Path(__file__).resolve().parents[1],
                capture_output=True, text=True, encoding='utf-8', timeout=45)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
