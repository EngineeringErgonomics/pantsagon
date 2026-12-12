from __future__ import annotations

import json
import tomllib
from datetime import date, time
from pathlib import Path
from typing import Any, cast

from pantsagon.domain.diagnostics import Diagnostic, FileLocation, Severity
from pantsagon.domain.result import Result

LockDict = dict[str, Any]


def lock_list(value: Any) -> list[Any]:
    return list(value) if isinstance(value, list) else []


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


def _quote(text: object) -> str:
    if not isinstance(text, str):
        raise TypeError("TOML keys must be strings")
    return json.dumps(text, ensure_ascii=False).replace("\x7f", "\\u007f")


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return _quote(value)
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, list):
        return (
            "["
            + ", ".join(_toml_value(item) for item in cast(list[object], value))
            + "]"
        )
    if isinstance(value, dict):
        return "{" + ", ".join(_assignments(cast(LockDict, value))) + "}"
    raise TypeError(f"Unsupported TOML value {type(value).__name__}")


def _assignments(mapping: LockDict) -> list[str]:
    return [f"{_quote(key)} = {_toml_value(mapping[key])}" for key in sorted(mapping)]


def _fallback_dumps(lock: LockDict) -> str:
    content = "\n".join(_assignments(lock)) + "\n"
    tomllib.loads(content)
    return content


def write_lock(path: Path, lock: LockDict) -> None:
    try:
        import tomli_w
    except ModuleNotFoundError:
        content = _fallback_dumps(lock)
    else:
        content = tomli_w.dumps(lock)
    path.write_text(content, encoding="utf-8")


def effective_strict(cli_strict: bool | None, lock: LockDict | None) -> bool:
    if cli_strict is not None:
        return cli_strict
    if lock is None:
        return False
    return bool(lock.get("settings", {}).get("strict", False))


def project_reserved_services(lock: LockDict | None) -> set[str]:
    if not lock:
        return set()
    naming = lock.get("settings", {}).get("naming", {})
    return set(naming.get("reserved_services", []) or [])
