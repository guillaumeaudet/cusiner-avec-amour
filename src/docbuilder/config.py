"""Configuration model and loader for DocBuilder."""

import unicodedata
from pathlib import Path

import tomllib
from pydantic import BaseModel, ValidationError, field_validator


class ConfigError(Exception):
    """Raised when the configuration file cannot be loaded or validated."""

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.field = field


class SourceConfig(BaseModel):
    root: Path


class OutputConfig(BaseModel):
    dir: Path = Path(".build/book")
    page_width_in: float = 6
    page_height_in: float = 9


class TemplatesConfig(BaseModel):
    """Template assignment rules.

    TOML keys are stored NFC-normalized; quote non-ASCII keys in the TOML file.
    """

    default: str = "image-top"
    folders: dict[str, str] = {}
    recipes: dict[str, str] = {}
    user_dir: Path | None = None

    @field_validator("folders", "recipes", mode="before")
    @classmethod
    def _normalize_keys(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        return {
            unicodedata.normalize("NFC", k): v
            for k, v in value.items()
        }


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
    """Load and validate ``docbuilder.toml`` using stdlib ``tomllib``.

    Raises ``ConfigError`` when the file is missing, malformed, or invalid.
    """
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Invalid TOML in {path}: {exc}") from exc
    except FileNotFoundError as exc:
        raise ConfigError(f"Config file not found: {path}") from exc
    except OSError as exc:
        raise ConfigError(f"Could not read config file {path}: {exc}") from exc

    try:
        return Config.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(f"Config validation failed: {exc}") from exc
