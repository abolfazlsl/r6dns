import argparse
import json
import sys

from r6_dns.backup import backup_exists, backup_summary
from r6_dns.config import (
    DEFAULT_JSON_URL,
    DEFAULT_MAX_WORKERS,
    DEFAULT_PRESET,
    PRESET_ALL,
    PRESET_GAMING_ONLY,
    PRESET_IRAN_PLUS_GLOBAL,
    UBISOFT_DOMAINS,
)
from r6_dns.discovery import collect_all_candidates
from r6_dns.dns_apply import apply_best_dns, detect_active_interface, restore_dns_from_backup
from r6_dns.tester import run_parallel_tests
from r6_dns.utils import is_admin, is_windows
from r6_dns.winner_cache import load_last_winner


def _parse_domains(text: str | None) -> list[str]:
    if not text:
        return list(UBISOFT_DOMAINS)
    domains = [d.strip() for d in text.split(",") if d.strip()]
    return domains or list(UBISOFT_DOMAINS)


def _run_test_flow(args: argparse.Namespace) -> list:
    preset = getattr(args, "preset", DEFAULT_PRESET)
    candidates, summary = collect_all_candidates(url=args.url, preset=preset)
    if not candidates:
        print("No DNS candidates to test.", file=sys.stderr)
        return []

    src = summary.get("sources", {})
    print(
        f"Loaded {len(candidates)} candidates (preset={summary.get('preset')}, "
        f"seed={src.get('seed', 0)}, trusted={src.get('trusted', 0)}, "
        f"system={src.get('system', 0)}, remote={src.get('remote', 0)})."
    )
    if len(candidates) > 12:
        print("Phase 1: prefilter -> top 12, then full Ubisoft test.")

    def progress(done, total, name, ip, phase=2):
        if args.quiet:
            return
        label = "prefilter" if phase == 1 else "full test"
        print(f"  [{label} {done}/{total}] {name} ({ip})")

    results = run_parallel_tests(
        candidates,
        domains=_parse_domains(args.domains),
        repeats=args.repeats,
        resolve_timeout=args.timeout,
        max_workers=args.workers,
        progress_callback=progress,
    )

    if not results:
        print("No working DNS found.")
        return []

    best = results[0]
    print(f"\nBest: {best.name} ({best.ip}) score={best.score}")

    if args.output:
        payload = [r.to_dict(rank=i + 1) for i, r in enumerate(results)]
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        print(f"Saved results to {args.output}")

    return results


def cmd_test(args: argparse.Namespace) -> int:
    results = _run_test_flow(args)
    return 0 if results else 1


def cmd_auto(args: argparse.Namespace) -> int:
    if args.apply:
        if not is_windows():
            print("DNS apply only works on Windows.", file=sys.stderr)
            return 1
        if not is_admin():
            print("Administrator rights required to apply DNS.", file=sys.stderr)
            return 1

    results = _run_test_flow(args)
    if not results:
        return 1
    if not args.apply:
        return 0

    best = results[0]
    secondary = results[1].ip if len(results) > 1 else None
    iface = detect_active_interface()

    if not args.yes:
        answer = input(
            f"Apply primary={best.ip} secondary={secondary or '-'} on {iface}? [y/N]: "
        ).strip().lower()
        if answer not in ("y", "yes"):
            print("Aborted.")
            return 0

    info = apply_best_dns(
        best.ip,
        secondary,
        interface_alias=iface,
        backup_first=True,
        winner_name=best.name,
        winner_score=best.score,
    )
    print(f"Applied DNS on {info['interface_alias']}: {info['primary']}")
    if info.get("backup"):
        print(f"Backup saved ({info['backup'].get('mode')}).")
    return 0


def cmd_restore(_args: argparse.Namespace) -> int:
    if not is_windows():
        print("Restore only works on Windows.", file=sys.stderr)
        return 1
    if not is_admin():
        print("Administrator rights required to restore DNS.", file=sys.stderr)
        return 1
    if not backup_exists():
        print("No backup found.", file=sys.stderr)
        return 1

    data = restore_dns_from_backup()
    print(f"Restored DNS on {data.get('interface_alias')} ({data.get('mode')}).")
    return 0


def cmd_status(_args: argparse.Namespace) -> int:
    iface = detect_active_interface() if is_windows() else None
    winner = load_last_winner()
    print(f"Interface: {iface or 'n/a'}")
    print(f"Admin: {is_admin()}")
    print(f"Backup: {backup_summary()}")
    if winner:
        print(f"Last winner: {winner.get('name')} ({winner.get('ip')}) score={winner.get('score')}")
    else:
        print("Last winner: none")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="R6 DNS Finder CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--url", default=DEFAULT_JSON_URL, help="Remote DNS JSON URL")
    common.add_argument("--domains", default=None, help="Comma-separated test domains")
    common.add_argument("--repeats", type=int, default=2)
    common.add_argument("--timeout", type=int, default=8, help="Resolve timeout (seconds)")
    common.add_argument("--workers", type=int, default=DEFAULT_MAX_WORKERS)
    common.add_argument(
        "--preset",
        default=DEFAULT_PRESET,
        choices=[PRESET_IRAN_PLUS_GLOBAL, PRESET_GAMING_ONLY, PRESET_ALL],
        help="Candidate pool preset",
    )
    common.add_argument("-q", "--quiet", action="store_true")

    test_p = sub.add_parser("test", parents=[common], help="Test DNS servers")
    test_p.add_argument("-o", "--output", help="Save results JSON path")
    test_p.set_defaults(func=cmd_test)

    auto_p = sub.add_parser("auto", parents=[common], help="Test and optionally apply best DNS")
    auto_p.add_argument("--apply", action="store_true", help="Apply best DNS after test")
    auto_p.add_argument("--yes", "-y", action="store_true", help="Skip confirmation prompt")
    auto_p.add_argument("-o", "--output", help="Save results JSON path")
    auto_p.set_defaults(func=cmd_auto)

    restore_p = sub.add_parser("restore", help="Restore DNS from backup")
    restore_p.set_defaults(func=cmd_restore)

    status_p = sub.add_parser("status", help="Show interface and backup status")
    status_p.set_defaults(func=cmd_status)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
