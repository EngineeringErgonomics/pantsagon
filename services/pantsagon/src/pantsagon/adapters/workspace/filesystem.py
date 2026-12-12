import shutil
import tempfile
from pathlib import Path

from pantsagon.adapters.errors import WorkspaceCommitError


class FilesystemWorkspace:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _copy_file(self, src: Path, dest: Path) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)

    def begin_transaction(self) -> Path:
        parent = self.root.parent
        while not parent.exists():
            parent = parent.parent
        return Path(tempfile.mkdtemp(prefix="pantsagon-stage-", dir=parent))

    def commit(self, stage: Path) -> None:
        created_files: list[Path] = []
        created_dirs: list[Path] = []
        overwritten_files: dict[Path, Path] = {}
        backup_root = Path(
            tempfile.mkdtemp(prefix="pantsagon-backup-", dir=stage.parent)
        )

        def ensure_directory(directory: Path) -> None:
            if directory.exists():
                if not directory.is_dir():
                    raise NotADirectoryError(str(directory))
                return
            # Track each newly created ancestor for rollback, including the repo root.
            ensure_directory(directory.parent)
            directory.mkdir()
            created_dirs.append(directory)

        try:
            for path in stage.rglob("*"):
                rel = path.relative_to(stage)
                dest = self.root / rel
                if path.is_dir():
                    ensure_directory(dest)
                else:
                    ensure_directory(dest.parent)
                    if dest.is_dir():
                        raise IsADirectoryError(str(dest))
                    if dest.exists():
                        backup_path = backup_root / rel
                        backup_path.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(dest, backup_path)
                        overwritten_files[dest] = backup_path
                    else:
                        created_files.append(dest)
                    self._copy_file(path, dest)
        except Exception as e:
            for copied in reversed(created_files):
                if copied.exists():
                    copied.unlink()
            for dest, backup in overwritten_files.items():
                if backup.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(backup, dest)
            for directory in reversed(created_dirs):
                if directory.exists():
                    try:
                        directory.rmdir()
                    except OSError:
                        pass
            raise WorkspaceCommitError("Workspace commit failed", cause=e)
        finally:
            shutil.rmtree(stage, ignore_errors=True)
            shutil.rmtree(backup_root, ignore_errors=True)
