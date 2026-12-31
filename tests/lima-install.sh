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
