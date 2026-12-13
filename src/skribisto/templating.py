"""Jinja templates and preset data."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from skribisto.config import load_yaml
from skribisto.errors import ConfigError

TEMPLATES = Path(__file__).parent / "templates"
PRESETS = TEMPLATES / "presets"


@lru_cache(maxsize=1)
def environment() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(TEMPLATES)),
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
        undefined=StrictUndefined,
    )


def render(name: str, **context: object) -> str:
    return environment().get_template(name).render(**context)


def preset_path(name: str) -> Path:
    path = PRESETS / f"{name}.yaml"
    if not path.is_file():
        raise ConfigError(f"Неизвестный пресет / unknown preset: {name}")
    return path


def load_preset(name: str) -> dict:
    data = load_yaml(preset_path(name))
    if not isinstance(data, dict):
        raise ConfigError(f"Пресет {name} должен быть словарём / preset must be a mapping")
    data.setdefault("name", name)
    return data


def preset_names() -> list[str]:
    if not PRESETS.is_dir():
        return []
    return sorted(path.stem for path in PRESETS.glob("*.yaml"))


def localized(value: object, lang: str, default: str = "") -> str:
    if isinstance(value, dict):
        return str(value.get(lang) or value.get("ru") or value.get("en") or default)
    return str(value) if value is not None else default


def localized_list(value: object, lang: str) -> list[str]:
    if isinstance(value, dict):
        items = value.get(lang) or value.get("ru") or value.get("en") or []
    else:
        items = value or []
    if isinstance(items, str):
        return [items]
    return [str(item) for item in items]
