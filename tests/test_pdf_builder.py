"""Tests for WeasyPrint PDF output and PDF inspection (M3)."""

from __future__ import annotations

import re
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from pypdf import PdfReader

from skribisto.html_builder import build_document, write_html
from skribisto.pdf_builder import page_count, pdf_metadata, write_pdf
from skribisto.project import Project

DEMO_BOOK = Path(__file__).resolve().parents[1] / "examples" / "demo-book"


@pytest.fixture(scope="module")
def built_demo(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Project, Path]]:
    root = tmp_path_factory.mktemp("pdf") / "demo-book"
    shutil.copytree(DEMO_BOOK, root, ignore=shutil.ignore_patterns("out", "__pycache__"))
    project = Project.load(explicit=root)
    document = build_document(project)
    write_html(document, project.out_dir / "book.html")
    target = project.out_dir / "book.pdf"
    write_pdf(document.html, project.root, target)
    pdf_metadata(target, project.book.title, project.book.author, project.book.subtitle)
    yield project, target


def test_demo_pdf_is_created(built_demo: tuple[Project, Path]) -> None:
    _, target = built_demo

    assert target.is_file()
    assert target.stat().st_size > 1000
    assert page_count(target) >= 5


def test_pdf_metadata(built_demo: tuple[Project, Path]) -> None:
    project, target = built_demo
    reader = PdfReader(str(target))

    assert reader.metadata is not None
    assert reader.metadata.title == project.book.title
    assert reader.metadata.creator == "Skribisto"


def test_pdf_contains_cyrillic_and_code(built_demo: tuple[Project, Path]) -> None:
    _, target = built_demo
    reader = PdfReader(str(target))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)

    assert "Демо-книга" in text
    assert "Содержание" in text
    assert "Решение как модель" in text
    assert "Практика" in text
    assert "def utility" in text
    assert "Альтернативы и признаки" in text


def test_pdf_toc_has_page_numbers(built_demo: tuple[Project, Path]) -> None:
    _, target = built_demo
    reader = PdfReader(str(target))
    toc_text = reader.pages[1].extract_text() or ""

    assert "Содержание" in toc_text
    assert re.search(r"Решение как модель[ .]+\d+", toc_text)
    assert re.search(r"Практика[ .]+\d+", toc_text)


def test_page_count_missing_file(tmp_path: Path) -> None:
    assert page_count(tmp_path / "missing.pdf") == 0


def test_write_pdf_creates_parents(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "doc.pdf"
    html_text = "<!DOCTYPE html><html><body><h1>Привет</h1><p>Текст.</p></body></html>"

    result = write_pdf(html_text, tmp_path, target)

    assert result == target
    assert page_count(target) == 1


def test_pdf_metadata_never_raises(tmp_path: Path) -> None:
    pdf_metadata(tmp_path / "missing.pdf", "Title", None)
    pdf_metadata(tmp_path / "missing.pdf", "Title", "Author", "Subject")
