import os
import stat

import pytest
from pantsagon.adapters.errors import WorkspaceCommitError
from pantsagon.adapters.workspace.filesystem import FilesystemWorkspace


def test_commit_creates_new_root_and_empty_directories(tmp_path):
    root = tmp_path / "new"
    ws = FilesystemWorkspace(root)
    stage = ws.begin_transaction()
    (stage / "services" / "empty").mkdir(parents=True)
    (stage / "services" / "README.md").write_text("README")

    ws.commit(stage)

    assert (root / "services" / "empty").is_dir()
    assert (root / "services" / "README.md").read_text() == "README"
    assert not stage.exists()


def test_only_own_staging_directories_can_be_committed(tmp_path):
    ws = FilesystemWorkspace(tmp_path)
    other = tmp_path / "other"
    other.mkdir()

    with pytest.raises(WorkspaceCommitError, match="staging directory"):
        ws.commit(other)
    assert other.is_dir()


@pytest.mark.skipif(os.name != "posix", reason="POSIX file modes and hard links")
def test_commit_replaces_one_directory_entry_and_preserves_template_mode(tmp_path):
    target = tmp_path / "build"
    target.write_text("old")
    previous = tmp_path / "previous"
    previous.hardlink_to(target)
    ws = FilesystemWorkspace(tmp_path)
    stage = ws.begin_transaction()
    (stage / "build").write_text("new")
    (stage / "build").chmod(0o750)

    ws.commit(stage)

    assert previous.read_text() == "old"
    assert target.read_text() == "new"
    assert stat.S_IMODE(target.stat().st_mode) == 0o750


@pytest.mark.skipif(
    os.name != "posix", reason="Creating symlinks may require privileges"
)
@pytest.mark.parametrize("linked", ["staging", "directory", "file", "dangling"])
def test_link_conflicts_are_reported_before_any_output(tmp_path, linked, monkeypatch):
    ws = FilesystemWorkspace(tmp_path)
    stage = ws.begin_transaction()
    (stage / "first.txt").write_text("generated")
    (stage / "service").mkdir()
    (tmp_path / "service").mkdir()
    if linked == "staging":
        (stage / "service" / "README.md").symlink_to("../first.txt")
    else:
        (stage / "service" / "README.md").write_text("README")
        if linked == "directory":
            (tmp_path / "service").rename(tmp_path / "docs")
            (tmp_path / "service").symlink_to("docs", target_is_directory=True)
        else:
            if linked == "file":
                (tmp_path / "service" / "notes.md").write_text("notes")
            (tmp_path / "service" / "README.md").symlink_to("notes.md")

    def unexpected_write(*args):
        pytest.fail("No generated file should be copied before all paths are checked")

    monkeypatch.setattr(ws, "_copy_file", unexpected_write)
    with pytest.raises(WorkspaceCommitError, match="service"):
        ws.commit(stage)
    assert not (tmp_path / "first.txt").exists()
    assert not stage.exists()
