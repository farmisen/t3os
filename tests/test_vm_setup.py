"""Exercise guided VM setup with isolated client and SSH commands."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SetupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home / "checkout"
        (self.root / "vm").mkdir(parents=True)
        for file in ("setup.py", "lima-ssh.py", "install.sh", "github.sh"):
            (self.root / "vm" / file).write_bytes((ROOT / "vm" / file).read_bytes())
        self.env = {"HOME": tmp.name, "PATH": f"{tmp.name}:/usr/bin:/bin"}
        self.stub("ssh", """
            if test "$1" = -G; then
                echo "forwardagent ${forward:-no}"
                if test "$3" = -F; then echo "port ${lima_port:-2222}"; else echo "port 2222"; fi
                exit 0
            fi
            for cmd; do :; done
            case "$cmd" in
                "tar -xf"*) cat >/dev/null ;;
                *ConditionResult*) if ! test -e "$HOME/waited"; then touch "$HOME/waited"; exit 1; fi ;;
                "python3 -I -") cat > "$HOME/smoke" ;;
                *"/etc/t3os/settings"*) printf 'T3OS_VM=1\\nT3OS_T3CODE=%s\\nT3OS_HERDR=%s\\n' "$t3" "$herdr" ;;
                "claude auth status"|"codex login status") test -e "$HOME/$cmd" ;;
                "claude auth login") touch "$HOME/claude auth status" ;;
                "codex login --device-auth") touch "$HOME/codex login status" ;;
                "t3os doctor --json") echo "[$doctor]"; exit 1 ;;
                "tailscale status"*) exit 1 ;;
                "whoami && tailscale"*) printf 'agent\\nexample.test\\nED25519 guest fingerprint\\n' ;;
                *"authorized_keys"*) cat > "$HOME/authorized" ;;
            esac
        """)
        self.stub("herdr", 'if test "$2" = list; then echo "$profiles"; fi')
        self.stub("hc", 'if test "$2" = ls; then echo "$machines"; else exit "${add_status:-0}"; fi')
        self.env["machines"] = '{"machines":[]}'
        (self.home / "Applications/Herdr.app").mkdir(parents=True)
        self.stub("open", "exit 99")
        self.stub("brew", "exit 99")
        self.stub("limactl", "exit 99")
        self.env.update(profiles="[]", doctor='{"checks":{"jobs.herdr":{"status":"ok"}}}')

    def stub(self, name, body):
        path = self.home / name
        path.write_text(f'#!/bin/sh\nset -eu\necho "{name} $*" >> "$HOME/events"\n' + body + "\n")
        path.chmod(0o755)

    def run_setup(self, answers, t3=0, herdr=0, success=True):
        events = self.home / "events"
        events.write_text("")
        run = subprocess.run([sys.executable, "-I", self.root / "vm/setup.py"], input=answers, timeout=10,
                             env=dict(self.env, t3=str(t3), herdr=str(herdr)), text=True, capture_output=True)
        self.assertEqual(run.returncode == 0, success, run.stderr + run.stdout)
        return events.read_text(), run.stdout

    def test_existing_lima_guest_sign_in_once_then_resume(self):
        guest = self.home / ".lima/t3os"
        guest.mkdir(parents=True)
        (guest / "ssh.config").touch()
        events, out = self.run_setup("2\ny\ny\nn\nn\n1\ny\nn\n", herdr=1)
        self.assertTrue((self.home / ".ssh/config").is_file())
        self.assertIn("-t lima-t3os claude auth login", events)
        self.assertIn("-t lima-t3os codex login --device-auth", events)
        self.assertIn("herdr machine add lima-t3os --remote-session default", events)
        self.assertNotIn("t3 --version", events)
        self.assertNotIn("hc machine", events)
        self.assertIn("herdr --remote lima-t3os", out)
        self.env["profiles"] = json.dumps([dict(target="lima-t3os", session="default", label="renamed")])
        events, _ = self.run_setup("2\nn\nn\n1\ny\n", herdr=1)
        for action in ("limactl", "machine add", "auth login", "--device-auth", "tailscale"):
            self.assertNotIn(action, events)
        self.assertIn("herdr --remote lima-t3os", events)
        self.env["lima_port"] = "3333"
        events, _ = self.run_setup("2\n", success=False)
        self.assertNotIn("/etc/t3os/settings", events)

    def test_unhealthy_herdr_and_optional_sign_ins(self):
        self.env["doctor"] = '{"checks":{"jobs.herdr":{"status":"fail"}}}'
        events, out = self.run_setup("4\nbox\nn\nn\nn\nn\nn\n1\ny\n", t3=1, herdr=1)
        self.assertIn("t3 --version", events)
        self.assertIn("Add environment", out)
        self.assertIn("not ready", out)
        for action in ("auth login", "--device-auth", "machine add", "--remote", "open ", "brew "):
            self.assertNotIn(action, events)

    def test_tmux_only_and_bad_ssh_defaults(self):
        events, _ = self.run_setup("4\nbox\nn\nn\nn\nn\nn\ny\n")
        self.assertNotIn("gh auth", events)
        self.assertIn("-t box tmux new -As work", events)
        self.assertNotIn("herdr", events)
        self.assertNotIn("t3 --version", events)
        self.env["forward"] = "yes"
        events, _ = self.run_setup("4\nbox\n", success=False)
        self.assertEqual(events, "ssh -G -T box\n")
        events, _ = self.run_setup("4\n-oProxyCommand=invalid\n", success=False)
        self.assertEqual(events, "")

    def test_github_runs_in_an_interactive_guest_session_without_a_shared_agent(self):
        events, _ = self.run_setup("4\nbox\nn\nn\ny\nn\nn\nn\n")
        self.assertIn("ForwardAgent=no -o ConnectTimeout=10 -S none -t box bash -c", events)
        self.assertIn("gh auth login --hostname github.com --git-protocol ssh --web", events)

    def test_tailnet_requires_approval_and_sends_one_verified_public_key(self):
        key = self.home / "client.pub"
        self.stub("ssh-keygen", 'cat > "$HOME/checked"')
        answers = "4\nbox\nn\nn\nn\ny\ny\n" + str(key) + "\n"
        key.write_text("ssh-ed25519 test public comment\nssh-ed25519 other\n")
        self.run_setup(answers, success=False)
        self.assertFalse((self.home / "checked").exists())
        key.write_text("ssh-ed25519 test public comment\n")
        events, _ = self.run_setup(answers + "n\nn\nn\n")
        self.assertNotIn("authorized_keys", events)
        events, out = self.run_setup(answers + "y\nn\nn\n")
        self.assertIn("sudo tailscale up", events)
        self.assertIn("HostName example.test", out)
        self.assertEqual((self.home / "authorized").read_text(), "ssh-ed25519 test\n")
        self.assertEqual((self.home / "checked").read_bytes(), (self.home / "authorized").read_bytes())

    def test_decline_new_guest(self):
        events, _ = self.run_setup("1\n2\n1\nn\n")
        self.assertEqual(events, "")
        events, _ = self.run_setup("3\nbox\n1\nn\n")
        self.assertNotIn("provision.sh", events)

    def test_t3code_opens_the_installed_app_only_on_request(self):
        app = self.home / "Applications/T3 Code (Beta).app"
        app.mkdir(parents=True)
        self.stub("open", ":")
        events, _ = self.run_setup("4\nbox\nn\nn\nn\nn\ny\nn\n", t3=1)
        self.assertIn("open ", events)
        self.assertNotIn("brew ", events)

    def test_missing_mac_client_requires_install_approval(self):
        (self.home / "herdr").unlink()
        events, _ = self.run_setup("4\nbox\nn\nn\nn\nn\n1\nn\n", herdr=1)
        self.assertNotIn("brew ", events)
        self.stub("brew", """echo '#!/bin/sh' > "$HOME/herdr"
            echo 'echo "[]"' >> "$HOME/herdr"
            chmod +x "$HOME/herdr" """)
        events, _ = self.run_setup("4\nbox\nn\nn\nn\nn\n1\ny\nn\n", herdr=1)
        self.assertIn("brew install herdr", events)

    def test_fresh_herdr_choices_only_install_the_selected_servers(self):
        self.stub("checkout/vm/lima.sh", 'echo "flags $T3OS_HERDR $T3OS_T3CODE" >> "$HOME/events"')
        for choice in (1, 2, 3):
            with self.subTest(choice=choice):
                tui, desktop = choice != 2, choice != 1
                answers = f"1\n2\n{choice}\ny\nn\nn\nn\nn\n"
                if desktop:
                    answers += "y\n" + ("n\n" if sys.platform == "darwin" else "")
                if tui:
                    answers += "y\nn\n"
                events, _ = self.run_setup(answers, herdr=int(tui))
                self.assertIn(f"flags {int(tui)} 0", events)
                self.assertEqual("hc machine add lima-t3os\n" in events, desktop)
                self.assertNotIn("--install", events)
                self.assertEqual("herdr machine add" in events, tui)
                self.assertEqual("t3os doctor" in events, tui)
                self.assertNotIn("tmux new", events)

    def test_desktop_uses_saved_ssh_target_and_respects_declining_add(self):
        self.env["machines"] = json.dumps({"machines": [dict(name="renamed", target="t3os-vm", session=None)]})
        events, out = self.run_setup("4\nt3os-vm\nn\nn\nn\nn\n2\nn\n", herdr=1)
        self.assertIn("already saved", out)
        self.assertNotIn("machine add", events)
        self.assertNotIn("herdr machine", events)
        events, _ = self.run_setup("4\nother\nn\nn\nn\nn\ny\nn\n")
        self.assertIn("hc machine ls", events)
        self.assertNotIn("machine add", events)

    def test_declining_remote_core_copy_still_allows_tui(self):
        self.env["add_status"] = "1"
        events, out = self.run_setup("4\nbox\nn\nn\nn\nn\n3\ny\ny\nn\n", herdr=1)
        self.assertIn("Retry with hc machine add box", out)
        self.assertIn("herdr machine add box", events)

    def test_desktop_list_error_does_not_add_a_duplicate_or_block_the_tui(self):
        self.stub("hc", "exit 1")
        events, out = self.run_setup("4\nbox\nn\nn\nn\nn\n3\ny\nn\n", herdr=1)
        self.assertIn("hc machine ls and retry", out)
        self.assertNotIn("hc machine add", events)
        self.assertIn("herdr machine add box", events)

    def test_fusion_installs_selected_tools_before_sign_in(self):
        self.stub("sleep", ":")
        self.stub("tar", "echo archive")
        (self.root / "tests").mkdir()
        (self.root / "tests/arm64_vm_smoke.py").write_text("smoke")
        (self.root / "stick").mkdir()
        self.stub("checkout/stick/desktop.sh", ":")
        events, _ = self.run_setup("3\nbox\n1\ny\nn\nn\nn\nn\nn\n", t3=1)
        self.assertNotIn("limactl", events)
        self.assertIn("sudo T3OS_HERDR=0 T3OS_T3CODE=1 bash t3os/vm/provision.sh", events)
        self.assertLess(events.index("bash t3os/vm/provision.sh"), events.index("sudo -n reboot"))
        self.assertEqual(events.count("ConditionResult"), 2)
        self.assertLess(events.rindex("ConditionResult"), events.index("desktop.sh"))
        self.assertLess(events.index("desktop.sh"), events.index("python3 -I -"))
        self.assertEqual((self.home / "smoke").read_text(), "smoke")
        self.assertLess(events.index("python3 -I -"), events.index("claude auth status"))
        self.assertIn("t3 --version", events)
        self.assertNotIn("herdr machine", events)
