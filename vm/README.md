# t3os in an Apple Silicon VM

Experimental. Use a fresh, dedicated Ubuntu Server 26.04 ARM64 guest with
internet access. Choose Lima or VMware Fusion. Both use the same provisioner.
The USB installer is still AMD64 only.

**Agents get passwordless root in the VM.** Use NAT, leave host folders unmounted
and disable SSH agent forwarding. The t3os firewall trusts private networks.
Provisioning sets SSH to key-only, installs system and agent settings, allows
unprivileged user namespaces and enables first boot. First boot upgrades Ubuntu,
installs Tailscale (without joining a network), the agent tools and browser,
and reboots. It keeps the VM's hostname, console login, kernel track, disk
layout and swap. It sends no t3os install ping.

## Choose how to run agents

On the Mac, use Git to get the fork if you have not already cloned it.

```sh
git clone https://github.com/farmisen/t3os.git ~/t3os
```

[Verify the checkout](../README.md#verify-the-checkout) before provisioning.
Run the setup commands from `~/t3os`. Its scripts run as root in the guest.
To add either tool on an existing guest, follow [Add a tool later](../docs/daily-use.md#add-a-tool-later)
instead of provisioning again.

Choose one command for a fresh Lima guest. Claude Code, Codex and their
hourly updates are available in every configuration.

| Setup | Command |
|---|---|
| T3 Code (default) | `vm/lima.sh` |
| herdr only | `T3OS_HERDR=1 T3OS_T3CODE=0 vm/lima.sh` |
| Both | `T3OS_HERDR=1 vm/lima.sh` |
| SSH and tmux | `T3OS_T3CODE=0 vm/lima.sh` |

For VMware, put the same settings after `sudo` in the provisioning step,
for example `sudo T3OS_HERDR=1 T3OS_T3CODE=0 bash t3os/vm/provision.sh`.
Both installers accept only `0` or `1` and save the choices in
`/etc/t3os/settings`.

After provisioning, set up SSH and [sign in to your agents](#sign-in-to-your-agents).
Use only the connection steps for the tools you selected. For SSH and tmux alone,
use `ssh -t lima-t3os 'tmux new -As work'` and run `claude` or `codex`.
For VMware, substitute your SSH alias for `lima-t3os` throughout.

## Lima on an Apple silicon Mac

Install [Lima](https://lima-vm.io/docs/installation/) with the Ubuntu 26.04
image template. Allow 4 CPUs, 8 GiB of memory, a 64 GiB sparse disk and
several GB of downloads. Run **one** command from the table above in the
root of your checkout.

This creates a VM named `t3os`, provisions it, waits through both reboots,
registers the desktop tools and runs the smoke test. It uses Lima's SSH
configuration directly and leaves your Mac's SSH config alone. The VM stays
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

On your Mac, open `~/.ssh/config`. If it doesn't exist, run
`mkdir -p -m 700 ~/.ssh` and create the file. Add this block once at the
**top**. If you set `LIMA_HOME`, replace `~/.lima` with its absolute path.
Lima maintains the port and key in the included file, so the alias still
works after a VM restart.

```sshconfig
Host lima-t3os
    ForwardAgent no
    Include "~/.lima/t3os/ssh.config"
Host *
```

Verify the alias with `ssh lima-t3os 'claude --version && codex --version'`.
For a terminal session, run `ssh -t lima-t3os tmux`.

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

### Connect herdr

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

### Sign in to your agents

Sign in **inside the guest** for each provider you use. Run the corresponding
command from your Mac and follow the prompts in your browser. Keep sign-in
links and device codes private.

```sh
ssh -t lima-t3os claude auth login
ssh -t lima-t3os codex login --device-auth
```

## VMware Fusion

Create an ARM Linux VM with UEFI, a virtual NVMe disk, NAT networking,
4 CPUs, 8 GiB of memory and at least 64 GiB of disk. Install the standard
[Ubuntu Server 26.04 ARM64 image](https://cdimage.ubuntu.com/releases/26.04/release/).
Select OpenSSH Server and add your public key to your regular Bash login.
Take a clean snapshot. Set `guest=user@address` on your Mac using that login
and the VM's address, or use an SSH alias. Connect once with
`ssh "$guest"` and verify the host key before using batch mode.

### Provision the VMware guest from the Mac

From the root of this checkout, verify key login and copy the runtime files
and offline guide. This works with uncommitted changes. Use a new guest each time.
The last command below uses the default tools. To change them, put the flags
from [Choose how to run agents](#choose-how-to-run-agents) immediately after `sudo`.

```sh
ssh -o BatchMode=yes "$guest" 'test "$(uname -m)" = aarch64 && mkdir t3os'
COPYFILE_DISABLE=1 tar -cf - vm/provision.sh VERSION bin/t3os-doctor stick/root stick/install-linux-user.sh \
  README.md UPDATING.md docs/guide.txt docs/daily-use.md docs/security.md |
  ssh "$guest" 'tar -xf - -C t3os'
ssh -t "$guest" 'sudo bash t3os/vm/provision.sh && sudo reboot'
```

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
