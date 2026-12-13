"""Tests for numbering, slugs and manifest editing."""

from __future__ import annotations

from pathlib import Path

from skribisto.config import Book
from skribisto.numbering import (
    add_chapter_to_manifest,
    add_part_to_manifest,
    chapter_filename,
    chapter_map,
    is_appendix,
    next_appendix_letter,
    next_number,
    slugify,
)


def _book(**kwargs: object) -> Book:
    data = {
        "title": "Book",
        "parts": [
            {
                "name": "Часть",
                "chapters": [
                    {"file": "chapters/01.md", "number": "1", "title": "One"},
                    {"file": "chapters/03.md", "number": "3", "title": "Three"},
                ],
            }
        ],
    }
    data.update(kwargs)
    return Book.model_validate(data)


def test_next_number_uses_max() -> None:
    assert next_number(_book()) == 4


def test_appendix_letters() -> None:
    book = _book()
    assert next_appendix_letter(book, "ru") == "А"
    book.parts[0].chapters[0].number = "А"
    assert next_appendix_letter(book, "ru") == "Б"
    assert next_appendix_letter(book, "en") == "A"


def test_is_appendix() -> None:
    assert is_appendix("Приложения")
    assert is_appendix("Appendices")
    assert not is_appendix("Основы")


def test_slugify_transliterates() -> None:
    assert slugify("Привет, мир!") == "privet-mir"


def test_chapter_filename_is_stable_and_unique() -> None:
    first = chapter_filename("3", "Tokenization")
    assert first == "03-tokenization.md"
    second = chapter_filename("3", "Tokenization", {first})
    assert second == "03-tokenization-2.md"
    assert chapter_filename("A", "Glossary") == "app-a-glossary.md"


def test_add_chapter_preserves_comments(tmp_path: Path) -> None:
    manifest = tmp_path / "book.yaml"
    manifest.write_text(
        """# top comment
title: Book
parts:
  # part comment
  - name: Part
    chapters:
      - file: chapters/01.md   # inline comment
        number: '1'
        title: One
""",
        encoding="utf-8",
    )
    chapter = chapter_map("chapters/02.md", "2", "Two", target_words=1000)
    text, diff = add_chapter_to_manifest(manifest, part=1, chapter=chapter)
    stored = manifest.read_text(encoding="utf-8")
    assert "# top comment" in stored
    assert "# part comment" in stored
    assert "# inline comment" in stored
    assert "chapters/02.md" in stored
    assert diff and "+" in diff
    assert text == stored


def test_add_chapter_dry_run_does_not_write(tmp_path: Path) -> None:
    manifest = tmp_path / "book.yaml"
    original = """title: Book
parts:
  - name: Part
    chapters: []
"""
    manifest.write_text(original, encoding="utf-8")
    chapter = chapter_map("chapters/01.md", "1", "One")
    _, diff = add_chapter_to_manifest(
        manifest, part=1, chapter=chapter, dry_run=True
    )
    assert manifest.read_text(encoding="utf-8") == original
    assert diff is not None


def test_add_part(tmp_path: Path) -> None:
    manifest = tmp_path / "book.yaml"
    manifest.write_text(
        "title: Book\nparts:\n  - name: One\n    chapters: []\n",
        encoding="utf-8",
    )
    _, diff = add_part_to_manifest(manifest, name="Two", after="One")
    stored = manifest.read_text(encoding="utf-8")
    assert "name: Two" in stored
    assert diff is not None
