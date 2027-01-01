# Daily use

Run commands from the computer you use to reach the box unless a step says
otherwise. Run `bin/` and `stick/` commands from the fork checkout.

## Give it work

Use your key-only SSH alias wherever the examples say `t3os`. On a Lima host
use `lima-t3os`. Check `ssh t3os hostname` before connecting. Keep projects
under `~/Code` on the box. Sign in there to each provider you use, for example
`ssh -t t3os claude auth login` or `ssh -t t3os codex login --device-auth`.
Keep links and codes private. Review the herdr SessionStart hook if Codex asks.

**Herdr Desktop** uses its own runtime and sessions. Run `hc machine ls`
on your client. If the box is missing, run `hc machine add t3os` and review
the prompt to copy `hc` to the box. Select the machine in the app. Agents
from the terminal UI stay in that UI.

For **Herdr TUI** and **T3 Code**, run `ssh t3os t3os doctor --json`. Look under `checks` for `jobs.herdr`
and `jobs.t3-local`. Enabled tools should show `ok` and disabled tools `-`.
**Check herdr before attaching.** If the user service is down, a client can
start a separate server. See [herdr recovery](#herdr-recovery) below.

| Task | Herdr TUI | T3 Code |
|---|---|---|
| Connect | [Install the client](https://herdr.dev/tui/docs/install/) on your computer. Run `herdr machine add t3os` once, then `herdr --remote t3os`. Cancel any unexpected remote install prompt. | In the desktop app, open **Settings → Environments → Add environment → SSH**. Enter the alias `t3os`, leaving username and port blank. |
| Start work | In a remote pane, change to the project and run `claude` or `codex`. | Choose **New thread**, pick the box and choose a project or **No project**. |
| Disconnect | Press Ctrl+B, then `q`. Panes keep running. Reattach with `herdr --remote t3os`. | Close the client and reopen the thread later. Leave the box's service running. |
| View a dev server | Use the SSH tunnel below. | Open **Servers** in the thread or use the same tunnel. |
| Update manually | `ssh -t t3os herdr update` updates the box. Update your local client separately. | Use **Update** or `ssh -t t3os t3 update`. Let active turns finish first. |

**SSH and tmux only** — Run `ssh -t t3os 'tmux new -As work'`. Start
`claude` or `codex` in the session. Press Ctrl+B then `d` to detach and
repeat the SSH command to reconnect.

**Development ports** — For a server on the box's loopback port 3000, run
`ssh -N -L 127.0.0.1:3000:127.0.0.1:3000 t3os` on your computer. Open
<http://127.0.0.1:3000> there. Ctrl+C closes the tunnel. Neither the tunnel
nor herdr requires a new public port.

### Claude Code hooks after sign-in

After signing in, start `claude` in a terminal on the box and open `/status`.
Look for `(file)` under **Setting sources**. If Claude lists `(remote)` there
and `(file)` under **Skipped sources**, your organization's
[managed settings](https://code.claude.com/docs/en/managed-settings#how-claude-code-combines-managed-sources)
take precedence over the box's hooks. Ask your administrator to review
them. The `screen.agent-shell` check in `t3os doctor` can still pass because
it checks the local configuration.

Claude Code 2.1.358 can omit both t3os hooks from `/hooks` even when they
run. To verify execution, run `log=$(mktemp)` and then
`claude --debug-file "$log"` on the box. Exit Claude and check the log
locally for **SessionStart** entries with status 0 for `agent-shell.sh`
(private screen setup), `t3os update --notice` and, if enabled,
`herdr-agent-state.sh`. Keep the log private and delete it with `rm "$log"`.

### herdr recovery

Check `systemctl --user status t3os-herdr.service` on the box. If it is
inactive, check `herdr status server --json`. If `running` is true, a separate
server may already own live agents. Leave it alone until the owner can save
their work and arrange a shutdown. If no server is running, start the managed
one with `systemctl --user start t3os-herdr.service` and recheck the doctor.
Never launch `herdr server` from an agent shell.

`herdr update` normally replaces the binary and leaves the running server
alone. To use new server features, save work and wait for all agents to
finish. **Restarting the service ends every running agent in it.** Only then,
from a separate SSH session, run `systemctl --user restart t3os-herdr.service`.

After a reboot, reconnect to check that Claude Code and Codex resumed their
conversations. Some sessions need a client to attach. In our 0.9.5 trial both
resumed before attachment. Running commands are lost. Put unattended jobs
that must start again at boot in their own enabled services. Pane status
comes from screen text and can be wrong, even at a prompt. Check the pane
before acting on it.

#### If the box runs out of memory

**Leave a running herdr server alone.** With `OOMPolicy=continue`, systemd
lets the rest of the service keep running after a kill. The kernel can
still kill more than one process. A shell command can keep writing output
after the agent that started it dies.

1. Look for `Killed` and a return to the shell prompt in the affected pane.
   In a separate SSH session on the box, check which processes the kernel
   killed at that time and which are still running.

   ```sh
   sudo journalctl -k -b -g 'Killed process'
   ps -u "$USER" -o pid,ppid,tty,comm --forest
   systemctl --user show t3os-herdr.service -p MainPID -p NRestarts
   ```

2. If only a tool died and the agent still responds, keep that session.
   If the agent died, wait for memory pressure to ease. In that pane,
   return to the project directory and run `claude --resume` or `codex resume`.
   Choose the interrupted conversation. For the most recent Claude session
   in that directory, `claude --continue` also works.
3. Find the last command in the conversation. Before retrying, check whether
   it's still running and what it already changed. Inspect its output files,
   `git status` and any external effects. Retry only unfinished work.
4. Check that the other agent still responds. Repeat the `systemctl` check
   above and confirm that the server PID and restart count stayed the same.

### Add a tool later

On a box installed from this fork with the tool settings, enable a missing
tool without rebuilding the stick or VM. Keep a backup and note a project
file you can check afterward. **This reboots the box and interrupts all work.**
Save work and get the owner's approval first. Use a separate SSH session
as the main user.

1. On the box, run `sudoedit /etc/t3os/settings`. Change just the disabled
   line to `T3OS_HERDR=1` or `T3OS_T3CODE=1`. Leave the other tool enabled
   if you want both. If these settings are absent, stop and check the build.
   T3 Code starts with LAN access and pairing enabled.
2. On the box, run the following once. Removing only the completion marker
   lets first boot install the new tool and retry any other incomplete steps.
   Keep all individual `*.done` files. The existing projects stay in place.

   ```sh
   sudo rm /var/lib/t3os/done && sudo systemctl start t3os-firstboot
   ```

3. Follow `sudo journalctl -fu t3os-firstboot` until SSH disconnects. Wait
   for the reboot. Reconnect, check the file you noted and run `t3os doctor --json`.
   Check the new tool and the original one as above, plus `tools.agent-updates`.
   If installation failed, read `/var/lib/t3os/herdr.log` or
   `/var/lib/t3os/t3code.log` before retrying. Connect using the table above.

### T3 Code settings

- **Link computers:** open **Settings → Environments → Linked environments → Link**
  so agents on one computer can send work to the other (one-way unless you tick
  **Also link … back**).
- **Copy settings:** to change only the PC, pick it under **Applying settings for …**
  at the top of Settings. To copy a value to every connected computer, choose
  **All environments**, open the layers icon next to a differing setting, and click
  **Apply to all** (offline computers keep their values).
- **More providers:** open **Settings → Providers**, choose the PC, turn on a provider
  such as Antigravity, install it there if missing, and click **Sign in**.
- **Skills:** copy your skills from `~/.claude/skills`, `~/.codex/skills`, or
  `~/.agents/skills` to the PC after checking them for passwords and local paths.

## Watch an agent

An agent gets a private screen when it first needs one. It goes away 30
minutes after the session ends. There is also one main screen that is always there.

With Tailscale, open `vnc://t3os:5999` in a VNC viewer. A Mac has one: in Finder,
choose **Go → Connect to Server**. Without Tailscale, run
`ssh -L 5999:localhost:5999 t3os` and open `vnc://localhost:5999`.

The password is in `~/.config/t3os/vnc-password` on the computer that you used for
the setup.

- Click **t3os** in the bar at the bottom, or press Super+A, and choose a screen. It
  opens for watching only.
- To use the mouse and keyboard there, press F8 (on a Mac, fn+F8), choose **Options**,
  then **Input**, turn off **View only**, and choose **OK**. To go back, press F8 and
  choose **Disconnect**. If F8 opens the menu of your own viewer, such as TigerVNC,
  choose **Send F8** in it first.
- You can also open a screen directly: `vnc://t3os:5911` is screen 1,
  `vnc://t3os:5912` is screen 2.
- Chrome on screen 1 saves downloads in `~/Downloads/screen-1/`, and so on. The files stay
  after the screen closes.
- For your own picture on all screens, save it on the PC as
  `~/.config/t3os/wallpaper.png`. New screens use it. For the main screen, also run
  `systemctl --user restart t3os-panel`.

## Updates

The hourly timer updates Claude Code and Codex only. Update herdr and T3 Code
manually. Ubuntu security fixes, Chrome, the GitHub CLI and Tailscale update
each day. Running agents keep their version until they end, and an open
Chrome keeps its version until it closes. An
update of Tailscale restarts it. This can end an SSH session over Tailscale, so use
`tmux` for work that must go on.

A new Linux kernel starts at the next restart. The PC never restarts for an update, so
restart it now and then. It waits for a restart if
`ssh t3os ls /var/run/reboot-required` finds a file.

You update these:

| What | How |
|---|---|
| herdr | `ssh -t t3os herdr update`. Read [herdr recovery](#herdr-recovery) before restarting the server. |
| T3 Code | The **Update** button in T3 Code, or `ssh -t t3os t3 update` |
| Other Ubuntu fixes | `ssh -t t3os 'sudo apt update && sudo apt full-upgrade'` |
| t3os itself | Run `ssh t3os t3os update` for instructions specific to the installation. |

This fork has no release channel. Review a fresh checkout of
[the fork](https://github.com/farmisen/t3os) before replacing a guest or building
a stick. An upstream release can remove the fork's features.

- **USB PC** — Follow [the backup and reinstall steps](../UPDATING.md), also
  available offline with `t3os guide update`. The installer erases the target disk.
- **ARM64 VM** — [Test a fresh VM](../vm/README.md#trying-a-newer-t3os-build)
  while keeping the old guest intact.

`t3os info` shows the version and any previous updates recorded in
`/var/lib/t3os/history.jsonl`.

## Restart or turn off

```sh
ssh t3os sudo reboot
ssh t3os sudo poweroff
```

A short press on the power button does nothing. In a VM it turns t3os off, so that
the host can stop the VM cleanly. Enabled agent services start again after a restart.

After a power cut the PC [may stay off](../README.md#the-pc-stays-off-after-a-power-cut).

## Which version it runs

On a USB installation, the login screen shows the version and Git commit,
for example `t3os Alpha Release 0.0.1 (a9ff2c4)`. To look up the commit, add
it to `https://github.com/farmisen/t3os/commit/`. The ARM64 VM records a local
build without a commit. Keep track of the checkout you used on your Mac.

```sh
ssh t3os cat /var/lib/t3os/history.jsonl
```

The first line says what the PC was installed from, and the last line what it runs
now. The file stays on the PC.

## The `t3os` command

Your agents use it, and you can too: `ssh t3os t3os info`.

| Command | Does |
|---|---|
| `t3os info` | Installed version, update history and hardware |
| `t3os guide agents` | Connect, detach, forward ports, update or add a tool later |
| `t3os guide catches` | [Known catches](../README.md#known-catches) from the installed checkout, available offline |
| `t3os feedback --help` | Prepare a [local draft](security.md#what-t3os-sends) for a public issue. You submit it on GitHub |
| `t3os update` | How to try a newer checkout of the fork |
| `t3os doctor` | The check below, on the PC itself |

The command prints and records. It never changes the system by itself.

## Check the PC

```sh
bin/t3os-doctor t3os
```

The doctor changes nothing on the PC. It prints a line for each problem. Look at each
line with `FAIL`. Some lines with `WARN`
[are normal](../README.md#the-doctor-prints-warnings-on-a-healthy-pc).

## When something is wrong

First read [Known catches](../README.md#known-catches), or give that link to your
agent. It has the problems with hardware, the kernel, Tailscale and T3 Connect.

**The screen says `dev tools incomplete` or `incomplete, ... failed`.** A website was
blocked or down. The rest is installed. This runs the failed steps again. It restarts the
PC at the end, so let your agents finish first:

```sh
ssh t3os 'sudo rm -f /var/lib/t3os/done /var/lib/t3os/tools.done && sudo systemctl start t3os-firstboot'
```

**First boot stops at a step.** It tries again every 20 seconds. Read the log:

```sh
ssh t3os 'tail -n 20 /var/lib/t3os/*.log'
```

**The screen says `Tailscale not joined`.** The key on the stick was wrong, too old or
used before. On your own network, run this and open the link. The second command shares
the agent screens on your tailnet:

```sh
ssh -t t3os 'sudo tailscale up --operator=$USER'
stick/desktop.sh t3os
```

**The PC does not answer.** Look at its screen. It shows its address and an error,
if there is one. On your own network, try `ssh -o HostName=t3os.local t3os`.
`stick/find.sh` searches your network for the PC. You cannot log in at its own
keyboard, unless you set `T3OS_PASSWORD_HASH`
[before the install](../stick/README.md#settings).

**You have a new Wi-Fi network or password.** Connect Ethernet and open the Wi-Fi
file with `ssh -t t3os sudo nano /etc/t3os/wifi.yaml`. It must look like this, with
the same spaces at the start of each line. Then run
`ssh t3os sudo chmod 600 /etc/t3os/wifi.yaml` and restart the PC.

```yaml
      access-points:
        "Home Network":
          password: "your password"
```

**The disk gets full.** Agents keep large files in `~/.cache`, and nothing deletes
them. `ssh t3os 'du -sh ~/.cache/* | sort -h | tail'` shows the largest folders.

**The memory gets full with T3 Code.** T3 Code limits its agents, but the kernel can still stop T3
Code itself. To protect it, run `ssh t3os t3 service protect --yes` and then
`ssh t3os t3 service restart`.

**No agent can open a screen.** This closes the open agent screens and starts the
service again:

```sh
ssh t3os systemctl --user restart t3os-spaced
```

## Change the name of the PC

Run this on the PC. SSH over Tailscale stops for a moment.

```sh
new=my-pc
sudo sed -i "s/^127\.0\.1\.1 .*/127.0.1.1 $new/" /etc/hosts
sudo hostnamectl set-hostname "$new"
sudo sed -i "s/^\(  t3os: .*ssh [^@]*@\)[^ ]*/\1$new/" /etc/issue.d/t3os.issue
sudo tailscale set --hostname=
sudo systemctl restart avahi-daemon tailscaled
```

A name that you set in the Tailscale admin console wins. Change the name in your
`~/.ssh/config` too.

## Remove t3os

There is no uninstall. You install another system over it.

1. Push your work to Git, and copy other files from the PC.
2. Do the steps in [If you lose the PC or the stick](security.md#if-you-lose-the-pc-or-the-stick).
   They remove its keys and logins from your accounts.
3. Start the installer of another system, such as Windows or Ubuntu, and let it
   erase the disk.
4. On your own computer, delete `~/t3os`, `~/.config/t3os` and the `Host t3os`
   part of `~/.ssh/config`. Keep them if you have another t3os PC.
5. Write over the USB drive.
