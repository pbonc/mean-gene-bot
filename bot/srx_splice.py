"""SRX turn-taking and persistent automatic song selection."""

import json
import logging
import random
import time
from collections import deque
from pathlib import Path


AUTO = "_srx_splice"
LIMIT = 3
LOGGER = logging.getLogger(__name__)


def requester(item):
    song, username = item[:2]
    if song.get(AUTO) or username in ("AutoPlaylist", "System"):
        return None
    return username.removesuffix(" (Hot)").strip().casefold()


def song_key(song):
    return (song.get("youtube_url") or song.get("local_file")
            or str(song.get("number")))


class Splice:
    def __init__(self, state_file, *, rng=None, clock=time.time):
        self.path = Path(state_file)
        self.rng = rng or random.Random()
        self.clock = clock
        self.enabled = False  # Deliberately never persisted.
        self.weaving = False
        self.pool = {}
        self.last_requester = None
        self.run_length = 0  # Successful starts, including the current song.
        self.last_song = None
        self.turn = 0
        self.last_turn = {}
        self.failed_until = {}
        self.generation = 0
        self._load()

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.pool = {
                int(number): {"plays": max(0, int(stats.get("plays", 0))),
                              "last_played": max(0.0, float(stats.get("last_played", 0)))}
                for number, stats in data["songs"].items() if int(number) > 0
            }
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            LOGGER.exception("Could not load SRX splice pool from %s", self.path)

    def _save(self, pool):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"songs": pool}, indent=2), encoding="utf-8")
        temporary.replace(self.path)
        self.pool = pool

    def add(self, number):
        if number in self.pool:
            return False
        self._save({**self.pool, number: {"plays": 0, "last_played": 0}})
        return True

    def remove(self, number):
        if number not in self.pool:
            return False
        self._save({key: value for key, value in self.pool.items() if key != number})
        self.generation += 1
        return True

    def clear(self):
        self._save({})
        self.generation += 1

    def set_enabled(self, enabled):
        if self.enabled != enabled:
            self.generation += 1
        self.enabled = enabled
        if not enabled:
            self.weaving = False

    def valid_automatic(self, song):
        return (self.enabled and song.get("number") in self.pool
                and song.get("_srx_splice_generation") == self.generation)

    def played(self, song, username):
        """Called once after successful audio start, even while Splice is off."""
        owner = requester((song, username))
        self.run_length = self.run_length + 1 if owner and owner == self.last_requester else (1 if owner else 0)
        self.last_requester = owner
        self.last_song = song_key(song)
        self.turn += 1
        if owner:
            self.last_turn[owner] = self.turn
        number = song.get("number")
        if number in self.pool:
            stats = self.pool[number]
            updated = {**self.pool, number: {"plays": stats["plays"] + 1,
                                            "last_played": self.clock()}}
            try:
                self._save(updated)
            except OSError:
                self.pool = updated
                LOGGER.exception("Could not save SRX splice playback history")

    def failed(self, song):
        # Never retry an automatic filler indefinitely or resurrect it after off.
        self.failed_until[song.get("number")] = self.clock() + 300

    def reorder(self, queue, catalog, on_cooldown=lambda song: False):
        """Return a new plan, retaining original manual tuples and per-user order."""
        previous_fillers = deque(item for item in queue if item[0].get(AUTO))
        manual = [item for item in queue if not item[0].get(AUTO)]
        if not self.enabled or not manual:
            if not manual:
                self.weaving = False
            return manual

        # Explicit moderator hot-queue entries retain their next-to-play priority.
        pinned = []
        while manual and manual[0][0].get("hot_queue"):
            pinned.append(manual.pop(0))
        owner, count = self.last_requester, self.run_length
        for item in pinned:
            next_owner = requester(item)
            count = count + 1 if next_owner == owner else 1
            owner = next_owner

        front = requester(manual[0]) if manual else None
        front_count = count if front and front == owner else 0
        for item in manual:
            if requester(item) != front:
                break
            front_count += 1
        triggered = bool(front and front_count >= LIMIT)
        if triggered:
            self.weaving = True

        if self.weaving:
            groups = {}
            for item in manual:
                groups.setdefault(requester(item), deque()).append(item)
            order = sorted(groups, key=lambda who: self.last_turn.get(who, -1))
            # The person dominating the front yields the first turn.
            if triggered and front in order:
                order.remove(front)
                order.append(front)
            elif owner in order:
                order.remove(owner)
                order.append(owner)
            manual = []
            while order:
                for who in list(order):
                    manual.append(groups[who].popleft())
                    if not groups[who]:
                        order.remove(who)

        by_number = {song.get("number"): song for song in catalog}
        excluded = {song_key(item[0]) for item in pinned + manual}
        excluded.add(self.last_song)

        def eligible(number):
            song = by_number.get(number)
            return (song is not None and number in self.pool
                    and song_key(song) not in excluded
                    and self.failed_until.get(number, 0) <= self.clock()
                    and not on_cooldown(song))

        def filler():
            # Keep already-visible reservations stable when the queue is rebuilt.
            number = None
            while previous_fillers:
                candidate = previous_fillers.popleft()[0].get("number")
                if eligible(candidate):
                    number = candidate
                    break
            if number is None:
                candidates = [n for n in self.pool if eligible(n)]
                if not candidates:
                    return None
                # Random, weighted toward less-used and less-recently-played songs.
                now = self.clock()
                weights = [(1 + min(max(now - self.pool[n]["last_played"], 0) / 3600, 24))
                           / (1 + self.pool[n]["plays"]) for n in candidates]
                number = self.rng.choices(candidates, weights=weights, k=1)[0]
            song = {**by_number[number], AUTO: True,
                    "_srx_splice_generation": self.generation}
            excluded.add(song_key(song))
            return (song, "SRX Splice", None)

        result = list(pinned)
        for item in manual:
            next_owner = requester(item)
            if next_owner and next_owner == owner and count >= LIMIT:
                automatic = filler()
                if automatic:
                    result.append(automatic)
                    owner, count = None, 0
            count = count + 1 if next_owner and next_owner == owner else (1 if next_owner else 0)
            owner = next_owner
            result.append(item)
        return result
