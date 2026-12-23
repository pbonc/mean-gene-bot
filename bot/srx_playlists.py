"""Named SRX playlists: ordered catalog song numbers, persisted as JSON."""

import json
import logging
import re
from pathlib import Path

LOGGER = logging.getLogger(__name__)
CODE_RE = re.compile(r"^[a-z0-9]{1,12}$")
RESERVED = {"add", "remove", "delete", "on", "off", "list", "rename", "move"}
MAX_SONGS = 500
MAX_PLAYLISTS = 100
MAX_NAME = 60


def valid_code(code):
    return isinstance(code, str) and bool(CODE_RE.match(code.lower())) and code.lower() not in RESERVED


class Playlists:
    def __init__(self, state_file):
        self.path = Path(state_file)
        self.lists = {}  # code -> {"name": str, "songs": [int]}
        self._load()

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            for code, entry in data["playlists"].items():
                if valid_code(code):
                    songs = []
                    for number in entry.get("songs", []):
                        if isinstance(number, int) and number > 0 and number not in songs:
                            songs.append(number)
                    self.lists[code] = {"name": str(entry.get("name") or code)[:MAX_NAME], "songs": songs[:MAX_SONGS]}
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            LOGGER.exception("Could not load SRX playlists from %s", self.path)

    def _save(self, lists):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"playlists": lists}, indent=2), encoding="utf-8")
        temporary.replace(self.path)
        self.lists = lists

    def _edit(self, code, songs=None, name=None):
        entry = self.lists[code]
        self._save({**self.lists, code: {"name": entry["name"] if name is None else name,
                                         "songs": entry["songs"] if songs is None else songs}})

    def get(self, code):
        return self.lists.get(code.lower()) if isinstance(code, str) else None

    def create(self, code, name=None):
        code = code.lower() if isinstance(code, str) else code
        if not valid_code(code):
            return False, "Codes are 1-12 letters/numbers and can't be a command word."
        if code in self.lists:
            return False, "That code already exists."
        if len(self.lists) >= MAX_PLAYLISTS:
            return False, "Too many playlists."
        self._save({**self.lists, code: {"name": (name or code).strip()[:MAX_NAME] or code, "songs": []}})
        return True, "Created."

    def delete(self, code):
        code = code.lower()
        if code not in self.lists:
            return False
        self._save({k: v for k, v in self.lists.items() if k != code})
        return True

    def rename(self, code, name):
        code = code.lower()
        name = (name or "").strip()[:MAX_NAME]
        if code not in self.lists or not name:
            return False
        self._edit(code, name=name)
        return True

    def add_song(self, code, number):
        code = code.lower()
        entry = self.lists.get(code)
        if entry is None:
            return False, "Playlist not found."
        if number in entry["songs"]:
            return False, "Already in that playlist."
        if len(entry["songs"]) >= MAX_SONGS:
            return False, "Playlist is full."
        self._edit(code, songs=[*entry["songs"], number])
        return True, "Added."

    def remove_song(self, code, number):
        code = code.lower()
        entry = self.lists.get(code)
        if entry is None or number not in entry["songs"]:
            return False
        self._edit(code, songs=[n for n in entry["songs"] if n != number])
        return True

    def move_song(self, code, number, offset):
        code = code.lower()
        entry = self.lists.get(code)
        if entry is None or number not in entry["songs"] or offset not in (-1, 1):
            return False
        songs = list(entry["songs"])
        i = songs.index(number)
        j = i + offset
        if not 0 <= j < len(songs):
            return False
        songs[i], songs[j] = songs[j], songs[i]
        self._edit(code, songs=songs)
        return True
