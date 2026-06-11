import socket
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from r6_dns.config import (
    DEFAULT_MAX_WORKERS,
    PREFILTER_PORT_TIMEOUT,
    PREFILTER_RESOLVE_TIMEOUT,
    PREFILTER_TOP_N,
    TCP_TEST_DOMAIN,
)
from r6_dns.resolver import is_poisoned_resolve, resolve_with_server


def tcp_port53_ms(ip: str, timeout: float = PREFILTER_PORT_TIMEOUT) -> float | None:
    start = time.perf_counter()
    try:
        with socket.create_connection((ip, 53), timeout=timeout):
            pass
        return round((time.perf_counter() - start) * 1000.0, 2)
    except Exception:
        return None


def prefilter_single(rec: dict) -> tuple[float | None, dict]:
    ip = str(rec["ip"]).strip()
    resolve_ms, ips = resolve_with_server(ip, TCP_TEST_DOMAIN, timeout=PREFILTER_RESOLVE_TIMEOUT)
    if resolve_ms is None or not ips:
        return None, {"resolve_ms": None, "blocked": False}

    blocked = any(is_poisoned_resolve(addr) for addr in ips)
    if blocked:
        return None, {"resolve_ms": resolve_ms, "blocked": True}

    score = resolve_ms
    if rec.get("tier") == "iran_gaming":
        score -= 40
    elif rec.get("tier") == "cache":
        score -= 20
    return score, {"resolve_ms": resolve_ms, "blocked": False}


def prefilter_candidates(
    candidates: list[dict],
    top_n: int = PREFILTER_TOP_N,
    max_workers: int = DEFAULT_MAX_WORKERS,
    progress_callback=None,
) -> tuple[list[dict], list[dict]]:
    """Returns (top_candidates, all_scored_for_debug)."""
    if len(candidates) <= top_n:
        return candidates, candidates

    scored: list[tuple[float, dict]] = []
    total = len(candidates)

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {executor.submit(prefilter_single, rec): rec for rec in candidates}
        done = 0
        for future in as_completed(future_map):
            done += 1
            rec = future_map[future]
            name = str(rec.get("name", "")).strip() or rec["ip"]
            if progress_callback:
                progress_callback(done, total, name, rec["ip"], phase=1)
            try:
                score, _info = future.result()
                if score is not None:
                    scored.append((score, rec))
            except Exception:
                pass

    if not scored:
        return candidates[:top_n], candidates

    scored.sort(key=lambda x: x[0])
    top = [rec for _score, rec in scored[:top_n]]
    return top, [rec for _score, rec in scored]
