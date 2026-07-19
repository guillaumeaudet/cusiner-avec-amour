"""Configuration model and loader for DocBuilder."""

from pathlib import Path

from pydantic import BaseModel


class ConfigError(Exception):
    """Raised when the configuration file cannot be loaded or validated."""

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.field = field


class SourceConfig(BaseModel):
    root: Path = Path("data/Recettes")


class OutputConfig(BaseModel):
    dir: Path = Path(".build/book")
    page_width_in: float = 6
    page_height_in: float = 9


class TemplatesConfig(BaseModel):
    default: str = "image-top"
    folders: dict[str, str] = {}
    recipes: dict[str, str] = {}


class TocConfig(BaseModel):
    order: list[str] = [
        "Plats principaux",
        "Entrées",
        "Desserts",
        "Salades",
        "Soupes",
        "Légumes et condiments",
        "Déjeuners et collations",
        "Bonus",
    ]


class Config(BaseModel):
    source: SourceConfig
    output: OutputConfig = OutputConfig()
    templates: TemplatesConfig = TemplatesConfig()
    toc: TocConfig = TocConfig()


def load_docbuilder_toml(path: Path) -> Config:
    """Load and validate ``docbuilder.toml``."""
    import tomllib

    with path.open("rb") as f:
        data = tomllib.load(f)
    try:
        return Config.model_validate(data)
    except Exception as exc:
        raise ConfigError(f"Invalid config: {exc}") from exc
