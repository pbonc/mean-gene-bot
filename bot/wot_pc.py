"""World of Tanks (PC) statistics for chat commands and the ticker.

Separate from the console (Modern Armor) code: different API host, no platform suffix,
no Cold War modes, and the garage is public so no login is needed.
"""

from __future__ import annotations

import asyncio
import os
import time
from dataclasses import dataclass
from typing import Any

import aiohttp

from bot.wot_api import WotApiError
from bot.wot_stats import TankLookupError, _number, _rate, _ratio

PC_API_ROOTS = {
    "na": "https://api.worldoftanks.com/wot",
    "eu": "https://api.worldoftanks.eu/wot",
    "asia": "https://api.worldoftanks.asia/wot",
}
CACHE_SECONDS = 300
VEHICLE_CACHE_SECONDS = 24 * 3600
MASTERY = {0: "none", 1: "3rd Class", 2: "2nd Class", 3: "1st Class", 4: "Ace"}

_cache: dict[str, tuple[float, Any]] = {}
_lock = asyncio.Lock()


@dataclass(frozen=True)
class WotPcConfig:
    application_id: str
    player_name: str = "iamdar"
    region: str = "na"
    api_root: str = PC_API_ROOTS["na"]

    @classmethod
    def from_env(cls) -> "WotPcConfig":
        region = os.getenv("WOTPC_REGION", "na").strip().lower() or "na"
        root = os.getenv("WOTPC_API_ROOT", "").strip().rstrip("/") or PC_API_ROOTS.get(
            region, PC_API_ROOTS["na"]
        )
        return cls(
            application_id=(
                os.getenv("WOTPC_APPLICATION_ID") or os.getenv("WOT_APPLICATION_ID") or ""
            ).strip(),
            player_name=os.getenv("WOTPC_PLAYER_NAME", "iamdar").strip() or "iamdar",
            region=region,
            api_root=root,
        )


class WotPcClient:
    def __init__(self, config: WotPcConfig, session: aiohttp.ClientSession):
        self.config = config
        self.session = session

    async def _get(self, path: str, **params: str) -> Any:
        if not self.config.application_id:
            raise WotApiError("Set WOT_APPLICATION_ID (or WOTPC_APPLICATION_ID) for PC stats.")
        query = {"application_id": self.config.application_id, "language": "en"}
        query.update({k: v for k, v in params.items() if v})
        try:
            async with self.session.get(
                f"{self.config.api_root}/{path.lstrip('/')}",
                params=query,
                timeout=aiohttp.ClientTimeout(total=20),
            ) as response:
                response.raise_for_status()
                payload = await response.json()
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            raise WotApiError("World of Tanks data service is unavailable.") from exc
        if payload.get("status") != "ok":
            error = payload.get("error") or {}
            raise WotApiError(error.get("message") or "World of Tanks API request failed.")
        return payload.get("data")

    async def resolve_account(self, name: str) -> tuple[str, str]:
        matches = await self._get("account/list/", search=name, type="exact")
        exact = [p for p in (matches or []) if str(p.get("nickname", "")).casefold() == name.casefold()]
        if len(exact) != 1:
            raise WotApiError(f'PC player "{name}" was not found.')
        return str(exact[0]["account_id"]), str(exact[0]["nickname"])

    async def vehicles(self) -> dict[int, dict[str, Any]]:
        cached = _cache.get("vehicles")
        now = time.monotonic()
        if cached and now - cached[0] < VEHICLE_CACHE_SECONDS:
            return cached[1]
        data = await self._get(
            "encyclopedia/vehicles/", fields="tank_id,name,short_name,tier,type,nation"
        )
        vehicles = {
            int(v["tank_id"]): {
                "tank_id": int(v["tank_id"]),
                "name": v.get("short_name") or v.get("name") or str(tank_id),
                "tier": v.get("tier"),
                "mode": "pc",
            }
            for tank_id, v in (data or {}).items()
            if v
        }
        _cache["vehicles"] = (now, vehicles)
        return vehicles

    async def profile(self, account_id: str) -> dict[str, Any]:
        data = await self._get("account/info/", account_id=account_id)
        return (data or {}).get(str(account_id)) or {}

    async def tank_stats(self, account_id: str) -> list[dict[str, Any]]:
        data = await self._get("tanks/stats/", account_id=account_id)
        return (data or {}).get(str(account_id)) or []

    async def garage(self, account_id: str) -> list[dict[str, Any]]:
        data = await self._get("account/tanks/", account_id=account_id)
        return (data or {}).get(str(account_id)) or []


def _assisted_per_battle(all_stats: dict[str, Any], battles: int) -> float | None:
    if "avg_damage_assisted" in all_stats:
        return float(all_stats["avg_damage_assisted"] or 0)
    fields = ("damage_assisted_radio", "damage_assisted_track")
    if any(f in all_stats for f in fields):
        return _ratio(sum(int(all_stats.get(f) or 0) for f in fields), battles)
    return None


def _record(label: str, stats: dict[str, Any], key: str, names: dict[int, str]) -> str | None:
    if key not in stats:
        return None
    tank_id = stats.get(f"{key}_vehicle") or stats.get(f"{key}_tank_id")
    tank = names.get(int(tank_id or 0), "unknown tank")
    return f"{label}: {_number(int(stats.get(key) or 0))} ({tank})"


def summarize_pc_stats(
    nickname: str,
    statistics: dict[str, Any],
    vehicle_stats: list[dict[str, Any]],
    names: dict[int, str],
) -> dict[str, str]:
    all_stats = statistics.get("all") or {}
    battles = int(all_stats.get("battles") or 0)
    wins = int(all_stats.get("wins") or 0)
    survived = int(all_stats.get("survived_battles") or 0)
    deaths = max(0, battles - survived)
    kills = int(all_stats.get("frags") or 0)
    trees = int(statistics.get("trees_cut") or 0)

    parts = [
        f"PC | {nickname}",
        f"{_number(battles)} battles",
        f"{_rate(wins, battles):.1f}% wins",
        f"{_ratio(kills, deaths):.2f} K/D",
        f"{_number(_ratio(int(all_stats.get('damage_dealt') or 0), battles))} avg dmg",
    ]
    assisted = _assisted_per_battle(all_stats, battles)
    if assisted is not None:
        parts.append(f"{_number(assisted)} avg assisted")
    parts += [
        f"{_number(_ratio(int(all_stats.get('xp') or 0), battles))} avg XP",
        f"{_rate(survived, battles):.1f}% survival",
        f"{_number(trees)} trees",
    ]
    most_played = max(
        vehicle_stats, key=lambda r: int((r.get("all") or {}).get("battles") or 0), default=None
    )
    if most_played and (most_played.get("all") or {}).get("battles"):
        parts.append(
            f"most played: {names.get(int(most_played['tank_id']), 'unknown tank')} "
            f"({_number(int(most_played['all']['battles']))} battles)"
        )

    record_parts = [
        _record("damage", statistics, "max_damage", names),
        _record("kills", statistics, "max_frags", names),
        _record("XP", statistics, "max_xp", names),
    ]
    records = " | ".join([f"PC | {nickname} records"] + [r for r in record_parts if r])
    return {
        "summary": " | ".join(parts),
        "records": records,
        "trees": f"PC | {nickname} has knocked over {_number(trees)} trees.",
    }


def summarize_pc_tank(vehicle: dict[str, Any], stats: dict[str, Any], nickname: str) -> str:
    all_stats = stats.get("all") or {}
    battles = int(all_stats.get("battles") or 0)
    survived = int(all_stats.get("survived_battles") or 0)
    deaths = max(0, battles - survived)
    parts = [
        f"PC | {nickname} — {vehicle['name']}",
        f"{_number(battles)} battles",
        f"{_rate(int(all_stats.get('wins') or 0), battles):.1f}% wins",
        f"{_ratio(int(all_stats.get('frags') or 0), deaths):.2f} K/D",
        f"{_number(_ratio(int(all_stats.get('damage_dealt') or 0), battles))} avg dmg",
    ]
    assisted = _assisted_per_battle(all_stats, battles)
    if assisted is not None:
        parts.append(f"{_number(assisted)} avg assisted")
    parts.append(f"{_number(_ratio(int(all_stats.get('xp') or 0), battles))} avg XP")
    parts.append(f"{_rate(survived, battles):.1f}% survival")
    if stats.get("max_frags") is not None:
        parts.append(f"{_number(int(stats['max_frags']))} max kills")
    parts.append(f"mastery: {MASTERY.get(int(stats.get('mark_of_mastery') or 0), 'unknown')}")
    return " | ".join(parts)


def pick_tank(query: str, vehicles: dict[int, dict[str, Any]], owned_ids: set[int]) -> dict[str, Any]:
    """Exact name first, then a unique partial match; ties prefer tanks the player has stats on."""
    requested = query.strip().casefold()
    pool = list(vehicles.values())
    for matcher in (lambda n: n == requested, lambda n: requested in n):
        hits = [v for v in pool if matcher(str(v["name"]).casefold())]
        if not hits:
            continue
        played = [v for v in hits if v["tank_id"] in owned_ids]
        hits = played if len(played) >= 1 else hits
        if len(hits) == 1:
            return hits[0]
        exact_names = {str(v["name"]).casefold() for v in hits}
        if len(exact_names) == 1:
            return hits[0]
        names = ", ".join(f"{v['name']} [Tier {v.get('tier')}]" for v in hits[:5])
        raise TankLookupError(f"Multiple tanks match: {names}{'…' if len(hits) > 5 else ''}")
    raise TankLookupError(f'No PC tank found matching "{query}".')


async def fetch_pc_stats(player_name: str | None = None) -> dict[str, str]:
    config = WotPcConfig.from_env()
    name = (player_name or config.player_name).strip()
    key = f"stats:{name.casefold()}"
    async with _lock:
        cached = _cache.get(key)
        if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
            return cached[1]
        async with aiohttp.ClientSession() as session:
            client = WotPcClient(config, session)
            account_id, nickname = await client.resolve_account(name)
            profile, tanks, vehicles = await asyncio.gather(
                client.profile(account_id), client.tank_stats(account_id), client.vehicles()
            )
        names = {tid: v["name"] for tid, v in vehicles.items()}
        result = summarize_pc_stats(nickname, profile.get("statistics") or {}, tanks, names)
        _cache[key] = (time.monotonic(), result)
        return result


async def fetch_pc_tank_stats(query: str, player_name: str | None = None) -> str:
    config = WotPcConfig.from_env()
    name = (player_name or config.player_name).strip()
    async with aiohttp.ClientSession() as session:
        client = WotPcClient(config, session)
        account_id, nickname = await client.resolve_account(name)
        tanks, vehicles = await asyncio.gather(client.tank_stats(account_id), client.vehicles())
    by_id = {int(r["tank_id"]): r for r in tanks}
    vehicle = pick_tank(query, vehicles, set(by_id))
    stats = by_id.get(vehicle["tank_id"])
    if not stats:
        raise TankLookupError(f"No PC statistics are available for {vehicle['name']}.")
    return summarize_pc_tank(vehicle, stats, nickname)


def build_pc_ticker_messages(
    nickname: str, statistics: dict[str, Any], garage_count: int, rotation_index: int
) -> list[str]:
    all_stats = statistics.get("all") or {}
    battles = int(all_stats.get("battles") or 0)
    pool = [
        f"Dar's PC Garage: {garage_count:,} tanks owned",
        f"Dar's PC Record: {battles:,} battles played",
        f"Dar's PC Record: {_rate(int(all_stats.get('wins') or 0), battles):.1f}% win rate",
        f"Dar's PC Arborist Record: {int(statistics.get('trees_cut') or 0):,} trees knocked over",
    ]
    return [pool[rotation_index % len(pool)]]


_ticker_cache: tuple[float, str, dict[str, Any], int] | None = None
_ticker_rotation = 0


async def get_wot_pc_ticker_messages() -> list[str]:
    """One rotating PC stat; empty when PC stats are not configured."""
    global _ticker_cache, _ticker_rotation
    config = WotPcConfig.from_env()
    if not config.application_id:
        return []
    async with _lock:
        now = time.monotonic()
        if not _ticker_cache or now - _ticker_cache[0] > 900:
            async with aiohttp.ClientSession() as session:
                client = WotPcClient(config, session)
                account_id, nickname = await client.resolve_account(config.player_name)
                profile, garage = await asyncio.gather(
                    client.profile(account_id), client.garage(account_id)
                )
            _ticker_cache = (now, nickname, profile.get("statistics") or {}, len(garage))
        _, nickname, statistics, garage_count = _ticker_cache
        messages = build_pc_ticker_messages(nickname, statistics, garage_count, _ticker_rotation)
        _ticker_rotation += 1
        return messages
