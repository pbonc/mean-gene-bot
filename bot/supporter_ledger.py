"""Per-viewer ledger of bits, gifted subs and sub tenure, fed by EventSub.

Persisted to data/supporters.json so `!me` and the ticker share one source.
Twitch's own running totals win over ours: a gift event's `cumulative_total`
and the bits leaderboard both overwrite a lower local count.
"""

import json
import logging
import os
import tempfile
import time
from collections import deque
from pathlib import Path

LOGGER = logging.getLogger("supporter_ledger")
LEDGER_FILE = Path(__file__).resolve().parents[1] / "data" / "supporters.json"
TIERS = {"1000": "Tier 1", "2000": "Tier 2", "3000": "Tier 3"}


def _login(name):
    return str(name or "").strip().lstrip("@").lower()


class SupporterLedger:
    def __init__(self, path=LEDGER_FILE, clock=time.time):
        self.path = Path(path)
        self.clock = clock
        self.users = {}
        self._seen = deque(maxlen=500)
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict):
                self.users = loaded
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            LOGGER.exception("Could not read supporter ledger; starting empty")

    def _save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self.users, handle)
            os.replace(tmp, self.path)
        except OSError:
            LOGGER.warning("Could not save supporter ledger", exc_info=True)

    def _entry(self, login, display=None):
        entry = self.users.setdefault(login, {"name": display or login, "bits": 0, "gifted": 0})
        if display:
            entry["name"] = display
        return entry

    def _duplicate(self, message_id):
        # EventSub redelivers on reconnects; the same message must not count twice.
        if not message_id:
            return False
        if message_id in self._seen:
            return True
        self._seen.append(message_id)
        return False

    def record_cheer(self, event, message_id=None):
        login = _login(event.get("user_login"))
        bits = int(event.get("bits") or 0)
        if event.get("is_anonymous") or not login or bits <= 0 or self._duplicate(message_id):
            return False
        entry = self._entry(login, event.get("user_name"))
        entry["bits"] += bits
        self._save()
        return True

    def record_gift(self, event, message_id=None):
        login = _login(event.get("user_login"))
        total = int(event.get("total") or 0)
        if event.get("is_anonymous") or not login or total <= 0 or self._duplicate(message_id):
            return False
        entry = self._entry(login, event.get("user_name"))
        entry["gifted"] += total
        cumulative = event.get("cumulative_total")
        if isinstance(cumulative, int) and cumulative > entry["gifted"]:
            entry["gifted"] = cumulative
        self._save()
        return True

    def record_sub(self, event, message_id=None):
        login = _login(event.get("user_login"))
        if not login or event.get("is_gift") or self._duplicate(message_id):
            return False
        entry = self._entry(login, event.get("user_name"))
        entry["tier"] = str(event.get("tier") or entry.get("tier") or "")
        months = event.get("cumulative_months")
        if isinstance(months, int) and months > 0:
            entry["months"] = months
        streak = event.get("streak_months")
        if isinstance(streak, int):
            entry["streak"] = streak
        self._save()
        return True

    def seed_bits(self, rows):
        """Apply Helix bits leaderboard rows ({user_login, user_name, score})."""
        changed = False
        for row in rows:
            login = _login(row.get("user_login"))
            score = int(row.get("score") or 0)
            if not login or score <= 0:
                continue
            entry = self._entry(login, row.get("user_name"))
            if score > entry["bits"]:
                entry["bits"] = score
                changed = True
        if changed:
            self._save()

    def top(self, field, count=3):
        ranked = sorted(
            ((entry.get(field, 0), entry["name"]) for entry in self.users.values() if entry.get(field, 0) > 0),
            key=lambda pair: (-pair[0], pair[1].lower()),
        )
        return ranked[:count]

    def profile(self, login):
        """Short `!me` fragments for whatever we know about this viewer."""
        entry = self.users.get(_login(login))
        if not entry:
            return []
        parts = []
        if entry.get("months"):
            tier = TIERS.get(str(entry.get("tier")), "")
            parts.append(f"⭐ Sub {entry['months']} mo" + (f" ({tier})" if tier else ""))
        if entry.get("gifted"):
            parts.append(f"🎁 {entry['gifted']:,} gifted subs")
        if entry.get("bits"):
            parts.append(f"💎 {entry['bits']:,} bits")
        return parts


def merge_top_label(label_text, ledger_pairs):
    """Raise label entries ("Name: 3990, ...") to the ledger's higher live counts."""
    import re

    live = {name.lower(): count for count, name in ledger_pairs}
    entries = []
    for chunk in re.split(r",\s*", str(label_text or "")):
        match = re.fullmatch(r"\s*(.+?)\s*:\s*([\d,]+)\s*", chunk)
        if not match:
            continue
        name, count = match.group(1), int(match.group(2).replace(",", ""))
        entries.append((max(count, live.get(name.lower(), 0)), name))
    known = {name.lower() for _, name in entries}
    entries.extend((count, name) for count, name in ledger_pairs if name.lower() not in known)
    entries.sort(key=lambda pair: -pair[0])
    return ", ".join(f"{name}: {count}" for count, name in entries[:3])


ledger = SupporterLedger()
