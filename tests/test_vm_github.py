"""Exercise the guest GitHub step with a local Git remote and fake gh and SSH."""

import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "vm/github.sh"


class GuestGitHubTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.env = {"HOME": temp.name, "PATH": f"{temp.name}:/usr/bin:/bin",
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_SSH_VARIANT": "ssh",
                    "GIT_SSH": str(self.home / "ssh")}
        self.git("init", "--bare", "-q", "source.git")
        self.stub("gh", """
            case "$1 $2" in
              'auth status') test -e "$HOME/logged-in" ;;
              'auth login') touch "$HOME/logged-in" "$HOME/has-key" ;;
              'api user') echo octocat ;;
              *) exit 42 ;;
            esac
        """)
        self.stub("ssh-keygen", "exit 1")
        self.stub("ssh", """
            case "$*" in
              *git-upload-pack*)
                echo clone >> "$HOME/events"
                if test -n "${deny:-}" && ! test -e "$HOME/retried"; then
                    touch "$HOME/retried"
                    echo "$deny" >&2
                    exit 1
                fi
                exec git-upload-pack "$HOME/source.git" ;;
              *git@github.com*)
                if ! test -f "$HOME/has-key"; then
                    echo "git@github.com: Permission denied (publickey)." >&2
                    exit 255
                fi
                echo "debug1: private diagnostics" >&2
                echo "debug1: Server accepts key: /example/key ED25519 SHA256:example agent" >&2
                echo "Hi ${ssh_login:-octocat}! You've successfully authenticated, but GitHub does not provide shell access." >&2
                exit 1 ;;
              *) exit 42 ;;
            esac
        """)

    def stub(self, name, body):
        path = self.home / name
        path.write_text(f'#!/bin/sh\nset -eu\necho "{name} $*" >> "$HOME/events"\n' + body + "\n")
        path.chmod(0o755)

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.home, env=self.env, text=True).strip()

    def setup_guest(self, answers, success=True, **env):
        events = self.home / "events"
        events.write_text("")
        result = subprocess.run(["bash", SCRIPT], cwd=self.home, env=dict(self.env, **env),
                                capture_output=True, text=True, input=answers, timeout=10)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode == 0, success, output)
        self.assertNotIn("private diagnostics", output)
        return events.read_text().splitlines(), output

    def test_new_login_sso_retry_and_existing_checkout(self):
        events, out = self.setup_guest("Test User\nuser@example.com\nexample/project\ny\n",
                                       deny="Organization has enforced SAML SSO.")
        self.assertIn("gh auth login --hostname github.com --git-protocol ssh --web", events)
        self.assertIn("SHA256:example", out)
        self.assertIn("Configure SSO", out)
        self.assertIn("https://github.com/orgs/example/sso", out)
        self.assertEqual(events.count("clone"), 2)
        self.assertEqual(self.git("config", "--global", "user.name"), "Test User")
        self.assertEqual(self.git("config", "--global", "user.email"), "user@example.com")
        self.assertEqual(self.git("-C", "Code/project", "remote", "get-url", "origin"),
                         "git@github.com:example/project.git")
        marker = self.home / "Code/project/local"
        marker.write_text("keep")
        events, out = self.setup_guest("example/project\n")
        self.assertFalse(any("auth login" in event or event == "clone" for event in events))
        self.assertIn("unchanged", out)
        self.assertEqual(marker.read_text(), "keep")

    def test_no_retry_without_sso_and_consent(self):
        for reason in ("SAML SSO", "Repository not found"):
            with self.subTest(reason=reason):
                events, out = self.setup_guest("\n\nexample/project\nn\n", success=False, deny=reason)
                self.assertEqual(events.count("clone"), 1)
                self.assertEqual("Configure SSO" in out, reason == "SAML SSO")
                (self.home / "retried").unlink()

    def test_wrong_account_stops_before_clone(self):
        events, out = self.setup_guest("", success=False, ssh_login="someone-else")
        self.assertIn("different account", out)
        self.assertNotIn("clone", events)

    def test_existing_login_without_ssh_key_needs_consent(self):
        (self.home / "logged-in").touch()
        events, _ = self.setup_guest("n\n", success=False)
        self.assertFalse(any("auth login" in event for event in events))
        events, _ = self.setup_guest("y\n\n\n\n")
        self.assertIn("gh auth login --hostname github.com --git-protocol ssh --web", events)
        self.assertNotIn("clone", events)

    def test_skip_and_reject_paths_outside_code(self):
        self.setup_guest("\n\n\n")
        for repo in ("example/..", "example/sub/dir", "--upload-pack=cmd", "example/$(id)"):
            events, _ = self.setup_guest("\n\n" + repo + "\n", success=False)
            self.assertNotIn("clone", events)
        self.assertFalse((self.home / "Code").exists())
