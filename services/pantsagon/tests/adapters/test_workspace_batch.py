from pathlib import Path

import pytest
from pantsagon.adapters.errors import WorkspaceCommitError
from pantsagon.adapters.workspace.filesystem import FilesystemWorkspace


def _snapshot(root):
    return {
        path.relative_to(root): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


def _stage(ws, outputs):
    stage = ws.begin_transaction()
    for relative, content in outputs.items():
        target = stage / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    return stage


def test_late_failure_in_batch_restores_full_snapshot_then_retry_succeeds(
    tmp_path, monkeypatch
):
    root = tmp_path / "repo"
    ws = FilesystemWorkspace(root)
    paths = [
        Path(f"services/service-{service:02d}/file-{file:02d}.txt")
        for service in range(8)
        for file in range(16)
    ]
    originals = {path: f"original {path}".encode() for path in paths[::2]}
    originals[Path("notes.md")] = b"handwritten notes"
    ws.commit(_stage(ws, originals))
    outputs = {path: str(path).encode().ljust(4096, b" ") for path in paths}
    stage = _stage(ws, outputs)
    copy = ws._copy_file

    def fail_final_write(src, dest):
        if src == stage / paths[-1]:
            raise OSError("last write interrupted")
        copy(src, dest)

    with monkeypatch.context() as patch:
        patch.setattr(ws, "_copy_file", fail_final_write)
        with pytest.raises(WorkspaceCommitError) as failure:
            ws.commit(stage)

    assert str(failure.value.cause) == "last write interrupted"
    assert _snapshot(root) == originals
    assert list(tmp_path.iterdir()) == [root]
    ws.commit(_stage(ws, outputs))
    assert _snapshot(root) == originals | outputs
    assert list(tmp_path.iterdir()) == [root]
