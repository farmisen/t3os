#!/bin/bash
# First boot runs this as the main user. Keep the current binary until the
# whole download has passed the checksum check, even on a retry.
set -euo pipefail
version=0.9.5
arch=$(uname -m)
case $arch in
  aarch64) sha=17d7536f2da50859523680ef279dffcac8e4a235f4e46fe8da6c2ec44141897c ;;
  x86_64)  sha=14d9e8bc8b4a9e0118d77c32266f76d461f09b40342eb23752960bd89f59929d ;;
  *) echo "herdr: unsupported architecture $arch" >&2; exit 1 ;;
esac

bin=$HOME/.local/bin
mkdir -p "$bin" "$HOME/.claude" "$HOME/.codex"
if [[ ! -x $bin/herdr ]] || ! echo "$sha  $bin/herdr" | sha256sum -c - >/dev/null 2>&1; then
  file=$(mktemp "$bin/.herdr.XXXXXXXX")
  trap 'rm -f "$file"' EXIT
  curl -q -fsSL --max-time 180 -o "$file" \
    "https://github.com/herdrdev/herdr/releases/download/v$version/herdr-linux-$arch"
  echo "$sha  $file" | sha256sum -c -
  chmod 755 "$file"
  mv -fT "$file" "$bin/herdr"
fi

"$bin/herdr" integration install claude
"$bin/herdr" integration install codex
systemctl --user daemon-reload
systemctl --user enable --now t3os-herdr.service
systemctl --user is-active --quiet t3os-herdr.service
