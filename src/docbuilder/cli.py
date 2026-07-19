"""Typer CLI for DocBuilder."""

import shutil
import tempfile
from pathlib import Path

import typer
from rich import print_json
from rich.console import Console

from docbuilder.config import ConfigError, load_docbuilder_toml
from docbuilder.ingest.book_tree import RecipeStub
from docbuilder.ir.parser import parse_recipe
from docbuilder.logging import get_logger
from docbuilder.output.paths import build_paths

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
    try:
        config = load_docbuilder_toml(config_path)
    except ConfigError as exc:
        console.print(f"[bold red]Config error:[/bold red] {exc.message}")
        raise typer.Exit(code=2) from exc

    logger.debug("config loaded: %s", config.source.root)
    paths = build_paths(config.output.dir)
    paths.staging.mkdir(parents=True, exist_ok=True)
    placeholder = paths.staging / "index.html"
    placeholder.write_text("<h1>DocBuilder — placeholder</h1>\n", encoding="utf-8")

    if paths.target.exists():
        import shutil

        shutil.rmtree(paths.target)
    paths.staging.rename(paths.target)

    console.print(
        "[bold green]Build complete (skeleton):[/bold green] .build/book/index.html"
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
        load_docbuilder_toml(config_path)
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
        recipe = parse_recipe(stub, tmpdir)
    except Exception as exc:
        console.print_exception()
        raise typer.Exit(code=1) from exc
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    logger.debug("parsed recipe: %s", recipe.recipe_id)
    print_json(recipe.model_dump_json(indent=2))


@app.command()
def clean(keep_images: bool = typer.Option(False, "--keep-images")) -> None:
    """Remove build output (not implemented in 01-01)."""
    console.print(
        f"clean: not implemented in 01-01 (keep_images={keep_images})",
        style="bold yellow",
    )
