import json

from pantsagon.application.pack_index import bundled_packs_root, load_pack_index, resolve_pack_ids


def test_bundled_packs_ignore_test_directory(tmp_path, monkeypatch):
    bundled = tmp_path / "packs"
    bundled.mkdir()
    (bundled / "_index.json").write_text("{}")
    tests = tmp_path / "services/pantsagon/tests"
    (tests / "packs").mkdir(parents=True)
    monkeypatch.delenv("PANTS_BUILDROOT", raising=False)
    monkeypatch.chdir(tests)
    assert bundled_packs_root() == bundled


def test_explicit_buildroot_wins_even_without_a_pack_index(tmp_path, monkeypatch):
    (tmp_path / "packs").mkdir()
    monkeypatch.setenv("PANTS_BUILDROOT", str(tmp_path))
    assert bundled_packs_root() == tmp_path / "packs"


def test_resolve_pack_ids_from_index(tmp_path):
    index_path = tmp_path / "_index.json"
    index_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "base_packs": ["pantsagon.core"],
                "languages": {"python": ["pantsagon.python"]},
                "features": {"openapi": ["pantsagon.openapi"], "docker": ["pantsagon.docker"]},
            }
        ),
        encoding="utf-8",
    )
    index = load_pack_index(index_path)
    result = resolve_pack_ids(index, languages=["python"], features=["openapi", "docker"])
    assert result.diagnostics == []
    assert result.value == [
        "pantsagon.core",
        "pantsagon.python",
        "pantsagon.openapi",
        "pantsagon.docker",
    ]


def test_resolve_pack_ids_unknown_language(tmp_path):
    index_path = tmp_path / "_index.json"
    index_path.write_text(
        json.dumps({"schema_version": 1, "base_packs": ["pantsagon.core"], "languages": {}, "features": {}}),
        encoding="utf-8",
    )
    index = load_pack_index(index_path)
    result = resolve_pack_ids(index, languages=["elixir"], features=[])
    assert any(d.code == "PACK_INDEX_UNKNOWN_LANGUAGE" for d in result.diagnostics)
