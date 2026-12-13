"""Project scaffolding: ``init`` and ``adopt``.

The module is deliberately declarative: presets are YAML data, documents are
Jinja templates, and the generated ``book.yaml`` is the only structural source
of truth.
"""

from __future__ import annotations

import math
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from skribisto import __version__
from skribisto.chapters import count_words
from skribisto.config import Book, load_book
from skribisto.errors import ConfigError
from skribisto.i18n import month_name, normalize_lang
from skribisto.numbering import (
    APPENDIX_EN,
    APPENDIX_RU,
    chapter_filename,
    write_generated_manifest,
)
from skribisto.templating import (
    TEMPLATES,
    localized,
    load_preset,
    preset_names,
    render,
)

DEFAULT_PRESET = "nonfiction"
SKIP_EXERCISES_ROLES = {"intro", "preface", "conclusion", "sources", "appendix", "reference"}
EDUCATIONAL = {
    "bachelor-thesis",
    "master-thesis",
    "phd-thesis",
    "coursework",
    "essay",
    "article",
    "report",
    "lab-report",
}


@dataclass(slots=True)
class ChapterSpec:
    """A chapter to create, independent of the manifest representation."""

    title: str
    number: str = ""
    part: str = ""
    role: str = "chapter"
    target_words: int | None = None
    skip_exercises: bool = False
    description: str | None = None
    file: str = ""
    markdown: str | None = None
    words: int = 0


@dataclass(slots=True)
class InitResult:
    root: Path
    files: list[str] = field(default_factory=list)
    chapters: list[ChapterSpec] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    dry_run: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "root": str(self.root),
            "files": self.files,
            "chapters": [
                {
                    "file": item.file,
                    "number": item.number,
                    "title": item.title,
                    "part": item.part,
                    "words": item.words,
                }
                for item in self.chapters
            ],
            "warnings": self.warnings,
            "dry_run": self.dry_run,
        }


@dataclass(slots=True)
class AdoptResult:
    source: Path
    target: Path
    actions: list[tuple[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    dry_run: bool = False
    files_created: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "source": str(self.source),
            "target": str(self.target),
            "actions": [{"action": action, "path": path} for action, path in self.actions],
            "warnings": self.warnings,
            "dry_run": self.dry_run,
        }


def today_text(lang: str = "ru", value: date | None = None) -> str:
    current = value or date.today()
    if normalize_lang(lang) == "ru":
        return f"{current.day} {month_name(current.month, 'ru')} {current.year}"
    return current.strftime("%B %-d, %Y") if hasattr(current, "strftime") else str(current)


def default_edition(lang: str) -> str:
    return "Черновик" if normalize_lang(lang) == "ru" else "Draft"


def _localized(value: Any, lang: str, default: str = "") -> str:
    return localized(value, normalize_lang(lang), default)


def _trim_or_pad(
    parts: list[dict[str, Any]],
    part_count: int | None,
    chapters_per_part: int | None,
    lang: str,
) -> list[dict[str, Any]]:
    """Apply ``--parts`` and ``--chapters-per-part`` to preset data."""
    result = [dict(part) for part in parts]
    if part_count is not None and part_count > 0:
        if len(result) > part_count:
            result = result[:part_count]
        while len(result) < part_count:
            index = len(result) + 1
            result.append(
                {
                    "name": {
                        "ru": f"Часть {index}",
                        "en": f"Part {index}",
                    },
                    "chapters": [
                        {
                            "title": {"ru": f"Глава {index}", "en": f"Chapter {index}"},
                            "role": "chapter",
                            "target_words": 3000,
                        }
                    ],
                }
            )
    if chapters_per_part is not None and chapters_per_part > 0:
        for part in result:
            chapters = list(part.get("chapters") or [])
            if len(chapters) > chapters_per_part:
                part["chapters"] = chapters[:chapters_per_part]
                continue
            index = 1
            while len(chapters) < chapters_per_part:
                chapters.append(
                    {
                        "title": {
                            "ru": f"Раздел {index}",
                            "en": f"Section {index}",
                        },
                        "role": "chapter",
                        "target_words": 3000,
                    }
                )
                index += 1
            part["chapters"] = chapters
    return result


def preset_chapters(
    preset: str,
    lang: str,
    *,
    parts: int | None = None,
    chapters_per_part: int | None = None,
) -> list[ChapterSpec]:
    """Turn preset YAML into a flat, numbered chapter list."""
    lang = normalize_lang(lang)
    data = load_preset(preset)
    raw_parts = data.get("parts") or []
    if not isinstance(raw_parts, list):
        raise ConfigError(f"Пресет {preset}: parts должен быть списком / must be a list")
    raw_parts = _trim_or_pad(raw_parts, parts, chapters_per_part, lang)

    specs: list[ChapterSpec] = []
    used_files: set[str] = set()
    numeric = 0
    intro_used = False
    appendix_index = 0
    alphabet = APPENDIX_RU if lang == "ru" else APPENDIX_EN

    for raw_part in raw_parts:
        part_name = _localized(raw_part.get("name"), lang, "Книга")
        for raw in raw_part.get("chapters") or []:
            title = _localized(raw.get("title"), lang, "Глава")
            role = str(raw.get("role") or "chapter")
            if role in ("intro", "preface") and not intro_used:
                number = "0"
                intro_used = True
            elif role == "appendix":
                if appendix_index >= len(alphabet):
                    raise ConfigError("Слишком много приложений / too many appendices")
                number = alphabet[appendix_index]
                appendix_index += 1
            else:
                numeric += 1
                number = str(numeric)
            target = raw.get("target_words")
            target_words = int(target) if isinstance(target, int | float) else None
            skip = raw.get("skip_exercises")
            if skip is None:
                skip = role in SKIP_EXERCISES_ROLES
            file_name = chapter_filename(number, title, used_files)
            used_files.add(file_name)
            specs.append(
                ChapterSpec(
                    title=title,
                    number=number,
                    part=part_name,
                    role=role,
                    target_words=target_words,
                    skip_exercises=bool(skip),
                    description=_localized(raw.get("description"), lang) or None,
                    file=file_name,
                )
            )
    if not specs:
        specs.append(
            ChapterSpec(
                title="Введение" if lang == "ru" else "Introduction",
                number="0",
                part="Книга" if lang == "ru" else "Book",
                role="intro",
                target_words=1000,
                skip_exercises=True,
                file="00-introduction.md",
            )
        )
    return specs


def demo_chapters(lang: str) -> list[ChapterSpec]:
    """A small book with real prose, used by ``init --demo`` and CI."""
    lang = normalize_lang(lang)
    if lang == "ru":
        preface = """# Как устроена эта книга

Это короткая демонстрационная книга. Она нужна, чтобы проверить весь путь:
Markdown → HTML → PDF, оглавление, сноски, формулы, код и таблицы.

> **Правило.** Если демо-книга собирается, каркас проекта настроен верно.

## Что внутри

- три главы с разными ролями;
- пример callout, таблицы и кода;
- формула и проверка кириллицы.

Дальше можно заменить этот текст своей рукописью.
"""
        chapter = """# Решение как модель

Решение — это не «правильный ответ», а выбор из альтернатив при неполной
информации. Полезно записать его как модель: альтернативы, признаки,
ограничения и критерий.

## 1.1 Альтернативы и признаки

Пусть у нас есть три варианта и два признака. Сравнение удобно держать
в таблице.

| Вариант | Стоимость | Риск | Итог |
|---|---:|---:|---|
| A | 10 | 3 | 13 |
| B | 7 | 6 | 13 |
| C | 12 | 1 | 13 |

## 1.2 Формула полезности

Простейшая аддитивная модель:

$$
U(x) = \\sum_i w_i f_i(x)
$$

Чем больше вес признака, тем сильнее он влияет на выбор.

> **Ловушка.** Веса не должны подгоняться под уже известный ответ.

## 1.3 Проверка на практике

```python
def utility(values, weights):
    return sum(value * weight for value, weight in zip(values, weights))
```

## Упражнения

1. Придумайте решение, в котором признаки конфликтуют.
2. Запишите модель в виде таблицы и формулы.
"""
        practice = """# Практика

Здесь мы проверяем, что собранная книга не рассыпается: есть заголовки,
список, ссылка и финальный вывод.

## 2.1 Чек-лист

1. Прочитайте предыдущую главу.
2. Сформулируйте свой пример.
3. Сравните результат с таблицей.

## 2.2 Вывод

Модель полезна не тем, что даёт идеальный ответ, а тем, что делает
допущения явными.

## Упражнения

1. Найдите ошибку в собственной модели.
2. Объясните результат коллеге за две минуты.
"""
        specs = [
            ChapterSpec("Как устроена эта книга", "0", "Введение", "intro", 500, True, markdown=preface, file="00-preface.md"),
            ChapterSpec("Решение как модель", "1", "I. Основы", "theory", 900, markdown=chapter, file="01-decision-model.md"),
            ChapterSpec("Практика", "2", "II. Практика", "practice", 600, markdown=practice, file="02-practice.md"),
        ]
    else:
        preface = """# How this book works

This is a short demonstration book. It exercises the whole path:
Markdown → HTML → PDF, the table of contents, footnotes, formulas, code,
and tables.

> **Rule.** If the demo builds, the project skeleton is wired correctly.

## What is inside

- three chapters with different roles;
- a callout, a table, and code;
- a formula and a Cyrillic smoke test.

Replace this text with your manuscript.
"""
        chapter = """# Decisions as models

A decision is not a "right answer"; it is a choice among alternatives under
incomplete information. Write it as a model: alternatives, features,
constraints, and a criterion.

## 1.1 Alternatives and features

Suppose there are three options and two features. A table keeps the
comparison honest.

| Option | Cost | Risk | Total |
|---|---:|---:|---|
| A | 10 | 3 | 13 |
| B | 7 | 6 | 13 |
| C | 12 | 1 | 13 |

## 1.2 Utility

The simplest additive model:

$$
U(x) = \\sum_i w_i f_i(x)
$$

The larger the weight, the stronger the feature influences the choice.

> **Trap.** Do not tune weights to the answer you already prefer.

## 1.3 A quick check

```python
def utility(values, weights):
    return sum(value * weight for value, weight in zip(values, weights))
```

## Exercises

1. Invent a decision where the features conflict.
2. Write the model as a table and a formula.
"""
        practice = """# Practice

This chapter checks that the assembled book holds together: headings, a
list, a link, and a final takeaway.

## 2.1 Checklist

1. Read the previous chapter.
2. Write your own example.
3. Compare the result with the table.

## 2.2 Takeaway

A model is useful not because it gives a perfect answer, but because it
makes assumptions explicit.

## Exercises

1. Find a mistake in your own model.
2. Explain the result to a colleague in two minutes.
"""
        specs = [
            ChapterSpec("How this book works", "0", "Introduction", "intro", 500, True, markdown=preface, file="00-preface.md"),
            ChapterSpec("Decisions as models", "1", "I. Foundations", "theory", 900, markdown=chapter, file="01-decision-model.md"),
            ChapterSpec("Practice", "2", "II. Practice", "practice", 600, markdown=practice, file="02-practice.md"),
        ]
    for spec in specs:
        spec.words = count_words(spec.markdown or "")
    return specs


def _chapter_markdown(spec: ChapterSpec, lang: str, *, first_intro: bool = False) -> str:
    if spec.markdown is not None:
        return spec.markdown if spec.markdown.endswith("\n") else spec.markdown + "\n"
    lang = normalize_lang(lang)
    if spec.role in ("intro", "preface") and first_intro:
        return render(
            f"{lang}/preface.md.j2",
            title=spec.title,
            number=spec.number,
            lang=lang,
        )
    if spec.role == "sources":
        heading = "Источники" if lang == "ru" else "Sources"
        body = (
            "1. TODO: добавьте источник в формате, принятом в вашей области.\n"
            if lang == "ru"
            else "1. TODO: add a source in the format used by your field.\n"
        )
        return f"# {spec.title}\n\n## {heading}\n\n{body}"
    if spec.role == "appendix":
        heading = "Материалы" if lang == "ru" else "Materials"
        todo = "TODO: вставьте таблицу, код или рисунок." if lang == "ru" else "TODO: add a table, code, or figure."
        return f"# {spec.title}\n\n## {heading}\n\n{todo}\n"
    return render(
        f"{lang}/chapter.md.j2",
        title=spec.title,
        number=spec.number or "1",
        lang=lang,
        skip_exercises=spec.skip_exercises,
        first_section="Проблема" if lang == "ru" else "Problem",
        second_section="Разбор" if lang == "ru" else "Analysis",
        third_section="Вывод" if lang == "ru" else "Takeaway",
    )


def _manifest_data(
    *,
    title: str,
    subtitle: str | None,
    author: str | None,
    lang: str,
    edition: str,
    date_text: str,
    pipeline: str,
    preset: str | None,
    specs: list[ChapterSpec],
    import_meta: dict[str, Any] | None,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "skribisto": 1,
        "title": title,
        "lang": normalize_lang(lang),
        "output": "book",
        "theme": "theme/book.css",
        "build": {
            "pipeline": pipeline,
            "out_dir": "out",
            "html": True,
            "pdf": True,
            "papersize": "A4",
            "toc_depth": 2,
            "words_per_page": 450,
            "math": True,
            "formula_cache": True,
            "latex_engine": "auto",
            "latex_converter": "auto",
        },
        "fonts": {
            "main": "Liberation Serif",
            "sans": "Liberation Sans",
            "mono": "Liberation Mono",
        },
    }
    if subtitle:
        data["subtitle"] = subtitle
    if author:
        data["author"] = author
    if date_text:
        data["date"] = date_text
    if edition:
        data["edition"] = edition
    if import_meta:
        data["import"] = import_meta
    if preset in EDUCATIONAL:
        data["titlepage"] = {
            "work_type": "Учебная работа" if normalize_lang(lang) == "ru" else "Academic work",
            "author": author or "",
            "year": str(date.today().year),
        }

    parts: list[dict[str, Any]] = []
    for spec in specs:
        if not parts or parts[-1]["name"] != spec.part:
            parts.append({"name": spec.part, "chapters": []})
        chapter: dict[str, Any] = {
            "file": f"chapters/{spec.file}",
            "number": spec.number,
            "title": spec.title,
            "status": "draft",
        }
        if spec.role and spec.role != "chapter":
            chapter["role"] = spec.role
        if spec.target_words is not None:
            chapter["target_words"] = int(spec.target_words)
        if spec.description:
            chapter["description"] = spec.description
        if spec.skip_exercises:
            chapter["skip_exercises"] = True
        parts[-1]["chapters"].append(chapter)
    data["parts"] = parts
    return data


def _plan_context(
    *,
    title: str,
    subtitle: str | None,
    author: str | None,
    lang: str,
    date_text: str,
    edition: str,
    preset: str | None,
    specs: list[ChapterSpec],
    import_meta: dict[str, Any] | None,
) -> dict[str, Any]:
    words_per_page = 450
    total_words = sum(spec.target_words or 0 for spec in specs)
    chapters = []
    for spec in specs:
        target = spec.target_words or 0
        chapters.append(
            {
                "part": spec.part,
                "number": spec.number,
                "title": spec.title,
                "status": "draft",
                "pages": max(1, math.ceil(target / words_per_page)) if target else 1,
                "description": spec.description or "",
                "file": f"chapters/{spec.file}",
                "role": spec.role,
                "target_words": target,
            }
        )
    return {
        "title": title,
        "subtitle": subtitle or "",
        "author": author or "",
        "lang": normalize_lang(lang),
        "date": date_text,
        "edition": edition,
        "preset": preset or "",
        "chapters": chapters,
        "chapters_dir": "chapters",
        "total_words": total_words,
        "average_words": round(total_words / len(specs)) if specs else 0,
        "import_meta": import_meta,
        "audience": "",
        "voice": "",
        "format_hint": "",
        "sources_hint": "",
    }


def write_chapter_files(
    root: Path,
    specs: list[ChapterSpec],
    lang: str,
    *,
    dry_run: bool = False,
) -> list[str]:
    files: list[str] = []
    first_intro = True
    for spec in specs:
        content = _chapter_markdown(spec, lang, first_intro=first_intro and spec.role in ("intro", "preface"))
        if spec.role in ("intro", "preface"):
            first_intro = False
        relative = f"chapters/{spec.file}"
        files.append(relative)
        spec.words = count_words(content)
        if dry_run:
            continue
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    return files


def init_project(
    root: Path,
    *,
    title: str | None = None,
    subtitle: str | None = None,
    author: str | None = None,
    lang: str = "ru",
    preset: str = DEFAULT_PRESET,
    parts: int | None = None,
    chapters_per_part: int | None = None,
    date_text: str | None = None,
    pipeline: str = "weasyprint",
    demo: bool = False,
    git: bool = True,
    force: bool = False,
    dry_run: bool = False,
    chapter_specs: list[ChapterSpec] | None = None,
    import_meta: dict[str, Any] | None = None,
    preset_label: str | None = None,
) -> InitResult:
    """Create a new book project.

    ``chapter_specs`` is used by the DOC/DOCX importer; when omitted the
    chapters come from a preset or from the built-in demo.
    """
    root = root.expanduser().resolve()
    lang = normalize_lang(lang)
    if root.exists() and not root.is_dir():
        raise ConfigError(f"Это не каталог / not a directory: {root}")
    if root.exists() and any(root.iterdir()) and not force:
        raise ConfigError(
            f"Каталог не пуст / directory is not empty: {root}. "
            "Используйте --force или выберите другой каталог."
        )

    if chapter_specs is not None:
        specs = chapter_specs
    elif demo:
        specs = demo_chapters(lang)
    else:
        if preset not in preset_names():
            raise ConfigError(
                f"Неизвестный пресет / unknown preset: {preset}. "
                f"Доступны: {', '.join(preset_names())}"
            )
        specs = preset_chapters(preset, lang, parts=parts, chapters_per_part=chapters_per_part)

    if not specs:
        raise ConfigError("Не удалось создать ни одной главы / no chapters were generated")

    title = (title or ("Новая книга" if lang == "ru" else "New book")).strip()
    edition = default_edition(lang)
    date_text = date_text or today_text(lang)
    pipeline = pipeline if pipeline in ("weasyprint", "latex") else "weasyprint"
    preset_name = "demo" if demo and chapter_specs is None else (preset_label or (None if demo else preset))

    result = InitResult(root=root, chapters=specs, dry_run=dry_run)
    for spec in specs:
        if not spec.markdown:
            # Fill in word estimates for dry-run/list output.
            spec.words = spec.target_words or 0

    data = _manifest_data(
        title=title,
        subtitle=subtitle,
        author=author,
        lang=lang,
        edition=edition,
        date_text=date_text,
        pipeline=pipeline,
        preset=preset_name,
        specs=specs,
        import_meta=import_meta,
    )
    context = _plan_context(
        title=title,
        subtitle=subtitle,
        author=author,
        lang=lang,
        date_text=date_text,
        edition=edition,
        preset=preset_name,
        specs=specs,
        import_meta=import_meta,
    )

    planned_files = [
        "book.yaml",
        "PLAN.md",
        "AUTHORING.md",
        "README.md",
        ".gitignore",
        "theme/book.css",
        "assets/.gitkeep",
        "figures/.gitkeep",
        "data/.gitkeep",
        "code/.gitkeep",
        "out/.gitkeep",
        *[f"chapters/{spec.file}" for spec in specs],
    ]
    if import_meta:
        planned_files.append("import/report.md")
        planned_files.append("import/style-map.yaml")

    if dry_run:
        result.files = planned_files
        return result

    root.mkdir(parents=True, exist_ok=True)
    for folder in ("chapters", "theme", "assets", "figures", "data", "code", "out"):
        (root / folder).mkdir(parents=True, exist_ok=True)
        if folder != "chapters" and folder != "theme":
            (root / folder / ".gitkeep").touch()
    if import_meta:
        (root / "import").mkdir(parents=True, exist_ok=True)

    write_generated_manifest(data, root / "book.yaml")
    plan = render(f"{lang}/PLAN.md.j2", **context)
    authoring = render(f"{lang}/AUTHORING.md.j2", **context)
    readme = render(f"{lang}/README.md.j2", **context)
    default_css = (TEMPLATES / "default.css").read_text(encoding="utf-8")
    theme = render("book.css.j2", default_css=default_css)
    (root / "PLAN.md").write_text(plan, encoding="utf-8", newline="\n")
    (root / "AUTHORING.md").write_text(authoring, encoding="utf-8", newline="\n")
    (root / "README.md").write_text(readme, encoding="utf-8", newline="\n")
    (root / "theme" / "book.css").write_text(theme, encoding="utf-8", newline="\n")
    (root / ".gitignore").write_text(render("gitignore.j2"), encoding="utf-8", newline="\n")
    result.files.extend(
        [
            "book.yaml",
            "PLAN.md",
            "AUTHORING.md",
            "README.md",
            ".gitignore",
            "theme/book.css",
            "assets/.gitkeep",
            "figures/.gitkeep",
            "data/.gitkeep",
            "code/.gitkeep",
            "out/.gitkeep",
        ]
    )
    result.files.extend(write_chapter_files(root, specs, lang))

    if import_meta:
        style_map = (TEMPLATES / "import" / "docx-style-map.yaml").read_text(encoding="utf-8")
        (root / "import" / "style-map.yaml").write_text(style_map, encoding="utf-8", newline="\n")

    if git:
        if shutil.which("git"):
            try:
                subprocess.run(
                    ["git", "init"],
                    cwd=root,
                    check=False,
                    capture_output=True,
                    text=True,
                )
            except OSError:
                result.warnings.append("git init не выполнен / git init failed")
        else:
            result.warnings.append("git не найден / git not found; пропущен git init")

    return result


def adopt_project(
    source: Path,
    *,
    target: Path | None = None,
    in_place: bool = False,
    dry_run: bool = False,
    with_plan: bool = True,
    with_authoring: bool = True,
) -> AdoptResult:
    """Adopt an existing book project without touching its sources."""
    source = source.expanduser().resolve()
    manifest = source / "book.yaml"
    if not manifest.is_file():
        raise ConfigError(f"Нет book.yaml в / no book.yaml in {source}")
    if not in_place and target is None:
        raise ConfigError("Укажите --copy-to DEST или --in-place / use --copy-to or --in-place")
    destination = source if in_place else target.expanduser().resolve()  # type: ignore[union-attr]
    result = AdoptResult(source=source, target=destination, dry_run=dry_run)

    if not in_place and destination.exists() and any(destination.iterdir()):
        raise ConfigError(
            f"Каталог назначения не пуст / destination is not empty: {destination}. "
            "Удалите его или выберите другой путь."
        )

    if not dry_run and not in_place:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(
            source,
            destination,
            ignore=shutil.ignore_patterns(".git", "out", "__pycache__", ".pytest_cache"),
            dirs_exist_ok=True,
        )
        result.actions.append(("copied", str(destination)))
    elif dry_run and not in_place:
        result.actions.append(("would copy", f"{source} -> {destination}"))

    manifest_root = source if (dry_run and not in_place) else destination
    book = load_book(manifest_root / "book.yaml")
    actions: list[tuple[str, str]] = []
    created: list[str] = []

    def add_file(relative: str, content: str, action: str = "add") -> None:
        path = destination / relative
        if path.exists():
            actions.append(("kept", relative))
            return
        created.append(relative)
        actions.append((action, relative))
        if not dry_run:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")

    lang = normalize_lang(book.lang)
    common = {
        "title": book.title,
        "subtitle": book.subtitle or "",
        "author": book.author or "",
        "lang": lang,
        "date": book.date or today_text(lang),
        "edition": book.edition or default_edition(lang),
        "preset": "",
        "chapters": [],
        "chapters_dir": "src" if (destination / "src").is_dir() else "chapters",
        "total_words": 0,
        "average_words": 0,
        "import_meta": None,
        "audience": "",
        "voice": "",
        "format_hint": "",
        "sources_hint": "",
    }
    add_file("README.md", render(f"{lang}/README.md.j2", **common))
    add_file(".gitignore", render("gitignore.j2"))
    default_css = (TEMPLATES / "default.css").read_text(encoding="utf-8")
    add_file("theme/book.css", render("book.css.j2", default_css=default_css))
    add_file("out/.gitkeep", "")
    if with_plan:
        add_file("PLAN.md", render(f"{lang}/PLAN.md.j2", **common))
    if with_authoring:
        add_file("AUTHORING.md", render(f"{lang}/AUTHORING.md.j2", **common))

    result.actions.extend(actions)
    result.files_created = created
    for part in book.parts:
        if not part.chapters:
            result.warnings.append(f"Пустая часть / empty part: {part.name}")
    return result
