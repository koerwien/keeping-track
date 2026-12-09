# Platform spellings: resolving WSL and Windows paths to the folder the
# app can read, and opening it in the OS file manager.


import os
from pathlib import Path

import pytest


@pytest.mark.skipif(os.name == "nt", reason="WSL UNC translation is a POSIX concern")
def test_resolve_dir_translates_windows_spellings(store):
    unc = "\\\\wsl.localhost\\Ubuntu\\home\\martin\\notes"
    assert store.resolve_dir(unc) == Path("/home/martin/notes")
    assert store.resolve_dir("//wsl.localhost/Ubuntu/home/martin/notes") == Path(
        "/home/martin/notes"
    )
    assert store.resolve_dir("C:\\Users\\Martin\\notes") == Path(
        "/mnt/c/Users/Martin/notes"
    )


@pytest.mark.skipif(os.name == "nt", reason="WSL UNC translation is a POSIX concern")
def test_wsl_unc_entry_is_adopted_when_chosen(store):
    import json

    target = store.settings_file.parent / "wsl-nodes"
    unc = "\\\\wsl.localhost\\Ubuntu\\" + str(target).lstrip("/")
    store.settings_file.write_text(
        json.dumps(
            {
                "current": str(store.nodes),
                "forests": [
                    {
                        "nodes_dir": str(store.nodes),
                        "visit_history": {"stems": [], "cursor": 0},
                    },
                    {
                        "nodes_dir": unc,
                        "visit_history": {"stems": ["saved-there"], "cursor": 0},
                    },
                ],
            }
        )
    )
    assert store.set_nodes_dir(unc) == str(target)
    state = store.get_state()
    # the same folder, not a second entry — and its trail came along
    assert len(state["forests"]) == 2
    chosen = next(f for f in state["forests"] if f["nodes_dir"] == unc)
    assert chosen["visit_history"] == {"stems": ["saved-there"], "cursor": 0}
    assert state["visit_history"] == {"stems": ["saved-there"], "cursor": 0}
    # the spelling stays usable on both sides of the WSL boundary
    assert state["nodes_dir"] == unc


@pytest.mark.skipif(os.name == "nt", reason="WSL UNC translation is a POSIX concern")
def test_remove_forest_accepts_the_unc_spelling(store):
    import json

    target = store.settings_file.parent / "wsl-nodes"
    unc = "\\\\wsl.localhost\\Ubuntu\\" + str(target).lstrip("/")
    store.settings_file.write_text(
        json.dumps(
            {
                "current": str(store.nodes),
                "forests": [
                    {"nodes_dir": str(store.nodes), "last_position": None},
                    {"nodes_dir": unc, "last_position": None},
                ],
            }
        )
    )
    store.remove_forest(unc)
    assert [f["nodes_dir"] for f in store.get_state()["forests"]] == [str(store.nodes)]


def test_windows_spelling_of_posix_paths(store, monkeypatch):
    import keeping_track.locations as locations_module

    monkeypatch.setattr(locations_module.sys, "platform", "win32")
    assert store._plain_dir("/mnt/c/Users/Martin/notes") == "C:\\Users\\Martin\\notes"
    assert store._plain_dir("C:\\Users\\Martin\\notes") == "C:\\Users\\Martin\\notes"
    assert store._plain_dir("/home/martin/notes") == (
        "\\\\wsl.localhost\\Ubuntu\\home\\martin\\notes"
    )
    monkeypatch.setenv("KEEPING_TRACK_WSL_DISTRO", "Debian")
    assert store._plain_dir("/home/martin/notes") == (
        "\\\\wsl.localhost\\Debian\\home\\martin\\notes"
    )


@pytest.mark.skipif(os.name == "nt", reason="WSL Explorer fallback is a POSIX concern")
def test_open_dir_uses_explorer_when_xdg_open_is_missing(store, monkeypatch):
    import keeping_track.locations as locations_module

    calls = []
    monkeypatch.setattr(
        locations_module.shutil,
        "which",
        lambda name: "/mnt/c/windows/explorer.exe" if name == "explorer.exe" else None,
    )
    monkeypatch.setattr(locations_module.subprocess, "Popen", lambda cmd: calls.append(cmd))
    windows = str(store.nodes).replace("/", "\\").lstrip("\\")
    unc = "\\\\wsl.localhost\\Ubuntu\\" + windows

    assert store.open_dir(unc) == str(store.nodes)
    assert calls == [["/mnt/c/windows/explorer.exe", unc]]


@pytest.mark.skipif(os.name == "nt", reason="WSL Explorer fallback is a POSIX concern")
def test_open_dir_activates_the_explorer_window(store, monkeypatch):
    import keeping_track.locations as locations_module

    calls = []

    def which(name):
        if name == "explorer.exe":
            return "/mnt/c/windows/explorer.exe"
        if name == "powershell.exe":
            return "/mnt/c/windows/System32/WindowsPowerShell/v1.0/powershell.exe"
        return None

    monkeypatch.setattr(locations_module.shutil, "which", which)
    monkeypatch.setattr(
        locations_module.subprocess, "Popen", lambda cmd, **kw: calls.append((cmd, kw))
    )
    windows = str(store.nodes).replace("/", "\\").lstrip("\\")
    unc = "\\\\wsl.localhost\\Ubuntu\\" + windows

    assert store.open_dir(unc) == str(store.nodes)
    cmd, options = calls[0]
    assert cmd[0].endswith("powershell.exe")
    assert "Start-Process explorer.exe" in cmd[-1]
    assert unc in cmd[-1]
    assert "Shell.Application" in cmd[-1]
    assert "keybd_event" in cmd[-1]
    assert "SetForegroundWindow" in cmd[-1]
    assert "OrdinalIgnoreCase" in cmd[-1]  # no wildcard meanings in the path
    assert "AppActivate" in cmd[-1]
    assert options["cwd"] == "/mnt/c/windows"


@pytest.mark.skipif(os.name == "nt", reason="Windows branch tested with a simulated platform")
def test_open_dir_activates_the_window_on_windows(store, monkeypatch):
    import keeping_track.locations as locations_module

    from pathlib import PureWindowsPath

    calls = []
    monkeypatch.setattr(locations_module.sys, "platform", "win32")
    monkeypatch.setattr(locations_module, "Path", PureWindowsPath)
    monkeypatch.setattr(store, "resolve_dir", lambda dir_str: store.nodes)
    monkeypatch.setattr(
        locations_module.shutil,
        "which",
        lambda name: (
            "C:\\Windows\\explorer.exe"
            if name == "explorer.exe"
            else "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
            if name == "powershell.exe"
            else None
        ),
    )
    monkeypatch.setattr(
        locations_module.subprocess, "Popen", lambda cmd, **kw: calls.append((cmd, kw))
    )

    assert store.open_dir("C:\\Users\\Martin\\notes") == str(store.nodes)
    cmd, options = calls[0]
    assert cmd[0].endswith("powershell.exe")
    assert "C:\\Users\\Martin\\notes" in cmd[-1]
    assert "SetForegroundWindow" in cmd[-1]
    assert "OrdinalIgnoreCase" in cmd[-1]
    assert options["cwd"] == "C:\\Windows"


@pytest.mark.skipif(os.name == "nt", reason="WSL Explorer fallback is a POSIX concern")
def test_open_dir_maps_a_posix_choice_to_explorer(store, monkeypatch):
    import keeping_track.locations as locations_module

    calls = []
    monkeypatch.setattr(
        locations_module.shutil,
        "which",
        lambda name: "/mnt/c/windows/explorer.exe" if name == "explorer.exe" else None,
    )
    monkeypatch.setattr(locations_module.subprocess, "Popen", lambda cmd: calls.append(cmd))

    assert store.open_dir(str(store.nodes)) == str(store.nodes)
    windows = str(store.nodes).replace("/", "\\").lstrip("\\")
    assert calls == [["/mnt/c/windows/explorer.exe", "\\\\wsl.localhost\\Ubuntu\\" + windows]]
