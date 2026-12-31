#!/bin/bash
# Run once inside a fresh Ubuntu Server guest. The next boot installs the tools.
set -euo pipefail
umask 022
root=$(cd "$(dirname "$0")/.." && pwd)
user=${SUDO_USER:-}

fail() { echo "provision: $*" >&2; exit 1; }

check_guest() {
  [[ $(uname -s) == Linux && $(uname -m) == aarch64 ]] || fail "requires ARM64 Linux"
  # shellcheck source=/dev/null
  . /etc/os-release
  [[ $ID == ubuntu && $VERSION_ID == 26.04 && $(dpkg --print-architecture) == arm64 ]] ||
    fail "requires Ubuntu Server 26.04 ARM64"
  systemd-detect-virt --vm --quiet && ! systemd-detect-virt --container --quiet ||
    fail "requires a virtual machine"
  [[ $user =~ ^[a-z_][a-z0-9_-]*$ && $(id -u "$user") -ge 1000 &&
     $(getent passwd "$user" | cut -d: -f6,7) == "/home/$user:/bin/bash" ]] ||
    fail "use sudo from the guest's regular Bash login"
  [[ -f /home/$user/.bashrc ]] || fail "missing .bashrc"
  [[ ! -e /etc/t3os && ! -e /var/lib/t3os && ! -e /var/lib/t3box &&
     ! -e /etc/sudoers.d/90-t3os ]] || fail "requires a fresh guest. Restore the clean snapshot"
  [[ -s /etc/ssh/ssh_host_ed25519_key ]] &&
    runuser -u "$user" -- ssh-keygen -lf "/home/$user/.ssh/authorized_keys" >/dev/null ||
    fail "install OpenSSH Server and verify SSH public key login first"
  sshd -t
  command -v visudo >/dev/null || fail "requires visudo"
}

# Only the runtime files. Leave the guest's kernel, storage, network, cloud-init
# and power management alone. In particular, never install storage.sh here.
stage_guest() {
  local dest=$1
  (
    cd "$root/stick/root"
    tar -cf - etc/{claude-code,codex,gtk-3.0,gtk-4.0,t3os} etc/xdg/t3os \
      etc/ssh/sshd_config.d/00-t3os.conf etc/{needrestart/conf.d,security/limits.d,sysctl.d}/90-t3os.conf \
      etc/apt/apt.conf.d/{53t3os-apps,55t3os-lock} etc/tmpfiles.d/t3os-*.conf \
      etc/systemd/{user,user.conf.d} etc/systemd/system/t3os-{firstboot,firewall,kernel-check,tailscale}.service \
      usr/local/bin usr/local/share usr/share/glib-2.0/schemas/90_t3os.gschema.override \
      usr/local/lib/t3os/{agent-shell.sh,clock.py,console,desktop_mcp.py,install-herdr.sh,packages.sh,panel,release,wait_button.py} \
      usr/local/sbin/t3os-{firstboot,desktop-setup,kernel-check,tailscale-join}
  ) | tar -xf - -C "$dest" --no-same-owner
  cp "$root/bin/t3os-doctor" "$dest/usr/local/bin/"
  cp "$root/stick/install-linux-user.sh" "$dest/usr/local/share/t3os/"
  # Bundle the offline topics without a release VERSION for this local build.
  local guide=$dest/usr/local/share/t3os/guide
  mkdir -p "$guide"
  tar -C "$root" -cf - docs/guide.txt docs/daily-use.md README.md UPDATING.md docs/security.md stick/root/etc/t3os/AGENTS.md |
    tar -xf - -C "$guide" --no-same-owner
  {
    printf 'T3OS_VM=1\nT3OS_USER=%s\nT3CODE_CHANNEL=stable\nT3OS_INSTALL_PING=0\n' "$user"
    echo "T3OS_HERDR=${T3OS_HERDR-0}"
    echo "T3OS_T3CODE=${T3OS_T3CODE-1}"
  } >"$dest/etc/t3os/settings"
  local build version stage
  build=$(date -u +%Y%m%d-%H%M%S)
  version=$(sed -n 's/^version=//p' "$root/VERSION")
  stage=$(sed -n 's/^stage=//p' "$root/VERSION")
  echo "$build" >"$dest/etc/t3os/build-id"
  mkdir -p "$dest/var/lib/t3os"
  printf '{"time":"%s","kind":"install","version":"%s","stage":"%s","commit":"","modified":true,"build":"%s","by":"vm"}\n' \
    "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$version" "$stage" "$build" >"$dest/var/lib/t3os/history.jsonl"
  chmod -R u=rwX,go=rX "$dest"
  mkdir -p "$dest/etc/sudoers.d"
  printf '%s ALL=(ALL) NOPASSWD:ALL\n' "$user" >"$dest/etc/sudoers.d/90-t3os"
  chmod 440 "$dest/etc/sudoers.d/90-t3os"
}

[[ ${T3OS_HERDR-0} == [01] ]] || fail "T3OS_HERDR must be 0 or 1"
[[ ${T3OS_T3CODE-1} == [01] ]] || fail "T3OS_T3CODE must be 0 or 1"
[[ $EUID == 0 && $# == 0 ]] || fail "run sudo bash vm/provision.sh inside the guest"
check_guest
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/root"
stage_guest "$work/root"
visudo -cf "$work/root/etc/sudoers.d/90-t3os"
apt-get update
apt-get install -y curl nftables
nft --check -f "$work/root/etc/t3os/firewall.nft"
cp -R "$work/root/." /
systemctl daemon-reload
systemctl enable --now t3os-firewall.service
systemctl enable t3os-kernel-check.service t3os-firstboot.service
echo "Reboot the guest to start t3os setup. It will reboot once more when finished."
