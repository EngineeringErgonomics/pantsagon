from __future__ import annotations

import ast
import fnmatch
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import yaml


@dataclass(frozen=True)
class LayerRule:
    name: str
    include: list[str]
    deny: list[str]


@dataclass(frozen=True)
class Config:
    layers: list[LayerRule]


def load_config(path: Path) -> Config:
    data = yaml.safe_load(path.read_text()) or {}
    layers = []
    for name, rules in (data.get("layers") or {}).items():
        layers.append(
            LayerRule(name=name, include=rules.get("include", []), deny=rules.get("deny", []))
        )
    return Config(layers=layers)


def _matches_any(path: Path, patterns: list[str]) -> bool:
    # Match a relative pattern against the end of either an absolute or relative
    # path. A recursive glob consumes zero or more complete path components.
    @cache
    def matches(parts: tuple[str, ...], pattern: tuple[str, ...]) -> bool:
        if not pattern:
            return True
        if pattern[-1] == "**":
            return matches(parts, pattern[:-1]) or bool(parts and matches(parts[:-1], pattern))
        return bool(
            parts and fnmatch.fnmatch(parts[-1], pattern[-1]) and matches(parts[:-1], pattern[:-1])
        )

    return any(matches(path.parts, Path(pattern).parts) for pattern in patterns)


def _deny_hit(import_name: str, deny: list[str]) -> bool:
    return any(import_name == d or import_name.startswith(d + ".") for d in deny)


def scan_files(config: Config, files: list[Path]) -> list[str]:
    violations: list[str] = []
    for file in files:
        for layer in config.layers:
            if _matches_any(file, layer.include):
                tree = ast.parse(file.read_text(), filename=str(file))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            if _deny_hit(alias.name, layer.deny):
                                violations.append(
                                    f"{file}:{node.lineno} forbidden import '{alias.name}' in "
                                    f"layer {layer.name}"
                                )
                    elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                        if _deny_hit(node.module, layer.deny):
                            violations.append(
                                f"{file}:{node.lineno} forbidden import '{node.module}' in "
                                f"layer {layer.name}"
                            )
    return violations


def scan_tree(config: Config, root: Path) -> list[str]:
    files: list[Path] = [p for p in root.rglob("*.py") if p.is_file()]
    return scan_files(config, files)
