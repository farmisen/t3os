#!/usr/bin/env bash
# Full install test on an Apple silicon Mac with Lima. See vm/README.md.
set -euo pipefail
umask 077
root=$(cd "$(dirname "$0")/.." && pwd)
# Isolate the instance, SSH keys, VNC password and Lima global overrides.
# The short path leaves room for Unix socket names on macOS.
work=$(mktemp -d /tmp/t3os-lima.XXXXXXXX)
export LIMA_HOME="$work/lima" T3OS_HOME="$work/keys"
cleanup() {
  if [[ -d $LIMA_HOME/t3os ]] && ! limactl delete --force t3os; then
    echo "Could not delete the test VM. Inspect LIMA_HOME=$LIMA_HOME" >&2
    exit 1
  fi
  rm -rf "$work"
}
trap cleanup EXIT
"$root/vm/lima.sh"

# Exercise the SSH alias from vm/README.md without touching ~/.ssh/config.
# A new connection (-S none) must work without Lima's existing control socket.
echo "== T3 Code desktop SSH login"
cat >"$work/config" <<EOF_SSH
Host lima-t3os
    ForwardAgent no
    Include "$LIMA_HOME/t3os/ssh.config"
Host *
EOF_SSH
unset SSH_AUTH_SOCK
ssh -F "$work/config" -S none -o BatchMode=yes -o ConnectTimeout=10 lima-t3os \
  'sh -lc "t3 --version && claude --version && codex --version"'
