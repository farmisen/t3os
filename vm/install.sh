#!/usr/bin/env bash
# Called by lima.sh with its private SSH wrapper, or by setup.py with a Fusion host.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
guest=${1:?expected an SSH target}
wrapper=${2:-}
[[ ${T3OS_HERDR-0} == [01] && ${T3OS_T3CODE-1} == [01] ]] || exit 1
box() { PATH="${wrapper:+$wrapper:}$PATH" ssh -o ForwardAgent=no -o BatchMode=yes -o ConnectTimeout=10 "$guest" "$@"; }

echo "== provision"
if [[ -n $wrapper ]]; then box 'sudo -n true'; fi
box 'test "$(uname -m)" = aarch64 && test ! -e /etc/t3os && mkdir t3os'
COPYFILE_DISABLE=1 tar -C "$root" -cf - vm/provision.sh VERSION bin/t3os-doctor stick/root stick/install-linux-user.sh \
  README.md UPDATING.md docs/guide.txt docs/daily-use.md docs/security.md |
  box 'tar -xf - -C t3os'
flags="T3OS_HERDR=${T3OS_HERDR-0} T3OS_T3CODE=${T3OS_T3CODE-1}"
if [[ -n $wrapper ]]; then
  box "sudo -n $flags bash t3os/vm/provision.sh"
else
  # Fusion's regular Ubuntu login may need an interactive sudo password.
  ssh -t -o ForwardAgent=no -o BatchMode=yes "$guest" "sudo $flags bash t3os/vm/provision.sh"
fi
# The provisioner has now installed the guest's passwordless sudo rule.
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
  if [[ -n $wrapper ]] && [[ $(limactl list --format '{{.Status}}' t3os) == Stopped ]]; then
    limactl start --tty=false t3os
  fi
  status=$(box "sed -n 's/^  t3os: //p' /etc/issue.d/t3os.issue" 2>/dev/null || true)
  [[ -z $status || $status == "$last" ]] || echo "$status"
  last=${status:-$last}
  sleep 15
done

echo "== agent screens and smoke test"
box 'timeout 300 systemctl --user is-system-running --wait || systemctl --user --failed --no-legend'
PATH="${wrapper:+$wrapper:}$PATH" "$root/stick/desktop.sh" "$guest"
box 'python3 -I -' <"$root/tests/arm64_vm_smoke.py"
