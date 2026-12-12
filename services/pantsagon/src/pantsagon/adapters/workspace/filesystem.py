import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

from pantsagon.adapters.errors import WorkspaceCommitError, WorkspaceRollbackError
from pantsagon.adapters.output_tree import plan_output


class FilesystemWorkspace:
    def __init__(self, root: Path) -> None:
        self.root = root
        self._stages: set[Path] = set()

    def _copy_file(self, src: Path, dest: Path) -> None:
        # Replace one directory entry at a time, even when staging is on another volume.
        with tempfile.TemporaryDirectory(
            prefix="pantsagon-write-", dir=dest.parent
        ) as tmp:
            pending = Path(tmp) / "file"
            shutil.copy2(src, pending)
            pending.replace(dest)

    def begin_transaction(self) -> Path:
        try:
            stage = Path(
                tempfile.mkdtemp(prefix="pantsagon-stage-", dir=self.root.parent)
            )
        except OSError as exc:
            raise WorkspaceCommitError(
                f"Could not stage output in {self.root.parent}: {exc.strerror}",
                cause=exc,
            ) from exc
        self._stages.add(stage)
        return stage

    def _rollback(
        self,
        created_files: list[Path],
        overwritten_files: dict[Path, Path],
        created_dirs: list[Path],
    ) -> list[dict[str, str]]:
        failures: list[dict[str, str]] = []

        def attempt(action: str, path: Path, undo: Callable[[], None]) -> None:
            try:
                undo()
            except Exception as exc:
                # One failed restore must not prevent recovery of the other files.
                failures.append(
                    {
                        "action": action,
                        "path": str(path.relative_to(self.root)),
                        "error": type(exc).__name__,
                    }
                )

        for copied in reversed(created_files):
            attempt("remove file", copied, lambda: copied.unlink(missing_ok=True))
        for dest, backup in overwritten_files.items():
            attempt("restore file", dest, lambda: self._copy_file(backup, dest))
        for directory in reversed(created_dirs):
            attempt("remove directory", directory, directory.rmdir)
        return failures

    def commit(self, stage: Path) -> None:
        if stage not in self._stages:
            raise WorkspaceCommitError(
                "Expected a staging directory created by this workspace"
            )
        self._stages.remove(stage)

        created_files: list[Path] = []
        created_dirs: list[Path] = []
        overwritten_files: dict[Path, Path] = {}
        backup_root: Path | None = None
        cleanup_backups = False
        try:
            directories, files = plan_output(stage, self.root)
            backup_root = Path(
                tempfile.mkdtemp(prefix="pantsagon-backup-", dir=self.root.parent)
            )
            for rel in directories:
                dest = self.root / rel
                if not dest.exists():
                    dest.mkdir()
                    created_dirs.append(dest)

            for rel in files:
                dest = self.root / rel
                if dest.exists():
                    backup = backup_root / rel
                    backup.parent.mkdir(parents=True, exist_ok=True)
                    # Never leave a partial original in the recovery directory.
                    self._copy_file(dest, backup)
                    overwritten_files[dest] = backup
                else:
                    created_files.append(dest)
                self._copy_file(stage / rel, dest)
            cleanup_backups = True
        except (Exception, KeyboardInterrupt) as exc:
            failures = self._rollback(created_files, overwritten_files, created_dirs)
            if failures and backup_root is not None:
                recovery = str(backup_root.absolute())
                actions = ", ".join(f"{f['action']} {f['path']}" for f in failures)
                raise WorkspaceRollbackError(
                    f"Rollback incomplete. Could not {actions}.",
                    details={"backup_dir": recovery, "failed_operations": failures},
                    hint=(
                        f"Check the workspace before retrying. Recover original files from "
                        f"{recovery} using the same relative paths."
                    ),
                    cause=exc if isinstance(exc, Exception) else None,
                ) from exc
            cleanup_backups = True
            if isinstance(exc, (WorkspaceCommitError, KeyboardInterrupt)):
                raise
            raise WorkspaceCommitError("Workspace commit failed", cause=exc) from exc
        finally:
            shutil.rmtree(stage, ignore_errors=True)
            if cleanup_backups and backup_root is not None:
                shutil.rmtree(backup_root, ignore_errors=True)
