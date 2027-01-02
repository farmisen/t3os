"""Interactive Mac setup for a new or already provisioned t3os VM."""

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMA = "lima-t3os"
SSH = ["ssh", "-o", "ForwardAgent=no", "-o", "ConnectTimeout=10"]


def ask(question):
    return input(question + " [y/N] ").strip().lower() in ("y", "yes")


def choose(title, choices):
    print(title)
    for number, label in enumerate(choices, 1):
        print(f"  {number}. {label}")
    while True:
        answer = input("Enter a number > ").strip()
        if answer in map(str, range(1, len(choices) + 1)):
            return int(answer)


def brew(*packages):
    if shutil.which("brew") and ask(f"Run brew install {' '.join(packages)} on this computer?"):
        subprocess.run(["brew", "install", *packages], check=True)
        return True
    return False


def check_ssh(host):
    # Clients also use the alias without our command-line SSH options.
    options = subprocess.check_output(["ssh", "-G", "-T", host], text=True).splitlines()
    if "forwardagent no" not in options:
        sys.exit("Set ForwardAgent no for this host before connecting. See vm/README.md.")
    if host == LIMA:
        conf = Path(os.environ.get("LIMA_HOME") or Path.home() / ".lima") / "t3os/ssh.config"
        expected = subprocess.check_output(["ssh", "-G", "-T", "-F", conf, host], text=True)
        for line in expected.splitlines():
            if line.startswith(("user ", "hostname ", "port ")) and line not in options:
                sys.exit("The SSH alias does not match Lima. Check the Include in vm/README.md.")


def choose_herdr():
    print("Herdr Desktop and Herdr TUI use separate servers. Each shows its own agents.")
    choice = choose("Which Herdr clients do you want?", ("Terminal (herdr TUI)", "Desktop (hc)", "Both"))
    return {1: {"tui"}, 2: {"desktop"}, 3: {"tui", "desktop"}}[choice]


def setup():
    action = choose("Which VM?", ("New Lima VM", "Existing t3os Lima VM",
                                  "Fresh Ubuntu VM in Fusion", "Existing t3os VM over SSH"))
    if action in (1, 2):
        host = LIMA
        if not shutil.which("limactl") and not brew("lima"):
            sys.exit("Install Lima first. See vm/README.md.")
        if action == 2:
            subprocess.run([sys.executable, "-I", "vm/lima-ssh.py"], check=True)
    else:
        host = input("Verified SSH alias or user@address > ").strip()
        if not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.@-]*", host):
            sys.exit("Use an SSH alias or user@address.")
        check_ssh(host)
    clients = None
    if action in (1, 3):
        tools = choose("How do you want to run agents?", ("T3 Code", "Herdr", "T3 Code and Herdr", "SSH and tmux"))
        clients = choose_herdr() if tools in (2, 3) else set()
        env = dict(os.environ, T3OS_HERDR=str(int("tui" in clients)), T3OS_T3CODE=str(int(tools in (1, 3))))
        if action == 1:
            print("Lima will create t3os with 4 CPUs, 8 GiB RAM and a 64 GiB sparse disk.")
            print("Default setup adds an Include to ~/.ssh/config once.")
            command = ["vm/lima.sh"]
        else:
            print("Use a fresh Ubuntu 26.04 ARM64 guest with NAT, no shared folders and a clean snapshot.")
            print("Check the SSH host key against the VM console.")
            subprocess.run([*SSH, host, "hostname && uname -sm"], check=True)
            command = ["bash", "vm/install.sh", host]
        print("Setup runs as root, gives agents passwordless sudo and reboots the guest twice.")
        if not ask(f"Provision {host}?"):
            return
        subprocess.run(command, env=env, check=True)
    if action in (1, 2):
        check_ssh(host)
    finish(host, clients)


def ssh(host, command, *, interactive=False, **kwargs):
    return subprocess.run([*SSH, "-o", "BatchMode=yes", "-t" if interactive else "-T", host, command],
                          text=True, **kwargs)


def login(host, name, status, command):
    def signed_in():
        result = ssh(host, status, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if result.returncode == 255:
            sys.exit("SSH connection failed.")
        return result.returncode == 0

    if signed_in():
        print(f"{name} is already signed in.")
    elif ask(f"Sign in to {name} inside {host}? Keep codes and links private."):
        if ssh(host, command, interactive=True).returncode or not signed_in():
            print(f"{name} sign-in incomplete. Run setup again to retry.")


def herdr_tui(host):
    if not shutil.which("herdr") and not brew("herdr"):
        print("Install Herdr TUI from https://herdr.dev/tui/docs/install/ and rerun setup.")
        return
    profiles = json.loads(subprocess.check_output(["herdr", "machine", "list", "--json"]))
    saved = any(p["target"] == host and p["session"] == "default" for p in profiles)
    if not saved and not ask(f"Save {host} in Herdr TUI on this computer?"):
        return
    print("Checking the managed herdr service before connecting…")
    report = ssh(host, "t3os doctor --json", stdout=subprocess.PIPE)
    if report.returncode not in (0, 1):
        report.check_returncode()
    [box] = json.loads(report.stdout)
    if box.get("checks", {}).get("jobs.herdr", {}).get("status") != "ok":
        print("herdr is not ready. Follow herdr recovery in docs/daily-use.md before connecting.")
        return
    print("Cancel any prompt to install or replace herdr on the guest.")
    if not saved:
        subprocess.run(["herdr", "machine", "add", host, "--remote-session", "default"], check=True)
    print(f"Connect with herdr --remote {host}. Detach with Ctrl+B then q.")
    if ask("Open Herdr TUI now?"):
        subprocess.run(["herdr", "--remote", host], check=True)


def herdr_desktop(host):
    def find_hc():
        return shutil.which("hc") or shutil.which("hc", path=str(Path.home() / ".local/bin"))

    app = None
    if sys.platform == "darwin":
        apps = (Path.home() / "Applications/Herdr.app", Path("/Applications/Herdr.app"))
        app = next((path for path in apps if path.exists()), None)
        if not app and brew("--cask", "herdr-app"):
            app = next((path for path in apps if path.exists()), None)
    hc = find_hc()
    if not hc and app and ask("Open Herdr Desktop to finish installing hc?"):
        subprocess.run(["open", str(app)], check=True)
        input("Finish setup in Herdr, then press Enter to continue.")
        hc = find_hc()
        app = None
    if not hc:
        print("Install Herdr Desktop from https://herdr.dev/ and hc from https://herdr.dev/core/.")
        print(f"Then run hc machine add {host}.")
        return
    listing = subprocess.run([hc, "machine", "ls", "--json"], stdout=subprocess.PIPE)
    if listing.returncode:
        print("Could not check Herdr Desktop machines. Run hc machine ls and retry setup.")
        return
    machines = json.loads(listing.stdout)["machines"]
    if any(m["target"] == host and not m.get("via") and not m.get("session") for m in machines):
        print(f"{host} is already saved in Herdr Desktop.")
    else:
        print("hc may ask to copy or update herdr-core on the VM. This is separate from the TUI server.")
        if not ask(f"Add {host} to Herdr Desktop on this computer?"):
            return
        if subprocess.run([hc, "machine", "add", host]).returncode:
            print(f"Desktop setup incomplete. Retry with hc machine add {host}.")
            return
    if app and ask("Open Herdr Desktop now?"):
        subprocess.run(["open", str(app)], check=True)
    else:
        print("Select the saved machine in Herdr Desktop.")


def t3code(host):
    ssh(host, 'sh -lc "t3 --version && claude --version && codex --version"', check=True)
    print(f"In T3 Code choose Settings → Environments → Add environment → SSH and enter {host}.")
    print("Leave username and port blank for an SSH alias. Look for Connected.")
    if not ask("Open T3 Code on this Mac?"):
        return
    apps = [d / name for d in (Path("/Applications"), Path.home() / "Applications")
            for name in ("T3 Code.app", "T3 Code (Beta).app")]
    app = next((p for p in apps if p.exists()), None)
    if not app:
        if not brew("--cask", "t3-code"):
            print("Install the desktop app from https://t3.codes and follow the SSH steps above.")
            return
        app = next((p for p in apps if p.exists()), None)
    if app:
        subprocess.run(["open", str(app)], check=True)
    else:
        print("Open T3 Code and follow the SSH steps above.")


def another_computer(host):
    if not ask("Set up access from another computer using Tailscale?"):
        return
    if ssh(host, "tailscale status >/dev/null 2>&1").returncode:
        if not ask("Join this guest to your tailnet? Follow the sign-in link privately."):
            return
        ssh(host, 'sudo tailscale up --operator="$USER"', interactive=True, check=True)
    details = ssh(host, "whoami && tailscale ip -4 && ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub",
                  stdout=subprocess.PIPE, check=True).stdout.splitlines()
    user, address, fingerprint = details
    print("Use an Ed25519 key on the other computer. If needed, create one there with ssh-keygen -t ed25519.")
    print("On that computer, run ssh-keygen -lf ~/.ssh/id_ed25519.pub.")
    print("Copy only the public .pub file to this Mac.")
    filename = input("Path to that .pub file on this Mac (Enter to skip) > ").strip()
    if filename:
        authorize(host, Path(filename).expanduser())
    print("On the other computer, add this to ~/.ssh/config before any Host blocks.")
    print(f"Host t3os-vm\n    HostName {address}\n    User {user}\n    IdentityFile ~/.ssh/id_ed25519"
          "\n    IdentitiesOnly yes\n    ForwardAgent no")
    print("Run ssh t3os-vm hostname and check the host key against", fingerprint)
    print("Use t3os-vm as the SSH alias on that computer. Keep the guest and Mac running.")


def authorize(host, path):
    if path.suffix != ".pub":
        sys.exit("Choose an OpenSSH .pub file.")
    lines = path.read_text().splitlines()
    if len(lines) != 1 or not lines[0].startswith("ssh-ed25519 ") or len(lines[0].split()) < 2:
        sys.exit("Expected one Ed25519 public key.")
    key = " ".join(lines[0].split()[:2]) + "\n"
    subprocess.run(["ssh-keygen", "-lf", "-"], input=key, text=True, check=True)
    if ask("Does the fingerprint match, and do you approve passwordless sudo for this key on the guest?"):
        ssh(host, """set -eu
umask 077
mkdir -p ~/.ssh
read -r key
touch ~/.ssh/authorized_keys
if ! grep -Fq -- "$key" ~/.ssh/authorized_keys; then
    printf '\\n%s\\n' "$key" >> ~/.ssh/authorized_keys
fi""", input=key, check=True)


def finish(host, clients):
    result = ssh(host, "test -f /var/lib/t3os/done && grep '^T3OS_' /etc/t3os/settings",
                 stdout=subprocess.PIPE)
    if result.returncode == 255:
        sys.exit("SSH failed. Check that the VM is running and verify the SSH alias in vm/README.md.")
    flags = result.stdout.splitlines()
    if result.returncode or "T3OS_VM=1" not in flags:
        sys.exit("Expected a t3os VM with first boot complete. Check sudo journalctl -u t3os-firstboot.")
    ssh(host, "claude --version && codex --version", check=True)
    login(host, "Claude Code", "claude auth status", "claude auth login")
    login(host, "Codex", "codex login status", "codex login --device-auth")
    if ask("Set up GitHub over SSH and optionally clone a project in the VM?"):
        # Use a fresh connection so an existing SSH master cannot forward its agent.
        script = (ROOT / "vm/github.sh").read_text()
        if subprocess.run([*SSH, "-S", "none", "-t", host, "bash -c " + shlex.quote(script)]).returncode:
            print("GitHub setup incomplete. Choose an existing VM to retry later.")
    another_computer(host)
    if "T3OS_T3CODE=0" not in flags:
        t3code(host)
    if clients is None:
        if "T3OS_HERDR=1" in flags:
            clients = choose_herdr()
        else:
            clients = {"desktop"} if ask("Set up Herdr Desktop (hc) on this computer?") else set()
    if "desktop" in clients:
        herdr_desktop(host)
    if "tui" in clients:
        herdr_tui(host)
    if "T3OS_T3CODE=0" in flags and not clients:
        print(f"Connect with ssh -t {host} 'tmux new -As work'. Detach with Ctrl+B then d.")
        if ask("Open tmux now?"):
            ssh(host, "tmux new -As work", interactive=True, check=True)


if __name__ == "__main__":
    os.chdir(ROOT)
    try:
        setup()
    except (KeyboardInterrupt, EOFError):
        sys.exit("Stopped. For a provisioned VM, choose an existing VM next time.")
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        sys.exit(f"Setup failed. {error}")
