from concurrent.futures import ThreadPoolExecutor, as_completed
from statistics import mean

from r6_dns.config import (
    BLOCK_PENALTY_MS,
    DEFAULT_MAX_WORKERS,
    DNS_LATENCY_REJECT_MS,
    FAILURE_PENALTY_MS,
    GAMING_TAG_BONUS,
    INCONSISTENT_RESOLVE_PENALTY_MS,
    IRAN_GAMING_TIER_BONUS,
    LAST_WINNER_SCORE_BONUS,
    PREFILTER_TOP_N,
    TCP_LATENCY_REJECT_MS,
    TCP_TEST_DOMAIN,
    TCP_TEST_PORT,
    UBISOFT_DOMAINS,
)
from r6_dns.models import ServerResult
from r6_dns.prefilter import prefilter_candidates
from r6_dns.resolver import is_poisoned_resolve, resolve_with_server, tcp_connect_ms


def score_candidate(
    dns_ip: str,
    domains: list[str] | None = None,
    repeats: int = 2,
    resolve_timeout: int = 8,
    port: int = TCP_TEST_PORT,
) -> tuple[float | None, dict]:
    domains = domains or UBISOFT_DOMAINS
    dns_samples: list[float] = []
    tcp_samples: list[float] = []
    resolve_failures = 0
    tcp_failures = 0
    block_hits = 0
    inconsistent_resolves = 0

    domain_ip_sets: dict[str, list[frozenset[str]]] = {d: [] for d in domains}

    for domain in domains:
        for _ in range(repeats):
            ms, ips = resolve_with_server(dns_ip, domain, timeout=resolve_timeout)
            if ms is None:
                resolve_failures += 1
                continue
            if ips and any(is_poisoned_resolve(ip) for ip in ips):
                block_hits += 1
            dns_samples.append(ms)
            if ips:
                domain_ip_sets[domain].append(frozenset(ips))

    for sets in domain_ip_sets.values():
        if len(sets) >= 2 and len({tuple(s) for s in sets}) > 1:
            inconsistent_resolves += 1

    for _ in range(repeats):
        ms, ips = resolve_with_server(dns_ip, TCP_TEST_DOMAIN, timeout=resolve_timeout)
        if ms is None or not ips:
            tcp_failures += 1
            continue
        if any(is_poisoned_resolve(ip) for ip in ips):
            block_hits += 1
            tcp_failures += 1
            continue
        ip = ips[0]
        tms = tcp_connect_ms(ip, port=port, timeout=2.5)
        if tms is None:
            tcp_failures += 1
        else:
            tcp_samples.append(tms)

    if block_hits > 0 and not tcp_samples:
        return None, {
            "resolve_failures": resolve_failures,
            "tcp_failures": tcp_failures,
            "block_hits": block_hits,
            "inconsistent_resolves": inconsistent_resolves,
            "dns_avg_ms": None,
            "tcp_avg_ms": None,
            "score": None,
        }

    if not dns_samples and not tcp_samples:
        return None, {
            "resolve_failures": resolve_failures,
            "tcp_failures": tcp_failures,
            "block_hits": block_hits,
            "inconsistent_resolves": inconsistent_resolves,
            "dns_avg_ms": None,
            "tcp_avg_ms": None,
            "score": None,
        }

    dns_avg = mean(dns_samples) if dns_samples else None
    tcp_avg = mean(tcp_samples) if tcp_samples else None

    if dns_avg is not None and dns_avg > DNS_LATENCY_REJECT_MS:
        return None, {
            "resolve_failures": resolve_failures,
            "tcp_failures": tcp_failures,
            "block_hits": block_hits,
            "inconsistent_resolves": inconsistent_resolves,
            "dns_avg_ms": round(dns_avg, 2),
            "tcp_avg_ms": round(tcp_avg, 2) if tcp_avg is not None else None,
            "score": None,
        }

    if tcp_avg is not None and tcp_avg > TCP_LATENCY_REJECT_MS:
        return None, {
            "resolve_failures": resolve_failures,
            "tcp_failures": tcp_failures,
            "block_hits": block_hits,
            "inconsistent_resolves": inconsistent_resolves,
            "dns_avg_ms": round(dns_avg, 2) if dns_avg is not None else None,
            "tcp_avg_ms": round(tcp_avg, 2),
            "score": None,
        }

    score = 0.0
    used_components = 0

    if dns_avg is not None:
        score += dns_avg * 0.55
        used_components += 1
    if tcp_avg is not None:
        score += tcp_avg * 0.45
        used_components += 1

    score += (resolve_failures * FAILURE_PENALTY_MS) + (tcp_failures * FAILURE_PENALTY_MS * 1.5)
    score += block_hits * BLOCK_PENALTY_MS
    score += inconsistent_resolves * INCONSISTENT_RESOLVE_PENALTY_MS

    if used_components == 0:
        return None, {
            "resolve_failures": resolve_failures,
            "tcp_failures": tcp_failures,
            "block_hits": block_hits,
            "inconsistent_resolves": inconsistent_resolves,
            "dns_avg_ms": None,
            "tcp_avg_ms": None,
            "score": None,
        }

    return round(score, 2), {
        "resolve_failures": resolve_failures,
        "tcp_failures": tcp_failures,
        "block_hits": block_hits,
        "inconsistent_resolves": inconsistent_resolves,
        "dns_avg_ms": round(dns_avg, 2) if dns_avg is not None else None,
        "tcp_avg_ms": round(tcp_avg, 2) if tcp_avg is not None else None,
        "score": round(score, 2),
    }


def finalize_score(base_score: float | None, rec: dict) -> float | None:
    if base_score is None:
        return None
    tags = list(rec.get("tags", []) or [])
    rate = int(rec.get("rate", 0) or 0)
    gaming_bonus = GAMING_TAG_BONUS if any("gaming" in str(t).lower() for t in tags) else 0.0
    tier_bonus = IRAN_GAMING_TIER_BONUS if rec.get("tier") == "iran_gaming" else 0.0
    cache_bonus = LAST_WINNER_SCORE_BONUS if rec.get("tier") == "cache" else 0.0
    return round(base_score - gaming_bonus - tier_bonus - cache_bonus - (rate * 0.5), 2)


def test_single_candidate(
    rec: dict,
    domains: list[str],
    repeats: int,
    resolve_timeout: int,
) -> ServerResult:
    name = str(rec.get("name", "")).strip() or rec["ip"]
    ip = str(rec["ip"]).strip()
    tags = list(rec.get("tags", []) or [])
    rate = int(rec.get("rate", 0) or 0)

    score, info = score_candidate(
        ip,
        domains=domains,
        repeats=repeats,
        resolve_timeout=resolve_timeout,
    )

    sr = ServerResult(
        name=name,
        ip=ip,
        tags=tags,
        rate=rate,
        dns_avg_ms=info["dns_avg_ms"],
        tcp_avg_ms=info["tcp_avg_ms"],
        resolve_failures=info["resolve_failures"],
        tcp_failures=info["tcp_failures"],
        block_hits=info["block_hits"],
        inconsistent_resolves=info["inconsistent_resolves"],
        score=score,
    )

    if score is None:
        if info.get("block_hits"):
            sr.notes = "Blocked/poisoned resolve"
        elif info.get("resolve_failures") and not info.get("dns_avg_ms"):
            sr.notes = "DNS resolve failed"
        elif info.get("dns_avg_ms") and info["dns_avg_ms"] > DNS_LATENCY_REJECT_MS:
            sr.notes = f"DNS latency too high ({info['dns_avg_ms']}ms)"
        elif info.get("tcp_avg_ms") and info["tcp_avg_ms"] > TCP_LATENCY_REJECT_MS:
            sr.notes = f"TCP latency too high ({info['tcp_avg_ms']}ms)"
        elif info.get("tcp_failures") and not info.get("tcp_avg_ms"):
            sr.notes = "TCP to Ubisoft failed"
        else:
            sr.notes = "Rejected or no usable result"
    else:
        sr.score = finalize_score(score, rec)

    return sr


def run_parallel_tests(
    candidates: list[dict],
    domains: list[str] | None = None,
    repeats: int = 2,
    resolve_timeout: int = 8,
    max_workers: int = DEFAULT_MAX_WORKERS,
    progress_callback=None,
    skip_prefilter: bool = False,
    prefilter_top_n: int = PREFILTER_TOP_N,
) -> list[ServerResult]:
    domains = domains or UBISOFT_DOMAINS
    pool = candidates

    if not skip_prefilter and len(candidates) > prefilter_top_n:
        pool, _all_scored = prefilter_candidates(
            candidates,
            top_n=prefilter_top_n,
            max_workers=max_workers,
            progress_callback=progress_callback,
        )

    results: list[ServerResult] = []
    total = len(pool)

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {
            executor.submit(test_single_candidate, rec, domains, repeats, resolve_timeout): rec
            for rec in pool
        }
        done = 0
        for future in as_completed(future_map):
            done += 1
            rec = future_map[future]
            name = str(rec.get("name", "")).strip() or rec["ip"]
            if progress_callback:
                progress_callback(done, total, name, rec["ip"], phase=2)
            try:
                results.append(future.result())
            except Exception as exc:
                results.append(
                    ServerResult(
                        name=name,
                        ip=str(rec["ip"]),
                        tags=list(rec.get("tags", []) or []),
                        rate=int(rec.get("rate", 0) or 0),
                        notes=f"Error: {exc}",
                    )
                )

    ranked = [r for r in results if r.score is not None]
    ranked.sort(
        key=lambda r: (r.score, r.resolve_failures, r.tcp_failures, r.dns_avg_ms or 99999.0)
    )
    if ranked:
        return ranked

    # Fallback: show best-effort ordering so the UI is not empty.
    partial = [r for r in results if r.dns_avg_ms is not None or r.tcp_avg_ms is not None]
    partial.sort(
        key=lambda r: (
            r.dns_avg_ms if r.dns_avg_ms is not None else 99999.0,
            r.tcp_avg_ms if r.tcp_avg_ms is not None else 99999.0,
        )
    )
    return partial
