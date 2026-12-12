import stat
from pathlib import Path

from pantsagon.adapters.errors import WorkspaceCommitError


def plan_output(stage: Path, root: Path | None = None) -> tuple[list[Path], list[Path]]:
    """Check parents before children, without following links in either tree."""
    directories: list[Path] = []
    files: list[Path] = []

    def visit(path: Path) -> None:
        rel = path.relative_to(stage)
        kind = stat.S_IFMT(path.lstat().st_mode)
        if (
            kind not in (stat.S_IFDIR, stat.S_IFREG)
            or (path == stage and kind != stat.S_IFDIR)
            or path.is_junction()
        ):
            raise WorkspaceCommitError(
                f"Expected a regular file or directory in staging: {rel}"
            )

        if root is not None:
            target = root / rel
            try:
                existing = target.lstat()
            except FileNotFoundError:
                pass
            else:
                if stat.S_IFMT(existing.st_mode) != kind or target.is_junction():
                    expected = "directory" if kind == stat.S_IFDIR else "regular file"
                    raise WorkspaceCommitError(
                        f"Expected a {expected} at output path: {rel}"
                    )

        if kind == stat.S_IFDIR:
            directories.append(rel)
            for child in sorted(path.iterdir()):
                visit(child)
        else:
            files.append(rel)

    visit(stage)
    return directories, files
