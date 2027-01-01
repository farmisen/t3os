# t3os in an Apple silicon VM

## Choose a VM

Use a fresh, dedicated Ubuntu Server 26.04 ARM64 guest with internet access.
Both options are experimental. The USB installer is still AMD64 only.

- **[Lima](#lima-on-an-apple-silicon-mac)** creates the VM and downloads Ubuntu
  for you. Choose this for the simplest setup from Terminal.
- **[VMware Fusion](#vmware-fusion)** lets you create and configure the VM
  yourself. Install Ubuntu in Fusion before running the t3os commands.

**Agents get passwordless root in the VM.** Use NAT, leave host folders unmounted
and disable SSH agent forwarding. The t3os firewall trusts private networks.
Provisioning sets SSH to key-only, installs system and agent settings, allows
unprivileged user namespaces and enables first boot. First boot upgrades Ubuntu,
installs Tailscale (without joining a network), the agent tools and browser,
and reboots. It keeps the VM's hostname, console login, kernel track, disk
layout and swap. It sends no t3os install ping.

## Lima on an Apple silicon Mac

[Guided setup](#guided-setup) offers to install Lima with [Homebrew](https://brew.sh)
if it's missing. To install it yourself, run these commands in Terminal.

```sh
brew install lima
limactl --version
```

If Lima is already installed, just check `limactl --version`. See the
[Lima installation guide](https://lima-vm.io/docs/installation/) for other options.

Guided setup runs `vm/lima.sh` for a new VM. It uses
[vm/t3os.yaml](t3os.yaml) to give the VM **4 CPUs, 8 GiB of RAM and a 64 GiB
sparse disk**. The disk file grows as the guest uses space. Lima includes
the Ubuntu 26.04 image template and downloads the ARM64 image on first use.
Expect several GB of downloads. You don't need to create a VM, download an
ISO or set the resources yourself.

Skip the Fusion instructions and [get the checkout](#get-the-checkout).

## VMware Fusion

In Fusion, create an ARM Linux VM with UEFI and NAT networking. In the VM
settings, assign **4 CPUs, 8 GiB of RAM and at least 64 GiB of disk**.
Use a virtual NVMe disk. Install the standard
[Ubuntu Server 26.04 ARM64 image](https://cdimage.ubuntu.com/releases/26.04/release/).
Select OpenSSH Server and add your public key to your regular Bash login.
Take a clean snapshot before installing t3os.

## Get the checkout

On the Mac, use Git to get the fork if you have not already cloned it.

```sh
git clone https://github.com/farmisen/t3os.git ~/t3os
```

[Verify the checkout](../README.md#verify-the-checkout) before provisioning.
Run the setup commands from `~/t3os`. Its scripts run as root in the guest.
To add either tool on an existing guest, follow [Add a tool later](../docs/daily-use.md#add-a-tool-later)
instead of provisioning again.

## Guided setup

Run this in Terminal on the Mac from the checkout.

```sh
python3 vm/setup.py
```

- **New Lima VM** creates `t3os` and adds the [SSH alias](#set-up-the-ssh-alias-on-your-mac)
  once after the smoke test passes. For a custom `LIMA_HOME`, set up the alias
  manually before continuing.
- **Fresh Ubuntu VM in Fusion** asks for the SSH alias or `user@address` of
  the [guest you prepared](#vmware-fusion). Verify the host key against the
  guest console. Keep its address stable across both reboots.
- **Existing t3os Lima VM** or **Existing t3os VM over SSH** finishes a running
  guest without provisioning, rebooting or restarting agents. Use this if
  you installed earlier, skipped a step or need to retry sign-in.

For a new VM, choose T3 Code, Herdr, both or SSH and tmux. If you choose
Herdr, select **Terminal**, **Desktop** or **Both**. Each has its own agents.
Desktop alone leaves the TUI server off. Confirm the target
before setup copies files and runs as root. It waits through both reboots,
sets up the desktop and runs the smoke test. Leave Terminal open.

The script reads your installed choices and checks SSH. You can skip any
of these steps and return later.

1. Sign in to Claude Code and Codex inside the guest. Signed-in providers
   are skipped. Complete browser approvals yourself and keep codes private.
2. [Connect GitHub](#github-and-your-first-project) and optionally clone a
   repository into `~/Code` inside the VM.
3. [Connect another computer](#reach-the-guest-from-another-computer) via
   Tailscale. Bring that computer's Ed25519 **public** key to the Mac as a
   `.pub` file. Check the fingerprint before granting passwordless sudo.
4. Install missing Mac clients with Homebrew if you approve. For [Herdr](#connect-herdr),
   setup registers each selected client separately and reuses saved machines.
   Desktop may ask to copy `hc` to the guest. The TUI checks its managed
   service before connecting.
   For T3 Code, it checks the guest and offers to open the app. Finish
   [adding the SSH environment](#connect-t3-code-on-your-mac) in the app.
   With neither client selected, it offers to open tmux.

On another computer, choose **Existing t3os VM over SSH** and enter `t3os-vm`
after verifying its SSH key. Choose the clients you want on that computer.
Existing guests keep their installed services. To enable a missing TUI server,
follow [Add a tool later](../docs/daily-use.md#add-a-tool-later).

Once connected, run `claude` or `codex` in a pane or start a T3 Code thread.
**Skip the manual setup below** if you've used guided setup.

### GitHub and your first project

Choose GitHub in guided setup. The VM uses its own GitHub CLI login and SSH
key. If prompted, let [GitHub CLI](https://cli.github.com/manual/gh_auth_login)
generate a key in the guest and upload the public key. Approve the browser
login on your computer. Keep the code and passphrase private. On first
connection, check [GitHub's host fingerprint](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints)
before accepting it.

Setup verifies that SSH and the CLI reach the same GitHub account. It asks
for any missing Git commit name and email. Enter `OWNER/REPO` to clone over
SSH, or press Enter to skip. An existing `~/Code/REPO` stays untouched.

If the organization requires SAML SSO, match the **VM key fingerprint** shown
by setup in [GitHub's SSH key settings](https://github.com/settings/keys).
Choose **Configure SSO → Authorize** for the organization. If it's missing,
follow the organization sign-in link printed by setup first. Return to
Terminal and confirm the retry. See [GitHub's SSO instructions](https://docs.github.com/en/enterprise-cloud@latest/authentication/authenticating-with-single-sign-on/authorizing-an-ssh-key-for-use-with-single-sign-on).

Open `~/Code/REPO` in a remote pane or add the guest folder in T3 Code.
To clone another project, rerun guided setup and choose the existing VM.

## Choose how to run agents

Claude Code, Codex and their hourly updates are included in all four setups.
The tables control the guest's TUI and T3 Code services. For Desktop alone,
choose SSH and tmux, then [connect Herdr Desktop](#herdr-desktop).
For manual setup, choose **one command** for your VM below. The settings apply
to that command only. You don't need to export them or edit `~/.zshrc`. The installer saves
the choices in `/etc/t3os/settings` inside the guest.

- [Set up t3os with Lima](#set-up-t3os-with-lima)
- [Set up t3os with VMware Fusion](#set-up-t3os-with-vmware-fusion)

## Set up t3os with Lima

From `~/t3os` on your Mac, run the command for your choice of tools.
After the smoke test passes, setup adds an [SSH include](#set-up-the-ssh-alias-on-your-mac)
to your Mac's `~/.ssh/config` once for the default Lima home.

| Setup | Command |
|---|---|
| T3 Code (default) | `vm/lima.sh` |
| Herdr TUI | `T3OS_HERDR=1 T3OS_T3CODE=0 vm/lima.sh` |
| T3 Code and Herdr TUI | `T3OS_HERDR=1 vm/lima.sh` |
| SSH and tmux | `T3OS_T3CODE=0 vm/lima.sh` |

This creates a VM named `t3os`, provisions it, waits through both reboots,
registers the desktop tools and runs the smoke test. The VM stays
running. Connect with `limactl shell t3os`. On the Mac, use
`limactl stop t3os` to shut it down and `limactl start t3os` to start it again.

New VMs skip automatic forwarding of UDP port 41641 so Lima can run alongside
Tailscale on the Mac. The guest can still use Tailscale. Existing VMs keep
their saved Lima configuration.

Setup refuses to reuse an existing `t3os` instance. It also checks for host
mounts, SSH agent forwarding and extra keys from the Mac's SSH directory
before starting the guest. If setup fails, it keeps the VM for inspection.
Use `limactl list` to see its state. In a running guest, check
`sudo journalctl -u t3os-firstboot` and the logs under `/var/lib/t3os/`.

### Set up the SSH alias on your Mac

**Already installed with an older checkout?** Choose **Existing t3os Lima VM**
in [guided setup](#guided-setup), or run `python3 vm/lima-ssh.py` for just the alias.

Verify the alias from your Mac. You should see both versions.

```sh
ssh lima-t3os 'claude --version && codex --version'
```

If that works, [sign in to your agents](#sign-in-to-your-agents).
For a terminal session, run `ssh -t lima-t3os tmux`.

Setup puts this line before any `Host` or `Match` blocks in `~/.ssh/config`.
It can sit alongside other includes such as OrbStack's.

```sshconfig
Include ~/.config/t3os/lima-ssh.conf
```

The file disables agent forwarding for `lima-t3os` and reads the current port
and key from Lima, so the alias follows restarts. Remove the line to opt out.
As long as you keep `~/.config/t3os/lima-ssh.conf`, setup won't add it again.
Restore the line above to re-enable it.

**Manual setup.** Setup skips symlinked configs, existing t3os entries in
`~/.ssh/config` and custom Lima homes. If the file is missing, run
`mkdir -p -m 700 ~/.ssh` and create it. If needed, add this block at the top of
`~/.ssh/config` instead of the include above. For a custom `LIMA_HOME`,
replace `~/.lima` with its absolute path. Use only one entry for `lima-t3os`.

```sshconfig
Host lima-t3os
    ForwardAgent no
    Include "~/.lima/t3os/ssh.config"
Host *
```

Skip the VMware steps and [sign in to your agents](#sign-in-to-your-agents).

## Set up t3os with VMware Fusion

In Terminal on the Mac, replace `user@address` with the guest's login and
address or an SSH alias. Verify the host key, then run `exit` to return to
the Mac. Keep this Terminal window open so `$guest` stays set.

```sh
guest=user@address
ssh "$guest"
```

### Provision the VMware guest from the Mac

From `~/t3os`, verify key login and copy the runtime files and offline guide.
This includes uncommitted changes. Stop if either command fails.

```sh
ssh -o BatchMode=yes "$guest" 'test "$(uname -m)" = aarch64 && mkdir t3os'
COPYFILE_DISABLE=1 tar -cf - vm/provision.sh VERSION bin/t3os-doctor stick/root stick/install-linux-user.sh \
  README.md UPDATING.md docs/guide.txt docs/daily-use.md docs/security.md |
  ssh "$guest" 'tar -xf - -C t3os'
```

Run **one** of these commands on the Mac to provision and reboot the guest.

| Setup | Command |
|---|---|
| T3 Code (default) | `ssh -t "$guest" 'sudo bash t3os/vm/provision.sh && sudo reboot'` |
| Herdr TUI | `ssh -t "$guest" 'sudo T3OS_HERDR=1 T3OS_T3CODE=0 bash t3os/vm/provision.sh && sudo reboot'` |
| T3 Code and Herdr TUI | `ssh -t "$guest" 'sudo T3OS_HERDR=1 bash t3os/vm/provision.sh && sudo reboot'` |
| SSH and tmux | `ssh -t "$guest" 'sudo T3OS_T3CODE=0 bash t3os/vm/provision.sh && sudo reboot'` |

Stop if any command fails. The reboot disconnects SSH. After reconnecting,
watch setup with `ssh "$guest" 'sudo journalctl -fu t3os-firstboot'`.
First boot reboots the guest one more time. If it reports incomplete steps,
inspect the corresponding logs in `/var/lib/t3os/`.

### Finish the VMware agent screens and check the guest

After the second reboot, run these commands on the Mac:

```sh
ssh "$guest" 'test -f /var/lib/t3os/done && t3os info'
stick/desktop.sh "$guest"
ssh -o BatchMode=yes "$guest" 'python3 -I -' < tests/arm64_vm_smoke.py
```

## Connect to the guest

For VMware, replace `lima-t3os` with your guest's SSH alias or `user@address`.
The `limactl` commands apply only to Lima.

### Sign in to your agents

Sign in **inside the guest** for each provider you use. Run the corresponding
command from your Mac and follow the prompts in your browser. Keep sign-in
links and device codes private.

```sh
ssh -t lima-t3os claude auth login
ssh -t lima-t3os codex login --device-auth
```

Follow the steps for [herdr](#connect-herdr), [T3 Code](#connect-t3-code-on-your-mac)
or both. For SSH and tmux alone, use `ssh -t lima-t3os 'tmux new -As work'`
and run `claude` or `codex`.

### Connect herdr

[Herdr Desktop and Herdr TUI](https://herdr.dev/) can run side by side.
They share the guest's files and provider logins. Each shows its own sessions.
Use `lima-t3os` on the hosting Mac or `t3os-vm` on the other computer.

#### Herdr Desktop

Install [Herdr Desktop](https://herdr.dev/download/) and open it on the
computer you'll use. Run `hc machine ls` in a terminal there. If the VM is
missing, add it once with `hc machine add lima-t3os` on the hosting Mac or
`hc machine add t3os-vm` on the other computer.

If the app can't add a machine, the terminal lets you answer SSH prompts
and approve copying or updating
[`herdr-core`](https://github.com/herdrdev/herdr-core/blob/main/docs/machines.md)
on the guest. Select the saved machine in the app. The `jobs.herdr`
doctor check covers only the TUI server.

#### Herdr TUI

On the client computer, [install herdr](https://herdr.dev/tui/docs/install/).
Run `ssh lima-t3os t3os doctor --json` and check that `jobs.herdr` is `ok`
before attaching. If the service is down, a client can start a separate
server. [Check the service](../docs/daily-use.md#herdr-recovery) first.

```sh
herdr machine add lima-t3os
herdr --remote lima-t3os
```

If asked to install herdr on the guest, cancel and check the SSH alias,
`ssh lima-t3os herdr --version` and client compatibility. In a pane, open
your project and run `claude` or `codex`. Review the herdr SessionStart hook
when Codex asks. Press Ctrl+B then `q` to detach. Repeat the second command
to reconnect. See `t3os guide agents` inside the guest for offline help.

### Connect T3 Code on your Mac

If you installed T3 Code, check the [desktop app's SSH connection](https://github.com/pingdotgg/t3code/blob/main/docs/user/remote-access.md#desktop-managed-ssh).
Its non-interactive login shell should print all three versions without asking for a password.

```sh
ssh -S none -o BatchMode=yes lima-t3os 'sh -lc "t3 --version && claude --version && codex --version"'
```

On first launch you can choose **Skip for now → Start without an agent**.
Open **Settings → Environments → Add environment → SSH**. Enter `lima-t3os`
and leave **Username** and **Port** blank so SSH uses Lima's settings.
Check **Environments → List** for **Connected**. You don't need a pairing
link, Tailscale or a provider login to check the connection.

Choose **Add project → lima-t3os → Local folder**. Here “Local folder”
means a folder in the guest. Clone repositories there under `~/Code`.
The Mac's home directory stays unmounted.

If SSH fails, check `limactl list` and start a stopped guest with
`limactl start t3os`. If `limactl shell t3os` works but the alias fails,
check the Include path and make sure the block precedes any `Host *` defaults.
See [Desktop and diagnostics](#desktop-and-diagnostics) to view the agent screen.

### Check a project across a restart

From the Mac, create a throwaway project in the guest. Note the SSH port
and check for `forwardagent no`. Keep this Mac terminal open for the restart.

```sh
project=$(ssh lima-t3os 'mkdir -p ~/Code && mktemp -d ~/Code/ssh-check.XXXXXX')
echo "$project"
ssh -G -T lima-t3os | grep -E '^(port|forwardagent) '
```

In T3 Code, add the printed path as a local folder on `lima-t3os`. Open
the terminal drawer. Check that `pwd` shows that directory, `uname -sm`
prints `Linux aarch64` and `findmnt -rn -t virtiofs,9p` lists no mounts.
Run `echo connected > marker.txt` there. Ubuntu can set `SSH_AUTH_SOCK`
to its own `ssh-agent.socket` even with forwarding off.

Back in the Mac terminal, confirm the first command prints `connected`.
Save any other work in the VM before stopping it.

```sh
limactl shell t3os cat "$project/marker.txt"
limactl stop t3os
limactl start t3os
ssh -G -T lima-t3os | grep '^port '
ssh lima-t3os 'timeout 300 systemctl --user is-system-running --wait'
```

SSH can come back before the desktop services are ready. Once the last
command prints `running`, check that the saved environment shows **Connected**.
Reopen the project and run `cat marker.txt` in a new terminal. It should
still print `connected`.

With T3 Code 0.1.18 and Lima 2.3.2, the saved environment reconnected
automatically when the SSH port changed. A new terminal read the same file.

### Reach the guest from another computer

`lima-t3os` on the Mac uses a local port and a private Lima key. Leave both
on the host. Join the **guest itself** to the same tailnet as the other
computer. No router port forward or Tailscale SSH is needed. This uses the
guest's existing key-only OpenSSH server.

1. On the hosting Mac, run the following. Follow the sign-in link privately.
   Note the guest's login, tailnet address and SSH host key fingerprint.

   ```sh
   ssh -t lima-t3os 'sudo tailscale up --operator="$USER"'
   ssh lima-t3os 'whoami && tailscale ip -4 && ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub'
   ```

2. On the other computer, use its own SSH key. If needed, create one with
   `ssh-keygen -t ed25519`. Transfer **only** its `~/.ssh/id_ed25519.pub`
   to a new file named `~/guest-client.pub` on the Mac. Compare the output
   of `ssh-keygen -lf` on both copies. This key grants passwordless sudo
   inside the guest. From the Mac, authorize the verified key:

   ```sh
   ssh lima-t3os 'umask 077 && mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys' < ~/guest-client.pub
   ```

3. On the other computer, add this entry near the top of `~/.ssh/config`.
   Substitute the address and login from step 1. Your tailnet policy must
   permit this client to reach the guest on TCP 22.

   ```sshconfig
   Host t3os-vm
       HostName <guest-tailnet-address>
       User agent
       IdentityFile ~/.ssh/id_ed25519
       IdentitiesOnly yes
       ForwardAgent no
   ```

4. Run `ssh t3os-vm hostname`. Check the host key fingerprint against step 1
   before accepting it. Use `t3os-vm` in place of `lima-t3os` on this computer,
   including in the connection and [port forwarding](../docs/daily-use.md#give-it-work)
   examples. Keep the guest and its host running.

## Desktop and diagnostics

The desktop step sets the VNC password and registers the desktop MCP server
for both agents. A message that VNC isn't shared on a tailnet is expected.
To reach the shared screen, run the command for your VM in a separate
Terminal window on the Mac. Use local port 15999 because Lima may already
forward the guest's VNC port to port 5999 on the Mac.

```sh
# Lima
ssh -F "${LIMA_HOME:-$HOME/.lima}/t3os/ssh.config" -S none -N -o ExitOnForwardFailure=yes \
  -L 127.0.0.1:15999:127.0.0.1:5999 lima-t3os
# VMware Fusion
ssh -S none -N -o ExitOnForwardFailure=yes -L 127.0.0.1:15999:127.0.0.1:5999 "$guest"
```

Leave the tunnel running and open `vnc://127.0.0.1:15999` on the Mac. The
password is in `~/.config/t3os/vnc-password` on the Mac by default. If SSH
reports that the address is in use, change 15999 in both the command and the
VNC URL. Press Ctrl-C in Terminal to close the tunnel.

Run `t3os guide` inside the guest to list help topics. Use `t3os guide agents`
for connections and updates. The guide always uses the copy installed from your checkout, even if a release was cached earlier.

The smoke test checks first-boot records and the offline guide, then runs
the installed CLIs. It requires the doctor to confirm the firewall, hourly
updates, selected servers, browser click, VNC, agent screens and desktop MCP
configuration. Disabled servers must have skipped checks.
It exits nonzero if any required check fails or is missing. For the full
report, run `t3os doctor` inside the guest.

The doctor can flag missing hardware watchdogs, limited swap and missing
reflinks on ext4. Budget extra disk space for copies on such filesystems.

## Trying a newer t3os build

Review a fresh checkout of [the fork](https://github.com/farmisen/t3os). In the guest,
`t3os info`, `t3os update` and `t3os guide update` explain how to try a fresh
build. The guest skips USB release notices and version comparisons, and
`t3os update start` refuses to record a USB release as the target. Ubuntu
and agent tool updates continue as usual.

To keep your current guest intact, run the disposable Lima test below from
the new checkout or provision a separate VMware guest from a clean snapshot.
For a persistent replacement, back up your work and settings outside the
guest. Create a new guest with the same tool choices. For Lima, set
`LIMA_HOME` to a new absolute path before running `vm/lima.sh` and use that
path for the new guest's SSH config. Restore your projects, sign in and
check `t3os doctor` before retiring the old guest.

## Test a checkout in a disposable Lima VM

On an Apple silicon Mac with Lima installed, run `tests/lima-install.sh` from
the checkout. Use the same flags as for `vm/lima.sh`, for example
`T3OS_HERDR=1 T3OS_T3CODE=0 tests/lima-install.sh`.
Allow 4 CPUs, 8 GiB of memory, a 64 GiB sparse disk and several
GB of downloads. The test uses a temporary Lima home, SSH keys and VNC
password. It leaves host folders unmounted and needs no SSH config changes.

The test provisions the guest, waits up to 90 minutes for first boot and its
reboot, registers the desktop tools and runs the smoke test. It checks a fresh
SSH login, then stops and starts the installed guest with Lima. It verifies
that Linux booted again and repeats the login and smoke checks with the same
temporary SSH config, without rerunning setup.

Leave port 15999 free on the Mac. After the restart, the test opens an SSH
tunnel on that port and checks that the guest's VNC server offers only
password authentication. It stops before sending a password. Screen viewing,
provider sign-in and the desktop app still need a manual check. The test
closes its tunnel and deletes its VM on exit, including after failure.
Use `vm/lima.sh` to keep a guest for debugging.
