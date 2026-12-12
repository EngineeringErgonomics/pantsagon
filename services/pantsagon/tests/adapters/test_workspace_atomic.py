import pytest

from pantsagon.adapters.errors import WorkspaceCommitError
from pantsagon.adapters.workspace.filesystem import FilesystemWorkspace


def test_workspace_rollback_on_error(tmp_path, monkeypatch):
    ws = FilesystemWorkspace(tmp_path)
    stage = ws.begin_transaction()
    (stage / "file.txt").write_text("data")

    def fail_copy(_src, _dest):
        raise RuntimeError("boom")

    monkeypatch.setattr(ws, "_copy_file", fail_copy)
    with pytest.raises(WorkspaceCommitError):
        ws.commit(stage)
    assert not (tmp_path / "file.txt").exists()


def test_workspace_restores_overwritten_file(tmp_path, monkeypatch):
    ws = FilesystemWorkspace(tmp_path)
    target = tmp_path / "file.txt"
    target.write_text("old")
    stage = ws.begin_transaction()
    (stage / "file.txt").write_text("new")
    (stage / "other.txt").write_text("data")
    original_copy = ws._copy_file
    calls = {"count": 0}

    def _flaky_copy(src, dest):
        calls["count"] += 1
        if calls["count"] == 2:
            raise RuntimeError("boom")
        return original_copy(src, dest)

    monkeypatch.setattr(ws, "_copy_file", _flaky_copy)
    with pytest.raises(WorkspaceCommitError):
        ws.commit(stage)
    assert target.read_text() == "old"
