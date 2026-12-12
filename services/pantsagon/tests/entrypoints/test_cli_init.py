import json

from pantsagon.entrypoints.cli import app
from typer.testing import CliRunner


def test_cli_init_writes_lock(tmp_path):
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
        ],
    )
    assert result.exit_code == 0
    assert (tmp_path / ".pantsagon.toml").exists()


def test_cli_init_json_output(tmp_path):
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
            "--json",
        ],
    )
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["command"] == "init"
    assert payload["exit_code"] == 0


def test_cli_init_reports_output_conflict_as_json(tmp_path):
    (tmp_path / "README.md").mkdir()
    result = CliRunner().invoke(
        app, ["init", str(tmp_path), "--lang", "python", "--json"]
    )

    assert result.exit_code == 3
    payload = json.loads(result.stdout)
    assert payload["exit_code"] == 3
    assert payload["diagnostics"][0]["code"] == "WORKSPACE_COMMIT_FAILED"
    assert "README.md" in payload["diagnostics"][0]["message"]
    assert list(tmp_path.iterdir()) == [tmp_path / "README.md"]
