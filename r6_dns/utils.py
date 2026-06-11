import ctypes
import os
import subprocess
import sys


def is_windows() -> bool:
    return os.name == "nt"


def is_admin() -> bool:
    if not is_windows():
        return False
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False


def request_admin_elevation() -> bool:
    """Restart with UAC. Returns True if a new elevated process was launched."""
    if not is_windows() or is_admin():
        return False
    if getattr(sys, "frozen", False):
        target = sys.executable
        params = " ".join(f'"{arg}"' for arg in sys.argv[1:])
    else:
        target = sys.executable
        params = " ".join(f'"{arg}"' for arg in sys.argv)
    try:
        ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", target, params, None, 1)
        if ret <= 32:
            return False
        sys.exit(0)
    except Exception:
        return False


def run_powershell(script: str, timeout: int = 20) -> str:
    completed = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            script,
        ],
        capture_output=True,
        text=True,
        timeout=timeout,
        encoding="utf-8",
        errors="ignore",
    )
    out = (completed.stdout or "").strip()
    if completed.returncode != 0 and not out:
        raise RuntimeError(
            (completed.stderr or "").strip() or f"PowerShell failed ({completed.returncode})"
        )
    return out
