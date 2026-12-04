"""Where a forest lives: a directory's platform spellings, and the OS file
manager.

A settings file travels between WSL and Windows, so one folder is spelled
several ways; every forest path goes through `resolve_dir`, which normalizes
the spelling before `Path` sees it. `open_dir` reveals a folder in Finder,
Explorer, or xdg-open.

`ForestLocations` is a mixin: `Store` supplies `settings_file` in __init__. The
settings file and the per-forest entries are `ForestState` in state.py.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


class ForestLocations:
    def _wsl_distro(self) -> str:
        return os.environ.get("KEEPING_TRACK_WSL_DISTRO", "Ubuntu")

    def _windows_dir(self, dir_str: str) -> str:
        """The Windows spelling of a folder — Explorer's own view, including
        the \\wsl.localhost view of a Linux folder. Used to open a folder
        from WSL and to read settings written on the POSIX side."""
        text = dir_str.strip()
        if text.startswith(("\\\\", "//")):
            parts = [p for p in text.replace("\\", "/").split("/") if p]
            return "\\\\" + "\\".join(parts)
        if (
            len(text) >= 3
            and text[0].isalpha()
            and text[1] == ":"
            and text[2] in "\\/"
        ):
            return text.replace("/", "\\")
        parts = [p for p in text.replace("\\", "/").split("/") if p]
        if (
            parts[:1] == ["mnt"]
            and len(parts) > 2
            and len(parts[1]) == 1
            and parts[1].isalpha()
        ):
            return parts[1].upper() + ":\\" + "\\".join(parts[2:])
        if text.startswith("/"):
            return "\\\\wsl.localhost\\" + self._wsl_distro() + "\\" + "\\".join(parts)
        return dir_str

    def _plain_dir(self, dir_str: str) -> str:
        """A spelling Path understands on this platform. On POSIX, WSL's UNC
        view (\\\\wsl.localhost\\Ubuntu\\home\\…) is /home/… and a drive path
        is /mnt/<letter>/…; on Windows the reverse holds."""
        if sys.platform.startswith("win"):
            return self._windows_dir(dir_str)
        text = dir_str.strip()
        slashed = text.replace("\\", "/")
        parts = [part for part in slashed.split("/") if part]
        marker = parts[0] if parts else ""
        if (
            text.startswith(("\\\\", "//", "\\wsl", "/wsl"))
            and marker in ("wsl.localhost", "wsl$")
            and len(parts) > 1
        ):
            return "/" + "/".join(parts[2:])  # drop \\wsl.localhost\distro
        if (
            len(text) >= 3
            and text[0].isalpha()
            and text[1] == ":"
            and text[2] in "\\/"
        ):
            rest = text[3:].replace("\\", "/")
            return f"/mnt/{text[0].lower()}/{rest}"
        return dir_str

    def resolve_dir(self, dir_str: str) -> Path:
        """Resolve a directory the way every forest does: ~ expands,
        relative paths anchor at the repo root (the settings file's
        parent), and Windows spellings mean the same folder under WSL."""
        path = Path(self._plain_dir(dir_str)).expanduser()
        if not path.is_absolute():
            return (self.settings_file.parent / path).resolve()
        return path.resolve()

    def _explorer_exe(self) -> str | None:
        """Explorer on PATH, or in the Windows directory on Windows."""
        found = shutil.which("explorer.exe")
        if found:
            return found
        if sys.platform.startswith("win"):
            candidate = Path(os.environ.get("WINDIR", r"C:\Windows")) / "explorer.exe"
            if candidate.is_file():
                return str(candidate)
        return None

    def _powershell_exe(self) -> str | None:
        found = shutil.which("powershell.exe")
        if found:
            return found
        if sys.platform.startswith("win"):
            candidate = (
                Path(os.environ.get("WINDIR", r"C:\Windows"))
                / "System32"
                / "WindowsPowerShell"
                / "v1.0"
                / "powershell.exe"
            )
            if candidate.is_file():
                return str(candidate)
        return None

    def _reveal_in_explorer(self, dir_str: str, explorer: str) -> bool:
        """Open a folder through PowerShell and bring its window forward.
        One home for Windows and WSL: a detached process may not steal
        focus from the browser, so the script finds the exact window and
        grants itself the right to activate it with a brief Alt key."""
        powershell = self._powershell_exe()
        if not powershell:
            return False
        target = self._windows_dir(dir_str).replace("'", "''")
        slashed = target.replace("\\", "/")
        url = (
            "file:" + slashed
            if slashed.startswith("//")
            else "file:///" + slashed.lstrip("/")
        )
        script = f"""
$p = '{target}';
Start-Process explorer.exe -ArgumentList ('"' + $p + '"');
Start-Sleep -Milliseconds 600;
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class KtFocus {{
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);
}}
"@
$leaf = Split-Path $p -Leaf;
$url = '{url}';
$sh = New-Object -ComObject Shell.Application;
$wins = @($sh.Windows() | Where-Object {{ ($_.LocationURL -and $_.LocationURL.StartsWith($url, [System.StringComparison]::OrdinalIgnoreCase)) -or $_.LocationName -eq $leaf }});
if ($wins.Count) {{
  $h = [IntPtr]$wins[-1].HWND;
  [KtFocus]::ShowWindow($h, 9) | Out-Null;
  # a background process may not steal focus until it sees a key event
  [KtFocus]::keybd_event(0x12, 0, 0, [UIntPtr]::Zero);
  [KtFocus]::keybd_event(0x12, 0, 2, [UIntPtr]::Zero);
  [KtFocus]::SetForegroundWindow($h) | Out-Null;
}} else {{
  $ws = New-Object -ComObject WScript.Shell;
  $null = $ws.AppActivate($leaf);
}}
"""
        subprocess.Popen(
            [
                powershell,
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            cwd=str(Path(explorer).parent),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True

    def open_dir(self, dir_str: str) -> str:
        """Reveal a directory in the OS file manager (Finder, Explorer,
        …). Resolves the path the way every forest does; it must exist.
        Popen, not run: the file manager stays open when we move on."""
        path = self.resolve_dir(dir_str)
        if not path.is_dir():
            raise ValueError(f"not a directory: {path}")
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            explorer = self._explorer_exe()
            if explorer and self._reveal_in_explorer(dir_str, explorer):
                return str(path)
            if explorer:
                subprocess.Popen([explorer, self._windows_dir(dir_str)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        return str(path)
