import importlib.util

import pytest
from pantsagon.adapters.policy.pack_validator import PackPolicyEngine
from pantsagon.adapters.renderer.copier_renderer import CopierRenderer
from pantsagon.adapters.workspace.filesystem import FilesystemWorkspace
from pantsagon.application.add_service import add_service
from pantsagon.application.repo_lock import read_lock, write_lock

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("copier") is None,
    reason="copier not installed",
)


def test_add_service_renders_scoped_files(service_repo):
    result = add_service(
        repo_path=service_repo,
        name="monitor-cost",
        lang="python",
        renderer_port=CopierRenderer(),
        policy_engine=PackPolicyEngine(),
        workspace=FilesystemWorkspace(service_repo),
    )
    assert not [d for d in result.diagnostics if d.severity.value == "error"]

    service_root = service_repo / "services" / "monitor-cost"
    assert (service_root / "src" / "monitor_cost" / "domain").exists()
    assert (service_root / "Dockerfile").exists()
    assert (service_repo / "shared" / "contracts" / "openapi" / "monitor-cost.yaml").exists()

    assert not (service_repo / ".github").exists()
    assert not (service_repo / "pants.toml").exists()
    assert not (service_repo / "tools").exists()
    assert not (service_repo / "shared" / "foundation").exists()

    lock = read_lock(service_repo / ".pantsagon.toml").value
    assert lock is not None
    assert lock["selection"]["services"] == ["monitor-cost"]
    assert lock["resolved"]["answers"]["service_name"] == "monitor-cost"
    assert lock["resolved"]["answers"]["service_pkg"] == "monitor_cost"
    assert lock["resolved"]["answers"]["service_packages"]["monitor-cost"] == "monitor_cost"


def test_add_service_skips_openapi_readme_if_present(service_repo):
    readme_path = service_repo / "shared" / "contracts" / "openapi" / "README.md"
    readme_path.parent.mkdir(parents=True, exist_ok=True)
    readme_path.write_text("keep")

    result = add_service(
        repo_path=service_repo,
        name="monitor-cost",
        lang="python",
        renderer_port=CopierRenderer(),
        policy_engine=PackPolicyEngine(),
        workspace=FilesystemWorkspace(service_repo),
    )
    assert not [d for d in result.diagnostics if d.severity.value == "error"]
    assert readme_path.read_text() == "keep"


def test_strict_warning_cannot_commit_service(service_repo):
    lock_path = service_repo / ".pantsagon.toml"
    lock = read_lock(lock_path).value
    assert lock is not None
    local = service_repo / "local"
    local.mkdir()
    (local / "pack.yaml").write_text(
        "id: local.example\nversion: 1.0.0\ncompatibility: {pants: '>=2.0.0'}\n"
        "variables: [{name: repo_name, type: string, default: repo}]\n"
    )
    (local / "copier.yml").write_text("repo_name: {type: str, default: other}\n")
    lock["resolved"]["packs"].insert(
        0, {"id": "local.example", "version": "1.0.0", "source": "local", "location": "local"}
    )
    write_lock(lock_path, lock)
    original = lock_path.read_bytes()
    result = add_service(
        repo_path=service_repo,
        name="orders",
        lang="python",
        strict=True,
        renderer_port=CopierRenderer(),
        policy_engine=PackPolicyEngine(),
        workspace=FilesystemWorkspace(service_repo),
    )
    assert result.exit_code == 2
    assert result.diagnostics[0].code == "COPIER_DEFAULT_MISMATCH"
    assert lock_path.read_bytes() == original
    assert not (service_repo / "services").exists()
