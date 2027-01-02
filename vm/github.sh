#!/usr/bin/env bash
# Run in the guest over an interactive SSH connection from vm/setup.py.
set -euo pipefail
export GH_HOST=github.com

login() {
  echo "Follow the browser prompt. Let gh generate and upload a VM key if needed."
  echo "Keep the code and key passphrase private."
  gh auth login --hostname github.com --git-protocol ssh --web
}

check_ssh() {
  account=$(gh api user --jq .login) || exit 1
  echo "Checking GitHub SSH access for $account."
  if ! ssh-keygen -F github.com >/dev/null 2>&1; then
    echo "Before accepting a GitHub host key, compare it with https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints"
  fi
  # GitHub exits 1 on success. Keep the verbose output private and use the
  # accepted key fingerprint, which may differ from ~/.ssh/id_ed25519.pub.
  reply=$(ssh -vT -S none -o ConnectTimeout=10 git@github.com 2>&1) || true
  if [[ $reply == *"Hi $account! You've successfully authenticated"* ]]; then
    fingerprint=$(sed -n '/Server accepts key:/s/.*\(SHA256:[^ ]*\).*/\1/p' <<<"$reply" | tail -1)
    echo "GitHub SSH verified for $account."
    if [[ -n $fingerprint ]]; then echo "SSH key $fingerprint"; fi
    return 0
  fi
  if [[ $reply == *"successfully authenticated"* ]]; then
    echo "SSH authenticated a different account. Check your VM's GitHub key before cloning." >&2
    exit 1
  fi
  echo "GitHub SSH failed. Run ssh -T git@github.com inside the VM to check the connection." >&2
  [[ $reply == *"Permission denied (publickey"* ]] || exit 1
  return 1
}

if gh auth status --hostname github.com >/dev/null 2>&1; then
  if ! check_ssh; then
    read -r -p "Run GitHub login again to generate or upload an SSH key? [y/N] " answer
    [[ $answer == [yY] ]] || exit 1
    login
    check_ssh
  fi
else
  login
  check_ssh
fi

for field in name email; do
  if ! git config --global --get "user.$field" >/dev/null; then
    read -r -p "Git commit $field for this VM (Enter to skip) > " value
    if [[ -n $value ]]; then git config --global "user.$field" "$value"; fi
  fi
done

read -r -p "GitHub repository to clone as OWNER/REPO (Enter to skip) > " repo
[[ -n $repo ]] || exit 0
repo=${repo%.git}
if [[ ! $repo =~ ^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+$ || $repo == */. || $repo == */.. ]]; then
  echo "Expected OWNER/REPO on github.com." >&2
  exit 1
fi
dest="$HOME/Code/${repo#*/}"
if [[ -e $dest || -L $dest ]]; then
  echo "Leaving existing path unchanged: $dest"
  exit 0
fi
mkdir -p "$HOME/Code"
echo "Cloning $repo into $dest"
remote="git@github.com:$repo.git"
if ! result=$(git clone -- "$remote" "$dest" 2>&1); then
  echo "$result" >&2
  [[ $result == *"SAML SSO"* ]] || exit 1
  org=${repo%/*}
  echo "Open https://github.com/settings/keys and find the VM's SSH key $fingerprint."
  echo "Choose Configure SSO, then Authorize for $org."
  echo "If the organization is missing, sign in at https://github.com/orgs/$org/sso first."
  read -r -p "Retry the clone after authorization? [y/N] " answer
  [[ $answer == [yY] ]] || exit 1
  git clone -- "$remote" "$dest"
fi
echo "Project ready at $dest"
