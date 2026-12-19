import json
import re
import time
from pathlib import Path

CACHE_DIR = Path.home() / ".iitkgp-erp-mcp" / "cache"
DEFAULT_TTL = 300  # 5 minutes
_KEY_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def _ensure_cache_dir():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _cache_path(key: str) -> Path:
    if not _KEY_RE.match(key):
        raise ValueError(
            f"Invalid cache key '{key}'. Only letters, numbers, '_' and '-' are allowed."
        )
    return CACHE_DIR / f"{key}.json"


def get(key: str):
    _ensure_cache_dir()
    cache_file = _cache_path(key)

    if not cache_file.exists():
        return None

    try:
        data = json.loads(cache_file.read_text(encoding="utf-8"))
        timestamp = data["timestamp"]
        ttl = data["ttl"]
        value = data["value"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        cache_file.unlink(missing_ok=True)
        return None

    if time.time() - timestamp > ttl:
        cache_file.unlink(missing_ok=True)
        return None

    return value


def set(key: str, value, ttl: int = DEFAULT_TTL):
    _ensure_cache_dir()
    cache_file = _cache_path(key)
    cache_file.write_text(
        json.dumps(
            {
                "value": value,
                "timestamp": time.time(),
                "ttl": ttl,
            }
        ),
        encoding="utf-8",
    )


def clear():
    _ensure_cache_dir()
    for f in CACHE_DIR.glob("*.json"):
        f.unlink(missing_ok=True)
