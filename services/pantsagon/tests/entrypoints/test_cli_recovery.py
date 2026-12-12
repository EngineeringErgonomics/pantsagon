import json
import shutil
import tomllib
from pathlib import Path

import pytest
from pantsagon.adapters.workspace.filesystem import FilesystemWorkspace
from pantsagon.entrypoints.cli import app
from typer.testing import CliRunner


@pytest.mark.parametrize("as_json", [False, True])
def test_init_reports_recovery_location_when_restore_fails(
    tmp_path, monkeypatch, as_json
):
    root = tmp_path / "repo"
    root.mkdir()
    lock = root / ".pantsagon.toml"
    lock.write_text("original lock")
    copy = FilesystemWorkspace._copy_file

    def interrupt_restore(self, src, dest):
        if dest == root / "README.md":
            raise OSError("write interrupted")
        if dest == lock and src.parent.name.startswith("pantsagon-backup-"):
            raise PermissionError("restore interrupted")
        copy(self, src, dest)

    monkeypatch.setattr(FilesystemWorkspace, "_copy_file", interrupt_restore)
    args = ["init", str(root), "--lang", "python"]
    if as_json:
        args.append("--json")

    result = CliRunner().invoke(app, args)

    assert result.exit_code == 3
    [backup] = tmp_path.glob("pantsagon-backup-*")
    assert (backup / lock.name).read_text() == "original lock"
    if as_json:
        [diagnostic] = json.loads(result.stdout)["diagnostics"]
        assert diagnostic["code"] == "WORKSPACE_ROLLBACK_INCOMPLETE"
        assert diagnostic["details"]["backup_dir"] == str(backup)
        assert diagnostic["details"]["failed_operations"][0]["path"] == lock.name
        assert str(backup) in diagnostic["hint"]
    else:
        assert "Rollback incomplete" in result.output
        assert lock.name in result.output
        assert str(backup) in result.output

    # Follow the documented recovery procedure and retry with the normal writer.
    monkeypatch.setattr(FilesystemWorkspace, "_copy_file", copy)
    if as_json:
        backup = Path(diagnostic["details"]["backup_dir"])
    shutil.copy2(backup / lock.name, lock)
    assert lock.read_text() == "original lock"
    assert list(root.iterdir()) == [lock]
    retry = CliRunner().invoke(app, args)
    assert retry.exit_code == 0
    assert tomllib.loads(lock.read_text())["tool"]["name"] == "pantsagon"
    assert (root / "README.md").is_file()
    assert (backup / lock.name).read_text() == "original lock"
