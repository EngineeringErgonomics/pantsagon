import importlib.util

import pytest
from typer.testing import CliRunner

from pantsagon.entrypoints.cli import app


pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("copier") is None,
    reason="copier not installed",
)


def test_cli_add_service_renders_scoped_files(service_repo, monkeypatch):
    monkeypatch.chdir(service_repo)

    runner = CliRunner()
    result = runner.invoke(
        app,
        ["add-service", "monitor-cost", "--lang", "python"],
    )
    assert result.exit_code == 0

    service_root = service_repo / "services" / "monitor-cost"
    assert (service_root / "src" / "monitor_cost" / "domain").exists()
    assert (service_root / "Dockerfile").exists()
    assert (
        service_repo
        / "shared"
        / "contracts"
        / "openapi"
        / "monitor-cost.yaml"
    ).exists()
