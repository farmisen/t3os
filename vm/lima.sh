#!/usr/bin/env bash
# Create and provision a new t3os guest on an Apple silicon Mac. See vm/README.md.
set -euo pipefail
umask 077
root=$(cd "$(dirname "$0")/.." && pwd)
[[ $(uname -sm) == "Darwin arm64" ]] || { echo "Requires an Apple silicon Mac" >&2; exit 1; }
command -v limactl >/dev/null || { echo "Install Lima first" >&2; exit 1; }
[[ ${T3OS_HERDR-0} == [01] ]] || { echo "T3OS_HERDR must be 0 or 1" >&2; exit 1; }
[[ ${T3OS_T3CODE-1} == [01] ]] || { echo "T3OS_T3CODE must be 0 or 1" >&2; exit 1; }

# create refuses an existing guest. A setup failure leaves the new guest
# available for inspection. Only the disposable test owns the VM it deletes.
export LIMA_HOME=${LIMA_HOME:-"$HOME/.lima"}
unset SSH_AUTH_SOCK
limactl create --tty=false --name=t3os --mount-none "$root/vm/t3os.yaml"
# Check the effective settings, including the user's global Lima overrides.
sharing=$(limactl list --format '{{len .Config.Mounts}} {{.Config.SSH.ForwardAgent}} {{.Config.SSH.LoadDotSSHPubKeys}}' t3os)
if [[ $sharing != "0 false false" ]]; then
  echo "Refusing to boot. Check Lima overrides for host mounts, SSH agent forwarding or extra SSH keys." >&2
  exit 1
fi
limactl start --tty=false t3os

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
# desktop.sh uses plain ssh. Give it the same private config as the setup script.
mkdir "$work/bin"
printf '#!/bin/sh\nexec "%s" -F "$LIMA_HOME/t3os/ssh.config" -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=10 "$@"\n' \
  "$(command -v ssh)" >"$work/bin/ssh"
chmod +x "$work/bin/ssh"
box() { "$work/bin/ssh" lima-t3os "$@"; }

echo "== provision"
box 'test "$(uname -m)" = aarch64 && sudo -n true && mkdir t3os'
COPYFILE_DISABLE=1 tar -C "$root" -cf - vm/provision.sh VERSION bin/t3os-doctor stick/root stick/install-linux-user.sh \
  README.md UPDATING.md docs/guide.txt docs/daily-use.md docs/security.md |
  box 'tar -xf - -C t3os'
box "sudo -n T3OS_HERDR=${T3OS_HERDR-0} T3OS_T3CODE=${T3OS_T3CODE-1} bash t3os/vm/provision.sh"
box 'sudo -n reboot' || [[ $? == 255 ]] # SSH may disconnect before the reply.

# First boot writes done before rebooting. Wait until the *next* boot skips
# the unit, just like tests/vm-install.sh. VZ can stop at either reboot.
deadline=$((SECONDS + 5400))
last=
until box 'test -f /var/lib/t3os/done && test "$(systemctl show -p ConditionResult --value t3os-firstboot)" = no' 2>/dev/null; do
  if ((SECONDS >= deadline)); then
    echo "First boot timed out. Last status: $last" >&2
    exit 1
  fi
  if [[ $(limactl list --format '{{.Status}}' t3os) == Stopped ]]; then
    limactl start --tty=false t3os
  fi
  status=$(box "sed -n 's/^  t3os: //p' /etc/issue.d/t3os.issue" 2>/dev/null || true)
  [[ -z $status || $status == "$last" ]] || echo "$status"
  last=${status:-$last}
  sleep 15
done

echo "== agent screens and smoke test"
box 'timeout 300 systemctl --user is-system-running --wait || systemctl --user --failed --no-legend'
PATH="$work/bin:$PATH" "$root/stick/desktop.sh" lima-t3os
box 'python3 -I -' <"$root/tests/arm64_vm_smoke.py"
echo "For SSH access from your Mac, follow the steps in vm/README.md."
