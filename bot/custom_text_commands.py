"""Single custom-command state owner; synchronous transactions never yield to a transport."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
import re
import tempfile
from threading import RLock

NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_]{1,24}$")
FORBIDDEN_TEXT = re.compile(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]")
MAX_COMMANDS = 75
MAX_RESPONSE_LENGTH = 400
RESERVED_NAMES = {"baron", "cmd", "customcmd", "lazerbeams"}


def normalize_name(name):
    """Match the Twitch moderator command's name normalization."""
    return name.lower().lstrip("!") if isinstance(name, str) else name


class CommandError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class CustomTextCommands:
    def __init__(self, path, *, reserved=lambda name: False, publish=lambda action, name: None):
        self.path = os.fspath(path)
        self.reserved = reserved
        self.publish = publish
        self._lock = RLock()
        try:
            with open(self.path, encoding="utf-8") as handle:
                payload = json.load(handle)
            if not isinstance(payload, dict):
                raise ValueError("Invalid command store")
            self._entries = payload
        except FileNotFoundError:
            self._entries = {}
        except (OSError, ValueError):
            logging.getLogger("custom_text_commands").error("Could not load custom commands")
            # Never overwrite unreadable persisted state with an empty store.
            raise CommandError("unavailable", "Custom commands could not be loaded.") from None

    @property
    def entries(self):
        with self._lock:
            return deepcopy(self._entries)

    def _revision(self):
        return hashlib.sha256(json.dumps(self._entries, ensure_ascii=True,
                                        sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def snapshot(self, query=""):
        with self._lock:
            query = query.casefold()
            return {"revision": self._revision(), "commands": [
                {"name": name, "response": entry["response"]}
                for name, entry in sorted(self._entries.items())
                if query in name.casefold() or query in entry["response"].casefold()
            ]}

    @staticmethod
    def _validate(name, response):
        if not isinstance(name, str) or not NAME_PATTERN.fullmatch(name):
            raise CommandError("invalid", "Command names must be 2-25 characters using letters, numbers, or underscores.")
        if not isinstance(response, str) or not response.strip() or len(response) > MAX_RESPONSE_LENGTH:
            raise CommandError("invalid", f"Responses must be 1-{MAX_RESPONSE_LENGTH} characters.")
        if FORBIDDEN_TEXT.search(response):
            raise CommandError("invalid", "Responses cannot contain control characters or hidden direction-changing text.")
        try:
            response.encode("utf-8")
        except UnicodeEncodeError:
            raise CommandError("invalid", "Responses must contain valid Unicode text.") from None

    def _save(self, serialized):
        directory = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(directory, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(prefix="custom_text_commands_", suffix=".json", dir=directory)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.write(serialized)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.path)
        finally:
            # Cleanup must not turn a completed replacement into reported failure.
            try:
                os.unlink(temporary)
            except OSError:
                pass

    def mutate(self, action, name, response=None, *, actor="unknown", revision=None):
        with self._lock:
            if action == "add":
                name = normalize_name(name)
            if revision is not None:
                if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{64}", revision):
                    raise CommandError("invalid", "A valid command revision is required.")
                if revision != self._revision():
                    raise CommandError("conflict", "Commands changed. Refresh and review before saving again.")
            candidate = deepcopy(self._entries)
            if action not in {"add", "edit", "remove"}:
                raise CommandError("invalid", "Unsupported command operation.")
            if not isinstance(name, str) or not NAME_PATTERN.fullmatch(name):
                raise CommandError("invalid", "Command names must be 2-25 characters using letters, numbers, or underscores.")
            exists = name in candidate
            if action == "add" and exists:
                raise CommandError("exists", f"!{name} already exists. Use !cmd edit {name} <text>.")
            if action in {"edit", "remove"} and not exists:
                message = (f"Custom command !{name} was not found." if action == "remove" else
                           f"!{name} does not exist. Use !cmd add {name} <text>.")
                raise CommandError("missing", message)
            if action == "add" and (name in RESERVED_NAMES or self.reserved(name)):
                raise CommandError("invalid", f"!{name} is reserved by an existing bot command.")
            if action == "remove":
                del candidate[name]
            else:
                self._validate(name, response)
                candidate[name] = {"response": response, "updated_by": actor,
                                   "updated_at": datetime.now(timezone.utc).isoformat()}
            if len(candidate) > MAX_COMMANDS:
                raise CommandError("invalid", f"Custom command limit reached ({MAX_COMMANDS}).")
            for candidate_name, entry in candidate.items():
                if not isinstance(entry, dict):
                    raise CommandError("invalid", "Stored custom commands need repair before editing.")
                self._validate(candidate_name, entry.get("response"))
            try:
                serialized = json.dumps(candidate, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
                serialized.encode("utf-8")
            except (TypeError, ValueError, UnicodeError):
                raise CommandError("invalid", "Stored custom commands need repair before editing.") from None
            try:
                self._save(serialized)
            except OSError:
                raise CommandError("persistence", "Could not save custom commands. No changes were applied.") from None
            self._entries = candidate
            self.publish(action, name)
            return self.snapshot()
