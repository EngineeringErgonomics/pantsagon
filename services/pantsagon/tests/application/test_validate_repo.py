import tomllib

import pytest
import tomli_w

from pantsagon.application.init_repo import init_repo
from pantsagon.application.validate_repo import validate_repo


def test_validate_repo_missing_lock(tmp_path):
    result = validate_repo(repo_path=tmp_path)
    assert any(d.code == "LOCK_MISSING" for d in result.diagnostics)


def test_validate_repo_invalid_lock(tmp_path):
    (tmp_path / ".pantsagon.toml").write_text("not=toml:::")
    result = validate_repo(repo_path=tmp_path)
    assert any(d.code == "LOCK_PARSE_FAILED" for d in result.diagnostics)


def test_validate_repo_missing_service_dir(tmp_path):
    init_repo(repo_path=tmp_path, languages=["python"], services=["missing"], features=[], renderer="copier")
    svc_dir = tmp_path / "services" / "missing"
    if svc_dir.exists():
        for path in sorted(svc_dir.rglob("*"), reverse=True):
            if path.is_file():
                path.unlink()
            elif path.is_dir():
                path.rmdir()
        svc_dir.rmdir()
    result = validate_repo(repo_path=tmp_path)
    assert any(d.code == "REPO_SERVICE_MISSING" for d in result.diagnostics)


def test_validate_repo_pack_not_found(tmp_path):
    init_repo(repo_path=tmp_path, languages=["python"], services=["svc"], features=[], renderer="copier")
    lock_path = tmp_path / ".pantsagon.toml"
    lock = tomllib.loads(lock_path.read_text(encoding="utf-8"))
    lock["resolved"]["packs"][0]["id"] = "pantsagon.missing"
    lock_path.write_text(tomli_w.dumps(lock), encoding="utf-8")

    result = validate_repo(repo_path=tmp_path)
    assert any(d.code == "PACK_NOT_FOUND" for d in result.diagnostics)


@pytest.mark.parametrize("layout", ["src/monitor_cost", "."])
def test_validate_python_layers_in_generated_and_flat_layouts(tmp_path, layout):
    init_repo(tmp_path, ["python"], ["monitor-cost"], [], renderer="copier")
    root = tmp_path / "services/monitor-cost" / layout
    for layer in ("domain", "ports", "application", "adapters", "entrypoints"):
        (root / layer).mkdir(parents=True)
    assert validate_repo(tmp_path).exit_code == 0

    (root / "domain").rmdir()
    result = validate_repo(tmp_path)
    assert result.exit_code == 2
    assert [d.code for d in result.diagnostics] == ["REPO_LAYER_MISSING"]
    assert result.diagnostics[0].location.path == str(root / "domain")


def test_flat_layers_can_coexist_with_a_package_but_cannot_be_split(tmp_path):
    init_repo(tmp_path, ["python"], ["monitor-cost"], [], renderer="copier")
    service = tmp_path / "services/monitor-cost"
    package = service / "src/monitor_cost"
    package.mkdir(parents=True)
    (package / "__init__.py").touch()
    for layer in ("domain", "ports", "application", "adapters", "entrypoints"):
        (service / layer).mkdir()
    assert validate_repo(tmp_path).exit_code == 0

    (service / "domain").rename(package / "domain")
    result = validate_repo(tmp_path)
    assert result.exit_code == 2
    assert [d.code for d in result.diagnostics] == ["REPO_LAYER_MISSING"]
    assert result.diagnostics[0].location.path == str(service / "domain")
