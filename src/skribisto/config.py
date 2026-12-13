"""Loading and validating ``book.yaml``.

The reader is deliberately tolerant: both new Skribisto manifests and the
legacy manifests from ``kev/book`` and ``girls_analys/book`` must load.
Unknown keys are preserved by the round-trip writer and ignored by the
readers.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from skribisto.errors import ConfigError

STATUSES = ("planned", "draft", "review", "final")
PIPELINES = ("weasyprint", "latex")


class Cover(BaseModel):
    model_config = ConfigDict(extra="allow")

    image: str | None = None
    kicker: str | None = None
    credit: str | None = None


class BuildSettings(BaseModel):
    model_config = ConfigDict(extra="allow")

    pipeline: Literal["weasyprint", "latex"] = "weasyprint"
    out_dir: str = "out"
    html: bool = True
    pdf: bool = True
    papersize: str = "A4"
    toc_depth: int = 2
    words_per_page: int = 450
    math: bool = True
    formula_cache: bool = True
    latex_engine: str = "auto"
    latex_converter: str = "auto"


class Fonts(BaseModel):
    model_config = ConfigDict(extra="allow")

    main: str = "Liberation Serif"
    sans: str = "Liberation Sans"
    mono: str = "Liberation Mono"


class ImportMeta(BaseModel):
    """Traceability block written by ``skribisto import``."""

    model_config = ConfigDict(extra="allow")

    source: str
    source_sha256: str | None = None
    engine: str = "auto"
    imported_at: str | None = None
    split: str = "auto"
    format: str = "markdown"


class Chapter(BaseModel):
    model_config = ConfigDict(extra="allow")

    file: str
    number: str = ""
    title: str
    kicker: str | None = None
    status: str = "draft"
    target_words: int | None = None
    skip_exercises: bool = False
    description: str | None = None
    role: str | None = None

    @field_validator("number", mode="before")
    @classmethod
    def _number_to_str(cls, value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, bool):
            return str(int(value))
        return str(value)

    @field_validator("status", mode="before")
    @classmethod
    def _status_default(cls, value: Any) -> str:
        return str(value) if value else "draft"


class Part(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    chapters: list[Chapter] = Field(default_factory=list)


class Book(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    skribisto: int = 1
    title: str = "Untitled"
    subtitle: str | None = None
    author: str | None = None
    date: str | None = None
    edition: str | None = None
    lang: str = "ru"
    output: str = "book"
    theme: str | None = None
    cover: Cover = Field(default_factory=Cover)
    build: BuildSettings = Field(default_factory=BuildSettings)
    fonts: Fonts = Field(default_factory=Fonts)
    parts: list[Part] = Field(default_factory=list)
    titlepage: dict[str, str] = Field(default_factory=dict)
    import_meta: ImportMeta | None = Field(default=None, alias="import")

    @model_validator(mode="after")
    def _legacy_cover(self) -> Book:
        data = self.model_extra or {}
        image = data.get("cover_image")
        kicker = data.get("cover_kicker")
        credit = data.get("cover_image_credit")
        if image and not self.cover.image:
            self.cover.image = str(image)
        if kicker and not self.cover.kicker:
            self.cover.kicker = str(kicker)
        if credit and not self.cover.credit:
            self.cover.credit = str(credit)
        if not self.title:
            self.title = "Untitled"
        return self

    @property
    def chapters(self) -> list[Chapter]:
        return [chapter for part in self.parts for chapter in part.chapters]

    def find_chapter(self, needle: str) -> Chapter | None:
        for chapter in self.chapters:
            if needle in (chapter.number, chapter.file, chapter.title):
                return chapter
            if Path(chapter.file).stem == needle:
                return chapter
        return None


def _plain(value: Any) -> Any:
    """Convert ruamel mappings/lists into plain Python containers."""
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def load_yaml(path: Path) -> Any:
    yaml = YAML(typ="safe", pure=True)
    yaml.allow_duplicate_keys = False
    try:
        with path.open("r", encoding="utf-8") as handle:
            return yaml.load(handle)
    except FileNotFoundError as exc:
        raise ConfigError(f"Файл не найден / file not found: {path}") from exc
    except YAMLError as exc:
        raise ConfigError(f"Ошибка YAML / invalid YAML in {path}:\n{exc}") from exc
    except UnicodeDecodeError as exc:
        raise ConfigError(f"{path} is not UTF-8: {exc}") from exc


def load_book(path: Path) -> Book:
    raw = load_yaml(path)
    if raw is None:
        raise ConfigError(f"Пустой book.yaml / empty manifest: {path}")
    if not isinstance(raw, dict):
        raise ConfigError("book.yaml должен быть словарём / must be a mapping")
    try:
        return Book.model_validate(_plain(raw))
    except Exception as exc:  # pydantic.ValidationError and friends
        raise ConfigError(f"Ошибка схемы book.yaml / manifest schema error:\n{exc}") from exc


def yaml_roundtrip() -> YAML:
    yaml = YAML()
    yaml.preserve_quotes = True
    yaml.width = 100
    yaml.indent(mapping=2, sequence=4, offset=2)
    yaml.allow_duplicate_keys = False
    return yaml


def dump_yaml(data: Any, path: Path) -> None:
    yaml = yaml_roundtrip()
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        yaml.dump(data, handle)
