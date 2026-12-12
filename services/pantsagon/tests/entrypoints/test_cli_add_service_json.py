import importlib.util
import json

import pytest
from typer.testing import CliRunner

from pantsagon.entrypoints.cli import app


pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("copier") is None,
    reason="copier not installed",
)


def test_cli_add_service_json_output(service_repo, monkeypatch):
    monkeypatch.chdir(service_repo)

    runner = CliRunner()
    result = runner.invoke(
        app,
        ["add-service", "monitor-cost", "--lang", "python", "--json"],
    )
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["command"] == "add-service"
    assert payload["exit_code"] == 0
