from pantsagon.adapters.errors import RendererExecutionError
from pantsagon.adapters.output_tree import plan_output
from pantsagon.ports.renderer import RenderOutcome, RenderRequest


class CopierRenderer:
    def render(self, request: RenderRequest) -> RenderOutcome:
        try:
            from copier import run_copy

            run_copy(
                str(request.pack_path),
                str(request.staging_dir),
                data=request.answers,
                defaults=True,
                unsafe=request.allow_hooks,
                overwrite=True,
            )
        except Exception as e:  # Copier raises various exceptions
            raise RendererExecutionError(
                "Copier failed", details={"pack": request.pack.id}, cause=e
            )
        # Later packs and service-scoped copies consume the rendered tree.
        plan_output(request.staging_dir)
        return RenderOutcome(rendered_paths=[request.staging_dir], warnings=[])
