"""WeasyPrint PDF writing and PDF inspection."""

from __future__ import annotations

from pathlib import Path

from skribisto.errors import BuildError


def write_pdf(html_text: str, base_url: Path, target: Path) -> Path:
    try:
        from weasyprint import HTML
    except Exception as exc:  # ImportError or OSError for missing Pango
        raise BuildError(
            "WeasyPrint недоступен / WeasyPrint is unavailable. "
            "Установите системные библиотеки Pango и повторите "
            "(macOS: brew install pango libffi; "
            "Ubuntu: sudo apt install libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b). "
            f"Детали: {exc}"
        ) from exc
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        HTML(string=html_text, base_url=str(base_url) + "/").write_pdf(str(target))
    except Exception as exc:
        raise BuildError(f"Не удалось собрать PDF / PDF build failed: {exc}") from exc
    if not target.is_file() or target.stat().st_size == 0:
        raise BuildError(f"PDF не создан / PDF was not created: {target}")
    return target


def page_count(path: Path) -> int:
    try:
        from pypdf import PdfReader

        return len(PdfReader(str(path)).pages)
    except Exception:
        return 0


def pdf_metadata(path: Path, title: str, author: str | None, subject: str | None = None) -> None:
    """Best-effort metadata pass; never fails the build."""
    try:
        from pypdf import PdfReader, PdfWriter

        reader = PdfReader(str(path))
        writer = PdfWriter()
        writer.append(reader)
        writer.add_metadata(
            {
                "/Title": title,
                "/Author": author or "",
                "/Subject": subject or "",
                "/Creator": "Skribisto",
                "/Producer": "Skribisto / WeasyPrint",
            }
        )
        with path.open("wb") as handle:
            writer.write(handle)
    except Exception:
        return
