import json
import os
import subprocess
import sys
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier


def _cli(cwd, *args):
    # CLI output redirection and the working directory are process-wide. Start each
    # command in its own interpreter with the same dependencies as the test runner.
    env = {
        **os.environ,
        "PANTSAGON_DETERMINISTIC": "1",
        "PANTS_BUILDROOT": str(Path.cwd()),
        "PYTHONPATH": os.pathsep.join(map(os.path.abspath, sys.path)),
    }
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            "from pantsagon.entrypoints.cli import app; app()",
            *args,
            "--json",
        ],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    result = json.loads(proc.stdout)
    assert result["command"] == args[0]
    assert result["exit_code"] == 0
    assert result["diagnostics"] == []


def test_parallel_independent_cli_workspaces(tmp_path):
    start = Barrier(2, timeout=30)

    def exercise(team):
        name = f"{team}-api"
        worker = f"{team}-worker"
        root = tmp_path / team
        start.wait()
        _cli(
            tmp_path,
            "init",
            str(root),
            "--lang",
            "python",
            "--services",
            name,
            "--feature",
            "openapi",
            "--feature",
            "docker",
        )
        readme = root / "services" / name / "README.md"
        readme.write_text(f"owner: {team}")
        _cli(root, "add-service", worker)
        _cli(root, "validate", "--strict")

        lock = tomllib.loads((root / ".pantsagon.toml").read_text())
        assert lock["selection"]["services"] == [name, worker]
        assert {p.name for p in (root / "services").iterdir()} == {name, worker}
        assert readme.read_text() == f"owner: {team}"
        for service in (name, worker):
            assert (root / "services" / service / "Dockerfile").is_file()
            spec = root / "shared" / "contracts" / "openapi" / f"{service}.yaml"
            assert spec.is_file()
        assert not list(root.glob("pantsagon-*"))

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(exercise, ("orders", "shipping")))
    assert {p.name for p in tmp_path.iterdir()} == {"orders", "shipping"}
