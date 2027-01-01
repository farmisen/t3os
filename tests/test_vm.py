"""Test VM staging in a temporary tree, without installing or starting services."""

import json
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import arm64_vm_smoke as smoke

ROOT = Path(__file__).resolve().parents[1]
PROVISION = (ROOT / "vm/provision.sh").read_text()
FIRSTBOOT = (ROOT / "stick/root/usr/local/sbin/t3os-firstboot").read_text()
GUIDE_FILES = {"docs/guide.txt"} | {
    line.split()[1].split("#")[0] for line in (ROOT / "docs/guide.txt").read_text().splitlines()
    if line.strip() and not line.startswith("#")
}


def function(text, name):
    return name + "() {" + text.split("\n" + name + "() {", 1)[1].split("\n}\n", 1)[0] + "\n}\n"


class GuestTests(unittest.TestCase):
    def test_stage_runtime_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            script = 'set -euo pipefail\numask 077\nroot=$1 user=agent\n' + function(PROVISION, "stage_guest")
            subprocess.run(["bash", "-c", script + 'stage_guest "$2"', "stage", ROOT, dest], check=True, env={})
            for name in ("usr/local/bin/t3os-doctor", "usr/local/sbin/t3os-firstboot",
                         "usr/local/sbin/t3os-desktop-setup", "usr/local/bin/t3os-space"):
                self.assertEqual((dest / name).stat().st_mode & 0o777, 0o755)
            for name in ("usr/local/share/t3os/install-linux-user.sh", "etc/t3os/firewall.nft",
                         "usr/local/lib/t3os/install-herdr.sh", "etc/systemd/user/t3os-herdr.service",
                         "etc/systemd/user/t3os-display.service", "etc/systemd/system/t3os-firstboot.service"):
                self.assertTrue((dest / name).is_file(), name)
            for name in ("usr/local/lib/t3os/storage.sh", "etc/netplan", "etc/cloud", "etc/fstab",
                         "etc/apt/sources.list.d", "etc/apt/preferences.d", "etc/apt/apt.conf.d/52t3os-kernel",
                         "etc/systemd/system/hw-watchdog-load.service", "etc/systemd/system/cpu-performance.service"):
                self.assertFalse((dest / name).exists(), name)
            settings = (dest / "etc/t3os/settings").read_text().splitlines()
            for setting in ("T3OS_VM=1", "T3OS_INSTALL_PING=0", "T3OS_HERDR=0", "T3OS_T3CODE=1"):
                self.assertIn(setting, settings)
            sudo = dest / "etc/sudoers.d/90-t3os"
            self.assertEqual(sudo.stat().st_mode & 0o777, 0o440)
            self.assertEqual(sudo.read_text(), "agent ALL=(ALL) NOPASSWD:ALL\n")
            history = json.loads((dest / "var/lib/t3os/history.jsonl").read_text())
            self.assertEqual(history["build"], (dest / "etc/t3os/build-id").read_text().strip())
            guide = dest / "usr/local/share/t3os/guide"
            self.assertFalse((guide / "VERSION").exists())
            for name in GUIDE_FILES:
                self.assertEqual((guide / name).read_bytes(), (ROOT / name).read_bytes(), name)
                self.assertEqual((guide / name).stat().st_mode & 0o777, 0o644)

    def test_manual_provisioning_records_the_selected_tools(self):
        script = 'set -eu\nroot=$1 user=agent\n' + function(PROVISION, "stage_guest") + 'stage_guest "$2"'
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["bash", "-c", script, "stage", ROOT, tmp], check=True,
                           env={"T3OS_HERDR": "1", "T3OS_T3CODE": "0"})
            settings = Path(tmp, "etc/t3os/settings").read_text().splitlines()
            self.assertIn("T3OS_HERDR=1", settings)
            self.assertIn("T3OS_T3CODE=0", settings)

    def test_guest_keeps_storage_hostname_and_kernel(self):
        steps = FIRSTBOOT.split("\nrepair_packages\n", 1)[1].split("\ncurrent=online", 1)[0]
        script = """set -eu
step() { echo "$1"; }
apt=(echo)
base_packages=(base)
kernel_package=kernel
unwanted_packages=(snapd)
update-grub() { echo grub; }
add_github_source() { :; }
ln() { :; }
""" + function(FIRSTBOOT, "packages") + steps.replace(". /usr/local/lib/t3os/storage.sh", ":") + "\npackages"
        for env, expected in (({"T3OS_VM": "1"}, ["update", "full-upgrade", "install base"]),
                              ({}, ["storage", "name", "purge --auto-remove snapd", "grub",
                                    "update", "full-upgrade", "install base", "install kernel"])):
            result = subprocess.run(["bash", "-c", script], check=True, text=True, capture_output=True, env=env)
            self.assertEqual(result.stdout.splitlines(), expected)

    def test_chrome_uses_the_guest_package_architecture(self):
        setup = (ROOT / "stick/root/usr/local/sbin/t3os-desktop-setup").read_text()
        url = next(line for line in setup.splitlines() if "dl.google.com/linux/direct/" in line)
        for arch in ("amd64", "arm64"):
            script = 'dpkg() { echo "$1" >&2; echo "$arch"; }\ncurl() { echo "$4"; }\n' + url
            result = subprocess.run(["bash", "-c", script], env={"arch": arch}, text=True, capture_output=True, check=True)
            self.assertEqual(result.stderr.strip(), "--print-architecture")
            self.assertTrue(result.stdout.strip().endswith(f"google-chrome-stable_current_{arch}.deb"))

    def test_reject_other_systems_before_writing(self):
        checks = function(PROVISION, "check_guest").replace(". /etc/os-release", ":")
        script = """set -eu
fail() { echo "$1"; exit 1; }
uname() { if [ "$1" = -s ]; then echo Linux; else echo "$cpu"; fi; }
dpkg() { echo arm64; }
systemd-detect-virt() { [ "$1" = "$virt" ]; }
""" + checks + "check_guest"
        for change, message in (({"cpu": "x86_64"}, "ARM64 Linux"), ({"ID": "debian"}, "Ubuntu Server"),
                                ({"VERSION_ID": "24.04"}, "Ubuntu Server"), ({"virt": "none"}, "virtual machine"),
                                ({"virt": "--container"}, "virtual machine"), ({"user": "bad name"}, "sudo")):
            env = dict(cpu="aarch64", ID="ubuntu", VERSION_ID="26.04", virt="--vm", user="agent")
            result = subprocess.run(["bash", "-c", script], text=True, capture_output=True, env=env | change)
            self.assertEqual(result.returncode, 1)
            self.assertIn(message, result.stdout)


class SmokeTests(unittest.TestCase):
    def test_done_alone_does_not_mean_setup_succeeded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = root / "etc/t3os/settings"
            settings.parent.mkdir(parents=True)
            settings.write_text("T3OS_VM=1\n")
            state = root / "var/lib/t3os"
            state.mkdir(parents=True)
            for file in ("done", "packages.done", "tools.done", "claude.done", "codex.done", "t3code.done"):
                (state / file).touch()
            with self.assertRaisesRegex(SystemExit, "desktop.log"):
                smoke.check_first_boot(root)
            (state / "desktop.done").touch()
            self.assertEqual(smoke.check_first_boot(root), {"t3code"})
            settings.write_text("T3OS_VM=1\nT3OS_HERDR=1\n")
            with self.assertRaisesRegex(SystemExit, "herdr.log"):
                smoke.check_first_boot(root)
            (state / "herdr.done").touch()
            self.assertEqual(smoke.check_first_boot(root), {"herdr", "t3code"})
            (state / "tools.log").write_text("t3os: user tools failed\n")
            with self.assertRaisesRegex(SystemExit, "tools.log"):
                smoke.check_first_boot(root)
            (state / "storage.done").touch()
            with self.assertRaisesRegex(SystemExit, "storage.done"):
                smoke.check_first_boot(root)

    def test_first_boot_cli_and_doctor_follow_the_selected_tools(self):
        for t3, herdr in ((0, 0), (0, 1), (1, 0), (1, 1)):
            with self.subTest(t3=t3, herdr=herdr), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                settings = root / "etc/t3os/settings"
                settings.parent.mkdir(parents=True)
                settings.write_text(f"T3OS_VM=1\nT3OS_T3CODE={t3}\nT3OS_HERDR={herdr}\n")
                selected = {name for name, enabled in (("t3code", t3), ("herdr", herdr)) if enabled}
                state = root / "var/lib/t3os"
                state.mkdir(parents=True)
                (state / "done").touch()
                for step in ("packages", "tools", "desktop", "claude", "codex", *selected):
                    (state / f"{step}.done").touch()
                with self.assertRaisesRegex(SystemExit, "agent_updates.log"):
                    smoke.check_first_boot(root)
                (state / "agent_updates.done").touch()
                self.assertEqual(smoke.check_first_boot(root), selected)

                with mock.patch.object(smoke.shutil, "which", return_value=None), \
                        mock.patch.object(smoke.subprocess, "run") as run:
                    smoke.check_tools(selected)
                    commands = [call.args[0][0] for call in run.call_args_list]
                    self.assertCountEqual(commands, ["claude", "codex", "google-chrome"] +
                                          ["t3"] * t3 + ["herdr"] * herdr)

                checks = {name: {"status": "ok"} for name in smoke.REQUIRED}
                checks["manifest.version"] = {"status": "-"}
                checks["jobs.t3-local"] = {"status": "ok" if t3 else "-"}
                checks["jobs.t3-connect-log"] = {"status": "-"}
                checks["jobs.herdr"] = {"status": "ok" if herdr else "-"}
                smoke.check_doctor({"checks": checks}, selected)
                for name in ("jobs.t3-local", "jobs.herdr", "tools.agent-updates", "manifest.version"):
                    for status in ("FAIL", "-" if checks[name]["status"] == "ok" else "ok"):
                        with self.assertRaisesRegex(SystemExit, name):
                            smoke.check_doctor({"checks": {**checks, name: {"status": status}}}, selected)

    def test_required_checks_must_run_and_pass(self):
        checks = {name: {"status": "ok"} for name in smoke.REQUIRED}
        checks["manifest.version"] = {"status": "-"}
        checks["sandbox.snapshots"] = {"status": "FAIL"}
        checks["jobs.t3-local"] = {"status": "ok"}
        checks["jobs.herdr"] = {"status": "-"}
        smoke.check_doctor({"checks": checks}, {"t3code"})
        checks["screen.vnc"] = {"status": "WARN", "detail": "VNC password file missing or empty"}
        checks["sandbox.firewall"] = {"status": "WARN", "detail": "off"}
        del checks["screen.browser"]
        with self.assertRaises(SystemExit) as failure:
            smoke.check_doctor({"checks": checks}, {"t3code"})
        self.assertIn("sandbox.firewall: WARN off", str(failure.exception))
        self.assertIn("screen.vnc: WARN VNC password file missing", str(failure.exception))
        self.assertIn("screen.browser: missing", str(failure.exception))
        with self.assertRaisesRegex(SystemExit, "probe failed"):
            smoke.check_doctor({"error": "probe failed", "checks": {}}, {"t3code"})

    def test_required_checks_exist_in_the_shipped_doctor(self):
        doctor = (ROOT / "bin/t3os-doctor").read_text()
        for name in smoke.REQUIRED:
            area, check = name.split(".")
            self.assertIn(f'@check("{area}", "{check}"', doctor)


class LimaInstallTests(unittest.TestCase):
    def vnc_server(self, auth):
        server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(server.close)
        server.settimeout(10)

        def reply():
            with server.accept()[0] as client:
                client.settimeout(5)
                client.sendall(b"RFB 003.008\n")
                if client.recv(12, socket.MSG_WAITALL) == b"RFB 003.008\n":
                    client.sendall(auth)

        threading.Thread(target=reply, daemon=True).start()
        return server.getsockname()[1]

    def test_setup_keeps_the_guest_and_the_disposable_test_deletes_it(self):
        cases = [(False, None, 0, 1), (False, "smoke", 0, 1), (True, "smoke", 1, 0),
                 (True, "restart", 1, 0), (True, "second smoke", 1, 0), (True, "vnc", 1, 0)]
        cases.extend((True, None, t3, herdr) for t3 in (0, 1) for herdr in (0, 1))
        for disposable, failure, t3, herdr in cases:
            with self.subTest(case=(disposable, failure, t3, herdr)), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for name in ("VERSION", "vm/provision.sh", "vm/t3os.yaml", "bin/t3os-doctor",
                             "stick/install-linux-user.sh", "tests/arm64_vm_smoke.py", *GUIDE_FILES):
                    (root / name).parent.mkdir(parents=True, exist_ok=True)
                    (root / name).write_text(name)
                script = (ROOT / "tests/lima-install.sh").read_text().replace("/tmp/t3os-lima.", "./t3os-lima.")
                if disposable and failure in (None, "vnc"):
                    # A second security type offers passwordless access.
                    port = self.vnc_server(b"\x02\x02\x01" if failure == "vnc" else b"\x01\x02")
                    script = script.replace("15999", str(port))
                (root / "python3").symlink_to(sys.executable)
                (root / "tests/lima-install.sh").write_text(script)
                (root / "vm/lima.sh").write_text((ROOT / "vm/lima.sh").read_text())
                (root / "vm/lima.sh").chmod(0o755)
                shutil.copy(ROOT / "vm/lima-ssh.py", root / "vm")
                shutil.copy(ROOT / "vm/install.sh", root / "vm")
                stubs = {
                    "uname": "echo Darwin arm64",
                    "sleep": ":",
                    "limactl": """
                        echo "$1" >>events
                        case "$1" in
                          create) mkdir -p "$LIMA_HOME/t3os"; touch "$LIMA_HOME/t3os/ssh.config" ;;
                          list) case "$3" in *Mounts*) echo "0 false false" ;; *) echo Stopped ;; esac ;;
                          stop) test "$*" = "stop t3os"; touch stopped ;;
                          start) test "$*" = "start --tty=false t3os"
                                 if test -f stopped && test "$failure" != restart; then touch restarted; fi ;;
                          delete) test "$*" = "delete --force t3os" ;;
                        esac""",
                    "stick/desktop.sh": 'ssh "$1" desktop',
                    "ssh": r"""
                        test "$1" = -F || exit 5
                        test -z "${SSH_AUTH_SOCK:-}" || exit 6
                        for cmd; do :; done
                        if test "$2" = "${LIMA_HOME%/*}/config"; then
                            grep -Fxq 'Host lima-t3os' "$2"
                            grep -Fxq "    Include \"$LIMA_HOME/t3os/ssh.config\"" "$2"
                            if test "$3" = -M; then
                                test "$4 $5" = "-S ${LIMA_HOME%/*}/vnc.sock"
                                case "$*" in
                                  *"ExitOnForwardFailure=yes -L 127.0.0.1:"*":127.0.0.1:5999 lima-t3os") ;;
                                  *) exit 7 ;;
                                esac
                                python3 -c 'import socket, sys; socket.socket(socket.AF_UNIX).bind(sys.argv[1])' "$5"
                                echo tunnel >>events
                                exit 0
                            fi
                            if test "$4" = "${LIMA_HOME%/*}/vnc.sock"; then
                                test "$5 $6" = "-O exit"
                                echo close >>events
                                exit 0
                            fi
                            test "$3 $4" = "-S none"
                            case "$cmd" in
                              'sh -lc "claude --version && codex --version"') echo login >>events ;;
                              *'t3 --version'*) echo t3 >>events ;;
                              *'herdr --version'*) echo herdr >>events ;;
                              'tmux -L '*) echo tmux >>events ;;
                              "cat /proc/sys/kernel/random/boot_id")
                                if test -f restarted; then echo second; else echo first; fi ;;
                              *"systemctl --user is-system-running --wait"*) echo ready >>events ;;
                              "python3 -I -") cmp - tests/arm64_vm_smoke.py; echo smoke >>events
                                              if test "$failure" = "second smoke"; then exit 43; fi ;;
                              *) exit 8 ;;
                            esac
                            exit 0
                        fi
                        test "$2" = "$LIMA_HOME/t3os/ssh.config" || exit 5
                        case "$cmd" in
                          "tar -xf"*) tar -tf - >files ;;
                          "sudo -n T3OS_HERDR="*) echo "$cmd" >provision; echo provision >>events ;;
                          "sudo -n reboot") echo reboot >>events; exit 255 ;;
                          *ConditionResult*) if ! test -e waited; then touch waited; exit 1; fi ;;
                          desktop) echo desktop >>events ;;
                          "python3 -I -") cmp - tests/arm64_vm_smoke.py; echo smoke >>events
                                          if test "$failure" = smoke; then exit 42; fi ;;
                        esac""",
                }
                for name, body in stubs.items():
                    (root / name).write_text("#!/bin/sh\nset -eu\n" + body + "\n")
                    (root / name).chmod(0o755)
                entry = "tests/lima-install.sh" if disposable else "vm/lima.sh"
                settings = {} if (t3, herdr) == (1, 0) else {"T3OS_HERDR": str(herdr), "T3OS_T3CODE": str(t3)}
                run = subprocess.run(["bash", entry], cwd=root, capture_output=True, text=True,
                                     env={"PATH": f"{root}:/usr/bin:/bin", "HOME": tmp,
                                          "SSH_AUTH_SOCK": "host", "failure": failure or "", **settings},
                                     timeout=10)
                expected = {None: 0, "smoke": 42, "restart": 1, "second smoke": 43, "vnc": 1}
                self.assertEqual(run.returncode, expected[failure], run.stderr)
                flags = f"T3OS_HERDR={herdr} T3OS_T3CODE={t3}"
                self.assertEqual((root / "provision").read_text().strip(), f"sudo -n {flags} bash t3os/vm/provision.sh")
                files = (root / "files").read_text().splitlines()
                self.assertIn("vm/provision.sh", files)
                self.assertFalse(GUIDE_FILES.difference(files))
                events = ["create", "list", "start", "provision", "reboot", "list", "start", "desktop", "smoke"]
                if disposable:
                    login = ["login"] + ["t3"] * t3 + ["herdr"] * herdr + ["tmux"]
                    if failure != "smoke":
                        events.extend([*login, "stop", "start"])
                    if failure == "restart":
                        self.assertIn("Expected a new Linux boot", run.stderr)
                    if failure not in ("smoke", "restart"):
                        events.extend(["ready", *login, "smoke"])
                    if failure in (None, "vnc"):
                        events.extend(["tunnel", "close"])
                    if failure == "vnc":
                        self.assertIn("Expected VNC password authentication only", run.stderr)
                    events.append("delete")
                self.assertEqual((root / "events").read_text().splitlines(), events)
                self.assertEqual((root / ".lima/t3os").is_dir(), not disposable)
                self.assertEqual((root / ".ssh/config").exists(), not disposable and not failure)
                self.assertEqual((root / ".config/t3os/lima-ssh.conf").exists(), not disposable and not failure)
                self.assertFalse(list(root.glob("t3os-lima.*")))

    def install_alias(self, home):
        guest = home / ".lima/t3os/ssh.config"
        guest.parent.mkdir(parents=True, exist_ok=True)
        guest.touch()
        subprocess.run([sys.executable, "-I", ROOT / "vm/lima-ssh.py"], env={"HOME": str(home)},
                       check=True, capture_output=True)

    def test_lima_alias_respects_removal_and_existing_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            config = home / ".ssh/config"
            config.parent.mkdir()
            original = b"Host lima-t3os\n    Port 1234\n"
            config.write_bytes(original)
            self.install_alias(home)
            self.assertEqual(config.read_bytes(), original)
            self.assertFalse((home / ".config/t3os/lima-ssh.conf").exists())
            config.unlink()
            target = home / "dotfiles"
            target.write_bytes(b"Host *\n    Port 2222\n")
            config.symlink_to(target)
            self.install_alias(home)
            self.assertTrue(config.is_symlink())
            self.assertEqual(config.read_bytes(), b"Host *\n    Port 2222\n")
            config.unlink()
            self.install_alias(home)
            first = config.read_bytes()
            self.assertEqual(first.count(b"Include ~/.config/t3os/lima-ssh.conf"), 1)
            self.assertEqual(config.stat().st_mode & 0o777, 0o600)
            self.install_alias(home)
            self.assertEqual(config.read_bytes(), first)
            config.write_bytes(original.replace(b"lima-t3os", b"other"))
            removed = config.read_bytes()
            self.install_alias(home)
            self.assertEqual(config.read_bytes(), removed)

    @unittest.skipUnless(shutil.which("ssh"), "needs OpenSSH")
    def test_lima_ssh_alias_uses_lima_settings_only_for_the_guest(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            config = home / ".ssh/config"
            config.parent.mkdir()
            (home / "orb").write_text("Host orb\n    Port 32222\n")
            original = f'Include "{home}/orb"\nHost *\n    ForwardAgent yes\n    Port 2222'
            config.write_text(original)
            self.install_alias(home)
            self.assertTrue(config.read_text().endswith(original))
            alias = home / ".config/t3os/lima-ssh.conf"
            # OpenSSH expands ~ using the system account, even with a temporary HOME.
            for path in (config, alias):
                path.write_text(path.read_text().replace("~/", tmp + "/"))
            guest = home / ".lima/t3os/ssh.config"
            guest.write_text("Host lima-t3os\n    HostName 127.0.0.1\n    Port 51234\n    User agent\n")

            def options(host):
                out = subprocess.check_output(["ssh", "-G", "-T", "-F", config, host], text=True)
                return out.splitlines()

            resolved = options("lima-t3os")
            for setting in ("hostname 127.0.0.1", "port 51234", "user agent", "forwardagent no"):
                self.assertIn(setting, resolved)
            guest.write_text(guest.read_text().replace("51234", "51235"))
            self.assertIn("port 51235", options("lima-t3os"))
            other = options("another-host")
            self.assertIn("port 2222", other)
            self.assertIn("forwardagent yes", other)
            self.assertIn("port 32222", options("orb"))

    def test_existing_guest_and_unsafe_overrides_stop_before_boot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "uname").write_text("#!/bin/sh\necho Darwin arm64\n")
            (root / "uname").chmod(0o755)
            (root / "limactl").write_text("""#!/bin/sh
echo "$1" >>events
case "$1" in
  create) exit "$existing" ;;
  list) echo "$sharing" ;;
  *) exit 2 ;;
esac
""")
            (root / "limactl").chmod(0o755)
            for key in ("T3OS_HERDR", "T3OS_T3CODE"):
                for value in ("", "2", "1; echo unsafe", "0\nT3OS_USER=other"):
                    for script in ("lima.sh", "provision.sh"):
                        run = subprocess.run(["bash", ROOT / "vm" / script, "invalid"], cwd=root,
                                             capture_output=True, text=True,
                                             env={"PATH": f"{root}:/usr/bin:/bin", key: value})
                        self.assertEqual(run.returncode, 1)
                        self.assertIn(f"{key} must be 0 or 1", run.stderr)
                        self.assertFalse((root / "events").exists())
            for existing, sharing in ((1, "0 false false"), (0, "1 false false"), (0, "0 true false"), (0, "0 false true")):
                with self.subTest(existing=existing, sharing=sharing):
                    (root / "events").write_text("")
                    run = subprocess.run(["bash", ROOT / "vm/lima.sh"], cwd=root, capture_output=True, text=True,
                                         env={"PATH": f"{root}:/usr/bin:/bin", "HOME": tmp,
                                              "existing": str(existing), "sharing": sharing})
                    self.assertEqual(run.returncode, 1, run.stderr)
                    self.assertEqual((root / "events").read_text().splitlines(), ["create"] if existing else ["create", "list"])
