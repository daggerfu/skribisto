"""Shared fixtures and helpers for the test suite."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DEMO_BOOK = ROOT / "examples" / "demo-book"
FIXTURES = Path(__file__).parent / "fixtures"


def _png_bytes() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    signature = b"\x89PNG\r\n\x1a\n"
    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    raw = b"\x00\xff\x00\x00"
    return (
        signature
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def make_docx(path: Path, kind: str = "simple") -> Path:
    """Generate a small DOCX fixture without committing binary files."""
    from docx import Document
    from docx.shared import Inches

    document = Document()
    document.core_properties.title = "Испытание импорта"
    document.core_properties.author = "Тестовый Автор"

    if kind == "simple":
        document.add_heading("Первая глава", level=1)
        document.add_paragraph("Первый абзац рукописи. " * 4)
        document.add_heading("Вторая глава", level=1)
        document.add_paragraph("Второй абзац рукописи. " * 4)
    elif kind == "headings-and-images":
        image = path.with_suffix(".png")
        image.write_bytes(_png_bytes())
        document.add_heading("Введение", level=1)
        document.add_paragraph("Вводный текст с *курсивом* и **жирным**.")
        document.add_heading("Глава с рисунком", level=1)
        document.add_heading("Раздел", level=2)
        document.add_paragraph("Текст раздела.")
        document.add_picture(str(image), width=Inches(0.4))
        document.add_paragraph("Подпись к рисунку.")
    elif kind == "tables-footnotes":
        document.add_heading("Таблицы", level=1)
        table = document.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "Ключ"
        table.cell(0, 1).text = "Значение"
        table.cell(1, 0).text = "A"
        table.cell(1, 1).text = "1"
        document.add_paragraph("Текст с обычной ссылкой и формулой $x^2$.")
    else:  # pragma: no cover - defensive
        raise ValueError(kind)

    document.save(str(path))
    return path


@pytest.fixture
def demo_copy(tmp_path: Path) -> Path:
    """A writable copy of the committed demo book, without build output."""
    import shutil

    destination = tmp_path / "demo-book"
    shutil.copytree(
        DEMO_BOOK,
        destination,
        ignore=shutil.ignore_patterns("out", "__pycache__"),
    )
    return destination


@pytest.fixture
def simple_docx(tmp_path: Path) -> Path:
    return make_docx(tmp_path / "simple.docx", "simple")


@pytest.fixture
def rich_docx(tmp_path: Path) -> Path:
    return make_docx(tmp_path / "headings.docx", "headings-and-images")


@pytest.fixture
def table_docx(tmp_path: Path) -> Path:
    return make_docx(tmp_path / "tables.docx", "tables-footnotes")
