"""Read-only log access for the Control Center: tail, filter, summarise, mask secrets."""
from __future__ import annotations

from collections import OrderedDict
from pathlib import Path
import re

DEFAULT_LOG_DIR = Path(__file__).resolve().parents[1] / "logs"
LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ (DEBUG|INFO|WARNING|ERROR|CRITICAL) (.*)$")
SECRET = re.compile(
    r"(?i)(oauth:|bearer\s+|(?:access_token|refresh_token|client_secret|token|password|api_key|authorization)[=:]\s*['\"]?)[A-Za-z0-9_\-\.]{8,}")
LEVELS = {"all": None, "info": {"INFO", "WARNING", "ERROR", "CRITICAL"},
          "warning": {"WARNING", "ERROR", "CRITICAL"}, "error": {"ERROR", "CRITICAL"}}
MAX_BYTES = 2_000_000
MAX_LINES = 1000


def mask(text: str) -> str:
    return SECRET.sub(lambda m: m.group(1) + "***", text)


def latest_log(log_dir: Path = DEFAULT_LOG_DIR):
    try:
        files = [p for p in Path(log_dir).glob("bot_*.log") if p.is_file()]
    except OSError:
        return None
    return max(files, key=lambda p: p.stat().st_mtime, default=None)


def _read_tail(path: Path) -> str:
    size = path.stat().st_size
    with open(path, "rb") as handle:
        if size > MAX_BYTES:
            handle.seek(size - MAX_BYTES)
            handle.readline()  # drop the partial first line
        return handle.read().decode("utf-8", errors="replace")


def parse_entries(text: str):
    """Group raw lines into entries; traceback continuation lines attach to the previous entry."""
    entries = []
    for raw in text.splitlines():
        match = LINE.match(raw)
        if match:
            entries.append({"time": match[1], "level": match[2], "message": match[3]})
        elif entries and raw.strip():
            entries[-1]["message"] += "\n" + raw
        elif raw.strip():
            entries.append({"time": "", "level": "INFO", "message": raw})
    return entries


def normalise(message: str) -> str:
    """Collapse variable parts so repeats of one problem group together."""
    first = message.split("\n", 1)[0]
    first = re.sub(r"https?://\S+", "URL", first)
    first = re.sub(r"\d+(\.\d+)?", "#", first)
    return first[:140]


def read_logs(log_dir: Path = DEFAULT_LOG_DIR, level: str = "all", query: str = "", limit: int = 200):
    path = latest_log(log_dir)
    if path is None:
        return {"file": None, "entries": [], "total": 0}
    allowed = LEVELS.get(level, None)
    needle = query.strip().lower()
    entries = parse_entries(_read_tail(path))
    matched = [e for e in entries
               if (allowed is None or e["level"] in allowed) and (not needle or needle in e["message"].lower())]
    limit = max(1, min(int(limit), MAX_LINES))
    shown = [dict(e, message=mask(e["message"])) for e in matched[-limit:]]
    return {"file": path.name, "entries": shown, "total": len(matched)}


def summarise_problems(log_dir: Path = DEFAULT_LOG_DIR, top: int = 15):
    """Repeated warnings and errors, grouped; most frequent first."""
    path = latest_log(log_dir)
    if path is None:
        return {"file": None, "groups": [], "errors": 0, "warnings": 0}
    groups: "OrderedDict[tuple, dict]" = OrderedDict()
    errors = warnings = 0
    for entry in parse_entries(_read_tail(path)):
        if entry["level"] not in ("WARNING", "ERROR", "CRITICAL"):
            continue
        is_error = entry["level"] != "WARNING"
        errors += is_error
        warnings += not is_error
        key = ("error" if is_error else "warning", normalise(entry["message"]))
        group = groups.setdefault(key, {"level": key[0], "message": mask(key[1]), "count": 0,
                                        "first": entry["time"], "last": entry["time"]})
        group["count"] += 1
        group["last"] = entry["time"]
    ordered = sorted(groups.values(), key=lambda g: (-g["count"], g["level"] != "error"))
    return {"file": path.name, "groups": ordered[:top], "errors": errors, "warnings": warnings}
