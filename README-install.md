# Install and set up Codex Status Monitor TUI (step by step)

This guide is for someone who has never used a terminal. Follow the steps in order. Every step is one command to copy and paste.
It describes release **v0.5.0**. For what the program can do in detail, see [README.md](README.md).

## Optional account profiles

No second account is needed. The existing single-profile installation keeps working.
See [Independent account profiles](README.md#independent-account-profiles-v050) to configure
separate pre-existing native homes later. Use `cust-codex-status --list-profiles`, then
`cust-codex-status --profile NAME --web` or `./install.sh --profile NAME` as needed.

## What it is

Codex Status Monitor is a small program that shows you what [OpenAI Codex](https://developers.openai.com/codex) is doing on your Mac.
It lists your Codex chats (Codex calls them "threads"), how full each chat's memory ("context window") is, how much of your rate limit is
used, and gives every chat a colour badge: **OK** (fine), **AMBER** (look soon) or **RED** (needs you now).

It is **read-only**. It only reads files Codex already keeps in the `~/.codex` folder on your Mac. It sends nothing over the internet and
uses no model tokens. It never opens your sign-in file for secrets. The only thing it ever writes is your clipboard, when you ask it to
copy a command.

What you will see: a full-screen text window inside Terminal with a strip of six small tiles at the top, your rate limits, and one box per
running Codex chat. You move with the arrow keys. A bar of key hints sits at the bottom.

## What you need

| You need | Why | How to check |
|---|---|---|
| A **Mac** | The program uses macOS tools (`ps`, `pbcopy`). Windows and Linux are not supported. | Apple menu, About This Mac |
| **Terminal** | The program runs in it. It is already on your Mac. | See below |
| **Python 3.9 or newer** | The program is written in Python. It needs nothing else to be installed. | `python3 --version` |
| **git** (or a zip download) | To fetch the program. You can skip git and download a zip instead. | `git --version` |
| **Codex**, installed and signed in | The program reads Codex's files. | `codex --version` |

**Open Terminal:** press `Command` + `Space`, type `Terminal`, press `Return`. A window with a blinking cursor opens. You type a command
there and press `Return` to run it. Everything in a grey box below is a command: copy it, paste it into Terminal, press `Return`.

**If something is missing:**
- No Python, or no git: the first time you run `python3 --version` or `git --version`, a Mac without them shows a window asking to install
  the "command line developer tools". Click **Install**, wait until it finishes (a few minutes), then run the command again.
- No Codex: the program still installs and starts, but it has nothing to show. Install and sign in to Codex first (the Codex app, the
  command-line tool or the editor extension; see [developers.openai.com/codex](https://developers.openai.com/codex)), and use it at least
  once, then come back.

### Check your Python version

```sh
python3 --version
```

You should see something like `Python 3.9.6` or `Python 3.13.1`. The first number must be 3, and the second number 9 or higher.
If it says 3.8 or lower, see [Troubleshooting](#troubleshooting).

## Step 1: Get the program

Choose **option A (git)** or **option B (zip)**. You do not need both.

### Option A: with git

1. Go to your home folder (the folder with your name, where Documents and Downloads live):

   ```sh
   cd ~
   ```

2. Download exactly release v0.5.0:

   ```sh
   git clone --branch v0.5.0 https://github.com/utvatsa/codex-status-monitor-tui.git
   ```

   You should see lines ending in `done.`. Git may print a long note about a "detached HEAD". That is normal: it means you have a fixed
   release, not the work in progress.

3. Go into the new folder:

   ```sh
   cd codex-status-monitor-tui
   ```

### Option B: download the zip

1. In your web browser open the Releases page: <https://github.com/utvatsa/codex-status-monitor-tui/releases>
2. Find **v0.5.0** and, under it, click **Source code (zip)**. The file goes to your Downloads folder.
3. Open Downloads in Finder and double-click the zip. A folder named `codex-status-monitor-tui-0.5.0` appears.
4. In Terminal, move that folder to your home folder so it does not get cleaned up with old downloads:

   ```sh
   mv ~/Downloads/codex-status-monitor-tui-0.5.0 ~/
   ```

5. Go into it:

   ```sh
   cd ~/codex-status-monitor-tui-0.5.0
   ```

**Important:** the installer in step 2 does not copy the program. It points to this folder. After you install, **do not move, rename or
delete this folder**. If you do, the command stops working (see [Update](#update) and [Uninstall](#uninstall)).

## Step 2: Install

1. First do a practice run. It changes nothing and only shows what would happen:

   ```sh
   ./install.sh --dry-run
   ```

   You should see three lines starting with `would link`, then `dry run: nothing changed`.
   If it says `Python 3.9 or newer is required`, fix Python first (see [Troubleshooting](#troubleshooting)).

   **Known quirk in v0.2.0:** if you instead see `note: ~/.local/bin is not on your PATH` followed by `cust: unbound variable`, nothing is
   wrong with your Mac. This is a small bug in the script's final message, and it only shows when `~/.local/bin` is not yet on your PATH
   (see below). Nothing was changed. Do the [PATH step](#make-sure-the-command-is-found) first, then come back to this step.

2. Now install for real:

   ```sh
   ./install.sh
   ```

   You should see three lines starting with `linked`, then something like:

   ```
   installed: cust-codex-status 0.5.0
   try:       cust-codex-status          (or cust-codex-status -t for the full-screen view)
   web view:  cust-codex-status --web    (on; ./install.sh --no-web turns it off)
   remove:    <the folder>/uninstall.sh
   ```

What the installer did, in plain words: it made **three shortcuts** (symlinks) and nothing else. It installed no packages, copied no files
and edited none of your settings files. It registers nothing with Claude.

| Shortcut | What it is for |
|---|---|
| `~/.local/bin/cust-codex-status` | lets you type `cust-codex-status` in Terminal |
| `~/.codex/bin/cust-codex-status` | the path the Codex skill uses |
| `~/.codex/skills/cust-codex-status` | adds the `$cust-codex-status` skill inside Codex |

The installer is safe to run again. It never overwrites a real file; if one is in the way it prints `SKIPPED` and tells you to move it aside.

### Make sure the command is found

`PATH` is the list of folders Terminal searches for commands. The shortcut lives in `~/.local/bin`, and on many Macs that folder is not on
the list yet. Check:

```sh
echo $PATH
```

If you do not see `.local/bin` in the answer, add it. This is the one step you do by hand, because the installer edits none of your
settings files:

```sh
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
```

Then close the Terminal window and open a new one (Terminal reads this file only when it starts). Go back into the program's folder, for
example `cd ~/codex-status-monitor-tui`, and run `./install.sh` again if the install ended with `cust: unbound variable`. Now it finishes
cleanly. Test it:

```sh
cust-codex-status --version
```

You should see `cust-codex-status 0.5.0`.

**If your real install already ended with `cust: unbound variable`:** the three shortcuts were made before the message, so the install
worked. Only the last "installed" lines were skipped. Do the PATH step, open a new Terminal window and test with the command above.

## Step 3: First run

Start the program:

```sh
cust-codex-status
```

Terminal turns into a full-screen dashboard:

- At the top: the header with your plan and how many chats are running, then **six tiles**: THREADS (live chats, with an OK/AMBER/RED
  bar), CACHE HIT, REASONING, CONTEXT HEADROOM (the fullest chat), TOKENS / TURN and RATE LIMIT.
- Below it: your **rate limits** (the 5-hour and the weekly window) as bars. They come from the newest Codex turn on disk, so they can be
  old; Codex's own `/status` shows live numbers.
- Then one box per running Codex chat, with its badge, model, how full its context is, and a ready-made `codex resume ...` command.
- At the bottom: the key hints.

**Keys you need first:**

| Key | What it does |
|---|---|
| Up / Down arrows | move the highlight between chats |
| `Enter` | select the highlighted chat; press `Enter` again to copy its "resume" command to your clipboard |
| `b` or `Esc` | go back one step |
| `m` | show every key |
| `r` | refresh now |
| `q` | **quit** (pressing `Esc` twice also quits) |

If Terminal ever looks stuck, press `Ctrl` + `C`.

**If you see dashes, `?` or "no usage data yet":** the program is working, but it found no running Codex chat or no rate-limit data yet.
Open Codex, send one message, and press `r` here. A chat only counts as "live" while a Codex process is running and has written to its log
recently, so a chat that has sat quiet for a long time can show up as archived.

Other ways to look, if you prefer plain output instead of the full-screen view:

```sh
cust-codex-status --no-tui
```

This prints one report and returns to the prompt.

## Optional extras

### The web view (on by default)

The same dashboard as a web page in your browser, with tiles, bars, copy buttons and several colour themes. It runs only on your own Mac
(address `127.0.0.1`) and nobody else can open it.

```sh
cust-codex-status --web
```

Your browser opens the page. You can also press `w` inside the full-screen view. The page closes itself about a minute after you close the
browser tab. Press `W` (capital) in the full-screen view to stop it sooner, or `Ctrl` + `C` if you started it with `--no-tui`.

To switch the web view off or on again:

```sh
cust-codex-status --set-web off
```

```sh
cust-codex-status --set-web on
```

### The `$cust-codex-status` skill inside Codex

The installer also added a skill. In Codex (command line or editor extension) type `$cust-codex-status`, or pick it from `/skills`, to see
the same status without leaving the chat. Start a new Codex chat after installing so it notices the new skill. If Codex does not pick it
up, its documentation names `~/.agents/skills` as a skill folder; you can add a second shortcut there (replace the folder name with the
real one):

```sh
mkdir -p ~/.agents/skills && ln -s ~/codex-status-monitor-tui/skill/cust-codex-status ~/.agents/skills/cust-codex-status
```

### Other handy options

```sh
cust-codex-status --level 40
```

Less detail (a number from 0 to 100; the default is 75). Use `--level 95` for everything.

```sh
cust-codex-status --help
```

Lists every option.

## Update

When a newer release comes out (say v0.5.0), check the Releases page: <https://github.com/utvatsa/codex-status-monitor-tui/releases>

**If you used git** (the shortcuts keep working, you do not need to install again):

```sh
cd ~/codex-status-monitor-tui
```

```sh
git fetch --tags
```

```sh
git checkout v0.5.0
```

Replace `v0.5.0` with the real new version number. Check it worked with `cust-codex-status --version`.

**If you used the zip:** download and unzip the new release as in option B, go into the new folder, and run `./install.sh`. It moves the
shortcuts to the new folder. Then you can delete the old folder (first run `./uninstall.sh` inside the old folder if you want a clean exit,
then run the new `./install.sh` again).

## Uninstall

1. Go into the program's folder (the one you installed from), for example:

   ```sh
   cd ~/codex-status-monitor-tui
   ```

2. Practice run first. It changes nothing:

   ```sh
   ./uninstall.sh --dry-run
   ```

3. Remove the shortcuts:

   ```sh
   ./uninstall.sh
   ```

   You should see three lines starting with `removed`, then `done`.

The uninstaller removes only the three shortcuts, and only if they point into this folder. It leaves a small settings file
(`~/.config/cust-codex-status/config.json`, which remembers whether the web view is on) and tells you so. If you made the extra
`~/.agents/skills` shortcut above, remove it yourself: `rm ~/.agents/skills/cust-codex-status`. To remove the program fully, afterwards
delete the folder (`rm -r ~/codex-status-monitor-tui`, using the folder's real name) and the settings file if you like. Your Codex files
are never touched.

## Troubleshooting

**1. `command not found: cust-codex-status`.** Terminal does not know where the shortcut is. Do the
[PATH step](#make-sure-the-command-is-found), then open a **new** Terminal window. Until then you can run it by its full path:
`~/.local/bin/cust-codex-status`. Also check that the program's folder was not moved or deleted after installing (a moved folder leaves a
broken shortcut; run `./install.sh` again from the folder's new place).

**2. `cust: unbound variable` at the end of `./install.sh`.** A known small bug in v0.2.0, shown only while `~/.local/bin` is not on your
PATH. The shortcuts are made anyway. Fix the PATH (see above), open a new Terminal window and run `./install.sh` once more.

**3. `error: Python 3.9 or newer is required (found: Python 3.8...)` or `found: none`.** Install the Apple tools with
`xcode-select --install` (click **Install** in the window that opens), or install a newer Python from <https://www.python.org/downloads/>.
Then open a new Terminal window and check `python3 --version` again.

**4. `Permission denied` when running `./install.sh`.** The file lost its "may run" mark (this can happen with some unzip tools). Run it
through bash instead: `bash install.sh`. If the command later says permission denied, run `chmod +x bin/cust-codex-status` once inside the
folder.

**5. `SKIPPED ... exists and is not a symlink`.** A real file or folder with that name is already in the way (for example from an older
hand-made install). The installer never overwrites real files. Move it aside as the message says (for a skill folder, move it out of
`~/.codex/skills` completely, because Codex reads skills by name and two with the same name clash), then run `./install.sh` again.

**6. The screen shows dashes, "no usage data yet" or no chats.** The program works, but Codex has no data yet. Make sure Codex is installed
and signed in, send one message in it, wait a moment and press `r`. Codex keeps its data under `~/.codex`; if you moved it with the
`CODEX_HOME` setting, the program follows that.

**7. The web page does not open, or the address is in use.** Run `cust-codex-status --web --no-open` and open the address it prints by
hand. Another program may hold port 8765; the program tries the next free ports by itself, or choose one with `--port 9000`.

**8. The screen looks garbled, or keys do nothing.** Make the Terminal window larger, then press `Ctrl` + `L` to repaint. As a fallback use
`cust-codex-status --no-tui`.

## Where to get help

Open an issue on the Issues page: <https://github.com/utvatsa/codex-status-monitor-tui/issues>. Say which version you have
(`cust-codex-status --version`), your macOS version, the exact command you ran and the message you saw. Copy the text; do not paste anything
private.
