import subprocess

from r6_dns.backup import load_backup, make_backup_record, save_backup
from r6_dns.winner_cache import save_last_winner
from r6_dns.utils import is_windows, run_powershell


def detect_active_interface() -> str | None:
    ps = r"""
    $cfg = Get-NetIPConfiguration |
      Where-Object { $_.IPv4DefaultGateway -ne $null -and $_.NetAdapter.Status -eq 'Up' } |
      Select-Object -First 1
    if ($cfg) { $cfg.InterfaceAlias }
    """
    try:
        out = run_powershell(ps, timeout=15).strip()
        return out if out else None
    except Exception:
        return None


def flush_dns_cache() -> None:
    if not is_windows():
        return
    subprocess.run("ipconfig /flushdns", shell=True, capture_output=True, text=True)


def get_current_dns(interface_alias: str) -> tuple[str, list[str]]:
    """Returns (mode, servers) where mode is 'dhcp' or 'static'."""
    alias = interface_alias.replace('"', "")
    ps = rf"""
    $addr = Get-DnsClientServerAddress -InterfaceAlias "{alias}" -AddressFamily IPv4 -ErrorAction SilentlyContinue |
      Select-Object -First 1
    if (-not $addr) {{ exit 1 }}
    $servers = @($addr.ServerAddresses | Where-Object {{ $_ }})
    if ($servers.Count -eq 0) {{
        Write-Output "dhcp|"
    }} else {{
        Write-Output ("static|" + ($servers -join ","))
    }}
    """
    out = run_powershell(ps, timeout=15).strip()
    if "|" not in out:
        raise RuntimeError(f"Unexpected DNS query output: {out}")
    mode, rest = out.split("|", 1)
    servers = [s.strip() for s in rest.split(",") if s.strip()]
    return mode.strip().lower(), servers


def backup_current_dns(interface_alias: str | None = None) -> dict:
    iface = interface_alias or detect_active_interface()
    if not iface:
        raise RuntimeError("Could not detect an active network adapter.")
    mode, servers = get_current_dns(iface)
    record = make_backup_record(iface, mode, servers)
    save_backup(record)
    return record


def get_system_dns_entries() -> list[dict]:
    iface = detect_active_interface()
    if not iface:
        return []
    try:
        _mode, servers = get_current_dns(iface)
    except Exception:
        return []
    entries = []
    for ip in servers:
        entries.append({
            "name": f"System DNS ({iface})",
            "ip": ip,
            "tier": "system",
            "tags": ["system"],
            "rate": 4,
            "source": "system",
        })
    return entries


def set_dns_on_interface(interface_alias: str, primary: str, secondary: str | None = None) -> None:
    primary = primary.strip()
    if secondary:
        secondary = secondary.strip()

    cmd1 = f'netsh interface ipv4 set dnsservers name="{interface_alias}" static {primary} primary'
    subprocess.run(cmd1, shell=True, check=True)

    if secondary:
        cmd2 = f'netsh interface ipv4 add dnsservers name="{interface_alias}" {secondary} index=2'
        subprocess.run(cmd2, shell=True, check=True)

    flush_dns_cache()


def restore_dhcp(interface_alias: str) -> None:
    cmd = f'netsh interface ipv4 set dnsservers name="{interface_alias}" dhcp'
    subprocess.run(cmd, shell=True, check=True)
    flush_dns_cache()


def restore_dns_from_backup() -> dict:
    data = load_backup()
    if not data:
        raise RuntimeError("No DNS backup found.")
    iface = data.get("interface_alias")
    if not iface:
        raise RuntimeError("Backup is missing interface_alias.")
    mode = (data.get("mode") or "dhcp").lower()
    servers = list(data.get("servers") or [])

    if mode == "dhcp" or not servers:
        restore_dhcp(iface)
    else:
        set_dns_on_interface(iface, servers[0], servers[1] if len(servers) > 1 else None)

    return data


def apply_best_dns(
    primary: str,
    secondary: str | None = None,
    interface_alias: str | None = None,
    backup_first: bool = True,
    winner_name: str | None = None,
    winner_score: float | None = None,
) -> dict:
    iface = interface_alias or detect_active_interface()
    if not iface:
        raise RuntimeError("Could not detect an active network adapter.")

    backup_record = None
    if backup_first:
        backup_record = backup_current_dns(iface)

    set_dns_on_interface(iface, primary, secondary)
    save_last_winner(winner_name or primary, primary, winner_score)
    return {
        "interface_alias": iface,
        "primary": primary,
        "secondary": secondary,
        "backup": backup_record,
    }
