#!/usr/bin/env python3
"""kt — the keeping-track launcher: install, build, start, stop, open.

This is the cross-platform core. bin/kt (bash) and bin/kt.cmd (Windows)
are thin shims around it, so the behaviour has one home.
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

try:  # keep progress lines in order when output is piped
    sys.stdout.reconfigure(line_buffering=True)
except (AttributeError, ValueError):
    pass

REPO = Path(__file__).resolve().parent.parent
BACKEND = REPO / "backend"
FRONTEND = REPO / "frontend"
SETTINGS = REPO / "settings.json"
URL = "http://127.0.0.1:8321"
PORT = 8321
LOG = Path(tempfile.gettempdir()) / "kt-server.log"
WINDOWS = os.name == "nt"
VENV = BACKEND / ".venv"
SCRIPTS = "Scripts" if WINDOWS else "bin"
PYTHON = VENV / SCRIPTS / ("python.exe" if WINDOWS else "python")
PIP = VENV / SCRIPTS / ("pip.exe" if WINDOWS else "pip")
USER_BIN = Path.home() / ".local" / "bin"
INITIAL_PATH = os.environ.get("PATH", "")  # the caller's PATH, before any edits


def shim(directory: Path) -> Path:
    return directory / ("kt.cmd" if WINDOWS else "kt")


def is_our_shim(path: Path) -> bool:
    if WINDOWS:
        return path.is_file() and str(REPO / "bin" / "kt.py") in path.read_text(
            encoding="utf-8", errors="replace"
        )
    return path.is_symlink() and Path(os.readlink(path)) == REPO / "bin" / "kt"


def is_kt_shim(path: Path) -> bool:
    """Any shim this launcher ever created, whatever checkout it points to.

    Cleanup must recognize stale links from an older clone as well as our
    own, otherwise a fresh clone keeps being shadowed by the old one.
    """
    if WINDOWS:
        if not path.is_file():
            return False
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False
        return text.startswith("@echo off") and "kt.py" in text and "%*" in text
    if not path.is_symlink():
        return False
    try:
        target = Path(os.readlink(path))
    except OSError:
        return False
    return target.name == "kt" and target.parent.name == "bin"


def install_shim(directory: Path, quiet: bool = False) -> None:
    dest = shim(directory)
    if is_our_shim(dest):
        return
    if dest.exists() or dest.is_symlink():
        return  # never replace somebody else's kt
    directory.mkdir(parents=True, exist_ok=True)
    if WINDOWS:
        dest.write_text(
            "@echo off\r\n"
            f'python "{REPO / "bin" / "kt.py"}" %*\r\n'
            "exit /b %ERRORLEVEL%\r\n",
            encoding="utf-8",
        )
    else:
        dest.symlink_to(REPO / "bin" / "kt")
    if not quiet:
        print(f"linked: {dest} -> {REPO / 'bin' / ('kt.py' if WINDOWS else 'kt')}")


def same_dir(a: str, b: Path) -> bool:
    return os.path.normcase(os.path.realpath(os.path.expandvars(a))) == os.path.normcase(
        os.path.realpath(b)
    )


def ensure_powershell_function() -> None:
    """Skip cmd.exe in PowerShell (it rejects UNC current directories)."""
    definition = (
        "\n# make the kt launcher available as a bare command in PowerShell\n"
        f'function kt {{ & "{sys.executable}" "{REPO / "bin" / "kt.py"}" @args }}\n'
    )
    documents = Path.home() / "Documents"
    for profile in (
        documents / "WindowsPowerShell" / "Microsoft.PowerShell_profile.ps1",
        documents / "PowerShell" / "Microsoft.PowerShell_profile.ps1",
    ):
        if not profile.parent.is_dir():
            continue
        try:
            text = (
                profile.read_text(encoding="utf-8", errors="replace")
                if profile.exists()
                else ""
            )
        except OSError:
            continue
        if "function kt " in text:
            continue
        try:
            with profile.open("a", encoding="utf-8") as f:
                f.write(definition)
        except OSError:
            continue
        print(f"kt: added a PowerShell kt function to {profile}")


def ensure_shell_path() -> None:
    """Make ~/.local/bin permanent for future shells (or user PATH on Windows)."""
    if WINDOWS:
        ensure_powershell_function()
        try:
            import winreg
        except ImportError:
            return
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_WRITE
        ) as key:
            try:
                value, kind = winreg.QueryValueEx(key, "Path")
            except FileNotFoundError:
                value, kind = "", winreg.REG_EXPAND_SZ
            if not any(same_dir(part, USER_BIN) for part in value.split(";")):
                updated = f"{value.rstrip(';')};{USER_BIN}" if value else str(USER_BIN)
                winreg.SetValueEx(key, "Path", 0, kind or winreg.REG_EXPAND_SZ, updated)
                print(f"kt: added {USER_BIN} to the user PATH — new terminals will find kt")
        return
    if sys.platform != "linux":  # macOS has its own shell setup
        return
    shell = os.environ.get("SHELL", "")
    profile = None
    if shell.endswith("/bash"):
        profile = Path.home() / ".bashrc"
    elif shell.endswith("/zsh"):
        profile = Path.home() / ".zshrc"
    if profile is None or not profile.is_file():
        return
    text = profile.read_text(encoding="utf-8", errors="replace")
    if "PATH=" in text and ".local/bin" in text:
        return
    with profile.open("a", encoding="utf-8") as f:
        f.write('\n# make the kt launcher available as a bare command\n'
                'export PATH="$HOME/.local/bin:$PATH"\n')
    print(f"kt: added ~/.local/bin to PATH in {profile} — restart your shell or source it")


def without_user_bin(value: str) -> str:
    """A PATH with the launcher's own bin directory removed."""
    sep = ";" if WINDOWS else os.pathsep
    return sep.join(
        part for part in value.split(sep) if part and not same_dir(part, USER_BIN)
    )


def remove_path_entry() -> None:
    """Undo the user-PATH entry added by ensure_shell_path."""
    if not WINDOWS:
        return
    try:
        import winreg
    except ImportError:
        return
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_WRITE
        ) as key:
            try:
                value, kind = winreg.QueryValueEx(key, "Path")
            except FileNotFoundError:
                return
            updated = without_user_bin(value)
            if updated != value:
                winreg.SetValueEx(key, "Path", 0, kind or winreg.REG_EXPAND_SZ, updated)
                print(f"kt: removed {USER_BIN} from the user PATH")
    except OSError:
        pass


def remove_powershell_function() -> None:
    """Undo the PowerShell `kt` function added by ensure_powershell_function."""
    marker = "# make the kt launcher available as a bare command in PowerShell"
    for profile in (
        Path.home() / "Documents" / "WindowsPowerShell" / "Microsoft.PowerShell_profile.ps1",
        Path.home() / "Documents" / "PowerShell" / "Microsoft.PowerShell_profile.ps1",
    ):
        if not profile.is_file():
            continue
        try:
            text = profile.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        kept: list[str] = []
        for line in text.splitlines(keepends=True):
            stripped = line.strip()
            if stripped.startswith("function kt {") and "kt.py" in stripped and "@args" in stripped:
                if kept and marker in kept[-1]:
                    kept.pop()
                continue
            if marker in stripped:
                continue
            kept.append(line)
        updated = "".join(kept)
        if updated != text:
            try:
                profile.write_text(updated, encoding="utf-8")
                print(f"kt: removed the kt function from {profile}")
            except OSError:
                pass


def link_on_path() -> None:
    """A child cannot change its parent's PATH; link into one it already has."""
    if any(same_dir(part, USER_BIN) for part in INITIAL_PATH.split(os.pathsep)):
        return
    home = Path.home()
    for raw in INITIAL_PATH.split(os.pathsep):
        if not raw:
            continue
        directory = Path(os.path.expandvars(raw))
        if home not in directory.parents or not directory.is_dir():
            continue
        if not os.access(directory, os.W_OK):
            continue
        if same_dir(str(directory), USER_BIN) or same_dir(str(directory), REPO / "bin"):
            continue
        dest = shim(directory)
        if is_our_shim(dest):
            return
        if dest.exists() or dest.is_symlink():
            continue  # never replace a different kt
        install_shim(directory, quiet=True)
        print(f"linked: {dest} -> {REPO / 'bin' / ('kt.py' if WINDOWS else 'kt')} (already on PATH)")
        return


def link() -> None:
    ensure_shell_path()
    install_shim(USER_BIN)
    link_on_path()


def cleanup() -> None:
    """Remove launcher artifacts from *every* checkout, not just this one.

    `init` uses this before linking a fresh clone: an old shim in PATH
    would otherwise keep shadowing the new one, and a stale PATH/profile
    entry keeps pointing shells at the old checkout.
    """
    print("kt: cleaning up launcher links from previous installs")
    directories = {USER_BIN}
    home = Path.home()
    for raw in INITIAL_PATH.split(os.pathsep):
        if not raw:
            continue
        directory = Path(os.path.expandvars(raw))
        if directory == home or home in directory.parents:
            directories.add(directory)
    for directory in directories:
        dest = shim(directory)
        if is_kt_shim(dest):
            dest.unlink()
            print(f"kt: removed {dest}")
    _remove_launch_icons()  # the generated launch icon belongs to the clone
    if USER_BIN.is_dir() and not any(USER_BIN.iterdir()):
        USER_BIN.rmdir()
        print(f"kt: removed empty {USER_BIN}")
    if WINDOWS:
        remove_path_entry()
        remove_powershell_function()
        log = Path(tempfile.gettempdir()) / "kt-server.log"
        if log.exists():
            log.unlink()
            print(f"kt: removed {log}")


def bootstrap() -> bool:
    if not PYTHON.exists() or not PIP.exists():
        print("kt: creating the backend virtualenv…")
        result = subprocess.run([sys.executable, "-m", "venv", str(VENV)], cwd=BACKEND)
        if result.returncode:
            # Debian/Ubuntu often ship Python without ensurepip
            print("kt: ensurepip unavailable — bootstrapping pip…")
            shutil.rmtree(VENV, ignore_errors=True)
            result = subprocess.run(
                [sys.executable, "-m", "venv", "--without-pip", str(VENV)], cwd=BACKEND
            )
            if result.returncode:
                return fail("virtualenv creation failed — install python3-venv or pip")
            with tempfile.TemporaryDirectory() as tmp:
                get_pip = Path(tmp) / "get-pip.py"
                try:
                    urllib.request.urlretrieve(
                        "https://bootstrap.pypa.io/get-pip.py", get_pip
                    )
                except Exception as exc:
                    return fail(f"could not download get-pip.py: {exc}")
                if subprocess.run([str(PYTHON), str(get_pip), "--quiet"]).returncode:
                    return fail("pip bootstrap failed — install python3-venv or pip")
    check = subprocess.run(
        [str(PYTHON), "-c", "import keeping_track"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if check.returncode:
        print("kt: installing backend dependencies…")
        if subprocess.run([str(PIP), "install", "-q", "-e", ".[dev]"], cwd=BACKEND).returncode:
            return fail("backend install failed")
    needs_install = not (FRONTEND / "node_modules").is_dir()
    sources = [FRONTEND / "index.html", FRONTEND / "vite.config.js"]
    sources.extend((FRONTEND / "src").rglob("*"))
    dist = FRONTEND / "dist" / "index.html"
    needs_build = not dist.is_file() or any(
        p.is_file() and p.stat().st_mtime > dist.stat().st_mtime for p in sources
    )
    if needs_install or needs_build:
        # npm is only needed to install or rebuild the frontend: starting
        # the server on an already-built checkout must not require it —
        # a Dock launch runs with a minimal PATH
        if shutil.which("npm") is None:
            return fail("npm not found — install Node 18+ first")
        if needs_install:
            print("kt: installing frontend dependencies…")
            if npm(["install", "--no-fund", "--no-audit"]):
                return fail("npm install failed")
        if needs_build:
            print("kt: building the frontend…")
            if npm(["run", "build", "--silent"]):
                return fail("frontend build failed")
    return True


def fail(message: str) -> bool:
    print(f"kt: {message}", file=sys.stderr)
    return False


def npm(args: list[str]) -> int:
    command = [shutil.which("npm") or "npm", *args]
    # Windows npm is a .cmd shim and needs a shell to launch
    return subprocess.run(command, cwd=FRONTEND, shell=WINDOWS).returncode


def port_in_use() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=0.3):
            return True
    except OSError:
        return False


def listener_pids() -> set[int]:
    if WINDOWS:
        result = subprocess.run(
            ["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True, errors="replace"
        )
        pids = set()
        for line in result.stdout.splitlines():
            cols = line.split()
            # netstat localizes the state column ("ABHÖREN" on German
            # Windows), so use the foreign address instead: only listeners
            # have 0.0.0.0:0 / [::]:0 there. Established browser connections
            # carry their own PID and must never be killed.
            if (len(cols) >= 5 and cols[0].lower() == "tcp"
                    and cols[1].endswith(f":{PORT}")
                    and cols[2] in ("0.0.0.0:0", "[::]:0")
                    and cols[4].isdigit() and int(cols[4]) > 0):
                pids.add(int(cols[4]))
        return pids
    if shutil.which("lsof"):
        result = subprocess.run(
            ["lsof", "-ti", f":{PORT}", "-sTCP:LISTEN"], capture_output=True, text=True
        )
        return {int(word) for word in result.stdout.split() if word.isdigit()}
    # Linux without lsof: find the listening socket's inode in /proc
    inodes = set()
    for table in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            lines = Path(table).read_text().splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            cols = line.split()
            if len(cols) > 9 and cols[3] == "0A" and int(cols[1].rsplit(":", 1)[1], 16) == PORT:
                inodes.add(cols[9])
    pids = set()
    for fd in Path("/proc").glob("[0-9]*/fd/*"):
        try:
            target = os.readlink(fd)
        except OSError:
            continue
        if target.startswith("socket:[") and target[8:-1] in inodes:
            pids.add(int(fd.parts[2]))
    return pids


def kill_listeners() -> bool:
    """Kill whatever listens on our port. True only once it is really free."""
    for pid in listener_pids():
        if WINDOWS:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
    for _ in range(40):
        if not port_in_use():
            return True
        time.sleep(0.25)
    return False


def settings() -> dict:
    try:
        return json.loads(SETTINGS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def home() -> dict | None:
    try:
        with urllib.request.urlopen(URL + "/api/home", timeout=2) as response:
            data = json.load(response)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def elapsed_seconds(value: str) -> int | None:
    """Parse `ps -o etime=` — [[DD-]hh:]mm:ss, all numeric, no month names."""
    value = value.strip()
    days = 0
    if "-" in value:
        head, value = value.split("-", 1)
        try:
            days = int(head)
        except ValueError:
            return None
    parts = value.split(":")
    if len(parts) not in (2, 3):
        return None
    try:
        numbers = [int(part) for part in parts]
    except ValueError:
        return None
    seconds = numbers[-1] + numbers[-2] * 60
    if len(numbers) == 3:
        seconds += numbers[0] * 3600
    return seconds + days * 86400


def process_start(pid: int) -> float:
    """Process start as Unix seconds, without parsing localized text."""
    if WINDOWS:
        # PowerShell formats a [double] with the current culture (comma
        # decimals in German), but Unix seconds are an integer.
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             f"([datetimeoffset]((Get-Process -Id {pid}).StartTime"
             ".ToUniversalTime())).ToUnixTimeSeconds()"],
            capture_output=True,
            text=True,
            errors="replace",
        )
        try:
            return float(result.stdout.strip())
        except ValueError:
            return 0.0
    proc = Path(f"/proc/{pid}/stat")
    if proc.is_file():
        try:
            ticks = int(proc.read_text().rsplit(") ", 1)[1].split()[19])
            uptime = float(Path("/proc/uptime").read_text().split()[0])
            return time.time() - uptime + ticks / os.sysconf("SC_CLK_TCK")
        except (OSError, ValueError, IndexError):
            pass
    result = subprocess.run(
        ["ps", "-p", str(pid), "-o", "etime="],
        capture_output=True,
        text=True,
        env={**os.environ, "LC_ALL": "C"},
    )
    seconds = elapsed_seconds(result.stdout)
    return time.time() - seconds if seconds is not None else 0.0


def code_stale() -> bool:
    """Backend imports source at start, so stale code needs a restart."""
    pids = listener_pids()
    if not pids:
        return False
    src = BACKEND / "keeping_track"
    newest = 0.0
    for path in src.rglob("*.py"):
        try:
            newest = max(newest, path.stat().st_mtime)
        except OSError:
            pass
    if not newest:
        return False
    started = max((process_start(pid) for pid in pids), default=0.0)
    return bool(started and newest > started)


def start() -> bool:
    if port_in_use():
        reported = home()
        if not reported or "nodes_dir" not in reported:
            return fail(f"{URL} is held by something that is not keeping-track")
        if reported.get("instance") == settings().get("instance", ""):
            if code_stale():
                print("kt: backend code is newer than the running server — restarting")
            else:
                print(f"keeping-track is already running at {URL}")
                return True
        else:
            print("kt: stale instance on that port — shutting it down")
        if not kill_listeners():
            return fail(f"could not free {URL} — stop the process holding port {PORT}")
    instance = uuid.uuid4().hex
    data = settings()
    data["instance"] = instance
    SETTINGS.write_text(json.dumps(data), encoding="utf-8")
    env = os.environ.copy()
    env["KT_INSTANCE"] = instance
    options = {
        "cwd": BACKEND,
        "env": env,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.STDOUT,
    }
    if WINDOWS:
        options["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
    else:
        options["start_new_session"] = True
    with LOG.open("ab") as log:
        options["stdout"] = log
        subprocess.Popen([str(PYTHON), "-m", "keeping_track"], **options)
    for _ in range(40):
        if port_in_use():
            break
        time.sleep(0.25)
    if port_in_use():
        print(f"keeping-track started at {URL}")
        return True
    return fail(f"failed to start — see {LOG}")


def stop() -> bool:
    if port_in_use():
        if not kill_listeners():
            return fail(f"could not stop the server on port {PORT}")
        print("keeping-track stopped")
    else:
        print("keeping-track is not running")
    return True


# the launcher's own OS launch icons, so `init` can clean them up again
_LAUNCH_MARKER = "X-keeping-track-launcher=true"


def _launch_manifest() -> Path:
    return USER_BIN / ".keeping-track-launch-icons"


def _record_launch_icon(path: Path) -> None:
    manifest = _launch_manifest()
    try:
        existing = (
            manifest.read_text(encoding="utf-8").splitlines()
            if manifest.exists()
            else []
        )
        resolved = str(path.resolve())
        entries = [line for line in existing if line and line != resolved]
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text("\n".join([*entries, resolved]) + "\n", encoding="utf-8")
    except OSError:
        pass


def _remove_launch_icons() -> None:
    manifest = _launch_manifest()
    if not manifest.exists():
        return
    try:
        paths = [
            Path(line)
            for line in manifest.read_text(encoding="utf-8").splitlines()
            if line
        ]
    except OSError:
        return
    for path in paths:
        try:
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            else:
                path.unlink(missing_ok=True)
            print(f"kt: removed {path}")
        except OSError:
            pass
    manifest.unlink(missing_ok=True)


def _ps_quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def _desktop_quote(text: str) -> str:
    return '"' + (
        text.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    ) + '"'


def _create_windows_shortcut(path: Path, kt: Path, icon: Path) -> bool:
    if path.exists():
        return False  # never replace somebody else's keeping-track icon
    path.parent.mkdir(parents=True, exist_ok=True)
    powershell = (
        shutil.which("powershell.exe")
        or shutil.which("powershell")
        or shutil.which("pwsh")
    )
    if powershell:
        script = (
            "$ws = New-Object -ComObject WScript.Shell\n"
            f"$sc = $ws.CreateShortcut({_ps_quote(str(path))})\n"
            f"$sc.TargetPath = {_ps_quote(str(kt))}\n"
            f"$sc.Arguments = ''\n"
            f"$sc.WorkingDirectory = {_ps_quote(str(REPO))}\n"
            f"$sc.IconLocation = {_ps_quote(str(icon) + ',0')}\n"
            "$sc.WindowStyle = 1\n"
            "$sc.Save()\n"
        )
        tmpdir = Path(tempfile.mkdtemp(prefix="kt-shortcut-"))
        try:
            ps1 = tmpdir / "shortcut.ps1"
            ps1.write_text(script, encoding="utf-8")
            result = subprocess.run(
                [
                    powershell,
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(ps1),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        if result.returncode == 0 and path.exists():
            _record_launch_icon(path)
            return True
        return False
    fallback = path.with_suffix(".cmd")  # no PowerShell: still launchable
    if fallback.exists():
        return False
    fallback.write_text(f'@echo off\r\n"{kt}" %*\r\n', encoding="utf-8")
    _record_launch_icon(fallback)
    return True


_LAUNCHER_OBJC = """\
#import <AppKit/AppKit.h>
#import <errno.h>
#import <libgen.h>
#import <limits.h>
#import <mach-o/dyld.h>
#import <stdio.h>
#import <stdlib.h>
#import <sys/wait.h>
#import <unistd.h>

/* A GUI launch needs a real executable identity: with a shell script
   as the bundle's executable, macOS sees /bin/sh and never attributes
   the process to the app — TCC grants on the app (Full Disk Access,
   Files and Folders) never apply, and the first access into the
   protected ~/Documents dies with an invisible EPERM. This trampoline
   execs the launch script next to it.

   It also has to look like a real app while the launch runs. The dock
   clears its launching bounce only when a checked-in app actually runs
   its event loop — finishLaunching alone never delivers that, and a
   process that execs away before the loop leaves the dock waiting for
   one that never comes: the icon bounces forever. Every launch leaves
   its LaunchServices record behind (the server it starts keeps the
   coalition alive), so later clicks see "already running" and never
   bounce — which is why the bounce showed only on the first click
   after startup. So: fork, let the child exec, and run the parent's
   loop until the child exits. */
int main(int argc, char **argv) {
    NSApplication *app = [NSApplication sharedApplication];
    [app finishLaunching];
    char self[PATH_MAX + 1];
    uint32_t size = sizeof(self);
    if (_NSGetExecutablePath(self, &size) != 0) return 1;
    char real[PATH_MAX + 1];
    if (realpath(self, real) == NULL) return 1;
    char script[PATH_MAX + 8];
    snprintf(script, sizeof(script), "%s/launch", dirname(real));

    pid_t pid = fork();
    if (pid < 0) {
        /* no fork: exec directly — the launch happens without the loop */
        argv[0] = script;
        execv(script, argv);
        perror("keeping-track");
        return 127;
    }
    if (pid == 0) {
        argv[0] = script;
        execv(script, argv);
        perror("keeping-track");
        _exit(127);
    }

    /* Pump the loop (the same nextEventMatchingMask + sendEvent calls
       -run makes) until the child exits. -stop: cannot be used to leave
       -run from a timer callback — it only applies after an event has
       been fully processed, so the loop would never return. */
    for (;;) {
        int status;
        pid_t done = waitpid(pid, &status, WNOHANG);
        if (done == pid) {
            return WIFEXITED(status) ? WEXITSTATUS(status) : 0;
        }
        if (done < 0 && errno != EINTR) {
            return 0;
        }
        NSEvent *event = [app nextEventMatchingMask:NSEventMaskAny
                                          untilDate:[NSDate dateWithTimeIntervalSinceNow:0.25]
                                             inMode:NSDefaultRunLoopMode
                                            dequeue:YES];
        if (event) {
            [app sendEvent:event];
        }
    }
}
"""


def _compile_launcher(executable: Path) -> bool:
    """A compiled bundle executable, ad-hoc signed. False without cc —
    the caller falls back to the launch script itself."""
    cc = shutil.which("cc")
    if cc is None:
        return False
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "launcher.m"
        source.write_text(_LAUNCHER_OBJC, encoding="utf-8")
        result = subprocess.run(
            [cc, "-framework", "AppKit", "-o", str(executable), str(source)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if result.returncode:
            return False
        os.chmod(executable, 0o755)
        codesign = shutil.which("codesign")
        if codesign:
            subprocess.run(
                [codesign, "--force", "--sign", "-", str(executable)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        return True


def _is_our_launch_icon(path: Path) -> bool:
    """True for an icon this launcher generated (recorded in the manifest)."""
    manifest = _launch_manifest()
    if not manifest.exists():
        return False
    try:
        return str(path.resolve()) in manifest.read_text(
            encoding="utf-8"
        ).splitlines()
    except OSError:
        return False


def _create_macos_app(path: Path, kt: Path) -> bool:
    executable = path / "Contents" / "MacOS" / "keeping-track"
    if path.exists():
        # a generated icon belongs to this clone: when the launcher core
        # is newer than the compiled bundle, the trampoline changed —
        # regenerate it. a foreign keeping-track.app stays untouched.
        fresh = executable.is_file() and executable.stat().st_mtime > (
            REPO / "bin" / "kt.py"
        ).stat().st_mtime
        if not _is_our_launch_icon(path) or fresh:
            return False
        shutil.rmtree(path, ignore_errors=True)
    macos = path / "Contents" / "MacOS"
    macos.mkdir(parents=True, exist_ok=True)
    launch = macos / "launch"
    # LaunchServices starts apps with a minimal PATH (/usr/bin:/bin:…):
    # carry the PATH of the shell that ran init, so the launch still
    # finds node, git and friends — plus the standard fallbacks
    parts = [*INITIAL_PATH.split(os.pathsep), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"]
    launch_path = os.pathsep.join(dict.fromkeys(p for p in parts if p))
    launch.write_text(
        "#!/bin/sh\n"
        f"# {_LAUNCH_MARKER}\n"
        f"PATH={shlex.quote(launch_path)}\n"
        "export PATH\n"
        f"KT={shlex.quote(str(kt))}\n"
        "# A GUI launch discards stderr: the launch output lands in the\n"
        "# server log, and a failure pops a dialog instead of dying\n"
        "# silently (a denied Documents access, a missing tool, …).\n"
        f'"$KT" "$@" >> {shlex.quote(str(LOG))} 2>&1 || '
        "osascript -e 'display dialog "
        f'"keeping-track failed to start — the reason is at the end of {LOG}" '
        'with title "keeping-track"\'\n',
        encoding="utf-8",
    )
    os.chmod(launch, 0o755)
    if not _compile_launcher(macos / "keeping-track"):
        shutil.copy2(launch, macos / "keeping-track")  # no cc: script fallback
        os.chmod(macos / "keeping-track", 0o755)
    icns = REPO / "bin" / "keeping-track.icns"
    if icns.is_file():
        resources = path / "Contents" / "Resources"
        resources.mkdir(parents=True, exist_ok=True)
        shutil.copy2(icns, resources / "keeping-track.icns")
    (path / "Contents" / "Info.plist").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<plist version="1.0"><dict>\n'
        "<key>CFBundleExecutable</key><string>keeping-track</string>\n"
        "<key>CFBundleIdentifier</key><string>local.keeping-track</string>\n"
        "<key>CFBundleName</key><string>keeping-track</string>\n"
        "<key>CFBundlePackageType</key><string>APPL</string>\n"
        "<key>CFBundleIconFile</key><string>keeping-track</string>\n"
        "</dict></plist>\n",
        encoding="utf-8",
    )
    _record_launch_icon(path)
    return True


def _create_desktop_file(path: Path, kt: Path, icon: Path) -> bool:
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=keeping-track\n"
        "Comment=Start keeping-track and open it in your browser\n"
        f"Exec={_desktop_quote(str(kt))}\n"
        f"Icon={icon}\n"
        "Terminal=false\n"
        "Categories=Utility;\n"
        f"{_LAUNCH_MARKER}\n",
        encoding="utf-8",
    )
    os.chmod(path, 0o755)
    _record_launch_icon(path)
    return True


def create_launch_icon() -> None:
    """A cross-platform launch icon that runs kt. Never overwrites an
    existing 'keeping-track' icon; skipped with KT_NO_LAUNCH_ICON."""
    if os.environ.get("KT_NO_LAUNCH_ICON"):
        return
    kt = shim(USER_BIN)
    if not (kt.exists() or kt.is_symlink()):
        install_shim(USER_BIN, quiet=True)
    icon = REPO / "frontend" / "public" / ("favicon.ico" if WINDOWS else "favicon.svg")
    try:
        home = Path.home()
        if sys.platform == "darwin":
            created = _create_macos_app(home / "Applications" / "keeping-track.app", kt)
        elif WINDOWS:
            created = _create_windows_shortcut(home / "Desktop" / "keeping-track.lnk", kt, icon)
        else:
            created = _create_desktop_file(home / "Desktop" / "keeping-track.desktop", kt, icon)
        if created:
            print(f"kt: launch icon created ({kt})")
    except OSError as exc:
        print(f"kt: could not create a launch icon: {exc}", file=sys.stderr)


def init_command(command: str) -> int:
    """Clean stale launcher artifacts, relink this clone, then run kt."""
    if not stop():
        return 1
    cleanup()
    link()  # even `init status` must leave working links behind
    create_launch_icon()
    return main(command)


def open_url() -> None:
    if os.environ.get("KT_NO_OPEN"):
        return
    try:
        options = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        if not WINDOWS:
            options["start_new_session"] = True
        subprocess.Popen([sys.executable, "-m", "webbrowser", URL], **options)
    except Exception:
        pass  # a headless machine can still serve the app


def main(command: str) -> int:
    if command in ("open", "start"):
        link()
        if not bootstrap() or not start():
            return 1
        open_url()
    elif command == "stop":
        if not stop():
            return 1
    elif command == "restart":
        if not stop():
            return 1
        link()
        if not bootstrap() or not start():
            return 1
    elif command == "status":
        print(f"running at {URL}" if port_in_use() else "not running")
    elif command == "link":
        link()
    else:
        print(
            "usage: kt [open|start|stop|restart|status|link|init]",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "init":
        sys.exit(init_command(args[1] if len(args) > 1 else "open"))
    sys.exit(main(args[0] if args else "open"))
