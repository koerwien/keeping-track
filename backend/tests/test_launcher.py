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
