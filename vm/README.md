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

## Lima

Use a current [Lima](https://lima-vm.io/docs/installation/) with the Ubuntu
26.04 image template. From the checkout on your Mac, run:

```sh
limactl start --name=t3os --tty=false ./vm/t3os.yaml
```

The template uses Apple's virtualization framework, 4 CPUs, 8 GiB of memory
and a 64 GiB disk. It uses Lima's own SSH key. Check for any global Lima
overrides that add mounts or forward credentials.

To let the usual t3os scripts reach the guest, put this line at the top of
your Mac's `~/.ssh/config` (adjust the directory if you set `LIMA_HOME`):

```sshconfig
Include ~/.lima/t3os/ssh.config
```

Use `guest=lima-t3os` for the commands below.

## VMware Fusion

Create an ARM Linux VM with UEFI, a virtual NVMe disk, NAT networking,
4 CPUs, 8 GiB of memory and at least 64 GiB of disk. Install the standard
[Ubuntu Server 26.04 ARM64 image](https://cdimage.ubuntu.com/releases/26.04/release/).
Select OpenSSH Server and add your public key to your regular Bash login.
Take a clean snapshot. Set `guest=user@address` on your Mac using that login
and the VM's address, or use an SSH alias. Connect once with
`ssh "$guest"` and verify the host key before using batch mode.

## Provision from the Mac

From the root of this checkout, verify key login and copy just the runtime files.
This works with uncommitted changes. Use a new guest each time.

```sh
ssh -o BatchMode=yes "$guest" 'test "$(uname -m)" = aarch64 && mkdir t3os'
COPYFILE_DISABLE=1 tar -cf - vm/provision.sh VERSION bin/t3os-doctor stick/root stick/install-linux-user.sh |
  ssh "$guest" 'tar -xf - -C t3os'
ssh -t "$guest" 'sudo bash t3os/vm/provision.sh && sudo reboot'
```

Stop if any command fails. The reboot
disconnects SSH. If Lima stops, use `limactl start t3os`. After reconnecting,
watch setup with `ssh "$guest" 'sudo journalctl -fu t3os-firstboot'`.
First boot reboots the guest one more time. If it reports incomplete steps,
inspect the corresponding logs in `/var/lib/t3os/`.

## Finish the agent screens and check the guest

After the second reboot, run these commands on the Mac:

```sh
ssh "$guest" 'test -f /var/lib/t3os/done && t3os info'
stick/desktop.sh "$guest"
ssh -o BatchMode=yes "$guest" 'python3 -I -' < tests/arm64_vm_smoke.py
```

The desktop step sets the VNC password and registers the desktop MCP server
for both agents. A message that VNC isn't shared on a tailnet is expected.
Use an SSH tunnel for the shared screen, `ssh -N -L 5999:localhost:5999 "$guest"`,
then open `vnc://localhost:5999` on the Mac. The password is in
`~/.config/t3os/vnc-password` on the Mac by default.

The smoke test checks first-boot records, runs the installed CLIs and requires
the doctor to confirm the firewall, T3 Code server, browser click, agent
screens and desktop MCP configuration. It exits nonzero if any required check
fails or is missing. For the full report, run `ssh "$guest" 't3os doctor'`.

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
test VM on exit, including after failure. Use the manual steps above if you
want to keep a guest for debugging.
