"""Tests for ``book.yaml`` loading and schema compatibility."""

from __future__ import annotations

from pathlib import Path

import pytest

from skribisto.config import Book, load_book
from skribisto.errors import ConfigError

FIXTURES = Path(__file__).parent / "fixtures"


def test_load_new_manifest(tmp_path: Path) -> None:
    manifest = tmp_path / "book.yaml"
    manifest.write_text(
        """
skribisto: 1
title: Книга
lang: ru
parts:
  - name: Часть
    chapters:
      - file: chapters/01.md
        number: 1
        title: Глава
""",
        encoding="utf-8",
    )
    book = load_book(manifest)
    assert book.title == "Книга"
    assert book.chapters[0].number == "1"
    assert book.chapters[0].status == "draft"


def test_legacy_manifest_maps_cover_keys() -> None:
    book = load_book(FIXTURES / "legacy-kev" / "book.yaml")
    assert book.title.startswith("Kev")
    assert book.cover.image == "assets/cover.png"
    assert book.cover.kicker == "Практикум"
    assert book.cover.credit == "Фото: архив"
    assert book.parts[0].chapters[0].number == "0"


def test_legacy_girls_manifest() -> None:
    book = load_book(FIXTURES / "legacy-girls" / "book.yaml")
    assert book.chapters[0].file == "src/01-intro.md"


def test_duplicate_yaml_keys_rejected(tmp_path: Path) -> None:
    manifest = tmp_path / "book.yaml"
    manifest.write_text("title: A\ntitle: B\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_book(manifest)


def test_empty_manifest_rejected(tmp_path: Path) -> None:
    manifest = tmp_path / "book.yaml"
    manifest.write_text("", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_book(manifest)


def test_import_block_is_exposed() -> None:
    book = Book.model_validate(
        {
            "title": "Imported",
            "import": {
                "source": "import/a.docx",
                "source_sha256": "abc",
                "engine": "pandoc",
            },
        }
    )
    assert book.import_meta is not None
    assert book.import_meta.source == "import/a.docx"
    assert book.import_meta.engine == "pandoc"


def test_unknown_keys_are_tolerated() -> None:
    book = Book.model_validate(
        {"title": "X", "custom": {"nested": True}, "parts": []}
    )
    assert book.title == "X"
    assert book.parts == []
