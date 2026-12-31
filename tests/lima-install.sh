#!/usr/bin/env bash
# Full install test on an Apple silicon Mac with Lima. See vm/README.md.
set -euo pipefail
umask 077
root=$(cd "$(dirname "$0")/.." && pwd)
[[ $(uname -sm) == "Darwin arm64" ]] || { echo "Requires an Apple silicon Mac" >&2; exit 1; }
command -v limactl >/dev/null || { echo "Install Lima first" >&2; exit 1; }

# Isolate the instance, SSH keys, VNC password and Lima global overrides.
# The short path leaves room for Unix socket names on macOS.
work=$(mktemp -d /tmp/t3os-lima.XXXXXXXX)
export LIMA_HOME="$work/lima" T3OS_HOME="$work/keys"
unset SSH_AUTH_SOCK
cleanup() {
  if [[ -d $LIMA_HOME/test ]] && ! limactl delete --force test; then
    echo "Could not delete the test VM. Inspect LIMA_HOME=$LIMA_HOME" >&2
    exit 1
  fi
  rm -rf "$work"
}
trap cleanup EXIT
limactl start --tty=false --name=test --mount-none "$root/vm/t3os.yaml"

# desktop.sh uses plain ssh. Give it the same private config as the test.
mkdir "$work/bin"
printf '#!/bin/sh\nexec "%s" -F "$LIMA_HOME/test/ssh.config" -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=10 "$@"\n' \
  "$(command -v ssh)" >"$work/bin/ssh"
chmod +x "$work/bin/ssh"
box() { "$work/bin/ssh" lima-test "$@"; }

echo "== provision"
box 'test "$(uname -m)" = aarch64 && sudo -n true && mkdir t3os'
COPYFILE_DISABLE=1 tar -C "$root" -cf - vm/provision.sh VERSION bin/t3os-doctor stick/root stick/install-linux-user.sh |
  box 'tar -xf - -C t3os'
box 'sudo -n bash t3os/vm/provision.sh'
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
  if [[ $(limactl list --format '{{.Status}}' test) == Stopped ]]; then
    limactl start --tty=false test
  fi
  status=$(box "sed -n 's/^  t3os: //p' /etc/issue.d/t3os.issue" 2>/dev/null || true)
  [[ -z $status || $status == "$last" ]] || echo "$status"
  last=${status:-$last}
  sleep 15
done

echo "== agent screens and smoke test"
box 'timeout 300 systemctl --user is-system-running --wait || systemctl --user --failed --no-legend'
PATH="$work/bin:$PATH" "$root/stick/desktop.sh" lima-test
box 'python3 -I -' <"$root/tests/arm64_vm_smoke.py"
