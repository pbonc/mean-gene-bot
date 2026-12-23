"""Read-only projection of TwitchIO 2.6 registered command metadata."""
from collections.abc import Mapping
from types import FunctionType, MethodType

MEDIA_MODULES = {
    "bot.commands.song_cog", "bot.commands.song_request_simple",
    "bot.commands.media_overlay", "bot.commands.tts_cog",
}

# Callback identities, not public command names (which may be renamed/aliased).
SFX_CALLBACKS = {
    "MediaOverlayCog.randomsfx", "MediaOverlayCog.sfxcount",
    "MediaOverlayCog.sfx_help", "MediaOverlayCog.syncsfx",
    "MediaOverlayCog.sfx_volume",
}


def inventory_callback(callback):
    """Resolve transparent wrappers/binding without invoking runtime callbacks."""
    seen = set()
    while callback is not None:
        if id(callback) in seen:
            return None  # Malformed wrapper chain: no authoritative identity.
        seen.add(id(callback))
        if isinstance(callback, MethodType):
            callback = callback.__func__
        elif hasattr(callback, "__wrapped__"):
            callback = callback.__wrapped__
        else:
            return callback
    return None


def media_category(command, callback):
    identity = getattr(callback, "__qualname__", None)
    if identity in SFX_CALLBACKS:
        return "SFX"
    marker = getattr(command, "_inventory_category", None)
    if isinstance(marker, str) and marker in {"SFX", "Songs/Media"}:
        return marker
    if identity == "MediaOverlayCog._register_media_command.<locals>.media_player":
        # Compatibility for live objects registered before inventory markers.
        # Read the exact entry used by playback, never a newer scan keyed by name.
        if isinstance(callback, FunctionType):
            cells = dict(zip(callback.__code__.co_freevars, callback.__closure__ or ()))
            if "entry" in cells:
                try:
                    entry = cells["entry"].cell_contents
                except ValueError:
                    entry = None
                if isinstance(entry, Mapping):
                    return "SFX" if "sfx" in entry else "Songs/Media"
        return "Other"  # Missing authoritative playback metadata.
    return "Songs/Media"


def registered_inventory(bot):
    registry = getattr(bot, "commands", None)
    if not isinstance(registry, Mapping):
        return None
    rows, seen = [], set()
    for command in registry.values():
        if id(command) in seen or getattr(command, "_custom_text_command", False):
            continue
        seen.add(id(command))
        name = getattr(command, "name", None)
        if not isinstance(name, str):
            continue
        aliases = getattr(command, "aliases", None) or ()
        if isinstance(aliases, str):
            aliases = (aliases,)
        aliases = sorted({alias for alias in aliases if isinstance(alias, str) and alias != name})
        cog = getattr(command, "cog", None)
        cog_name = getattr(cog, "name", None)
        callback = inventory_callback(getattr(command, "_callback", None))
        module = getattr(callback, "__module__", None)
        owner = cog_name if isinstance(cog_name, str) else module if isinstance(module, str) else None
        category = "Songs/Media" if module in MEDIA_MODULES or (
            module in {"bot.main", "__main__"} and
            getattr(callback, "__qualname__", None) == "Bot.yt_command") else "Other"
        if module == "bot.commands.media_overlay":
            category = media_category(command, callback)
        rows.append({"name": name, "aliases": aliases, "owner": owner,
                     "category": category, "kind": "builtin", "editable": False})
    return sorted(rows, key=lambda row: (row["name"], row["owner"] or "", row["category"], tuple(row["aliases"])))


def matches(row, query):
    return query.casefold() in " ".join([
        row["name"], *row.get("aliases", []), row.get("owner") or "",
        row.get("category", ""), row.get("response", ""),
    ]).casefold()
