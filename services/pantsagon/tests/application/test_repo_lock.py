import tomllib

from pantsagon.application.repo_lock import read_lock, write_lock


def test_read_lock_missing(tmp_path):
    result = read_lock(tmp_path / ".pantsagon.toml")
    assert any(d.code == "LOCK_MISSING" for d in result.diagnostics)


def test_write_lock_roundtrip(tmp_path):
    lock = {
        "tool": {"name": "pantsagon", "version": "1.0.0"},
        "settings": {
            "renderer": "copier",
            "strict": False,
            "strict_manifest": True,
            "allow_hooks": False,
        },
        "selection": {
            "languages": ["python"],
            "features": ["openapi"],
            "services": ["svc"],
            "augmented_coding": "none",
        },
        "resolved": {
            "packs": [{"id": "pantsagon.core", "version": "1.0.0", "source": "bundled"}],
            "answers": {"repo_name": "demo"},
        },
    }
    path = tmp_path / ".pantsagon.toml"
    write_lock(path, lock)
    parsed = tomllib.loads(path.read_text(encoding="utf-8"))
    assert parsed["tool"]["name"] == "pantsagon"
    assert parsed["resolved"]["packs"][0]["id"] == "pantsagon.core"


def test_minimal_writer_preserves_extensions_and_failed_writes(tmp_path, monkeypatch):
    import sys

    import pytest

    monkeypatch.setitem(sys.modules, "tomli_w", None)
    path = tmp_path / ".pantsagon.toml"
    lock = {
        "settings": {"naming": {"reserved_services": ["web", "api"]}, "strict": False},
        "selection": {"languages": ["python"]},
        "resolved": {
            "packs": [{"id": "base", "ref": "v2", "params": {"size": 2}}],
            "answers": {"literal.key": '日本語\n\x01\x7f"\\', "space key": [True, ""]},
        },
        "custom": {"empty": {}, "list": [{"key": 0.5}]},
    }
    write_lock(path, lock)
    assert read_lock(path).value == lock
    snapshot = path.read_bytes()
    write_lock(path, dict(reversed(list(lock.items()))))
    assert path.read_bytes() == snapshot
    with pytest.raises(TypeError):
        write_lock(path, {"bad": object()})
    assert path.read_bytes() == snapshot
