import ipaddress
import json
from urllib.request import urlopen

from r6_dns.config import (
    DEFAULT_JSON_URL,
    DEFAULT_PRESET,
    GAMING_KEYWORDS,
    PRESET_ALL,
    PRESET_GAMING_ONLY,
    PRESET_IRAN_PLUS_GLOBAL,
    PRESET_TIERS,
    REMOTE_FETCH_TIMEOUT,
    SOURCE_PRIORITY,
    fallback_dns_path,
    seed_dns_path,
    trusted_global_path,
)
from r6_dns.dns_apply import get_system_dns_entries


def fetch_json(url: str, timeout: int = REMOTE_FETCH_TIMEOUT):
    with urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _candidate(
    name: str,
    ip: str,
    tier: str,
    tags: list | None = None,
    rate: int = 0,
    source: str | None = None,
) -> dict:
    return {
        "name": name,
        "ip": ip,
        "tier": tier,
        "tags": list(tags or []),
        "rate": rate,
        "source": source or tier,
    }


def flatten_records(records, default_tier: str = "remote") -> list[dict]:
    candidates = []
    seen = set()
    for item in records:
        name = str(item.get("name", "")).strip()
        tier = str(item.get("tier", default_tier)).strip() or default_tier
        tags = item.get("tags", []) or []
        rate = int(item.get("rate", 0) or 0)
        servers = item.get("servers", []) or []
        for ip in servers:
            ip = str(ip).strip()
            if not ip or ip == "0.0.0.0":
                continue
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                continue
            if ip in seen:
                continue
            seen.add(ip)
            candidates.append(_candidate(name or ip, ip, tier, tags, rate, default_tier))
    return candidates


def load_seed_servers() -> list[dict]:
    path = seed_dns_path()
    if not path.is_file():
        path = fallback_dns_path()
    if not path.is_file():
        return []
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return flatten_records(data, default_tier="iran_gaming")


def load_trusted_global() -> list[dict]:
    path = trusted_global_path()
    if not path.is_file():
        return []
    ips = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                ipaddress.ip_address(line)
                ips.append(line)
            except ValueError:
                continue
    return [_candidate("Trusted DNS", ip, "global_trusted", ["global"], 3, "trusted") for ip in ips]


def load_remote_servers(url: str = DEFAULT_JSON_URL) -> list[dict]:
    try:
        data = fetch_json(url)
        records = flatten_records(data, default_tier="remote")
        return records
    except Exception:
        return []


def _merge_candidates(layers: list[tuple[str, list[dict]]]) -> list[dict]:
    by_ip: dict[str, dict] = {}
    for _source_name, items in layers:
        for item in items:
            ip = item["ip"]
            tier = item.get("tier", "remote")
            priority = SOURCE_PRIORITY.get(tier, 0)
            existing = by_ip.get(ip)
            if existing is None or priority > SOURCE_PRIORITY.get(existing.get("tier", ""), 0):
                by_ip[ip] = dict(item)
    return list(by_ip.values())


def apply_preset(candidates: list[dict], preset: str, remote_gaming: list[dict] | None = None) -> list[dict]:
    if preset == PRESET_ALL:
        return candidates

    allowed = PRESET_TIERS.get(preset, PRESET_TIERS[DEFAULT_PRESET])
    if allowed is None:
        return candidates

    filtered = [c for c in candidates if c.get("tier") in allowed]

    if preset == PRESET_GAMING_ONLY and remote_gaming:
        seen = {c["ip"] for c in filtered}
        for rec in remote_gaming:
            if rec["ip"] in seen:
                continue
            name = str(rec.get("name", "")).lower()
            tag_text = " ".join(map(str, rec.get("tags", []))).lower()
            if any(k in name for k in GAMING_KEYWORDS) or any(k in tag_text for k in GAMING_KEYWORDS):
                filtered.append(rec)
                seen.add(rec["ip"])

    return filtered


def collect_all_candidates(
    url: str = DEFAULT_JSON_URL,
    preset: str = DEFAULT_PRESET,
    include_remote: bool = True,
) -> tuple[list[dict], dict]:
    from r6_dns.winner_cache import load_cached_winner

    cache_items = load_cached_winner()
    system_items = get_system_dns_entries()
    seed_items = load_seed_servers()
    trusted_items = load_trusted_global()
    remote_items = load_remote_servers(url) if include_remote else []

    remote_gaming = [
        r
        for r in remote_items
        if any(k in str(r.get("name", "")).lower() for k in GAMING_KEYWORDS)
        or any(k in " ".join(map(str, r.get("tags", []))).lower() for k in GAMING_KEYWORDS)
    ]

    merged = _merge_candidates([
        ("cache", cache_items),
        ("system", system_items),
        ("seed", seed_items),
        ("trusted", trusted_items),
        ("remote", remote_items),
    ])

    filtered = apply_preset(merged, preset, remote_gaming=remote_gaming if preset == PRESET_GAMING_ONLY else None)

    summary = {
        "preset": preset,
        "total": len(filtered),
        "merged_total": len(merged),
        "sources": {
            "cache": len(cache_items),
            "system": len(system_items),
            "seed": len(seed_items),
            "trusted": len(trusted_items),
            "remote": len(remote_items),
        },
    }
    return filtered, summary


def load_dns_candidates(
    url: str = DEFAULT_JSON_URL,
    preset: str = DEFAULT_PRESET,
) -> tuple[list[dict], str]:
    """Backward-compatible wrapper."""
    candidates, summary = collect_all_candidates(url=url, preset=preset)
    if not candidates:
        raise RuntimeError("No DNS candidates found from any source.")
    parts = [f"{k}={v}" for k, v in summary["sources"].items() if v]
    source_desc = f"{summary['preset']} ({summary['total']} dns, {', '.join(parts) or 'local'})"
    return candidates, source_desc


def filter_gaming_only(candidates: list[dict]) -> list[dict]:
    return apply_preset(candidates, PRESET_GAMING_ONLY, remote_gaming=candidates)
