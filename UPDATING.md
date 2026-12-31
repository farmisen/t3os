# Refresh a USB installation of this fork

Review a fresh checkout of https://github.com/farmisen/t3os before you install.
This fork has no release channel. Applying an upstream release can remove fork
features. Ubuntu security updates and hourly Claude Code and Codex updates continue
independently.

For an ARM64 VM, keep the current guest and follow [Trying a newer t3os build](vm/README.md#trying-a-newer-t3os-build).

## Before you install

1. Run `t3os info` on the old PC and save the installed commit and any local changes.
   On the computer you use to build the stick, clone the fork into a new directory
   with `git clone https://github.com/farmisen/t3os t3os-refresh`. Review the changes
   since that commit and the install scripts. They will run with root access.
2. Push your branches. Back up uncommitted work, local data, agent and T3 Code
   state, SSH keys and custom settings to secure storage off the PC. Stop work
   before the final copy. Test that you can restore the backup.
3. **Get the owner's permission before erasing anything.** The USB installer
   erases the target disk. Prefer a spare empty disk so you can keep the original
   intact. Disconnect all other disks, including the backup.

## Install and verify

On the build computer, run `cd t3os-refresh`. Use the tools listed in step 1 of
the manual guide and skip the clone you already made. Start at
[Write the settings](docs/setup-by-hand.md#2-write-the-settings).
Review your existing build settings before building and flashing the stick.

After first boot, verify SSH access and the new commit with `t3os info`.
Restore projects and selected settings, sign in again as needed and run
`t3os doctor`. Check your work and agents before retiring the old disk or backup.
