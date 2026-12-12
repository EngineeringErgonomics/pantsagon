import importlib.util
from pathlib import Path

import pytest
from pantsagon.application.repo_lock import write_lock
from pantsagon.entrypoints.cli import app
from typer.testing import CliRunner

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("copier") is None,
    reason="copier not installed",
)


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


def test_cli_add_service_renders_scoped_files(tmp_path, monkeypatch):
    write_lock(tmp_path / ".pantsagon.toml", _base_lock(tmp_path))
    monkeypatch.chdir(tmp_path)

    runner = CliRunner()
    result = runner.invoke(
        app,
        ["add-service", "monitor-cost", "--lang", "python"],
    )
    assert result.exit_code == 0

    service_root = tmp_path / "services" / "monitor-cost"
    assert (service_root / "src" / "monitor_cost" / "domain").exists()
    assert (service_root / "Dockerfile").exists()
    assert (tmp_path / "shared" / "contracts" / "openapi" / "monitor-cost.yaml").exists()
