from pathlib import Path

import pytest
from pantsagon.adapters.errors import WorkspaceCommitError, WorkspaceRollbackError
from pantsagon.adapters.workspace.filesystem import FilesystemWorkspace


@pytest.mark.parametrize("interruption", [OSError, KeyboardInterrupt])
def test_rollback_restores_files_and_removes_new_outputs(
    tmp_path, monkeypatch, interruption
):
    root = tmp_path / "repo"
    root.mkdir()
    ws = FilesystemWorkspace(root)
    target = root / "file.txt"
    target.write_text("old")
    stage = ws.begin_transaction()
    (stage / "file.txt").write_text("new")
    (stage / "files").mkdir()
    (stage / "files" / "created.txt").write_text("created")
    (stage / "last.txt").write_text("data")
    original_copy = ws._copy_file

    def fail_last_copy(src, dest):
        if src == stage / "last.txt":
            assert target.read_text() == "new"
            assert (root / "files" / "created.txt").exists()
            raise interruption()
        original_copy(src, dest)

    monkeypatch.setattr(ws, "_copy_file", fail_last_copy)
    error = (
        KeyboardInterrupt if interruption is KeyboardInterrupt else WorkspaceCommitError
    )
    with pytest.raises(error):
        ws.commit(stage)

    assert target.read_text() == "old"
    assert list(root.iterdir()) == [target]
    assert list(tmp_path.iterdir()) == [root]


def test_failed_restore_keeps_backups_and_recovers_other_files(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    ws = FilesystemWorkspace(root)
    stage = ws.begin_transaction()
    for directory in (root, stage):
        (directory / "docs").mkdir()
    for name in ("docs/first.md", "second.md"):
        (root / name).write_text("original")
        (stage / name).write_text("generated")
    (stage / "last.txt").write_text("temporary")
    (stage / "stop.txt").write_text("stop")
    copy = ws._copy_file

    def fail_write_and_one_restore(src, dest):
        if src == stage / "stop.txt":
            raise OSError("write stopped")
        if dest == root / "docs/first.md" and src != stage / "docs/first.md":
            raise PermissionError("restore stopped")
        copy(src, dest)

    monkeypatch.setattr(ws, "_copy_file", fail_write_and_one_restore)
    with pytest.raises(WorkspaceRollbackError) as raised:
        ws.commit(stage)

    error = raised.value
    assert isinstance(error.cause, OSError)
    assert error.details["failed_operations"] == [
        {
            "action": "restore file",
            "path": str(Path("docs/first.md")),
            "error": "PermissionError",
        }
    ]
    backup = Path(error.details["backup_dir"])
    assert backup.is_absolute() and str(backup) in error.hint
    assert (backup / "docs/first.md").read_text() == "original"
    assert (root / "docs/first.md").read_text() == "generated"
    assert (root / "second.md").read_text() == "original"
    assert not (root / "last.txt").exists()
    assert not stage.exists()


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
