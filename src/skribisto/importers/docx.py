"""DOCX → Markdown conversion.

Two engines are supported:

* Pandoc gives the best fidelity and handles tables, footnotes, lists and
  embedded media.  It is preferred whenever it is available.
* ``python-docx`` is a dependency-free fallback.  It walks the document body
  in order and understands headings, paragraphs, simple tables, lists,
  block quotes, code styles, and inline images.  Complex objects are reported
  as warnings instead of silently disappearing.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import count
from pathlib import Path
from typing import Any

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from skribisto.config import load_yaml
from skribisto.errors import BuildError
from skribisto.templating import TEMPLATES

PANDOC_INPUT = "docx"
# ``grid_tables``/``multiline_tables``/``simple_tables`` are disabled so that
# DOCX tables always become pipe tables, which is the Skribisto chapter
# contract.  Pandoc otherwise prefers grid tables when a table has no header.
PANDOC_OUTPUT = (
    "markdown+pipe_tables-grid_tables-multiline_tables-simple_tables"
    "+tex_math_dollars+footnotes+raw_html+implicit_figures"
)
MD_IMAGE_ATTR_RE = re.compile(r"(!\[[^\]]*\]\([^)]+\))\{[^}]*\}")
MD_IMAGE_RE = re.compile(
    r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)"
)
MD_LINK_RE = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)\s]+)\)")
HTML_IMAGE_RE = re.compile(
    r"<img\b[^>]*\bsrc\s*=\s*[\"']([^\"']+)[\"'][^>]*>", re.IGNORECASE
)
MONO_HINTS = (
    "mono",
    "courier",
    "consolas",
    "menlo",
    "source code",
    "preformatted",
    "code",
)
HEADING_NAME_RE = re.compile(
    r"^(?:heading|заголовок|überschrift|titre|título|titolo|kop|nadpis)\s*([1-6])$",
    re.IGNORECASE,
)
LIST_BULLET_RE = re.compile(r"list\s*(?:bullet|paragraph)", re.IGNORECASE)
LIST_NUMBER_RE = re.compile(r"list\s*(?:number|continue)", re.IGNORECASE)


@dataclass(slots=True)
class Conversion:
    markdown: str
    engine: str
    warnings: list[str] = field(default_factory=list)
    media_root: Path | None = None


def default_style_map() -> dict[str, dict[str, Any]]:
    path = TEMPLATES / "import" / "docx-style-map.yaml"
    data = load_yaml(path)
    styles = data.get("styles") if isinstance(data, dict) else None
    if not isinstance(styles, dict):
        raise BuildError(f"Повреждена карта стилей / invalid style map: {path}")
    return {str(key): dict(value) for key, value in styles.items() if isinstance(value, dict)}


def load_style_map(path: Path | None = None) -> dict[str, dict[str, Any]]:
    """Load the default map and merge an optional user override."""
    styles = default_style_map()
    if path is None:
        return styles
    data = load_yaml(path.expanduser())
    user = data.get("styles") if isinstance(data, dict) else None
    if not isinstance(user, dict):
        raise BuildError(
            f"Карта стилей должна содержать styles: / style map needs styles: {path}"
        )
    for key, value in user.items():
        if isinstance(value, dict):
            styles[str(key)] = dict(value)
    return styles


def _style_entry(style_map: dict[str, dict[str, Any]], name: str | None) -> dict[str, Any] | None:
    if not name:
        return None
    if name in style_map:
        return style_map[name]
    lowered = name.strip().lower()
    for key, value in style_map.items():
        if key.strip().lower() == lowered:
            return value
    match = HEADING_NAME_RE.match(name.strip())
    if match:
        return {"role": "chapter", "level": int(match.group(1))}
    return None


def _clean_pandoc(markdown: str) -> str:
    markdown = markdown.replace("\r\n", "\n").replace("\r", "\n")
    markdown = MD_IMAGE_ATTR_RE.sub(r"\1", markdown)
    return markdown


def _pandoc_command(source: Path, media_dir: Path) -> list[str]:
    pandoc = shutil.which("pandoc")
    if pandoc is None:
        raise BuildError("pandoc not found")
    return [
        pandoc,
        str(source),
        "-f",
        PANDOC_INPUT,
        "-t",
        PANDOC_OUTPUT,
        "--markdown-headings=atx",
        "--wrap=none",
        f"--extract-media={media_dir}",
    ]


def convert_with_pandoc(
    source: Path,
    media_dir: Path,
    *,
    timeout: int = 180,
) -> Conversion:
    media_dir.mkdir(parents=True, exist_ok=True)
    pandoc = shutil.which("pandoc")
    if pandoc is not None:
        completed = subprocess.run(
            _pandoc_command(source, media_dir),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if completed.returncode != 0:
            raise BuildError(
                "Pandoc не смог прочитать DOCX / pandoc failed:\n"
                + (completed.stderr or "").strip()[-2000:]
            )
        return Conversion(
            markdown=_clean_pandoc(completed.stdout),
            engine="pandoc",
            media_root=media_dir,
        )

    try:
        import pypandoc
    except Exception as exc:  # pragma: no cover - depends on environment
        raise BuildError(
            "Pandoc не найден / pandoc not found. Установите pandoc или "
            "pypandoc-binary (extra [import])."
        ) from exc

    try:
        markdown = pypandoc.convert_file(
            str(source),
            "markdown",
            format=PANDOC_INPUT,
            extra_args=[
                "--markdown-headings=atx",
                "--wrap=none",
                f"--extract-media={media_dir}",
                "-t",
                PANDOC_OUTPUT,
            ],
        )
    except Exception as exc:
        raise BuildError(f"pypandoc не смог прочитать DOCX / pypandoc failed: {exc}") from exc
    return Conversion(
        markdown=_clean_pandoc(markdown),
        engine="pandoc",
        media_root=media_dir,
    )


def _escape_inline(text: str) -> str:
    return re.sub(r"([\\`*_\[\]<>#|])", r"\\\1", text)


def _run_markdown(run: Run) -> str:
    text = run.text
    if not text:
        return ""
    style_name = ""
    try:
        style_name = run.style.name if run.style else ""
    except (KeyError, AttributeError):
        style_name = ""
    font_name = ""
    try:
        font_name = run.font.name or ""
    except (KeyError, AttributeError):
        font_name = ""
    lowered = f"{style_name} {font_name}".lower()
    if any(hint in lowered for hint in MONO_HINTS):
        fence = "`"
        return f"{fence}{text}{fence}"
    value = _escape_inline(text)
    if run.bold:
        value = f"**{value}**"
    if run.italic:
        value = f"*{value}*"
    if run.underline:
        value = f"<u>{value}</u>"
    return value


def _paragraph_text(paragraph: Paragraph) -> str:
    return "".join(_run_markdown(run) for run in paragraph.runs).strip()


def _has_tag(element: Any, tag: str) -> bool:
    try:
        return any(node.tag == qn(tag) for node in element.iter())
    except (TypeError, AttributeError):
        return False


def _extract_images(
    paragraph: Paragraph,
    media_dir: Path,
    counter: Any,
    warnings: list[str],
) -> list[tuple[str, str]]:
    images: list[tuple[str, str]] = []
    try:
        drawings = list(paragraph._p.iter(qn("w:drawing")))
    except (TypeError, AttributeError):
        return images
    for drawing in drawings:
        for blip in drawing.iter(qn("a:blip")):
            relationship_id = blip.get(qn("r:embed"))
            if not relationship_id:
                continue
            try:
                part = paragraph.part.related_parts[relationship_id]
            except KeyError:
                warnings.append("Изображение без связи пропущено / image relationship missing")
                continue
            suffix = Path(str(part.partname)).suffix or ".png"
            name = f"image-{next(counter):02d}{suffix}"
            media_dir.mkdir(parents=True, exist_ok=True)
            (media_dir / name).write_bytes(part.blob)
            alt = ""
            for doc_pr in drawing.iter(qn("wp:docPr")):
                alt = doc_pr.get("descr") or doc_pr.get("title") or ""
                break
            images.append((f"media/{name}", alt))
    return images


def _table_markdown(table: Table, warnings: list[str]) -> str:
    rows: list[list[str]] = []
    for row in table.rows:
        cells: list[str] = []
        seen: set[int] = set()
        for cell in row.cells:
            identity = id(cell._tc)
            if identity in seen:
                warnings.append(
                    "Объединённые ячейки упрощены / merged table cells were flattened"
                )
            seen.add(identity)
            value = " ".join(part.text for part in cell.paragraphs).strip()
            value = value.replace("|", "\\|").replace("\n", " ")
            cells.append(value)
        rows.append(cells)
    if not rows:
        return ""
    width = max(len(row) for row in rows)
    rows = [row + [""] * (width - len(row)) for row in rows]
    header = rows[0]
    body = rows[1:] or [[""] * width]
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join(["---"] * width) + "|",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in body)
    return "\n".join(lines) + "\n"


def _paragraph_role(
    paragraph: Paragraph,
    style_map: dict[str, dict[str, Any]],
) -> tuple[str, dict[str, Any]]:
    try:
        name = paragraph.style.name if paragraph.style else None
    except (KeyError, AttributeError):
        name = None
    entry = _style_entry(style_map, name)
    if entry:
        return str(entry.get("role") or "body"), entry
    lowered = (name or "").lower()
    if LIST_BULLET_RE.search(lowered):
        return "list_bullet", {}
    if LIST_NUMBER_RE.search(lowered):
        return "list_number", {}
    return "body", {}


def _block_children(document: Any) -> Iterator[Paragraph | Table]:
    body = document.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, document)
        elif child.tag == qn("w:tbl"):
            yield Table(child, document)


def convert_with_python_docx(
    source: Path,
    media_dir: Path,
    style_map: dict[str, dict[str, Any]] | None = None,
) -> Conversion:
    style_map = style_map or default_style_map()
    try:
        document = Document(str(source))
    except Exception as exc:
        raise BuildError(f"python-docx не смог открыть DOCX / cannot open DOCX: {exc}") from exc

    warnings: list[str] = []
    media_dir.mkdir(parents=True, exist_ok=True)
    image_counter = count(1)
    blocks: list[str] = []
    code_buffer: list[str] = []
    code_language = "text"

    def flush_code() -> None:
        nonlocal code_buffer, code_language
        if not code_buffer:
            return
        blocks.append(f"```{code_language}\n" + "\n".join(code_buffer) + "\n```\n")
        code_buffer = []
        code_language = "text"

    for item in _block_children(document):
        if isinstance(item, Table):
            flush_code()
            table = _table_markdown(item, warnings)
            if table:
                blocks.append(table)
            continue

        paragraph = item
        if _has_tag(paragraph._p, "m:oMath"):
            flush_code()
            blocks.append("<!-- import:unsupported formula -->\n")
            warnings.append(
                "Формула Word (OMML) не сконвертирована / OMML formula left as placeholder"
            )
            continue
        if _has_tag(paragraph._p, "w:txbxContent"):
            warnings.append("Text box пропущен / text box was skipped")

        role, entry = _paragraph_role(paragraph, style_map)
        text = _paragraph_text(paragraph)
        images = _extract_images(paragraph, media_dir, image_counter, warnings)

        if role == "code":
            code_language = str(entry.get("lang") or "text")
            if text:
                code_buffer.append(text.replace("`", "\u0060"))
            if images:
                flush_code()
                blocks.extend(f"![{alt}]({path})\n" for path, alt in images)
            continue

        flush_code()

        if role in ("chapter", "section", "subsection", "title"):
            level = int(entry.get("level") or 1)
            level = max(1, min(6, level))
            if text:
                blocks.append(f"{'#' * level} {text}\n")
            continue
        if role == "blockquote":
            if text:
                quoted = "\n".join(f"> {line}" for line in text.splitlines())
                blocks.append(quoted + "\n")
            continue
        if role in ("figure_caption", "table_caption"):
            if text:
                blocks.append(f"*{text}*\n")
            continue
        if role == "footnote":
            if text:
                warnings.append("Сноска Word вставлена как обычный текст / footnote became text")
                blocks.append(text + "\n")
            continue
        if role in ("list_bullet", "list_number"):
            marker = "- " if role == "list_bullet" else "1. "
            if text:
                blocks.append(marker + text + "\n")
            if images:
                blocks.extend(f"![{alt}]({path})\n" for path, alt in images)
            continue

        if text:
            if text.startswith("#"):
                text = "\\" + text
            blocks.append(text + "\n")
        for path, alt in images:
            blocks.append(f"![{alt}]({path})\n")

    flush_code()

    if _has_tag(document.element.body, "w:footnoteReference"):
        warnings.append(
            "Сноски документа требуют Pandoc для полной конвертации / "
            "footnotes need Pandoc for full fidelity"
        )
    if _has_tag(document.element.body, "w:ins") or _has_tag(
        document.element.body, "w:del"
    ):
        warnings.append(
            "Отслеживаемые изменения прочитаны как обычный текст / "
            "tracked changes were read as plain text"
        )

    markdown = "\n\n".join(block.rstrip() for block in blocks).strip() + "\n"
    return Conversion(
        markdown=markdown,
        engine="python-docx",
        warnings=warnings,
        media_root=media_dir,
    )


def clean_markdown_images(markdown: str) -> str:
    """Remove Pandoc image attributes and normalise line endings."""
    markdown = markdown.replace("\r\n", "\n").replace("\r", "\n")
    markdown = MD_IMAGE_ATTR_RE.sub(r"\1", markdown)
    return markdown


__all__ = [
    "Conversion",
    "clean_markdown_images",
    "convert_with_pandoc",
    "convert_with_python_docx",
    "default_style_map",
    "load_style_map",
]
