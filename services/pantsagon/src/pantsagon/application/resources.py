"""Locate the same bundled resources in a source tree, wheel, or Pants sandbox."""

import os
from pathlib import Path


def _resource_path(relative: str, stripped: str) -> Path:
    buildroot = os.environ.get("PANTS_BUILDROOT")
    roots = [Path(buildroot)] if buildroot else []
    roots.extend(Path(__file__).resolve().parents)
    roots.append(Path.cwd())
    for root in roots:
        # Pants strips source roots from resources when building a PEX.
        for path in (root / relative, root / stripped):
            if path.is_file():
                return path
    raise FileNotFoundError(f"Missing bundled resource: {relative}")


def bundled_packs_root() -> Path:
    return _resource_path("packs/_index.json", "_index.json").parent


def schema_path(name: str) -> Path:
    return _resource_path(f"shared/contracts/schemas/{name}", f"schemas/{name}")
