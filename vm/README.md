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

## Lima on an Apple silicon Mac

Install [Lima](https://lima-vm.io/docs/installation/) with the Ubuntu 26.04
image template. Allow 4 CPUs, 8 GiB of memory, a 64 GiB sparse disk and
several GB of downloads. Run this from the root of your checkout:

```sh
vm/lima.sh
```

This creates a VM named `t3os`, provisions it, waits through both reboots,
registers the desktop tools and runs the smoke test. It uses Lima's SSH
configuration directly and leaves your Mac's SSH config alone. The VM stays
running. Connect with `limactl shell t3os`. On the Mac, use
`limactl stop t3os` to shut it down and `limactl start t3os` to start it again.

Setup refuses to reuse an existing `t3os` instance. It also checks for host
mounts, SSH agent forwarding and extra keys from the Mac's SSH directory
before starting the guest. If setup fails, it keeps the VM for inspection.
Use `limactl list` to see its state. In a running guest, check
`sudo journalctl -u t3os-firstboot` and the logs under `/var/lib/t3os/`.

Continue to [Desktop and diagnostics](#desktop-and-diagnostics) to view the
agent screen.

## VMware Fusion

Create an ARM Linux VM with UEFI, a virtual NVMe disk, NAT networking,
4 CPUs, 8 GiB of memory and at least 64 GiB of disk. Install the standard
[Ubuntu Server 26.04 ARM64 image](https://cdimage.ubuntu.com/releases/26.04/release/).
Select OpenSSH Server and add your public key to your regular Bash login.
Take a clean snapshot. Set `guest=user@address` on your Mac using that login
and the VM's address, or use an SSH alias. Connect once with
`ssh "$guest"` and verify the host key before using batch mode.

### Provision the VMware guest from the Mac

From the root of this checkout, verify key login and copy just the runtime files.
This works with uncommitted changes. Use a new guest each time.

```sh
ssh -o BatchMode=yes "$guest" 'test "$(uname -m)" = aarch64 && mkdir t3os'
COPYFILE_DISABLE=1 tar -cf - vm/provision.sh VERSION bin/t3os-doctor stick/root stick/install-linux-user.sh |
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
To reach the shared screen, start an SSH tunnel on your Mac:

```sh
# Lima
ssh -F "${LIMA_HOME:-$HOME/.lima}/t3os/ssh.config" -N -L 5999:localhost:5999 lima-t3os
# VMware Fusion
ssh -N -L 5999:localhost:5999 "$guest"
```

Then open `vnc://localhost:5999` on the Mac. The password is in
`~/.config/t3os/vnc-password` on the Mac by default.

The smoke test checks first-boot records, runs the installed CLIs and requires
the doctor to confirm the firewall, T3 Code server, browser click, agent
screens and desktop MCP configuration. It exits nonzero if any required check
fails or is missing. For the full report, run `t3os doctor` inside the guest.

The doctor can flag missing hardware watchdogs, limited swap and missing
reflinks on ext4. Budget extra disk space for copies on such filesystems.
Use a clean snapshot or a fresh VM to try another build. The upstream update
guide assumes a USB installation.

## Test a checkout in a disposable Lima VM

On an Apple silicon Mac with Lima installed, run `tests/lima-install.sh` from
the checkout. Allow 4 CPUs, 8 GiB of memory, a 64 GiB sparse disk and several
GB of downloads. The test uses a temporary Lima home, SSH keys and VNC
password. It leaves host folders unmounted and needs no SSH config changes.

The test provisions the guest, waits up to 90 minutes for first boot and its
reboot, registers the desktop tools and runs the smoke test. It deletes the
test VM on exit, including after failure. Use `vm/lima.sh` if you want to
keep the guest for debugging.
