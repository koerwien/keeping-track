import importlib.util
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("kt_launcher", ROOT / "bin" / "kt.py")
kt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kt)


def test_listener_pids_ignores_localized_state(monkeypatch):
    # German Windows prints "ABHÖREN" instead of "LISTENING"; the foreign
    # address is the locale-independent way to spot a listener.
    output = "\r\n".join([
        "  Proto  Local Address          Foreign Address        State           PID",
        "  TCP    127.0.0.1:8321         0.0.0.0:0              ABHÖREN         3676",
        "  TCP    [::]:8321              [::]:0                 ABHÖREN         4242",
        "  TCP    127.0.0.1:8321         127.0.0.1:57710        HERGESTELLT     19552",
        "  TCP    127.0.0.1:57710        127.0.0.1:8321         HERGESTELLT     19552",
    ])

    class Result:
        stdout = output

    monkeypatch.setattr(kt, "WINDOWS", True)
    monkeypatch.setattr(kt.subprocess, "run", lambda *args, **kwargs: Result())

    assert kt.listener_pids() == {3676, 4242}


def test_stop_only_reports_success_once_port_is_free(monkeypatch, capsys):
    states = iter([True, False])  # initial check, then the first retry

    monkeypatch.setattr(kt, "port_in_use", lambda: next(states, False))
    monkeypatch.setattr(kt, "listener_pids", lambda: {3676})
    monkeypatch.setattr(kt.subprocess, "run", lambda *args, **kwargs: None)

    assert kt.stop() is True
    assert "keeping-track stopped" in capsys.readouterr().out


def test_stop_reports_failure_when_port_stays_busy(monkeypatch, capsys):
    monkeypatch.setattr(kt, "port_in_use", lambda: True)
    monkeypatch.setattr(kt, "listener_pids", lambda: {3676})
    monkeypatch.setattr(kt.subprocess, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(kt.time, "sleep", lambda seconds: None)

    assert kt.stop() is False
    captured = capsys.readouterr()
    assert "keeping-track stopped" not in captured.out
    assert "could not stop" in captured.err


def test_elapsed_seconds_is_numeric_and_locale_free():
    assert kt.elapsed_seconds("00:05") == 5
    assert kt.elapsed_seconds("01:02:03") == 3723
    assert kt.elapsed_seconds("1-02:03:04") == 93784
    assert kt.elapsed_seconds("Di Nov 30 14:01:00 2026") is None


def test_windows_process_start_uses_unix_seconds(monkeypatch):
    commands = []

    class Result:
        stdout = "1796045345\n"

    def fake_run(command, **kwargs):
        commands.append(command)
        return Result()

    monkeypatch.setattr(kt, "WINDOWS", True)
    monkeypatch.setattr(kt.subprocess, "run", fake_run)

    assert kt.process_start(3676) == 1796045345
    command = commands[0][-1]
    assert "ToUnixTimeSeconds" in command
    assert "TotalSeconds" not in command  # culture-formatted [double]


def test_code_stale_uses_process_start(tmp_path, monkeypatch):
    package = tmp_path / "keeping_track"
    package.mkdir()
    source = package / "server.py"
    source.write_text("pass", encoding="utf-8")
    newer = time.time() + 10
    os.utime(source, (newer, newer))

    monkeypatch.setattr(kt, "BACKEND", tmp_path)
    monkeypatch.setattr(kt, "listener_pids", lambda: {3676})
    monkeypatch.setattr(kt, "process_start", lambda pid: time.time())

    assert kt.code_stale() is True


def test_without_user_bin_removes_only_our_path_entry(tmp_path, monkeypatch):
    user_bin = tmp_path / ".local" / "bin"
    monkeypatch.setattr(kt, "USER_BIN", user_bin)
    monkeypatch.setattr(kt, "WINDOWS", True)

    value = f"C:\\Tools;{user_bin};C:\\Other"
    assert kt.without_user_bin(value) == "C:\\Tools;C:\\Other"


def test_cleanup_removes_stale_symlinks(tmp_path, monkeypatch):
    monkeypatch.setattr(kt.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setattr(kt, "WINDOWS", False)
    user_bin = tmp_path / ".local" / "bin"
    user_bin.mkdir(parents=True)
    old_dir = tmp_path / "oldpath"
    old_dir.mkdir()
    stale = user_bin / "kt"
    stale.symlink_to(tmp_path / "oldclone" / "bin" / "kt")
    other = old_dir / "kt"
    other.symlink_to(tmp_path / "otherclone" / "bin" / "kt")
    unrelated = old_dir / "unrelated"
    unrelated.write_text("x", encoding="utf-8")

    monkeypatch.setattr(kt, "USER_BIN", user_bin)
    monkeypatch.setattr(kt, "INITIAL_PATH", str(old_dir))
    kt.cleanup()

    assert not stale.exists()
    assert not other.exists()
    assert unrelated.exists()
    assert not user_bin.exists()


def test_cleanup_removes_stale_windows_shims_and_log(tmp_path, monkeypatch):
    monkeypatch.setattr(kt.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setattr(kt, "WINDOWS", True)
    user_bin = tmp_path / ".local" / "bin"
    user_bin.mkdir(parents=True)
    old_dir = tmp_path / "oldpath"
    old_dir.mkdir()
    stale = user_bin / "kt.cmd"
    stale.write_text(
        '@echo off\npython "C:\\old\\bin\\kt.py" %*\nexit /b %ERRORLEVEL%\n',
        encoding="utf-8",
    )
    other = old_dir / "kt.cmd"
    other.write_text(
        '@echo off\npy -3 "\\\\wsl.localhost\\Ubuntu\\home\\martin\\'
        'projects\\keeping-track\\bin\\kt.py" %*\nexit /b %ERRORLEVEL%\n',
        encoding="utf-8",
    )
    unrelated = old_dir / "unrelated.cmd"
    unrelated.write_text("@echo off\n", encoding="utf-8")
    log = tmp_path / "kt-server.log"
    log.write_text("old log", encoding="utf-8")

    monkeypatch.setattr(kt, "USER_BIN", user_bin)
    monkeypatch.setattr(kt, "INITIAL_PATH", str(old_dir))
    monkeypatch.setattr(kt, "remove_path_entry", lambda: None)
    monkeypatch.setattr(kt, "remove_powershell_function", lambda: None)
    monkeypatch.setattr(kt.tempfile, "gettempdir", lambda: str(tmp_path))
    kt.cleanup()

    assert not stale.exists()
    assert not other.exists()
    assert unrelated.exists()
    assert not user_bin.exists()
    assert not log.exists()


def test_cleanup_removes_powershell_function(tmp_path, monkeypatch):
    monkeypatch.setattr(kt.Path, "home", classmethod(lambda cls: tmp_path))
    profile = (
        tmp_path / "Documents" / "WindowsPowerShell" / "Microsoft.PowerShell_profile.ps1"
    )
    profile.parent.mkdir(parents=True)
    profile.write_text(
        "# other setting\n"
        "\n# make the kt launcher available as a bare command in PowerShell\n"
        'function kt { & "python" "C:\\old\\bin\\kt.py" @args }\n'
        "Write-Host done\n",
        encoding="utf-8",
    )

    kt.remove_powershell_function()
    text = profile.read_text(encoding="utf-8")

    assert "function kt" not in text
    assert "# make the kt launcher" not in text
    assert "# other setting" in text
    assert "Write-Host done" in text


def test_init_cleans_relinks_then_runs_the_launcher(monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(kt, "stop", lambda: calls.append("stop") or True)
    monkeypatch.setattr(kt, "cleanup", lambda: calls.append("cleanup"))
    monkeypatch.setattr(kt, "link", lambda: calls.append("link"))
    monkeypatch.setattr(kt, "create_launch_icon", lambda: calls.append("icon"))
    monkeypatch.setattr(kt, "main", lambda command: calls.append(command) or 0)

    assert kt.init_command("status") == 0
    assert calls == ["stop", "cleanup", "link", "icon", "status"]
