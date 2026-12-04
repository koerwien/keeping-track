import pytest

from keeping_track.store import Store


@pytest.fixture()
def store(tmp_path):
    return Store(tmp_path / "nodes")
