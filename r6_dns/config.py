import os
from pathlib import Path

from r6_dns.paths import bundle_dir, project_root

APP_TITLE = "R6 DNS Finder"
APP_TITLE_FA = "یابنده دی‌ان‌اس رینبو سیکس"
APP_DATA_DIR = Path(os.environ.get("APPDATA", "")) / "R6DnsFinder"
BACKUP_FILENAME = "dns_backup.json"
LAST_WINNER_FILENAME = "last_winner.json"

DEFAULT_JSON_URL = (
    "https://raw.githubusercontent.com/DnsChanger/dnsChanger-desktop/store/servers_DB.json"
)

PRESET_IRAN_PLUS_GLOBAL = "iran_plus_global"
PRESET_GAMING_ONLY = "gaming_only"
PRESET_ALL = "all"
DEFAULT_PRESET = PRESET_GAMING_ONLY

PRESET_LABELS = {
    PRESET_GAMING_ONLY: "گیمینگ ایران (پیشنهادی)",
    PRESET_IRAN_PLUS_GLOBAL: "ایران + جهانی",
    PRESET_ALL: "همه منابع",
}

PRESET_TIERS = {
    PRESET_IRAN_PLUS_GLOBAL: frozenset({"iran_gaming", "iran_isp", "global_trusted", "system", "cache"}),
    PRESET_GAMING_ONLY: frozenset({"iran_gaming", "cache", "system"}),
    PRESET_ALL: None,
}

SOURCE_PRIORITY = {
    "cache": 100,
    "system": 90,
    "iran_gaming": 80,
    "iran_isp": 70,
    "global_trusted": 60,
    "remote": 50,
}

PREFILTER_TOP_N = 10
PREFILTER_PORT_TIMEOUT = 1.5
PREFILTER_RESOLVE_TIMEOUT = 4
LAST_WINNER_SCORE_BONUS = 5.0
IRAN_GAMING_TIER_BONUS = 30.0
REMOTE_FETCH_TIMEOUT = 8

# Core domains — faster test, enough for R6/Ubisoft reachability.
CORE_UBISOFT_DOMAINS = [
    "connect.ubisoft.com",
    "public-ubiservices.ubi.com",
    "account.ubisoft.com",
]

UBISOFT_DOMAINS = [
    "connect.ubisoft.com",
    "public-ubiservices.ubi.com",
    "ubisoft.com",
    "uplay.com",
    "ubi.com",
    "account.ubisoft.com",
]

TCP_TEST_DOMAIN = "connect.ubisoft.com"
TCP_TEST_PORT = 443

FAILURE_PENALTY_MS = 500.0
GAMING_TAG_BONUS = 20.0
HIGH_LATENCY_REJECT_MS = 500.0
DNS_LATENCY_REJECT_MS = 800.0
TCP_LATENCY_REJECT_MS = 500.0
BLOCK_PENALTY_MS = 2000.0
INCONSISTENT_RESOLVE_PENALTY_MS = 300.0

GAMING_KEYWORDS = ("gaming", "game", "r6", "rainbow", "siege")

DEFAULT_MAX_WORKERS = 8

# Private/reserved ranges often returned by poisoned DNS.
BLOCKED_IP_PREFIXES = (
    "0.",
    "127.",
    "10.",
    "192.168.",
    "172.16.",
    "172.17.",
    "172.18.",
    "172.19.",
    "172.20.",
    "172.21.",
    "172.22.",
    "172.23.",
    "172.24.",
    "172.25.",
    "172.26.",
    "172.27.",
    "172.28.",
    "172.29.",
    "172.30.",
    "172.31.",
    "169.254.",
)

# Known filtering sinkhole IPs (common in Iran).
KNOWN_BLOCK_IPS = frozenset({
    "10.10.34.36",
    "10.202.10.202",
    "127.0.0.1",
    "0.0.0.0",
})


def seed_dns_path() -> Path:
    bundled = bundle_dir() / "seed_dns.json"
    if bundled.is_file():
        return bundled
    return project_root() / "seed_dns.json"


def fallback_dns_path() -> Path:
    bundled = bundle_dir() / "fallback_dns.json"
    if bundled.is_file():
        return bundled
    return project_root() / "fallback_dns.json"


def trusted_global_path() -> Path:
    bundled = bundle_dir() / "r6_dns" / "data" / "trusted_global.txt"
    if bundled.is_file():
        return bundled
    return Path(__file__).resolve().parent / "data" / "trusted_global.txt"


def backup_path() -> Path:
    return APP_DATA_DIR / BACKUP_FILENAME


def last_winner_path() -> Path:
    return APP_DATA_DIR / LAST_WINNER_FILENAME
