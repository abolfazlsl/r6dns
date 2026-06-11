import json
from datetime import datetime, timezone

from r6_dns.config import APP_DATA_DIR, last_winner_path


def ensure_app_data_dir() -> None:
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)


def save_last_winner(name: str, ip: str, score: float | None = None) -> None:
    ensure_app_data_dir()
    payload = {
        "name": name,
        "ip": ip,
        "score": score,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    with open(last_winner_path(), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def load_last_winner() -> dict | None:
    path = last_winner_path()
    if not path.is_file():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_cached_winner() -> list[dict]:
    data = load_last_winner()
    if not data or not data.get("ip"):
        return []
    return [{
        "name": data.get("name") or data["ip"],
        "ip": str(data["ip"]),
        "tier": "cache",
        "tags": ["cache", "winner"],
        "rate": 5,
        "source": "cache",
    }]
