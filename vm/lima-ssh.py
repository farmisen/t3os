"""Add the default Lima guest to the Mac's SSH config once."""

import os
import tempfile
from pathlib import Path


INCLUDE = "Include ~/.config/t3os/lima-ssh.conf"
ALIAS = """Host lima-t3os
    ForwardAgent no
    Include "~/.lima/t3os/ssh.config"
"""


def install():
    home = Path.home()
    lima = Path(os.environ.get("LIMA_HOME") or home / ".lima")
    if lima != home / ".lima":
        print("Custom LIMA_HOME. See vm/README.md to set up SSH manually.")
        return
    if not (lima / "t3os/ssh.config").is_file():
        raise SystemExit("Missing Lima SSH config. Start the t3os VM first.")

    config = home / ".ssh/config"
    alias = home / ".config/t3os/lima-ssh.conf"
    # Keep the file as the record of first setup even if the user removes the Include.
    if alias.exists() or alias.is_symlink():
        print("Keeping your SSH settings. See vm/README.md to restore the alias.")
        return
    if config.is_symlink() or (config.exists() and not config.is_file()):
        print("SSH config isn't a regular file. See vm/README.md to set up SSH manually.")
        return
    previous = config.read_bytes() if config.exists() else b""
    if any(name in previous.lower() for name in (b"lima-t3os", b"t3os/ssh.config", b"lima-ssh.conf")):
        print("Found an existing t3os SSH entry. Leaving it unchanged.")
        return

    config.parent.mkdir(mode=0o700, exist_ok=True)
    alias.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    header = f"""# Added by t3os for lima-t3os. Keep this before any Host or Match blocks.
# Remove the Include to disable it. Setup won't add it again.
{INCLUDE}

"""
    with tempfile.TemporaryDirectory(dir=config.parent) as tmp:
        updated = Path(tmp) / "config"
        updated.write_bytes(header.encode() + previous)
        with alias.open("x") as f:
            f.write(ALIAS)
        try:
            updated.replace(config)
        except OSError:
            alias.unlink()
            raise
    print("Added lima-t3os to ~/.ssh/config.")


if __name__ == "__main__":
    os.umask(0o077)
    install()
