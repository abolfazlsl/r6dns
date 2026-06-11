import json
from datetime import datetime, timezone

from r6_dns.config import APP_DATA_DIR, backup_path


def ensure_app_data_dir() -> None:
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)


def save_backup(data: dict) -> str:
    ensure_app_data_dir()
    path = backup_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return str(path)


def load_backup() -> dict | None:
    path = backup_path()
    if not path.is_file():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def backup_exists() -> bool:
    return backup_path().is_file()


def backup_summary() -> str:
    data = load_backup()
    if not data:
        return "بدون بکاپ"
    ts = data.get("timestamp", "?")
    mode = data.get("mode", "?")
    servers = ", ".join(data.get("servers") or []) or "-"
    return f"{mode} | {servers} | {ts}"


def make_backup_record(interface_alias: str, mode: str, servers: list[str]) -> dict:
    return {
        "interface_alias": interface_alias,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "servers": servers,
    }
