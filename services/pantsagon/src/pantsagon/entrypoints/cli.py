import contextlib
import json as json_module
import os
from collections.abc import Iterator
from pathlib import Path

import typer

from pantsagon.adapters.pack_catalog.bundled import BundledPackCatalog
from pantsagon.adapters.policy.pack_validator import PackPolicyEngine
from pantsagon.adapters.renderer.copier_renderer import CopierRenderer
from pantsagon.adapters.workspace.filesystem import FilesystemWorkspace
from pantsagon.application.add_service import add_service as add_service_use_case
from pantsagon.application.init_repo import init_repo
from pantsagon.application.pack_index import bundled_packs_root
from pantsagon.application.result_serialization import serialize_result
from pantsagon.application.validate_repo import validate_repo
from pantsagon.domain.result import Result

app = typer.Typer(add_completion=False)


@contextlib.contextmanager
def _quiet_renderer(enabled: bool) -> Iterator[None]:
    """Keep renderer messages out of machine-readable command output."""
    if not enabled:
        yield
        return
    with (
        open(os.devnull, "w", encoding="utf-8") as devnull,
        contextlib.redirect_stdout(devnull),
        contextlib.redirect_stderr(devnull),
    ):
        yield


def _finish(result: Result[None], command: str, args: list[str], as_json: bool) -> None:
    if as_json:
        data = serialize_result(result, command=command, args=args)
        typer.echo(json_module.dumps(data))
    raise typer.Exit(result.exit_code)


@app.command(hidden=True)
def _noop() -> None:  # pyright: ignore[reportUnusedFunction]
    """Placeholder to keep Typer in group mode when only one command exists."""
    return None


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
    features = feature or []
    svc_list = [s for s in services.split(",") if s]
    packs_root = bundled_packs_root()
    catalog = BundledPackCatalog(packs_root)
    renderer_port = CopierRenderer()
    policy_engine = PackPolicyEngine()
    workspace = FilesystemWorkspace(repo)
    with _quiet_renderer(json):
        result = init_repo(
            repo,
            [lang],
            svc_list,
            features,
            renderer="copier",
            renderer_port=renderer_port,
            pack_catalog=catalog,
            policy_engine=policy_engine,
            workspace=workspace,
            augmented_coding=augmented_coding,
            strict=strict,
        )
    _finish(result, "init", [str(repo)], json)


@app.command()
def validate(json: bool = False, strict: bool | None = typer.Option(None, "--strict")):
    policy_engine = PackPolicyEngine()
    result = validate_repo(Path("."), strict=strict, policy_engine=policy_engine)
    _finish(result, "validate", [], json)


@app.command()
def add_service(
    name: str,
    lang: str = typer.Option("python"),
    strict: bool | None = typer.Option(None, "--strict"),
    json: bool = typer.Option(False, "--json"),
):
    renderer_port = CopierRenderer()
    policy_engine = PackPolicyEngine()
    workspace = FilesystemWorkspace(Path("."))
    with _quiet_renderer(json):
        result = add_service_use_case(
            Path("."),
            name=name,
            lang=lang,
            strict=strict,
            renderer_port=renderer_port,
            policy_engine=policy_engine,
            workspace=workspace,
        )
    _finish(result, "add-service", [name], json)
