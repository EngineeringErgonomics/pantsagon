from pathlib import Path

import pytest

from pantsagon.application.pack_index import bundled_packs_root
from pantsagon.application.repo_lock import write_lock


def _base_lock(repo_path: Path) -> dict:
    return {
        "tool": {"name": "pantsagon", "version": "1.0.0"},
        "settings": {
            "renderer": "copier",
            "strict": False,
            "strict_manifest": True,
            "allow_hooks": False,
        },
        "selection": {
            "languages": ["python"],
            "features": ["openapi", "docker"],
            "services": [],
            "augmented_coding": "none",
        },
        "resolved": {
            "packs": [
                {"id": "pantsagon.core", "version": "1.0.0", "source": "bundled"},
                {"id": "pantsagon.python", "version": "1.0.0", "source": "bundled"},
                {"id": "pantsagon.openapi", "version": "1.0.0", "source": "bundled"},
                {"id": "pantsagon.docker", "version": "1.0.0", "source": "bundled"},
            ],
            "answers": {"repo_name": repo_path.name},
        },
    }


@pytest.fixture
def service_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Prepare an isolated repo whose bundled resources survive a change of cwd."""
    root = bundled_packs_root().parent
    monkeypatch.setenv("PANTS_BUILDROOT", str(root))
    write_lock(tmp_path / ".pantsagon.toml", _base_lock(tmp_path))
    return tmp_path
