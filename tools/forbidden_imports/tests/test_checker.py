from pathlib import Path

from forbidden_imports.checker import load_config, scan_files


def test_ports_reject_framework_import(tmp_path: Path) -> None:
    cfg = tmp_path / "forbidden_imports.yaml"
    cfg.write_text(
        "layers:\n  ports:\n    include: ['ports/*.py']\n    deny: ['fastapi', 'requests']\n"
    )
    bad = tmp_path / "ports" / "bad.py"
    bad.parent.mkdir(parents=True)
    bad.write_text("import fastapi\n")

    config = load_config(cfg)
    violations = scan_files(config, [bad])
    assert violations, "Expected a violation for ports layer"


def test_recursive_layer_glob_includes_direct_and_nested_modules(tmp_path):
    cfg = tmp_path / "config.yaml"
    cfg.write_text(
        "layers:\n"
        "  domain:\n"
        "    include: ['services/**/src/**/domain/**/*.py']\n"
        "    deny: ['requests']\n"
    )
    layer = tmp_path / "services/orders/src/orders/domain"
    (layer / "nested").mkdir(parents=True)
    direct = layer / "direct.py"
    nested = layer / "nested/imports.py"
    local = layer / "relative.py"
    direct.write_text("import requests\n")
    nested.write_text("from requests.api import get\n")
    local.write_text("from .requests import OrderRequest\n")
    violations = scan_files(load_config(cfg), [direct, nested, local])
    assert len(violations) == 2
    assert str(direct) in violations[0]
    assert str(nested) in violations[1]
