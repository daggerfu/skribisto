"""Tests for HTML document assembly (M3)."""

from __future__ import annotations

from pathlib import Path

import pytest

from skribisto.errors import BuildError
from skribisto.html_builder import (
    build_document,
    clean_title,
    write_html,
)
from skribisto.project import Project


def _project(root: Path) -> Project:
    return Project.load(explicit=root)


def test_build_demo_document(demo_copy: Path) -> None:
    document = build_document(_project(demo_copy))

    assert document.title == "Демо-книга"
    assert len(document.chapters) == 3
    assert document.words > 0
    html_text = document.html
    assert '<html lang="ru">' in html_text
    assert "Skribisto 0.1.0" in html_text
    assert 'class="cover"' in html_text
    assert "Содержание" in html_text
    assert "I. Основы" in html_text
    assert 'class="part-page"' in html_text
    assert 'class="chapter"' in html_text
    assert "Решение как модель" in html_text
    assert "Практика" in html_text
    assert 'id="chapter-1-решение-как-модель"' in html_text
    assert "language-python" in html_text
    assert ".code-block" in html_text
    assert "--skribisto-font-main" in html_text


def test_toc_has_page_number_targets(demo_copy: Path) -> None:
    document = build_document(_project(demo_copy))

    assert 'class="toc-entry toc-chapter"' in document.html
    assert 'class="toc-entry toc-section"' in document.html
    assert 'class="toc-page" data-target="#chapter-1-решение-как-модель"' in document.html
    assert 'content: leader(".") target-counter(attr(data-target), page)' in document.html


def test_toc_depth_one_omits_sections(demo_copy: Path) -> None:
    project = _project(demo_copy)
    project.book.build.toc_depth = 1

    document = build_document(project)

    assert "toc-chapter" in document.html
    assert 'class="toc-entry toc-section"' not in document.html


def test_only_builds_one_chapter(demo_copy: Path) -> None:
    document = build_document(_project(demo_copy), only="1")

    assert len(document.chapters) == 1
    assert document.chapters[0].chapter.number == "1"
    assert "Решение как модель" in document.html
    assert "Практика" not in document.html


def test_only_accepts_file_stem_and_title(demo_copy: Path) -> None:
    project = _project(demo_copy)

    assert build_document(project, only="01-decision-model").chapters[0].chapter.number == "1"
    assert build_document(project, only="Практика").chapters[0].chapter.number == "2"


def test_only_unknown_chapter_raises(demo_copy: Path) -> None:
    with pytest.raises(BuildError, match="not found"):
        build_document(_project(demo_copy), only="does-not-exist")


def test_missing_chapter_file_raises(demo_copy: Path) -> None:
    project = _project(demo_copy)
    (demo_copy / project.book.chapters[0].file).unlink()

    with pytest.raises(BuildError, match="chapter file not found"):
        build_document(project)


def test_custom_theme_is_used(demo_copy: Path) -> None:
    theme = demo_copy / "theme" / "book.css"
    theme.write_text(theme.read_text(encoding="utf-8") + "\n/* custom-marker */\n", encoding="utf-8")

    document = build_document(_project(demo_copy))

    assert "/* custom-marker */" in document.html


def test_titlepage_is_rendered(demo_copy: Path) -> None:
    project = _project(demo_copy)
    project.book.titlepage = {
        "work_type": "Учебная работа",
        "university": "Университет",
        "author": "Автор",
        "supervisor": "Научный руководитель",
        "city": "Москва",
        "year": "2026",
    }

    html_text = build_document(project).html

    assert 'class="titlepage"' in html_text
    assert "Университет" in html_text
    assert "Научный руководитель" in html_text
    assert "Москва 2026" in html_text


def test_cover_with_existing_image(demo_copy: Path) -> None:
    project = _project(demo_copy)
    (demo_copy / "assets").mkdir(exist_ok=True)
    (demo_copy / "assets" / "cover.png").write_bytes(b"png")
    project.book.cover.image = "assets/cover.png"
    project.book.cover.kicker = "Практикум"
    project.book.cover.credit = "Фото: архив"

    html_text = build_document(project).html

    assert "cover-with-image" in html_text
    assert "assets/cover.png" in html_text
    assert "Практикум" in html_text
    assert "Фото: архив" in html_text


def test_write_html(tmp_path: Path, demo_copy: Path) -> None:
    document = build_document(_project(demo_copy))
    target = tmp_path / "nested" / "book.html"

    result = write_html(document, target)

    assert result == target
    assert target.read_text(encoding="utf-8") == document.html


def test_clean_title() -> None:
    assert clean_title("Глава 1: Введение!") == "Глава-1-Введение"
    assert clean_title("///") == "book"
