from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any, cast

import jsonschema

from pantsagon.application.resources import schema_path
from pantsagon.domain.diagnostics import Diagnostic, FileLocation, Severity
from pantsagon.domain.naming import validate_pack_id
from pantsagon.domain.result import Result

LockDict = dict[str, Any]


def validate_lock(lock: LockDict) -> list[Diagnostic]:
    schema = json.loads(schema_path("repo-lock.schema.v1.json").read_text())
    try:
        jsonschema.validate(lock, schema)
    except jsonschema.ValidationError as exc:
        return [
            Diagnostic(
                code="LOCK_SCHEMA_INVALID",
                rule="lock.schema",
                severity=Severity.ERROR,
                message=f"{exc.json_path}: {exc.message}",
            )
        ]
    entries = lock["resolved"]["packs"]
    if not entries:
        return [
            Diagnostic(
                code="LOCK_SECTION_MISSING",
                rule="lock.section",
                severity=Severity.ERROR,
                message="Missing [resolved.packs] entries in .pantsagon.toml",
            )
        ]

    diagnostics: list[Diagnostic] = []
    seen: set[str] = set()
    for entry in entries:
        pack_id = entry["id"]
        diagnostics.extend(validate_pack_id(pack_id))
        if not entry["version"]:
            diagnostics.append(
                Diagnostic(
                    code="LOCK_PACK_INVALID",
                    rule="lock.resolved.packs",
                    severity=Severity.ERROR,
                    message=f"Missing pack version: {pack_id}",
                )
            )
        if pack_id in seen:
            diagnostics.append(
                Diagnostic(
                    code="LOCK_PACK_DUPLICATE",
                    rule="lock.resolved.packs",
                    severity=Severity.ERROR,
                    message=f"Duplicate pack id: {pack_id}",
                )
            )
        seen.add(pack_id)
    return diagnostics


def validate_pin(entry: LockDict, manifest: LockDict) -> list[Diagnostic]:
    expected = f"{entry['id']}@{entry['version']}"
    actual = f"{manifest.get('id')}@{manifest.get('version')}"
    if entry["id"] == manifest.get("id") and entry["version"] == manifest.get("version"):
        return []
    return [
        Diagnostic(
            code="LOCK_PACK_INVALID",
            rule="lock.resolved.packs",
            severity=Severity.ERROR,
            message=f"Expected pinned pack {expected}, found {actual}",
        )
    ]


def lock_list(value: Any) -> list[Any]:
    return list(cast(list[Any], value)) if isinstance(value, list) else []


def read_lock(path: Path) -> Result[LockDict]:
    if not path.exists():
        return Result(
            diagnostics=[
                Diagnostic(
                    code="LOCK_MISSING",
                    rule="lock.exists",
                    severity=Severity.ERROR,
                    message=".pantsagon.toml not found",
                )
            ]
        )
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        return Result(
            diagnostics=[
                Diagnostic(
                    code="LOCK_PARSE_FAILED",
                    rule="lock.parse",
                    severity=Severity.ERROR,
                    message=str(e),
                    location=FileLocation(str(path)),
                )
            ]
        )
    return Result(value=data)


def _toml_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return f'"{_toml_escape(value)}"'
    if isinstance(value, list):
        inner = ", ".join(_toml_value(item) for item in value)
        return f"[{inner}]"
    return f'"{_toml_escape(str(value))}"'


def _render_table(lines: list[str], name: str, mapping: dict[str, Any]) -> None:
    lines.append(f"[{name}]")
    for key in sorted(mapping.keys()):
        lines.append(f"{key} = {_toml_value(mapping[key])}")
    lines.append("")


def _fallback_dumps(lock: LockDict) -> str:
    lines: list[str] = []
    tool = lock.get("tool", {}) if isinstance(lock.get("tool"), dict) else {}
    settings = lock.get("settings", {}) if isinstance(lock.get("settings"), dict) else {}
    selection = lock.get("selection", {}) if isinstance(lock.get("selection"), dict) else {}
    resolved = lock.get("resolved", {}) if isinstance(lock.get("resolved"), dict) else {}

    _render_table(lines, "tool", tool)
    if settings:
        _render_table(lines, "settings", settings)
    if selection:
        _render_table(lines, "selection", selection)

    packs = resolved.get("packs") if isinstance(resolved.get("packs"), list) else []
    for pack in packs:
        if not isinstance(pack, dict):
            continue
        lines.append("[[resolved.packs]]")
        for key in ("id", "version", "source", "location", "ref", "digest"):
            if pack.get(key) is not None:
                lines.append(f"{key} = {_toml_value(pack[key])}")
        lines.append("")

    answers = resolved.get("answers") if isinstance(resolved.get("answers"), dict) else {}
    if answers:
        _render_table(lines, "resolved.answers", answers)

    return "\n".join(lines).rstrip() + "\n"


def write_lock(path: Path, lock: LockDict) -> None:
    try:
        import tomli_w

        content = tomli_w.dumps(lock)
    except ModuleNotFoundError:
        content = _fallback_dumps(lock)
    path.write_text(content, encoding="utf-8")


def effective_strict(cli_strict: bool | None, lock: LockDict | None) -> bool:
    if cli_strict is not None:
        return cli_strict
    if lock is None:
        return False
    settings: LockDict | None = lock.get("settings")
    return isinstance(settings, dict) and settings.get("strict") is True


def project_reserved_services(lock: LockDict | None) -> set[str]:
    if not lock:
        return set()
    settings: LockDict | None = lock.get("settings")
    naming: LockDict | None = settings.get("naming") if isinstance(settings, dict) else None
    reserved: list[object] | None = (
        naming.get("reserved_services") if isinstance(naming, dict) else None
    )
    return {s for s in reserved if isinstance(s, str)} if isinstance(reserved, list) else set()
