from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any

from pantsagon.application.pack_index import (
    bundled_pack_path,
    bundled_packs_root,
    load_pack_index,
    resolve_pack_ids,
)
from pantsagon.application.rendering import render_pack
from pantsagon.application.repo_lock import (
    effective_strict,
    lock_list,
    project_reserved_services,
    read_lock,
    validate_lock,
    validate_pin,
    write_lock,
)
from pantsagon.domain.diagnostics import Diagnostic, Severity
from pantsagon.domain.naming import BUILTIN_RESERVED_SERVICES, validate_service_name
from pantsagon.domain.pack import PackRef
from pantsagon.domain.result import Result
from pantsagon.domain.strictness import apply_strictness
from pantsagon.ports.policy_engine import PolicyEnginePort
from pantsagon.ports.renderer import RendererPort, RenderRequest
from pantsagon.ports.workspace import WorkspacePort

OPENAPI_PACK_ID = "pantsagon.openapi"


def _build_answers(lock: dict[str, Any], repo_path: Path, name: str) -> dict[str, Any]:
    existing: dict[str, Any] = lock["resolved"].get("answers", {})
    answers = dict(existing)
    service_pkg = name.replace("-", "_")
    service_packages: dict[str, str] = {}
    if isinstance(existing.get("service_packages"), dict):
        service_packages = dict(existing.get("service_packages", {}))
    service_packages[name] = service_pkg
    answers.setdefault("repo_name", repo_path.resolve().name)
    answers["service_name"] = name
    answers["service_pkg"] = service_pkg
    answers["service_packages"] = service_packages
    return answers


def _resolve_pack_path(
    entry: dict[str, Any], repo_path: Path
) -> tuple[Path | None, list[Diagnostic]]:
    diagnostics: list[Diagnostic] = []
    pack_id = str(entry.get("id") or "")
    source = str(entry.get("source") or "")
    if source == "bundled":
        pack_path = bundled_pack_path(pack_id)
        if not pack_path.exists():
            diagnostics.append(
                Diagnostic(
                    code="PACK_NOT_FOUND",
                    rule="pack.catalog.fetch",
                    severity=Severity.ERROR,
                    message=f"Bundled pack not found: {pack_id}",
                )
            )
            return None, diagnostics
        return pack_path, diagnostics
    if source == "local":
        location = entry.get("location")
        if not location:
            diagnostics.append(
                Diagnostic(
                    code="PACK_LOCATION_MISSING",
                    rule="pack.catalog.fetch",
                    severity=Severity.ERROR,
                    message=f"Local pack missing location: {pack_id}",
                )
            )
            return None, diagnostics
        location_path = Path(str(location))
        pack_path = (
            location_path if location_path.is_absolute() else repo_path / location_path
        )
        if not pack_path.exists():
            diagnostics.append(
                Diagnostic(
                    code="PACK_NOT_FOUND",
                    rule="pack.catalog.fetch",
                    severity=Severity.ERROR,
                    message=f"Local pack not found: {pack_id}",
                )
            )
            return None, diagnostics
        return pack_path, diagnostics

    diagnostics.append(
        Diagnostic(
            code="LOCK_PACK_INVALID",
            rule="lock.resolved.packs",
            severity=Severity.ERROR,
            message=f"Unsupported pack source: {source}",
        )
    )
    return None, diagnostics


def _is_service_path(rel: Path, service_name: str) -> bool:
    return (
        len(rel.parts) >= 2
        and rel.parts[0] == "services"
        and rel.parts[1] == service_name
    )


def _openapi_spec_path(service_name: str) -> Path:
    return Path("shared") / "contracts" / "openapi" / f"{service_name}.yaml"


def _openapi_readme_path() -> Path:
    return Path("shared") / "contracts" / "openapi" / "README.md"


def _copy_service_scoped(
    temp_root: Path,
    stage_root: Path,
    repo_root: Path,
    service_name: str,
    allow_openapi: bool,
) -> None:
    spec_rel = _openapi_spec_path(service_name)
    readme_rel = _openapi_readme_path()
    for path in temp_root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(temp_root)
        dest = stage_root / rel
        if _is_service_path(rel, service_name):
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)
            continue
        if allow_openapi and rel == spec_rel:
            if not dest.exists() and not (repo_root / rel).exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, dest)
            continue
        if allow_openapi and rel == readme_rel:
            if not dest.exists() and not (repo_root / rel).exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, dest)


def add_service(
    repo_path: Path,
    name: str,
    lang: str,
    strict: bool | None = None,
    *,
    renderer_port: RendererPort | None = None,
    policy_engine: PolicyEnginePort | None = None,
    workspace: WorkspacePort | None = None,
) -> Result[None]:
    diagnostics: list[Diagnostic] = []
    lock_result = read_lock(repo_path / ".pantsagon.toml")
    diagnostics.extend(lock_result.diagnostics)
    lock = lock_result.value
    strict_enabled = effective_strict(strict, lock)
    if lock is None:
        return Result(diagnostics=apply_strictness(diagnostics, strict_enabled))

    diagnostics.extend(
        validate_service_name(
            name, BUILTIN_RESERVED_SERVICES, project_reserved_services(lock)
        )
    )
    if any(d.severity == Severity.ERROR for d in diagnostics):
        return Result(diagnostics=apply_strictness(diagnostics, strict_enabled))

    svc_dir = repo_path / "services" / name
    if svc_dir.exists():
        diagnostics.append(
            Diagnostic(
                code="SERVICE_EXISTS",
                rule="service.name",
                severity=Severity.ERROR,
                message="Service already exists",
            )
        )
        return Result(diagnostics=apply_strictness(diagnostics, strict_enabled))

    if not isinstance(lock.get("resolved"), dict):
        diagnostics.append(
            Diagnostic(
                code="LOCK_SECTION_MISSING",
                rule="lock.section",
                severity=Severity.ERROR,
                message="Missing [resolved] section in .pantsagon.toml",
            )
        )
        return Result(diagnostics=apply_strictness(diagnostics, strict_enabled))

    diagnostics.extend(validate_lock(lock))
    if any(d.severity == Severity.ERROR for d in diagnostics):
        return Result(diagnostics=diagnostics)

    selection: dict[str, Any] = lock.get("selection", {})
    existing_services = lock_list(selection.get("services"))
    if name in existing_services:
        diagnostics.append(
            Diagnostic(
                code="SERVICE_EXISTS",
                rule="service.name",
                severity=Severity.ERROR,
                message="Service already exists",
            )
        )
        return Result(diagnostics=diagnostics)

    resolved: dict[str, Any] = lock["resolved"]
    pack_entries: list[dict[str, Any]] = resolved["packs"]
    pack_ids = {entry["id"] for entry in pack_entries}
    index = load_pack_index(bundled_packs_root() / "_index.json")
    language = resolve_pack_ids(index, languages=[lang], features=[])
    diagnostics.extend(language.diagnostics)
    if not language.diagnostics and not set(language.value or []).issubset(pack_ids):
        diagnostics.append(
            Diagnostic(
                code="PACK_MISSING_REQUIRED",
                rule="pack.requires.packs",
                severity=Severity.ERROR,
                message=f"No pinned pack for language: {lang}",
            )
        )
    if any(d.severity == Severity.ERROR for d in diagnostics):
        return Result(diagnostics=apply_strictness(diagnostics, strict_enabled))

    if renderer_port is None or policy_engine is None or workspace is None:
        diagnostics.append(
            Diagnostic(
                code="ADD_SERVICE_PORTS_MISSING",
                rule="add_service.ports",
                severity=Severity.ERROR,
                message="Add service requires renderer, policy engine, and workspace ports.",
            )
        )
        return Result(diagnostics=apply_strictness(diagnostics, strict_enabled))

    renderer = renderer_port
    engine = policy_engine
    workspace_impl = workspace
    allow_hooks = bool(lock.get("settings", {}).get("allow_hooks", False))

    answers = _build_answers(lock, repo_path, name)
    allow_openapi = OPENAPI_PACK_ID in pack_ids

    stage = workspace_impl.begin_transaction()
    try:
        for entry in pack_entries:
            pack_id = str(entry.get("id"))
            version = str(entry.get("version"))
            pack_path, pack_diags = _resolve_pack_path(entry, repo_path)
            diagnostics.extend(pack_diags)
            if pack_path is None:
                return Result(diagnostics=apply_strictness(diagnostics, strict_enabled))

            validation = engine.validate_pack(pack_path)
            diagnostics.extend(apply_strictness(validation.diagnostics, strict_enabled))
            if any(d.severity == Severity.ERROR for d in diagnostics):
                return Result(diagnostics=diagnostics)

            pin_errors = validate_pin(entry, validation.value or {})
            if pin_errors:
                return Result(diagnostics=diagnostics + pin_errors)

            with tempfile.TemporaryDirectory() as tempdir:
                request = RenderRequest(
                    pack=PackRef(id=pack_id, version=version, source=entry["source"]),
                    pack_path=pack_path,
                    staging_dir=Path(tempdir),
                    answers=answers,
                    allow_hooks=allow_hooks,
                )
                errors = render_pack(renderer, request)
                if errors:
                    return Result(diagnostics=diagnostics + errors)

                _copy_service_scoped(
                    Path(tempdir),
                    stage,
                    repo_path,
                    name,
                    allow_openapi,
                )

        selection["services"] = [*existing_services, name]
        lock["selection"] = selection
        # Service-specific render answers must not change the primary service.
        saved_answers: dict[str, Any] = resolved.setdefault("answers", {})
        saved_answers.setdefault("repo_name", answers["repo_name"])
        primary = saved_answers.setdefault("service_name", name)
        saved_answers.setdefault("service_pkg", str(primary).replace("-", "_"))
        saved_answers["service_packages"] = answers["service_packages"]
        write_lock(stage / ".pantsagon.toml", lock)
        workspace_impl.commit(stage)
        return Result(diagnostics=apply_strictness(diagnostics, strict_enabled))
    finally:
        if stage.exists():
            shutil.rmtree(stage, ignore_errors=True)
