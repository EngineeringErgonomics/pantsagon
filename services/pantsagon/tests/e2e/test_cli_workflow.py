import json
import shutil
import tomllib

import jsonschema
import pytest
from pantsagon.application.resources import bundled_packs_root, schema_path
from pantsagon.entrypoints.cli import app
from typer.testing import CliRunner


def _invoke(*args, expected=0):
    result = CliRunner().invoke(app, [*args, "--json"], catch_exceptions=False)
    payload = json.loads(result.stdout)
    assert result.exit_code == payload["exit_code"] == expected, payload
    schema = json.loads(schema_path("result.schema.v1.json").read_text())
    jsonschema.validate(payload, schema)
    return payload


def test_services_round_trip(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _invoke(
        "init",
        "project",
        "--lang",
        "python",
        "--services",
        "monitor-cost,governance",
        "--feature",
        "openapi",
        "--feature",
        "docker",
    )
    project = tmp_path / "project"
    monkeypatch.chdir(project)
    _invoke("validate", "--strict")
    _invoke("add-service", "user-billing")
    _invoke("validate", "--strict")

    lock = tomllib.loads((project / ".pantsagon.toml").read_text())
    services = ["monitor-cost", "governance", "user-billing"]
    assert lock["selection"]["services"] == services
    assert lock["resolved"]["answers"]["service_name"] == "monitor-cost"
    assert lock["resolved"]["answers"]["service_pkg"] == "monitor_cost"
    assert "Primary service: monitor-cost" in (project / "README.md").read_text()
    for name in services:
        pkg = name.replace("-", "_")
        assert lock["resolved"]["answers"]["service_packages"][name] == pkg
        root = project / "services" / name
        assert (root / "src" / pkg / "entrypoints/main.py").is_file()
        build = (root / "BUILD").read_text()
        assert f"{pkg}.entrypoints.main:main" in build
        assert f'repository="{name}"' in build
        assert f'output_path="{name}.pex"' in build
        assert f"COPY {name}.pex /app/app.pex" in (root / "Dockerfile").read_text()
        assert (project / "shared/contracts/openapi" / f"{name}.yaml").is_file()

    layer = project / "services/monitor-cost/src/monitor_cost/domain"
    layer.rename(layer.with_name("removed"))
    diagnostics = _invoke("validate", expected=2)["diagnostics"]
    assert [d["code"] for d in diagnostics] == ["REPO_LAYER_MISSING"]
    assert diagnostics[0]["location"]["path"] == str(layer.relative_to(project))


def test_init_default_service_is_locked(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _invoke("init", ".", "--lang", "python")
    lock = tomllib.loads((tmp_path / ".pantsagon.toml").read_text())
    assert lock["selection"]["services"] == ["service"]
    assert lock["resolved"]["answers"]["repo_name"] == tmp_path.name
    assert (tmp_path / "services/service").is_dir()
    _invoke("validate")


@pytest.mark.parametrize(
    "args, code",
    [
        (["--services", "orders,orders"], "SERVICE_EXISTS"),
        (["--augmented-coding", "unknown"], "LOCK_SCHEMA_INVALID"),
    ],
)
def test_invalid_init_leaves_no_output(tmp_path, args, code):
    repo = tmp_path / "project"
    result = _invoke("init", str(repo), "--lang", "python", *args, expected=2)
    assert result["diagnostics"][0]["code"] == code
    assert not repo.exists()


def test_init_rejects_mismatched_bundled_pack(tmp_path, monkeypatch):
    packs = shutil.copytree(bundled_packs_root(), tmp_path / "packs")
    manifest = packs / "python/pack.yaml"
    original = manifest.read_text()
    manifest.write_text(original.replace("id: pantsagon.python", "id: local.other"))
    monkeypatch.setenv("PANTS_BUILDROOT", str(tmp_path))
    repo = tmp_path / "project"
    result = _invoke("init", str(repo), "--lang", "python", expected=2)
    assert result["diagnostics"][0]["code"] == "LOCK_PACK_INVALID"
    assert not repo.exists()


def test_failed_add_service_preserves_lock(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _invoke("init", ".", "--lang", "python", "--services", "orders")
    lock = tmp_path / ".pantsagon.toml"
    original = lock.read_text()
    result = _invoke("add-service", "cart", "--lang", "unknown", expected=2)
    assert result["diagnostics"][0]["code"] == "PACK_INDEX_UNKNOWN_LANGUAGE"
    assert lock.read_text() == original
    assert not (tmp_path / "services/cart").exists()

    different_version = original.replace('version = "1.0.0"', 'version = "1.1.0"')
    lock.write_text(different_version)
    for command in (["add-service", "cart"], ["validate"]):
        result = _invoke(*command, expected=2)
        assert result["diagnostics"][0]["code"] == "LOCK_PACK_INVALID"
        assert lock.read_text() == different_version
        assert not (tmp_path / "services/cart").exists()


def test_init_nested_path_and_workspace_error(tmp_path):
    target = tmp_path / "repos/new"
    _invoke("init", str(target), "--lang", "python")
    assert (target / ".pantsagon.toml").is_file()
    conflict = tmp_path / "repo-file"
    conflict.write_text("keep")
    result = _invoke("init", str(conflict), "--lang", "python", expected=3)
    assert result["diagnostics"][0]["code"] == "WORKSPACE_FAILED"
    assert conflict.read_text() == "keep"


def test_validate_reports_invalid_settings_and_missing_lock(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(app, ["validate"])
    assert result.exit_code == 2
    assert "LOCK_MISSING" in result.output
    lock = tmp_path / ".pantsagon.toml"
    lock.write_text(
        'settings = "strict"\n[tool]\nname = "pantsagon"\nversion = "1.0.0"\n[resolved]\npacks=[]\n'
    )
    for command in (["validate"], ["add-service", "cart"]):
        result = _invoke(*command, expected=2)
        assert result["diagnostics"][0]["code"] == "LOCK_SCHEMA_INVALID"
