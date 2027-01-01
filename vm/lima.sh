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
bash "$root/vm/install.sh" lima-t3os "$work/bin"
python3 -I "$root/vm/lima-ssh.py"
