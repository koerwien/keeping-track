# keeping-track

A localhost-only, single-user web app for tracking tasks and projects.

The data is plain text, nothing else: **one flat `nodes/` folder of
`.txt` files — the filesystem is the database, the prose is the tree.**
A node's lines starting with `- ` declare its children, in order; a
child's filename carries its whole ancestry (`learn-rust_build a CLI.txt`
hangs below `learn-rust.txt`). A `_` in a name is doubled in its
filename; stems without an unescaped `_` are roots, and there may be
any number of them. No folders, no indexes, no formats beyond that. The app is just a lens over it.

The repo holds the app; `nodes/` is gitignored — the data lives on
disk. A forest may be its own git repo with an optional remote, but
`settings.json` stays local.

Status: **V1 implemented** — the model lives in [DESIGN.md](DESIGN.md).

Pinned notes are a per-forest local jump list (`★` / `P`), shown first
on home; pinning is separate from `status` and doesn’t change note files.

## From clone to running app

    git clone <repo-url> keeping-track
    cd keeping-track
    bin/kt                  # macOS / Linux / WSL / Git Bash
    bin\kt.cmd              # Windows CMD / PowerShell

That's it. `bin/kt.py` is the cross-platform launcher; `bin/kt` and
`bin/kt.cmd` are thin shims around it. It links the command into your
own directory (`~/.local/bin/kt` on Unix, `%USERPROFILE%\.local\bin\kt.cmd`
on Windows — so bare `kt` works from anywhere), creates the backend
virtualenv and installs the Python dependencies, installs the frontend
dependencies, builds the SPA when stale, starts the server, and opens
http://127.0.0.1:8321 in your browser. Every later `kt` skips whatever
is already done.

If this clone replaces an older checkout, run `init` first instead:

    init                    # Windows CMD / PowerShell
    ./init                  # macOS / Linux / WSL / Git Bash

It stops any running server, removes `kt` shims, the user-PATH entry, the
PowerShell function and the log left by *every* previous checkout, then
relinks this clone, creates a **launch icon**, and runs `bin/kt`. Plain
`kt` never overwrites a shim that points somewhere else, so `init` is
what makes a fresh clone really fresh. Arguments pass through, e.g.
`init status`.

The launch icon runs `kt` (start + open browser): a
`keeping-track.desktop` on your Linux desktop, a `keeping-track.lnk` on
Windows, or a `keeping-track.app` on macOS. The bundled favicon is used
where the platform supports it — macOS gets a real `.icns` built from it
(`bin/keeping-track.icns`), so Finder, Spotlight and the Dock show the
keeping-track icon. Drag the app into the Dock for quick access. It never
overwrites an existing
`keeping-track` icon; `KT_NO_LAUNCH_ICON=1` skips creation; a re-run of
`init` removes the generated icon before recreating it. Because the
clone lives in `~/Documents`, macOS protects the launch: the first click
asks to allow access to your Documents folder — allow it once (or grant
the app Full Disk Access). A denied prompt sticks — macOS never asks
again; `tccutil reset All local.keeping-track` wipes the records so the
prompt returns. A failed launch now pops a dialog instead of dying
silently; the reason is at the end of the server log (`kt-server.log`
in the temp folder). `kt` still needs
Python/Node on `PATH`, and the server still must be started once per
machine reboot — the icon just does that for you. On Windows the
persistent `python -m keeping_track` console minimizes itself with
`GetConsoleWindow` + `ShowWindow(SW_MINIMIZE)`; no `pythonw.exe`, no
`CREATE_NO_WINDOW`, no child processes, so nothing flickers.

Prerequisites: Python 3.10+ and Node 18+ (with npm), both on PATH.
Data lives in `nodes/` — plain text files, created on first use.

On Linux/WSL systems whose Python lacks `ensurepip`, `kt` bootstraps pip
into the virtualenv from PyPA. Without a browser opener (`xdg-open` or
`wslview`), it still starts the server — open the URL yourself, or use
`KT_NO_OPEN=1 kt` to skip the browser attempt. On Linux, `kt` adds
`~/.local/bin` to PATH for itself and adds the same export once to your
shell startup file (`~/.bashrc` for bash, `~/.zshrc` for zsh). If that
directory wasn't on PATH already, it also links into a writable
directory that was, so bare `kt` works in the current terminal without
a restart.

On Windows the launcher adds `%USERPROFILE%\.local\bin` to your user
PATH through the registry and also drops a `kt.cmd` into a writable
directory that is already on PATH, so bare `kt` works in the current
CMD/PowerShell window and in new ones. PowerShell also gets a `kt`
function in its profile, so bare `kt` there calls Python directly and
avoids `cmd.exe` — no UNC-directory warning when your prompt sits in a
`\\wsl.localhost` path. In CMD that warning is Windows itself refusing a
UNC current directory; it is harmless. Port checks use `netstat` and
`taskkill`; no Unix tools are needed.

The link into your own directory — `~/.local/bin/kt` or
`%USERPROFILE%\.local\bin\kt.cmd`, pointing at the repo's launcher —
is ensured on every run: created if missing, silent when already correct.
`kt link` (re)creates it explicitly; a shim pointing at another checkout
is left alone, which is why `init` exists.

    init        # clean older installs, relink, then run the launcher
    kt          # install anything missing, build if stale, start, open
    kt stop     # stop (kills only the app's listener)
    kt restart
    kt status
    kt link     # (re)create the ~/.local/bin/kt link

Every start mints a fresh instance token — remembered in
`settings.json` and reported by the app at `/api/home`. If a
later start finds the port held by an instance reporting a different
token — a zombie left over from a deleted clone — it shuts the zombie
down and takes the port. Anything else squatting on 8321 is refused,
not killed: taking the port by force is what `kt stop` is for.

## Manual setup (for development)

The convenient way — the launcher links itself into your own directory
(`~/.local/bin/kt` → this repo's `bin/kt`, or `%USERPROFILE%\.local\bin\kt.cmd`
→ `bin\kt.py` on Windows) on first run, then a single command works from
anywhere:

    kt          # start if needed, then open the app in the browser
    kt stop     # stop (kills only the app's listener)
    kt restart
    kt status

Under the hood (or without the launcher):

Backend (Python 3.10+):

    cd backend
    python3 -m venv .venv
    .venv/bin/pip install -e '.[dev]'
    .venv/bin/pytest                    # tests — pure filesystem logic
    .venv/bin/python -m keeping_track   # http://127.0.0.1:8321

On Windows use `.venv\Scripts\pip`, `.venv\Scripts\pytest` and
`.venv\Scripts\python` in those commands.

Frontend (Node 18+):

    cd frontend
    npm install
    npm run dev                         # http://localhost:5173, proxies /api
    npm run build                       # dist/ → served by the backend

The built app is one uvicorn process on http://127.0.0.1:8321 serving the
SPA, the REST API, and the WebSocket push — localhost only, no auth.
The port is a quiet corner of the registered range (8321), overridable
with `KT_PORT`.
App state (the forests list, each forest with its own last position,
view preferences and session state, and optional git remote, plus the
launcher's instance token) sits in `settings.json`: gitignored,
disposable, per-machine.

A forest can also be its own git repo with a remote, configured in
settings. The notes and `.gitattributes` are versioned there;
`settings.json` never is. **⇅ sync now** makes one commit for the
current batch, rebases on the remote and pushes. With `auto_sync` on,
the same sync also runs quietly after edits settle, after the last tab
closes, and on shutdown. Remote changes are pulled on startup; a dirty
forest is skipped and a conflict stops with a loud error instead of
overwriting notes. A read-only fetch runs in the background every few
minutes, so settings can show how many commits the remote has that this
forest does not.
