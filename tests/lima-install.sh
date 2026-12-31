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
  if [[ -S $work/vnc.sock ]]; then
    ssh -F "$work/config" -S "$work/vnc.sock" -O exit lima-t3os || true
  fi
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

# Use a private control socket so cleanup closes only this tunnel. With -f
# and ExitOnForwardFailure, ssh returns only after binding the local port.
echo "== VNC over SSH"
ssh -F "$work/config" -M -S "$work/vnc.sock" -f -N -o BatchMode=yes -o ConnectTimeout=10 \
  -o ExitOnForwardFailure=yes -L 127.0.0.1:15999:127.0.0.1:5999 lima-t3os
python3 -I - <<'PY'
import socket
import sys

with socket.create_connection(("127.0.0.1", 15999), timeout=10) as client, client.makefile("rb") as server:
    if server.read(12) != b"RFB 003.008\n":
        sys.exit("Expected a VNC server on the SSH tunnel")
    client.sendall(b"RFB 003.008\n")
    if server.read(2) != b"\x01\x02":  # one security type, VncAuth
        sys.exit("Expected VNC password authentication only")
print("VNC tunnel reached the guest and requires a password")
PY
