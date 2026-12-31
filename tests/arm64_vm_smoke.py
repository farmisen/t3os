"""After desktop setup, run inside the guest via ssh "$guest" 'python3 -I -' < tests/arm64_vm_smoke.py."""

import json
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

# A VM may have no hardware watchdog, Tailscale login or filesystem snapshots.
# Require a positive result for each part of the agent workflow instead.
REQUIRED = (
    "boot.kernel", "sandbox.install", "sandbox.firewall", "sandbox.userns",
    "shell.plain-path", "tools.agent-updates", "jobs.t3-local", "jobs.user-services",
    "screen.display", "screen.vnc", "screen.browser", "screen.spaces", "screen.desktop-mcp", "screen.agent-shell",
)


def check_first_boot(root):
    path = root / "etc/t3os/settings"
    settings = path.read_text().splitlines() if path.is_file() else []
    if "T3OS_VM=1" not in settings:
        sys.exit("Expected a guest provisioned with vm/provision.sh")
    state = root / "var/lib/t3os"
    for name in ("storage.done", "name.done"):
        if (state / name).exists():
            sys.exit(f"Unexpected physical installer step: {name}")
    if (root / "etc/apt/sources.list.d/t3os-kernel.sources").exists():
        sys.exit("Unexpected kernel source from the USB installer")
    if not (state / "done").is_file():
        sys.exit("First boot has not finished. Check sudo journalctl -u t3os-firstboot")
    steps = ["packages", "tools", "desktop", "claude", "codex", "t3code"]
    herdr = "T3OS_HERDR=1" in settings
    if herdr:
        steps.append("herdr")
    for step in steps:
        if not (state / f"{step}.done").is_file():
            sys.exit(f"{step} did not finish. Check {state}/{step}.log")
    # First boot logs optional tool failures but still writes tools.done.
    log = state / "tools.log"
    if log.is_file():
        for line in log.read_text(errors="replace").splitlines():
            if line.startswith("t3os: ") and line.endswith(" failed"):
                sys.exit(f"{line}. Check {log}")
    return herdr


def check_doctor(host, herdr=False):
    if "error" in host:
        sys.exit(host["error"])
    failed = []
    required = REQUIRED + ("jobs.herdr",) if herdr else REQUIRED
    for name in required:
        result = host["checks"].get(name, {})
        if result.get("status") != "ok":
            failed.append(f"{name}: {result.get('status', 'missing')} {result.get('detail', '')}")
    if failed:
        sys.exit("\n".join(failed))
    return len(required)


def main():
    if platform.system() != "Linux" or platform.machine() != "aarch64":
        sys.exit("Run this check inside the ARM64 Linux guest")
    herdr = check_first_boot(Path("/"))
    # Force the install copy even if a previous run cached a release.
    with tempfile.TemporaryDirectory() as home:
        offline = {"HOME": home, "PATH": "/usr/local/bin:/usr/bin:/bin", "T3OS_RELEASES_URL": "http://127.0.0.1:9"}
        subprocess.run(["t3os", "guide", "catches"], env=offline, check=True, timeout=10, stdout=subprocess.DEVNULL)
    for tool in ("claude", "codex", "t3", "google-chrome"):
        subprocess.run([tool, "--version"], check=True, timeout=30)
    # The doctor exits 1 even when only an optional feature is unavailable.
    report = subprocess.run(["t3os", "doctor", "--json"], stdout=subprocess.PIPE, timeout=120)
    if report.returncode not in (0, 1):
        report.check_returncode()
    try:
        [host] = json.loads(report.stdout)
    except (TypeError, ValueError):
        sys.exit("Expected a single JSON report from t3os doctor --json")
    count = check_doctor(host, herdr)
    print(f"ARM64 VM smoke test passed ({count} required doctor checks)")


if __name__ == "__main__":
    main()
