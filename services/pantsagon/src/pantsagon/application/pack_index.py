from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import yaml

from pantsagon.domain.diagnostics import Diagnostic, Severity
from pantsagon.domain.result import Result


@dataclass(frozen=True)
class PackIndex:
    base_packs: list[str]
    languages: dict[str, list[str]]
    features: dict[str, list[str]]


def bundle_roots() -> list[Path]:
    """Search the explicit build root, the working tree, then the installed sources."""
    cwd = Path.cwd().resolve()
    roots = [cwd, *cwd.parents, *Path(__file__).resolve().parents]
    if buildroot := os.environ.get("PANTS_BUILDROOT"):
        roots.insert(0, Path(buildroot))
    return list(dict.fromkeys(roots))


def bundled_packs_root() -> Path:
    buildroot = os.environ.get("PANTS_BUILDROOT")
    # A tests/packs directory can sit closer to the caller than the real bundle.
    fallback = None
    for root in bundle_roots():
        packs = root / "packs"
        if (packs / "_index.json").is_file():
            return packs
        # Pants strips the packs source root from the CLI's PEX resources.
        if (root / "_index.json").is_file() and (root / "core/pack.yaml").is_file():
            return root
        if buildroot and root == Path(buildroot):
            return packs
        if fallback is None and packs.is_dir():
            fallback = packs
    if fallback is not None:
        return fallback
    raise FileNotFoundError("Could not locate bundled packs directory")


def bundled_pack_path(pack_id: str) -> Path:
    return bundled_packs_root() / pack_id.split(".")[-1]


def load_manifest(pack_path: Path) -> dict[str, Any]:
    try:
        raw: object = yaml.safe_load((pack_path / "pack.yaml").read_text()) or {}
    except FileNotFoundError:
        return {}
    return cast(dict[str, Any], raw) if isinstance(raw, dict) else {}


def required_pack_ids(manifest: dict[str, Any]) -> list[str]:
    requires_block: dict[str, Any] | None = manifest.get("requires")
    if isinstance(requires_block, dict):
        raw: list[object] | None = requires_block.get("packs")
        if isinstance(raw, list):
            return [str(item) for item in raw]
    return []


def _as_list_map(raw: Any) -> dict[str, list[str]]:
    if not isinstance(raw, dict):
        return {}
    mapped: dict[str, list[str]] = {}
    for key, value in raw.items():
        if isinstance(value, list):
            mapped[str(key)] = [str(item) for item in value]
    return mapped


def load_pack_index(path: Path) -> PackIndex:
    raw = json.loads(path.read_text(encoding="utf-8"))
    base = raw.get("base_packs")
    base_packs = [str(item) for item in base] if isinstance(base, list) else []
    languages = _as_list_map(raw.get("languages"))
    features = _as_list_map(raw.get("features"))
    return PackIndex(base_packs=base_packs, languages=languages, features=features)


def resolve_pack_ids(
    index: PackIndex, languages: list[str], features: list[str]
) -> Result[list[str]]:
    diagnostics: list[Diagnostic] = []
    packs: list[str] = []
    packs.extend(index.base_packs)

    for lang in languages:
        if lang not in index.languages:
            diagnostics.append(
                Diagnostic(
                    code="PACK_INDEX_UNKNOWN_LANGUAGE",
                    rule="pack.index.language",
                    severity=Severity.ERROR,
                    message=f"Unknown language in pack index: {lang}",
                )
            )
            continue
        packs.extend(index.languages[lang])

    for feature in features:
        if feature not in index.features:
            diagnostics.append(
                Diagnostic(
                    code="PACK_INDEX_UNKNOWN_FEATURE",
                    rule="pack.index.feature",
                    severity=Severity.ERROR,
                    message=f"Unknown feature in pack index: {feature}",
                )
            )
            continue
        packs.extend(index.features[feature])

    seen: set[str] = set()
    ordered: list[str] = []
    for pack_id in packs:
        if pack_id not in seen:
            seen.add(pack_id)
            ordered.append(pack_id)

    return Result(value=ordered, diagnostics=diagnostics)
