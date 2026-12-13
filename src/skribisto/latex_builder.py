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
FIGURE_RE = re.compile(
    r"(?is)<figure\b[^>]*>.*?<img\b[^>]*\bsrc\s*=\s*[\"']([^\"']+)[\"'][^>]*>"
    r".*?(?:<figcaption\b[^>]*>(.*?)</figcaption>)?.*?</figure>"
)
FIGURE_DIV_RE = re.compile(
    r"(?is)<div\b[^>]*class\s*=\s*[\"'][^\"']*figure[^\"']*[\"'][^>]*>.*?"
    r"<img\b[^>]*\bsrc\s*=\s*[\"']([^\"']+)[\"'][^>]*>.*?"
    r"(?:<div\b[^>]*class\s*=\s*[\"'][^\"']*figure-caption[^\"']*[\"'][^>]*>(.*?)</div>)?"
    r".*?</div>"
)
QUOTE_RE = re.compile(
    r"(?ms)\\begin\{quote\}\s*\n\\textbf\{(.+?)\}\s*(.*?)\n\\end\{quote\}"
)
HTML_TAG_RE = re.compile(r"</?[A-Za-z][A-Za-z0-9-]*\b[^>]*>")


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
        src = match.group(1)
        caption = (match.group(2) or "").strip()
        caption = HTML_TAG_RE.sub("", caption).strip()
        return f"\n\n![{caption}]({src})\n\n"

    text = FIGURE_RE.sub(repl, text)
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


def _fallback_convert(markdown_text: str) -> str:
    """A small converter used only when Pandoc is unavailable.

    It covers the chapter contract: paragraphs, ATX headings, emphasis,
    inline code, fenced code, lists, quotes, and simple pipe tables.
    """
    lines = markdown_text.splitlines()
    output: list[str] = []
    paragraph: list[str] = []
    in_code = False
    code: list[str] = []

    def flush() -> None:
        if paragraph:
            value = " ".join(part.strip() for part in paragraph if part.strip())
            if value:
                output.extend([_inline(value), ""])
            paragraph.clear()

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            if in_code:
                output.append("\\begin{verbatim}")
                output.extend(code)
                output.append("\\end{verbatim}")
                output.append("")
                code.clear()
                in_code = False
            else:
                flush()
                in_code = True
            continue
        if in_code:
            code.append(line)
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        if heading:
            flush()
            level = len(heading.group(1))
            command = {1: "chapter", 2: "section", 3: "subsection", 4: "subsubsection"}.get(
                level, "paragraph"
            )
            output.append(f"\\{command}*{{{_inline(heading.group(2))}}}")
            output.append("")
            continue
        if not stripped:
            flush()
            continue
        quote = re.match(r"^>\s?(.*)$", line)
        if quote:
            flush()
            output.append("\\begin{quote}")
            output.append(_inline(quote.group(1)))
            output.append("\\end{quote}")
            output.append("")
            continue
        item = re.match(r"^\s*[-*+]\s+(.*)$", line)
        numbered = re.match(r"^\s*\d+[.)]\s+(.*)$", line)
        if item:
            flush()
            output.append(f"\\begin{{itemize}}\\item {_inline(item.group(1))}\\end{{itemize}}")
            output.append("")
            continue
        if numbered:
            flush()
            output.append(f"\\begin{{enumerate}}\\item {_inline(numbered.group(1))}\\end{{enumerate}}")
            output.append("")
            continue
        if stripped.startswith("|") and stripped.endswith("|"):
            flush()
            cells = [cell.strip() for cell in stripped.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells):
                continue
            output.append(" & ".join(_inline(cell) for cell in cells) + r" \\ \hline")
            continue
        paragraph.append(line)
    flush()
    if in_code:
        output.append("\\begin{verbatim}")
        output.extend(code)
        output.append("\\end{verbatim}")
    return "\n".join(output).strip() + "\n"


def _inline(text: str) -> str:
    text = re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", text)
    text = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"\\emph{\1}", text)
    text = re.sub(r"`([^`]+)`", r"\\texttt{\1}", text)
    text = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r"", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\\href{\2}{\1}", text)
    return tex_escape(text) if False else text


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

            result = pypandoc.convert_text(
                markdown_text,
                "latex",
                format="markdown+pipe_tables+tex_math_dollars+raw_html+footnotes",
                extra_args=[
                    "--wrap=none",
                    "--syntax-highlighting=none",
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
                        "--syntax-highlighting=none",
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


def _preamble(project: Project) -> str:
    book = project.book
    return render(
        "preamble.tex.j2",
        title=book.title,
        title_tex=tex_escape(book.title),
        author=book.author or "",
        author_tex=tex_escape(book.author or ""),
        lang=book.lang,
        language="russian" if book.lang == "ru" else "english",
        fonts=book.fonts.model_dump(),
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
        rf"{{\sffamily\Large {tex_escape(book.author or '')}\par}}",
        r"\vspace{24mm}",
        rf"{{\sffamily\Huge\bfseries {tex_escape(book.title)}\par}}",
    ]
    if book.subtitle:
        lines.extend([r"\vspace{8mm}", rf"{{\sffamily\Large {tex_escape(book.subtitle)}\par}}"])
    if book.date:
        lines.extend([r"\vfill", rf"{{\sffamily {tex_escape(book.date)}\par}}"])
    lines.extend([r"\end{titlepage}", r"\tableofcontents", ""])

    current_part = ""
    main_started = False
    for built in chapters:
        chapter = built.chapter
        if chapter.number.isdigit() and int(chapter.number) > 0 and not main_started:
            lines.append(r"\mainmatter")
            main_started = True
        if built.part != current_part and (not chapter.number.isdigit() or int(chapter.number) > 0):
            current_part = built.part
            lines.append(rf"\part{{{tex_escape(current_part)}}}")
        title = tex_escape(chapter.title)
        if chapter.kicker:
            kicker = tex_escape(chapter.kicker)
            lines.append(rf"\noindent{{\sffamily\small\color{{skribistoaccent}} {kicker}}}\par\vspace{{2mm}}")
        if chapter.number.isdigit() and int(chapter.number) > 0:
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
