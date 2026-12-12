from __future__ import annotations

from pathlib import Path
from typing import Any

from pantsagon.domain.diagnostics import Diagnostic, Severity
from pantsagon.domain.pack import PackRef
from pantsagon.ports.renderer import RendererPort, RenderRequest


def render_pack(renderer: RendererPort, request: RenderRequest) -> list[Diagnostic]:
    try:
        renderer.render(request)
    except Exception as exc:
        return [
            Diagnostic(
                code="PACK_RENDER_FAILED",
                rule="pack.render",
                severity=Severity.ERROR,
                message=f"Failed to render {request.pack.id}: {exc}",
                is_execution=True,
            )
        ]
    return []


def render_bundled_packs(
    stage_dir: Path,
    packs: list[dict[str, Any]],
    answers: dict[str, Any],
    *,
    renderer: RendererPort,
    allow_hooks: bool = False,
) -> list[Diagnostic]:
    for pack in packs:
        # Repository-wide templates use the primary service once. Service packs
        # get their own answers without changing the primary answers in the lock.
        contexts = [answers]
        if pack["service_scoped"]:
            contexts = [
                dict(answers, service_name=name, service_pkg=pkg)
                for name, pkg in answers["service_packages"].items()
            ]
        for context in contexts:
            request = RenderRequest(
                pack=PackRef(id=pack["id"], version=pack["version"], source="bundled"),
                pack_path=pack["path"],
                staging_dir=stage_dir,
                answers=context,
                allow_hooks=allow_hooks,
            )
            errors = render_pack(renderer, request)
            if errors:
                return errors
    return []
