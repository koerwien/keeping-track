import importlib.util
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
