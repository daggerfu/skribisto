"""Markdown → LaTeX export.

Markdown remains canonical.  This module writes a derived tree under
``out/latex/``; the generated ``.tex`` files are never read back into the
book.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from skribisto.chapters import parse_chapter
from skribisto.config import Chapter
from skribisto.errors import BuildError, LatexUnavailable
from skribisto.markdown import expand_includes, expand_snippets, strip_first_h1
from skribisto.project import Project
from skribisto.templating import render

FORMULA_CARD_RE = re.compile(
    r"(?ms)^[ \t]*:::formula[ \t]*(.*?)[ \t]*\n(.*?)^[ \t]*:::[ \t]*$"
)
NOTE_RE = re.compile(r"(?im)^[ \t]*(?:note|примечание|прим\.)\s*:\s*(.+?)[ \t]*$")
FIGURE_BLOCK_RE = re.compile(r"(?is)<figure\b[^>]*>(.*?)</figure>")
FIGURE_DIV_RE = re.compile(
    r"(?is)<div\b[^>]*class\s*=\s*[\"'][^\"']*figure[^\"']*[\"'][^>]*>(.*?)</div>"
)
IMG_SRC_RE = re.compile(r"(?is)<img\b[^>]*\bsrc\s*=\s*[\"']([^\"']+)[\"'][^>]*>")
FIGCAPTION_RE = re.compile(r"(?is)<figcaption\b[^>]*>(.*?)</figcaption>")
FIGURE_CAPTION_DIV_RE = re.compile(
    r"(?is)<div\b[^>]*class\s*=\s*[\"'][^\"']*figure-caption[^\"']*[\"'][^>]*>(.*?)</div>"
)
QUOTE_RE = re.compile(
    r"(?ms)\\begin\{quote\}\s*\n\\textbf\{(.+?)\}\s*(.*?)\n\\end\{quote\}"
)
HTML_TAG_RE = re.compile(r"</?[A-Za-z][A-Za-z0-9-]*\b[^>]*>")
TABLE_SEPARATOR_RE = re.compile(r"^:?-{2,}:?$")
IMAGE_LINE_RE = re.compile(r"^!\[([^\]]*)\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)$")
MATH_BLOCK_RE = re.compile(r"\$\$(.+?)\$\$", re.DOTALL)
MATH_INLINE_RE = re.compile(r"(?<!\$)\$(?!\$)(.+?)(?<!\$)\$(?!\$)")
INLINE_CODE_RE = re.compile(r"`([^`]+)`")
INLINE_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
ITALIC_RE = re.compile(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)")

SERIF_FALLBACKS = (
    "DejaVu Serif",
    "Liberation Serif",
    "TeX Gyre Termes",
    "Latin Modern Roman",
)
SANS_FALLBACKS = (
    "DejaVu Sans",
    "Liberation Sans",
    "TeX Gyre Heros",
    "Latin Modern Sans",
)
MONO_FALLBACKS = (
    "DejaVu Sans Mono",
    "Liberation Mono",
    "TeX Gyre Cursors",
    "Latin Modern Mono",
)


@dataclass(slots=True)
class BuiltTexChapter:
    part: str
    chapter: Chapter
    tex: str
    body: str


@dataclass(slots=True)
class LatexResult:
    out_dir: Path
    main_tex: Path
    chapters: list[BuiltTexChapter] = field(default_factory=list)
    converter: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "out_dir": str(self.out_dir),
            "main_tex": str(self.main_tex),
            "chapters": [item.chapter.file for item in self.chapters],
            "converter": self.converter,
        }


def tex_escape(value: str) -> str:
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(char, char) for char in str(value))


def _extract_formula_cards(text: str) -> tuple[str, dict[str, str]]:
    placeholders: dict[str, str] = {}

    def replace(match: re.Match[str]) -> str:
        title = match.group(1).strip() or "Формула"
        body = match.group(2).strip()
        note_match = NOTE_RE.search(body)
        note = note_match.group(1).strip() if note_match else ""
        if note_match:
            body = body[: note_match.start()].strip()
        body = re.sub(r"^\$\$?|\$\$?$", "", body.strip(), flags=re.DOTALL).strip()
        key = f"SKRIBISTOFORMULA{len(placeholders) + 1:04d}"
        latex = [f"\\begin{{skribistoformula}}{{{tex_escape(title)}}}"]
        latex.append("\\[")
        latex.append(body)
        latex.append("\\]")
        if note:
            latex.append(f"\\par\\small {tex_escape(note)}")
        latex.append("\\end{skribistoformula}")
        placeholders[key] = "\n".join(latex)
        return f"\n\n{key}\n\n"

    return FORMULA_CARD_RE.sub(replace, text), placeholders


def _figures_to_markdown(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        inner = match.group(1)
        image = IMG_SRC_RE.search(inner)
        if image is None:
            return match.group(0)
        caption_match = FIGCAPTION_RE.search(inner) or FIGURE_CAPTION_DIV_RE.search(inner)
        caption = caption_match.group(1) if caption_match else ""
        caption = HTML_TAG_RE.sub("", caption).strip()
        return f"\n\n![{caption}]({image.group(1)})\n\n"

    text = FIGURE_BLOCK_RE.sub(repl, text)
    return FIGURE_DIV_RE.sub(repl, text)


def _postprocess_tex(text: str, placeholders: dict[str, str]) -> str:
    for key, value in placeholders.items():
        def replace_line(_match: re.Match[str], replacement: str = value) -> str:
            return replacement

        text = re.sub(rf"(?m)^\s*{key}\s*$", replace_line, text)
        text = text.replace(key, value)

    def quote(match: re.Match[str]) -> str:
        label = match.group(1).strip().rstrip(".:—- ")
        body = match.group(2).strip()
        return (
            f"\\begin{{skribistocallout}}{{{tex_escape(label)}}}\n"
            f"{body}\n\\end{{skribistocallout}}"
        )

    text = QUOTE_RE.sub(quote, text)
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    return text.strip() + "\n"


def _table_alignment(separator: list[str], width: int) -> str:
    columns: list[str] = []
    for index in range(width):
        cell = separator[index] if index < len(separator) else ""
        if cell.startswith(":") and cell.endswith(":"):
            columns.append("c")
        elif cell.endswith(":"):
            columns.append("r")
        else:
            columns.append("l")
    return "".join(columns)


def _render_table(lines: list[str]) -> str:
    rows: list[list[str]] = []
    separator: list[str] = []
    for line in lines:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells and all(TABLE_SEPARATOR_RE.fullmatch(cell) for cell in cells):
            separator = cells
            continue
        rows.append(cells)
    if not rows:
        return ""
    width = max(len(row) for row in rows)
    rows = [row + [""] * (width - len(row)) for row in rows]
    output = [f"\\begin{{longtable}}{{{_table_alignment(separator, width)}}}", "\\toprule"]
    for row in rows:
        output.append(" & ".join(_inline(cell) for cell in row) + r" \\")
    output.extend(["\\bottomrule", "\\end{longtable}", ""])
    return "\n".join(output)


def _render_list(kind: str, items: list[str]) -> str:
    environment = "enumerate" if kind == "number" else "itemize"
    output = [f"\\begin{{{environment}}}"]
    output.extend(f"\\item {_inline(item)}" for item in items)
    output.append(f"\\end{{{environment}}}")
    output.append("")
    return "\n".join(output)


def _fallback_convert(markdown_text: str) -> str:
    """A small converter used only when Pandoc is unavailable.

    It covers the chapter contract: paragraphs, ATX headings, emphasis,
    inline code, math, fenced code, lists, quotes, images, and simple pipe
    tables.  Pandoc is preferred and produces better output; this path only
    keeps ``skribisto tex`` useful on a minimal installation.
    """
    lines = markdown_text.replace("\r\n", "\n").replace("\r", "\n").splitlines()
    output: list[str] = []
    paragraph: list[str] = []
    quote_lines: list[str] = []
    list_kind: str | None = None
    list_items: list[str] = []
    table_lines: list[str] = []
    in_code = False
    code: list[str] = []

    def flush_paragraph() -> None:
        if paragraph:
            value = " ".join(part.strip() for part in paragraph if part.strip())
            if value:
                output.extend([_inline(value), ""])
            paragraph.clear()

    def flush_quote() -> None:
        if quote_lines:
            output.extend(
                ["\\begin{quote}", _inline(" ".join(quote_lines)), "\\end{quote}", ""]
            )
            quote_lines.clear()

    def flush_list() -> None:
        nonlocal list_kind
        if list_items and list_kind is not None:
            output.append(_render_list(list_kind, list_items))
            list_items.clear()
        list_kind = None

    def flush_table() -> None:
        if table_lines:
            rendered = _render_table(table_lines)
            if rendered:
                output.append(rendered)
            table_lines.clear()

    def flush_all() -> None:
        flush_paragraph()
        flush_quote()
        flush_list()
        flush_table()

    for line in lines:
        stripped = line.strip()
        if in_code:
            if stripped.startswith("```"):
                output.extend(["\\begin{verbatim}", *code, "\\end{verbatim}", ""])
                code.clear()
                in_code = False
            else:
                code.append(line)
            continue
        if stripped.startswith("```"):
            flush_all()
            in_code = True
            continue
        if not stripped:
            flush_all()
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        if heading:
            flush_all()
            level = len(heading.group(1))
            command = {1: "chapter", 2: "section", 3: "subsection", 4: "subsubsection"}.get(
                level, "paragraph"
            )
            output.extend([f"\\{command}*{{{_inline(heading.group(2))}}}", ""])
            continue
        if re.fullmatch(r"(?:[-*_]\s*){3,}", stripped):
            flush_all()
            output.extend(
                ["\\begin{center}\\rule{\\linewidth}{0.4pt}\\end{center}", ""]
            )
            continue
        image = IMAGE_LINE_RE.match(stripped)
        if image:
            flush_all()
            alt = image.group(1).strip()
            source = image.group(2)
            output.append("\\begin{figure}[htbp]")
            output.append("\\centering")
            output.append(
                f"\\includegraphics[width=\\linewidth]{{\\detokenize{{{source}}}}}"
            )
            if alt:
                output.append(f"\\caption{{{_inline(alt)}}}")
            output.extend(["\\end{figure}", ""])
            continue
        if stripped.startswith("|") and stripped.endswith("|"):
            flush_paragraph()
            flush_quote()
            flush_list()
            table_lines.append(stripped)
            continue
        flush_table()
        quote = re.match(r"^>\s?(.*)$", line)
        if quote:
            flush_paragraph()
            flush_list()
            quote_lines.append(quote.group(1))
            continue
        flush_quote()
        item = re.match(r"^\s*[-*+]\s+(.*)$", line)
        numbered = re.match(r"^\s*\d+[.)]\s+(.*)$", line)
        if item or numbered:
            flush_paragraph()
            kind = "item" if item else "number"
            if list_kind != kind:
                flush_list()
                list_kind = kind
            match = item or numbered
            assert match is not None
            list_items.append(match.group(1))
            continue
        flush_list()
        paragraph.append(line)
    flush_all()
    if in_code:
        output.extend(["\\begin{verbatim}", *code, "\\end{verbatim}"])
    return "\n".join(output).strip() + "\n"


def _inline(text: str) -> str:
    """Convert inline Markdown to LaTeX while protecting math and code."""
    tokens: dict[str, str] = {}

    def hold(value: str) -> str:
        key = f"@@SKRIBISTO{len(tokens)}@@"
        tokens[key] = value
        return key

    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = MATH_BLOCK_RE.sub(
        lambda match: hold("\\[" + match.group(1).strip() + "\\]"), text
    )
    text = MATH_INLINE_RE.sub(lambda match: hold("$" + match.group(1) + "$"), text)
    text = INLINE_CODE_RE.sub(
        lambda match: hold("\\texttt{" + tex_escape(match.group(1)) + "}"), text
    )
    text = INLINE_LINK_RE.sub(
        lambda match: hold(
            "\\href{"
            + tex_escape(match.group(2))
            + "}{"
            + tex_escape(match.group(1))
            + "}"
        ),
        text,
    )
    text = tex_escape(text)
    text = BOLD_RE.sub(lambda match: "\\textbf{" + match.group(1) + "}", text)
    text = ITALIC_RE.sub(lambda match: "\\emph{" + match.group(1) + "}", text)
    for key, value in tokens.items():
        text = text.replace(key, value)
    return text


def _highlight_args(version: str) -> list[str]:
    match = re.match(r"(\d+)\.(\d+)", version or "")
    if match and (int(match.group(1)), int(match.group(2))) >= (3, 2):
        return ["--syntax-highlighting=none"]
    return ["--no-highlight"]


@lru_cache(maxsize=8)
def _pandoc_version(executable: str) -> str:
    try:
        completed = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    lines = (completed.stdout or "").splitlines()
    if not lines:
        return ""
    parts = lines[0].split()
    return parts[1] if len(parts) >= 2 else ""


def convert_markdown(
    markdown_text: str,
    *,
    converter: str = "auto",
    timeout: int = 180,
) -> tuple[str, str]:
    """Convert Markdown to LaTeX, returning ``(text, converter_name)``."""
    errors: list[str] = []
    if converter in ("auto", "pypandoc"):
        try:
            import pypandoc

            try:
                version = str(pypandoc.get_pandoc_version())
            except Exception:
                version = ""
            result = pypandoc.convert_text(
                markdown_text,
                "latex",
                format="markdown+pipe_tables+tex_math_dollars+raw_html+footnotes",
                extra_args=[
                    "--wrap=none",
                    *_highlight_args(version),
                    "--top-level-division=chapter",
                ],
            )
            return result, "pypandoc"
        except Exception as exc:
            errors.append(f"pypandoc: {exc}")
            if converter == "pypandoc":
                raise LatexUnavailable(
                    "pypandoc не установлен или не смог сконвертировать текст. "
                    "Установите extra [latex]: pip install 'skribisto[latex]'."
                ) from exc

    if converter in ("auto", "pandoc"):
        pandoc = shutil.which("pandoc")
        if pandoc:
            try:
                completed = subprocess.run(
                    [
                        pandoc,
                        "-f",
                        "markdown+pipe_tables+tex_math_dollars+raw_html+footnotes",
                        "-t",
                        "latex",
                        "--wrap=none",
                        *_highlight_args(_pandoc_version(pandoc)),
                        "--top-level-division=chapter",
                    ],
                    input=markdown_text,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    check=False,
                )
                if completed.returncode == 0:
                    return completed.stdout, "pandoc"
                errors.append(completed.stderr.strip()[-1000:])
            except (OSError, subprocess.SubprocessError) as exc:
                errors.append(f"pandoc: {exc}")
        elif converter == "pandoc":
            raise LatexUnavailable(
                "Pandoc не найден / pandoc not found. Установите pandoc "
                "или pypandoc-binary (extra [latex])."
            )

    if converter == "auto":
        return _fallback_convert(markdown_text), "fallback"
    raise BuildError("Не удалось конвертировать Markdown в LaTeX:\n" + "\n".join(errors))


def _prepare_tex_markdown(project: Project, chapter: Chapter) -> tuple[str, dict[str, str]]:
    info = parse_chapter(project.root, chapter)
    if not info.exists:
        raise BuildError(f"Нет файла главы / chapter file not found: {chapter.file}")
    text = expand_snippets(info.text, project.root)
    text = expand_includes(text, project.root)
    text = strip_first_h1(text)
    text = _figures_to_markdown(text)
    text, placeholders = _extract_formula_cards(text)
    return text, placeholders


def _font_declaration(command: str, primary: str, fallbacks: tuple[str, ...]) -> str:
    candidates: list[str] = []
    for name in (primary, *fallbacks):
        value = (name or "").strip()
        if value and value not in candidates:
            candidates.append(value)
    if not candidates:
        return ""

    def declare(index: int) -> str:
        name = tex_escape(candidates[index])
        declaration = f"\\{command}{{{name}}}"
        if index == len(candidates) - 1:
            return declaration
        return f"\\IfFontExistsTF{{{name}}}{{{declaration}}}{{{declare(index + 1)}}}"

    return declare(0)


def _graphics_paths(project: Project) -> str:
    root = project.root.resolve().as_posix().rstrip("/")
    paths = ["./", f"{root}/", f"{root}/assets/", f"{root}/figures/", f"{root}/chapters/"]
    seen: list[str] = []
    for path in paths:
        if path not in seen:
            seen.append(path)
    return "".join("{" + path + "}" for path in seen)


def _preamble(project: Project) -> str:
    book = project.book
    language = "russian" if book.lang == "ru" else "english"
    other_language = "english" if language == "russian" else "russian"
    fonts = book.fonts.model_dump()
    return render(
        "preamble.tex.j2",
        title=book.title,
        title_tex=tex_escape(book.title),
        author=book.author or "",
        author_tex=tex_escape(book.author or ""),
        lang=book.lang,
        language=language,
        default_language=language,
        other_language=other_language,
        fonts=fonts,
        main_font=_font_declaration("setmainfont", fonts["main"], SERIF_FALLBACKS),
        sans_font=_font_declaration("setsansfont", fonts["sans"], SANS_FALLBACKS),
        mono_font=_font_declaration("setmonofont", fonts["mono"], MONO_FALLBACKS),
        graphics_paths=_graphics_paths(project),
    )


def _main_tex(project: Project, chapters: list[BuiltTexChapter]) -> str:
    book = project.book
    lines = [
        r"\documentclass[11pt,a4paper,oneside]{book}",
        r"\input{preamble}",
        r"\begin{document}",
        r"\frontmatter",
        r"\begin{titlepage}",
        r"\centering",
        r"\vspace*{30mm}",
    ]
    if book.author:
        lines.append(rf"{{\sffamily\Large {tex_escape(book.author)}\par}}")
    lines.extend(
        [
            r"\vspace{24mm}",
            rf"{{\sffamily\Huge\bfseries {tex_escape(book.title)}\par}}",
        ]
    )
    if book.subtitle:
        lines.extend([r"\vspace{8mm}", rf"{{\sffamily\Large {tex_escape(book.subtitle)}\par}}"])
    if book.date:
        lines.extend([r"\vfill", rf"{{\sffamily {tex_escape(book.date)}\par}}"])
    lines.extend([r"\end{titlepage}", r"\tableofcontents", ""])

    current_part = ""
    main_started = False
    for built in chapters:
        chapter = built.chapter
        numeric = chapter.number.isdigit() and int(chapter.number) > 0
        if numeric and not main_started:
            lines.append(r"\mainmatter")
            main_started = True
        if built.part != current_part and numeric:
            current_part = built.part
            lines.append(rf"\part{{{tex_escape(current_part)}}}")
        title = tex_escape(chapter.title)
        if chapter.kicker:
            kicker = tex_escape(chapter.kicker)
            lines.append(rf"\noindent{{\sffamily\small\color{{skribistoaccent}} {kicker}}}\par\vspace{{2mm}}")
        if numeric:
            lines.append(rf"\setcounter{{chapter}}{{{int(chapter.number) - 1}}}")
            lines.append(rf"\skribistochapter{{{tex_escape(chapter.number)}}}{{{title}}}")
        else:
            lines.append(rf"\skribistochapternonum{{{tex_escape(chapter.number)}}}{{{title}}}")
        lines.append(rf"\input{{chapters/{Path(chapter.file).stem}}}")
        lines.append("")
    if not main_started:
        lines.append(r"\mainmatter")
    lines.extend([r"\end{document}", ""])
    return "\n".join(lines)


def build_latex(
    project: Project,
    *,
    out_dir: Path | None = None,
    only: str | None = None,
    converter: str = "auto",
) -> LatexResult:
    target = out_dir or (project.out_dir / "latex")
    target = target.expanduser().resolve()
    chapters_dir = target / "chapters"
    chapters_dir.mkdir(parents=True, exist_ok=True)

    selected: list[tuple[str, Chapter]] = [
        (part.name, chapter) for part, chapter in project.iter_chapters()
    ]
    if only:
        found = False
        filtered: list[tuple[str, Chapter]] = []
        for part_name, chapter in selected:
            if only in (chapter.number, chapter.file, chapter.title) or Path(chapter.file).stem == only:
                filtered.append((part_name, chapter))
                found = True
        if not found:
            raise BuildError(f"Глава не найдена / chapter not found: {only}")
        selected = filtered

    built: list[BuiltTexChapter] = []
    converter_name = ""
    for part_name, chapter in selected:
        markdown_text, placeholders = _prepare_tex_markdown(project, chapter)
        tex_text, used_converter = convert_markdown(markdown_text, converter=converter)
        converter_name = converter_name or used_converter
        tex_text = _postprocess_tex(tex_text, placeholders)
        destination = chapters_dir / f"{Path(chapter.file).stem}.tex"
        destination.write_text(tex_text, encoding="utf-8", newline="\n")
        built.append(BuiltTexChapter(part=part_name, chapter=chapter, tex=tex_text, body=tex_text))

    (target / "preamble.tex").write_text(_preamble(project), encoding="utf-8", newline="\n")
    (target / "pygments.tex").write_text(
        "% Code is highlighted by Pandoc or rendered as verbatim.\n",
        encoding="utf-8",
        newline="\n",
    )
    (target / "main.tex").write_text(_main_tex(project, built), encoding="utf-8", newline="\n")
    return LatexResult(
        out_dir=target,
        main_tex=target / "main.tex",
        chapters=built,
        converter=converter_name,
    )
