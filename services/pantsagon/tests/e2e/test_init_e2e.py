import json
from pathlib import Path

from typer.testing import CliRunner

from pantsagon.entrypoints.cli import app


def test_init_generates_core_files(tmp_path, monkeypatch):
    monkeypatch.setenv("PANTSAGON_DETERMINISTIC", "1")
    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "init",
            str(tmp_path),
            "--lang",
            "python",
            "--services",
            "monitors",
            "--feature",
            "openapi",
            "--feature",
            "docker",
        ],
    )
    assert result.exit_code == 0
    assert (tmp_path / "pants.toml").exists()
    assert (tmp_path / ".pantsagon.toml").exists()
    service_root = tmp_path / "services" / "monitors"
    assert (service_root / "src" / "monitors" / "domain" / "__init__.py").exists()
    assert (service_root / "Dockerfile").exists()
    assert (
        tmp_path
        / "shared"
        / "contracts"
        / "openapi"
        / "monitors.yaml"
    ).exists()

    monkeypatch.setenv("PANTS_BUILDROOT", str(Path.cwd()))
    monkeypatch.chdir(tmp_path)
    added = runner.invoke(app, ["add-service", "monitor-cost", "--lang", "python", "--json"])
    assert added.exit_code == 0, added.output
    assert json.loads(added.stdout)["exit_code"] == 0

    validated = runner.invoke(app, ["validate", "--json", "--strict"])
    assert validated.exit_code == 0, validated.output
    assert json.loads(validated.stdout)["diagnostics"] == []
