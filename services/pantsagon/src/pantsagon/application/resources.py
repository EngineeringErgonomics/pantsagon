"""Locate the same bundled resources in a source tree, wheel, or Pants sandbox."""

from pathlib import Path

from pantsagon.application.pack_index import bundle_roots, bundled_packs_root

__all__ = ["bundled_packs_root", "schema_path"]


def schema_path(name: str) -> Path:
    relative = Path("shared/contracts/schemas") / name
    for root in bundle_roots():
        # Pants strips source roots from resources when building a PEX.
        for path in (root / relative, root / "schemas" / name):
            if path.is_file():
                return path
    raise FileNotFoundError(f"Missing bundled resource: {relative}")
