"""Typer CLI for DocBuilder."""

import shutil
import tempfile
import time
from pathlib import Path

import typer
from rich import print_json
from rich.console import Console
from rich.progress import Progress
from rich.table import Table

from docbuilder.config import ConfigError, load_docbuilder_toml, resolve_cover_image
from docbuilder.context import build_context
from docbuilder.enhance import EnhanceError, apply_enhancements
from docbuilder.ingest.book_tree import RecipeStub
from docbuilder.ingest.folder_walker import walk_source_folder
from docbuilder.ingest.index_walker import walk_index
from docbuilder.ir import Recipe
from docbuilder.ir.parser import parse_recipe
from docbuilder.logging import get_logger
from docbuilder.output.writer import atomic_build
from docbuilder.render import write_html_book, write_pptx_book
from docbuilder.templates.assign import TemplateLookupError, assign_recipe
from docbuilder.templates.loader import TemplateLoadError

app = typer.Typer(name="docbuilder", no_args_is_help=True)
console = Console()


@app.command()
def build(
    config_path: Path = typer.Option(Path("docbuilder.toml"), "--config", "-c"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
    quiet: bool = typer.Option(False, "--quiet"),
) -> None:
    """Build .pptx and HTML preview from the configured source folder."""
    logger = get_logger(verbose=verbose, quiet=quiet)
    start = time.perf_counter()
    try:
        config = load_docbuilder_toml(config_path)
    except ConfigError as exc:
        console.print(f"[bold red]Config error:[/bold red] {exc.message}")
        raise typer.Exit(code=2) from exc

    logger.debug("config loaded: %s", config.source.root)

    # Fail fast on a configured-but-missing cover image, before any
    # walking/parsing/enhancement (Real-ESRGAN runs for minutes).
    try:
        resolve_cover_image(config)
    except ConfigError as exc:
        console.print(f"[bold red]Config error:[/bold red] {exc.message}")
        raise typer.Exit(code=2) from exc

    try:
        ctx = build_context(config)
    except TemplateLoadError as exc:
        console.print(f"[bold red]Template error:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    if config.source.index is not None:
        tree = walk_index(config.source.root, config.source.index, config)
    else:
        tree = walk_source_folder(config.source.root, config)
    if not any(s.recipes for s in tree.sections):
        console.print("[bold yellow]No recipes found.[/bold yellow]")
        raise typer.Exit(code=3)

    recipes_global: list[Recipe] = []
    assignment_map: dict[str, list[str]] = {}

    def _populate(staging: Path) -> None:
        # Build fresh context rooted at the staging directory provided by atomic_build.
        from docbuilder.context import BuildContext
        from docbuilder.output.paths import BuildPaths

        paths = BuildPaths(
            target=ctx.paths.target,
            staging=staging,
            images=staging / "images",
        )
        inner_ctx = BuildContext(
            paths=paths,
            config=config,
            templates=ctx.templates,
            style_set=ctx.style_set,
        )

        recipes: list[Recipe] = []
        assignment_map_inner: dict[str, list[str]] = {}

        progress = Progress(disable=quiet or not console.is_terminal)
        with progress:
            task = progress.add_task(
                "Parsing recipes...", total=sum(len(s.recipes) for s in tree.sections)
            )
            for section in tree.sections:
                for stub in section.recipes:
                    try:
                        recipe = parse_recipe(stub, inner_ctx.paths.images, config)
                    except Exception as exc:
                        console.print(
                            f"[bold red]Failed to parse {stub.source_path}:[/bold red] {exc}"
                        )
                        raise typer.Exit(code=1) from exc
                    try:
                        assign_recipe(recipe, config, inner_ctx.templates)
                    except TemplateLookupError as exc:
                        console.print(f"[bold red]Template error:[/bold red] {exc}")
                        raise typer.Exit(code=1) from exc
                    recipes.append(recipe)
                    assignment_map_inner.setdefault(recipe.template_name, []).append(
                        recipe.recipe_id
                    )
                    progress.advance(task)

        recipes_global.clear()
        recipes_global.extend(recipes)
        assignment_map.clear()
        assignment_map.update(assignment_map_inner)

        if config.enhance.enabled:
            try:
                enhanced = apply_enhancements(recipes, config)
            except EnhanceError as exc:
                console.print(f"[bold red]Enhancement error:[/bold red] {exc}")
                raise typer.Exit(code=1) from exc
            if enhanced:
                console.print(
                    f"[bold cyan]Enhanced[/bold cyan] {len(enhanced)} image(s) below "
                    f"{config.enhance.min_dpi} dpi with Real-ESRGAN."
                )

        write_html_book(inner_ctx, tree, recipes)
        write_pptx_book(inner_ctx, tree, recipes)

    try:
        atomic_build(ctx.paths.target, _populate)
    except Exception as exc:
        console.print(f"[bold red]Build failed:[/bold red] {exc}")
        console.print_exception()
        raise typer.Exit(code=1) from exc

    recipes = recipes_global
    wall_time = time.perf_counter() - start
    image_files = list(ctx.paths.target.glob("images/*"))
    image_bytes = sum(f.stat().st_size for f in image_files)
    image_mb = image_bytes / (1024 * 1024)

    summary = Table(title="Build Report")
    summary.add_column("Metric", style="cyan")
    summary.add_column("Value", style="green")
    summary.add_row("Sections", str(len(tree.sections)))
    summary.add_row("Recipes", str(len(recipes)))
    summary.add_row("Images", f"{len(image_files)} ({image_mb:.2f} MB)")
    summary.add_row("Wall time", f"{wall_time:.2f} s")
    console.print(summary)

    assignment = Table(title="Template Assignments")
    assignment.add_column("Template", style="cyan")
    assignment.add_column("Recipes", style="green")
    for name, ids in sorted(assignment_map.items()):
        assignment.add_row(name, ", ".join(ids))
    console.print(assignment)

    console.print(
        f"[bold green]Build complete:[/bold green] {ctx.paths.target / 'index.html'} + {ctx.paths.target / 'book.pptx'}"
    )


@app.command()
def validate(
    docx_path: Path = typer.Argument(..., exists=True, dir_okay=False),
    config_path: Path = typer.Option(Path("docbuilder.toml"), "--config", "-c"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
    quiet: bool = typer.Option(False, "--quiet"),
) -> None:
    """Print parsed IR for a single .docx file as pretty JSON."""
    logger = get_logger(verbose=verbose, quiet=quiet)
    try:
        config = load_docbuilder_toml(config_path)
    except ConfigError as exc:
        console.print(f"[bold red]Config error:[/bold red] {exc.message}")
        raise typer.Exit(code=2) from exc

    tmpdir = Path(tempfile.mkdtemp(prefix="docbuilder-validate-"))
    try:
        stub = RecipeStub(
            recipe_id=docx_path.stem,
            source_path=docx_path,
            section_name="",
            is_legacy=False,
        )
        recipe = parse_recipe(stub, tmpdir, config)
    except Exception as exc:
        console.print_exception()
        raise typer.Exit(code=1) from exc
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    logger.debug("parsed recipe: %s", recipe.recipe_id)
    print_json(recipe.model_dump_json(indent=2))


@app.command()
def clean(
    keep_images: bool = typer.Option(False, "--keep-images"),
    config_path: Path = typer.Option(Path("docbuilder.toml"), "--config", "-c"),
) -> None:
    """Remove build output."""
    try:
        config = load_docbuilder_toml(config_path)
        target = config.output.dir
    except ConfigError:
        target = Path(".build/book")

    if not target.exists():
        console.print("Nothing to clean.")
        raise typer.Exit()

    if keep_images:
        images = target / "images"
        for child in target.iterdir():
            if child.resolve() == images.resolve():
                continue
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
        console.print("Build output cleaned; images preserved.")
    else:
        shutil.rmtree(target)
        console.print("Build output cleaned.")
