"""Typer CLI for DocBuilder."""

from pathlib import Path

import typer
from rich.console import Console

from docbuilder.config import ConfigError, load_docbuilder_toml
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
    docx_path: Path = typer.Argument(...),
    config_path: Path = typer.Option(Path("docbuilder.toml"), "--config", "-c"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
    quiet: bool = typer.Option(False, "--quiet"),
) -> None:
    """Print parsed IR for a single .docx file (not implemented in 01-01)."""
    logger = get_logger(verbose=verbose, quiet=quiet)
    try:
        load_docbuilder_toml(config_path)
    except ConfigError as exc:
        console.print(f"[bold red]Config error:[/bold red] {exc.message}")
        raise typer.Exit(code=2) from exc
    logger.debug("docx path argument: %s", docx_path)
    console.print("validate: not implemented in 01-01", style="bold yellow")


@app.command()
def clean(keep_images: bool = typer.Option(False, "--keep-images")) -> None:
    """Remove build output (not implemented in 01-01)."""
    console.print(
        f"clean: not implemented in 01-01 (keep_images={keep_images})",
        style="bold yellow",
    )
