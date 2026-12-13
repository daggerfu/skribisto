"""Chapter numbering, slugs and comment-preserving manifest edits."""

from __future__ import annotations

import difflib
import io
import re
from pathlib import Path
from typing import Any

from ruamel.yaml.comments import CommentedMap, CommentedSeq
from slugify import slugify as _slugify

from skribisto.config import Book, Chapter, dump_yaml, yaml_roundtrip
from skribisto.errors import ConfigError

APPENDIX_RU = "АБВГДЕЖЗИКЛМНОПРСТУФХЦЧШЩЭЮЯ"
APPENDIX_EN = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
APPENDIX_RE = re.compile(r"прилож|append", re.IGNORECASE)
NUMERIC_RE = re.compile(r"^\d+$")
LETTER_RE = re.compile(r"^[A-Za-zА-Яа-я]$")


def slugify(text: str, max_length: int = 60) -> str:
    value = _slugify(text, max_length=max_length, word_boundary=True, separator="-")
    return value or "chapter"


def is_appendix(name: str) -> bool:
    return bool(APPENDIX_RE.search(name))


def next_number(book: Book) -> int:
    numbers = [int(chapter.number) for chapter in book.chapters if NUMERIC_RE.match(chapter.number)]
    return max(numbers, default=0) + 1


def next_appendix_letter(book: Book, lang: str = "ru") -> str:
    alphabet = APPENDIX_RU if lang == "ru" else APPENDIX_EN
    used = {chapter.number.strip().upper() for chapter in book.chapters}
    for letter in alphabet:
        if letter not in used:
            return letter
    raise ConfigError("Свободных букв для приложений нет / no free appendix letters left")


def chapter_filename(number: str, title: str, existing: set[str] | None = None) -> str:
    """Return a stable file name like ``03-tokenization.md``."""
    existing = existing or set()
    slug = slugify(title)
    if NUMERIC_RE.match(number):
        base = f"{int(number):02d}-{slug}"
    elif LETTER_RE.match(number):
        base = f"app-{number.lower()}-{slug}"
    elif number:
        base = f"{slugify(number)}-{slug}"
    else:
        base = slug
    name = f"{base}.md"
    counter = 2
    while name in existing:
        name = f"{base}-{counter}.md"
        counter += 1
    return name


def chapter_map(
    file: str,
    number: str,
    title: str,
    *,
    kicker: str | None = None,
    status: str = "draft",
    target_words: int | None = None,
    role: str | None = None,
    description: str | None = None,
    skip_exercises: bool = False,
) -> CommentedMap:
    data = CommentedMap()
    data["file"] = file
    data["number"] = number
    data["title"] = title
    if kicker:
        data["kicker"] = kicker
    data["status"] = status
    if target_words is not None:
        data["target_words"] = int(target_words)
    if role:
        data["role"] = role
    if description:
        data["description"] = description
    if skip_exercises:
        data["skip_exercises"] = True
    return data


def _load_roundtrip(path: Path) -> Any:
    yaml = yaml_roundtrip()
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = yaml.load(handle)
    except Exception as exc:
        raise ConfigError(f"Не удалось прочитать {path}: {exc}") from exc
    if not isinstance(data, CommentedMap):
        raise ConfigError("book.yaml must be a mapping")
    return data


def _yaml_text(data: Any) -> str:
    yaml = yaml_roundtrip()
    stream = io.StringIO()
    yaml.dump(data, stream)
    return stream.getvalue()


def _part_index(parts: CommentedSeq, part: str | int) -> int:
    if isinstance(part, int):
        index = part - 1 if part > 0 else part
        if not 0 <= index < len(parts):
            raise ConfigError(f"Нет части с индексом {part} / no part #{part}")
        return index
    for index, item in enumerate(parts):
        if str(item.get("name", "")) == part:
            return index
    for index, item in enumerate(parts):
        if part.lower() in str(item.get("name", "")).lower():
            return index
    raise ConfigError(f"Часть не найдена / part not found: {part}")


def _chapter_index(chapters: CommentedSeq, after: str) -> int:
    for index, item in enumerate(chapters):
        candidates = {
            str(item.get("number", "")),
            str(item.get("file", "")),
            Path(str(item.get("file", ""))).stem,
            str(item.get("title", "")),
        }
        if after in candidates:
            return index + 1
    raise ConfigError(f"Глава не найдена / chapter not found: {after}")


def add_chapter_to_manifest(
    manifest: Path,
    *,
    part: str | int,
    chapter: CommentedMap,
    after: str | None = None,
    dry_run: bool = False,
) -> tuple[str, str | None]:
    """Insert a chapter. Returns (new text, unified diff or None)."""
    data = _load_roundtrip(manifest)
    before = _yaml_text(data)
    parts = data.get("parts")
    if not isinstance(parts, CommentedSeq):
        raise ConfigError("book.yaml: parts must be a list")
    part_index = _part_index(parts, part)
    chapters = parts[part_index].get("chapters")
    if chapters is None:
        chapters = CommentedSeq()
        parts[part_index]["chapters"] = chapters
    if not isinstance(chapters, CommentedSeq):
        raise ConfigError("book.yaml: part.chapters must be a list")
    insert_at = _chapter_index(chapters, after) if after else len(chapters)
    chapters.insert(insert_at, chapter)
    after_text = _yaml_text(data)
    diff = "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after_text.splitlines(keepends=True),
            fromfile=str(manifest),
            tofile=str(manifest),
        )
    )
    if not dry_run:
        with manifest.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(after_text)
    return after_text, diff or None


def add_part_to_manifest(
    manifest: Path,
    *,
    name: str,
    after: str | int | None = None,
    dry_run: bool = False,
) -> tuple[str, str | None]:
    data = _load_roundtrip(manifest)
    before = _yaml_text(data)
    parts = data.get("parts")
    if not isinstance(parts, CommentedSeq):
        parts = CommentedSeq()
        data["parts"] = parts
    new_part = CommentedMap()
    new_part["name"] = name
    new_part["chapters"] = CommentedSeq()
    if after is None:
        parts.append(new_part)
    else:
        index = _part_index(parts, after) + 1
        parts.insert(index, new_part)
    after_text = _yaml_text(data)
    diff = "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after_text.splitlines(keepends=True),
            fromfile=str(manifest),
            tofile=str(manifest),
        )
    )
    if not dry_run:
        with manifest.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(after_text)
    return after_text, diff or None


def write_generated_manifest(data: dict[str, Any], path: Path) -> None:
    """Write a fresh manifest with a short header comment."""
    from ruamel.yaml.comments import CommentedMap

    commented = CommentedMap()
    for key, value in data.items():
        commented[key] = value
    text = _yaml_text(commented)
    header = (
        "# Skribisto book manifest.\n"
        "# Порядок частей и глав — единственный источник структуры книги.\n"
        "# Chapter order is the single source of truth for the book structure.\n\n"
    )
    path.write_text(header + text, encoding="utf-8", newline="\n")


def chapter_data_from_model(chapter: Chapter) -> CommentedMap:
    return chapter_map(
        chapter.file,
        chapter.number,
        chapter.title,
        kicker=chapter.kicker,
        status=chapter.status,
        target_words=chapter.target_words,
        role=chapter.role,
        description=chapter.description,
        skip_exercises=chapter.skip_exercises,
    )


def dump_data(data: Any) -> str:
    return _yaml_text(data)


def save_data(data: Any, path: Path) -> None:
    dump_yaml(data, path)
