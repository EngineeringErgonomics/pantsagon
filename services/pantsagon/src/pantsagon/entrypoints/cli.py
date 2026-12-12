import contextlib
import json as jsonlib
import os
from collections.abc import Callable
from pathlib import Path

import typer

from pantsagon.adapters.errors import WorkspaceCommitError
from pantsagon.adapters.pack_catalog.bundled import BundledPackCatalog
from pantsagon.adapters.policy.pack_validator import PackPolicyEngine
from pantsagon.adapters.renderer.copier_renderer import CopierRenderer
from pantsagon.adapters.workspace.filesystem import FilesystemWorkspace
from pantsagon.application.add_service import add_service as add_service_use_case
from pantsagon.application.init_repo import init_repo
from pantsagon.application.pack_index import bundled_packs_root
from pantsagon.application.result_serialization import serialize_result
from pantsagon.application.validate_repo import validate_repo
from pantsagon.domain.diagnostics import Diagnostic, Severity
from pantsagon.domain.result import Result

app = typer.Typer(add_completion=False)


def _run(
    command: str, args: list[str], as_json: bool, operation: Callable[[], Result[None]]
) -> None:
    try:
        with contextlib.ExitStack() as stack:
            if as_json:
                # Keep Copier progress messages out of the JSON payload.
                sink = stack.enter_context(open(os.devnull, "w", encoding="utf-8"))
                stack.enter_context(contextlib.redirect_stdout(sink))
                stack.enter_context(contextlib.redirect_stderr(sink))
            result = operation()
    except (OSError, WorkspaceCommitError) as exc:
        cause = exc.cause if isinstance(exc, WorkspaceCommitError) else exc
        result = Result[None](
            diagnostics=[
                Diagnostic(
                    code="WORKSPACE_FAILED",
                    rule="workspace.io",
                    severity=Severity.ERROR,
                    message=str(cause or exc),
                    is_execution=True,
                )
            ]
        )
    if as_json:
        typer.echo(jsonlib.dumps(serialize_result(result, command=command, args=args)))
    else:
        for diag in result.diagnostics:
            typer.echo(f"{diag.severity.value} [{diag.code}] {diag.message}", err=True)
    raise typer.Exit(result.exit_code)


@app.command()
def init(
    repo: Path = typer.Argument(...),
    lang: str = typer.Option(...),
    services: str = "",
    feature: list[str] = typer.Option(None),
    augmented_coding: str = typer.Option("none", "--augmented-coding"),
    strict: bool | None = typer.Option(None, "--strict"),
    json: bool = typer.Option(False, "--json"),
):
    _run(
        "init",
        [str(repo)],
        json,
        lambda: init_repo(
            repo,
            [lang],
            [s for s in services.split(",") if s],
            feature or [],
            renderer="copier",
            renderer_port=CopierRenderer(),
            pack_catalog=BundledPackCatalog(bundled_packs_root()),
            policy_engine=PackPolicyEngine(),
            workspace=FilesystemWorkspace(repo),
            augmented_coding=augmented_coding,
            strict=strict,
        ),
    )


@app.command()
def validate(json: bool = False, strict: bool | None = typer.Option(None, "--strict")):
    _run(
        "validate",
        [],
        json,
        lambda: validate_repo(
            Path("."), strict=strict, policy_engine=PackPolicyEngine()
        ),
    )


@app.command()
def add_service(
    name: str,
    lang: str = typer.Option("python"),
    strict: bool | None = typer.Option(None, "--strict"),
    json: bool = typer.Option(False, "--json"),
):
    _run(
        "add-service",
        [name],
        json,
        lambda: add_service_use_case(
            Path("."),
            name=name,
            lang=lang,
            strict=strict,
            renderer_port=CopierRenderer(),
            policy_engine=PackPolicyEngine(),
            workspace=FilesystemWorkspace(Path(".")),
        ),
    )
