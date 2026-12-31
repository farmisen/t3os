"""After desktop setup, run inside the guest via ssh "$guest" 'python3 -I -' < tests/arm64_vm_smoke.py."""

import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path

# A VM may have no hardware watchdog, Tailscale login or filesystem snapshots.
# Require a positive result for each part of the agent workflow instead.
REQUIRED = (
    "boot.kernel", "sandbox.install", "sandbox.firewall", "sandbox.userns",
    "shell.plain-path", "tools.agent-updates", "jobs.user-services",
    "screen.display", "screen.vnc", "screen.browser", "screen.spaces", "screen.desktop-mcp", "screen.agent-shell",
)
SUPERVISORS = {"t3code": ("t3", "jobs.t3-local"), "herdr": ("herdr", "jobs.herdr")}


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
    steps = ["packages", "tools", "desktop", "claude", "codex"]
    selected = set()
    if "T3OS_T3CODE=0" not in settings:
        selected.add("t3code")
    if "T3OS_HERDR=1" in settings:
        selected.add("herdr")
    # Older guests enabled the timer inside the T3 Code step. Check the live timer in every mode.
    if any(line.startswith("T3OS_T3CODE=") for line in settings):
        steps.append("agent_updates")
    for name in SUPERVISORS:
        if name in selected:
            steps.append(name)
        elif (state / f"{name}.done").exists():
            sys.exit(f"Unexpected disabled step: {name}")
    for step in steps:
        if not (state / f"{step}.done").is_file():
            sys.exit(f"{step} did not finish. Check {state}/{step}.log")
    # First boot logs optional tool failures but still writes tools.done.
    log = state / "tools.log"
    if log.is_file():
        for line in log.read_text(errors="replace").splitlines():
            if line.startswith("t3os: ") and line.endswith(" failed"):
                sys.exit(f"{line}. Check {log}")
    return selected


def check_doctor(host, selected):
    if "error" in host:
        sys.exit(host["error"])
    failed = []
    expected = dict.fromkeys(REQUIRED, "ok")
    expected["manifest.version"] = "-"
    for name, (_, check) in SUPERVISORS.items():
        expected[check] = "ok" if name in selected else "-"
    if "t3code" not in selected:
        expected["jobs.t3-connect-log"] = "-"
    for name, status in expected.items():
        result = host["checks"].get(name, {})
        if result.get("status") != status:
            failed.append(f"{name}: {result.get('status', 'missing')} {result.get('detail', '')}")
    if failed:
        sys.exit("\n".join(failed))
    return len(REQUIRED) + len(selected)


def check_tools(selected):
    tools = ["claude", "codex", "google-chrome"]
    for name, (cli, _) in SUPERVISORS.items():
        if name in selected:
            tools.append(cli)
        elif shutil.which(cli):
            sys.exit(f"Unexpected disabled CLI: {cli}")
    for tool in tools:
        subprocess.run([tool, "--version"], check=True, timeout=30)


def main():
    if platform.system() != "Linux" or platform.machine() != "aarch64":
        sys.exit("Run this check inside the ARM64 Linux guest")
    selected = check_first_boot(Path("/"))
    subprocess.run(["t3os", "guide", "catches"], check=True, timeout=10, stdout=subprocess.DEVNULL)
    advice = subprocess.check_output(["t3os", "guide", "update"], text=True, timeout=10)
    if "fresh VM" not in advice or "farmisen/t3os" not in advice:
        sys.exit("Expected instructions for testing a fresh VM from the fork")
    check_tools(selected)
    # The doctor exits 1 even when only an optional feature is unavailable.
    report = subprocess.run(["t3os", "doctor", "--json"], stdout=subprocess.PIPE, timeout=120)
    if report.returncode not in (0, 1):
        report.check_returncode()
    try:
        [host] = json.loads(report.stdout)
    except (TypeError, ValueError):
        sys.exit("Expected a single JSON report from t3os doctor --json")
    count = check_doctor(host, selected)
    print(f"ARM64 VM smoke test passed ({count} required doctor checks)")


if __name__ == "__main__":
    main()
