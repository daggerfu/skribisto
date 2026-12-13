"""HTML document assembly for the WeasyPrint pipeline."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from pygments.formatters import HtmlFormatter

from skribisto import __version__
from skribisto.chapters import ChapterInfo, heading_anchor, parse_chapter
from skribisto.config import Chapter, Part
from skribisto.errors import BuildError
from skribisto.markdown import collect_h2, escape_html, render_markdown
from skribisto.project import Project, resolve_inside

DEFAULT_THEME = Path(__file__).parent / "templates" / "default.css"


@dataclass(slots=True)
class BuiltChapter:
    part: Part
    chapter: Chapter
    info: ChapterInfo
    anchor: str
    body: str
    sections: list[tuple[str, str]] = field(default_factory=list)


@dataclass(slots=True)
class Document:
    html: str
    chapters: list[BuiltChapter]
    words: int
    title: str


def _find_chapter(project: Project, only: str) -> tuple[Part, Chapter]:
    for part, chapter in project.iter_chapters():
        if only in (chapter.number, chapter.file, chapter.title) or Path(chapter.file).stem == only:
            return part, chapter
    raise BuildError(f"Глава не найдена / chapter not found: {only}")


def _cover(project: Project) -> str:
    book = project.book
    title = escape_html(book.title)
    subtitle = f'<p class="cover-subtitle">{escape_html(book.subtitle)}</p>' if book.subtitle else ""
    author = f'<p class="cover-author">{escape_html(book.author)}</p>' if book.author else ""
    kicker = f'<div class="cover-kicker">{escape_html(book.cover.kicker or book.edition or "")}</div>'
    credit = (
        f'<div class="cover-credit">{escape_html(book.cover.credit)}</div>'
        if book.cover.credit
        else ""
    )
    image_style = ""
    image_class = ""
    if book.cover.image:
        image_path = resolve_inside(project.root, book.cover.image)
        if image_path.is_file():
            src = project.rel(image_path).replace("'", "%27")
            image_style = f" style=\"background-image: url('{src}');\""
            image_class = " cover-with-image"
    return (
        f'<section class="cover{image_class}"{image_style}>'
        '<div class="cover-panel">'
        f"{kicker}"
        f'<h1 class="cover-title">{title}</h1>'
        f"{subtitle}{author}"
        "</div>"
        f"{credit}"
        "</section>"
    )


TITLEPAGE_ORDER = (
    "work_type",
    "university",
    "faculty",
    "department",
    "program",
    "author",
    "supervisor",
    "city",
    "year",
)


def _titlepage(project: Project) -> str:
    data = project.book.titlepage
    if not data:
        return ""
    rows: list[str] = []
    for key in ("work_type", "university", "faculty", "department", "program"):
        value = data.get(key)
        if value:
            rows.append(f'<div class="titlepage-{key}">{escape_html(value)}</div>')
    rows.append('<div class="titlepage-spacer"></div>')
    rows.append(f'<h1 class="titlepage-title">{escape_html(project.book.title)}</h1>')
    if project.book.subtitle:
        rows.append(f'<p class="titlepage-subtitle">{escape_html(project.book.subtitle)}</p>')
    rows.append('<div class="titlepage-spacer"></div>')
    if data.get("author") or project.book.author:
        label = "Выполнил" if project.book.lang == "ru" else "Author"
        rows.append(
            f'<div class="titlepage-author"><span>{label}:</span> '
            f"{escape_html(data.get('author') or project.book.author or '')}</div>"
        )
    if data.get("supervisor"):
        label = "Научный руководитель" if project.book.lang == "ru" else "Supervisor"
        rows.append(
            f'<div class="titlepage-supervisor"><span>{label}:</span> '
            f"{escape_html(data['supervisor'])}</div>"
        )
    rows.append('<div class="titlepage-spacer"></div>')
    city = data.get("city")
    year = data.get("year")
    if city or year:
        rows.append(
            f'<div class="titlepage-place">{escape_html(" ".join(filter(None, [city, year])))}</div>'
        )
    return f'<section class="titlepage">{"".join(rows)}</section>'


def _toc(project: Project, chapters: list[BuiltChapter]) -> str:
    lang = project.book.lang
    label = "Содержание" if lang == "ru" else "Contents"
    entries: list[str] = [f'<h1 class="toc-title">{label}</h1>']
    current_part: Part | None = None
    for built in chapters:
        if built.part is not current_part:
            current_part = built.part
            entries.append(
                f'<div class="toc-part">{escape_html(current_part.name)}</div>'
            )
        number = (
            f'<span class="toc-number">{escape_html(built.chapter.number)}</span>'
            if built.chapter.number
            else '<span class="toc-number"></span>'
        )
        entries.append(
            f'<a class="toc-entry toc-chapter" href="#{built.anchor}">'
            f'{number}<span class="toc-name">{escape_html(built.chapter.title)}</span>'
            f'<span class="toc-page" data-target="#{built.anchor}"></span></a>'
        )
        if project.book.build.toc_depth >= 2:
            for anchor, title in built.sections:
                entries.append(
                    f'<a class="toc-entry toc-section" href="#{anchor}">'
                    f'<span class="toc-name">{escape_html(title)}</span>'
                    f'<span class="toc-page" data-target="#{anchor}"></span></a>'
                )
    return f'<nav class="toc">{"".join(entries)}</nav>'


def _override_css(project: Project) -> str:
    book = project.book
    fonts = book.fonts
    title = book.title.replace("\\", "\\\\").replace('"', '\\"')
    size = book.build.papersize
    return f"""
:root {{
  --skribisto-font-main: {fonts.main!r}, "DejaVu Serif", "Noto Serif", serif;
  --skribisto-font-sans: {fonts.sans!r}, "DejaVu Sans", "Noto Sans", sans-serif;
  --skribisto-font-mono: {fonts.mono!r}, "DejaVu Sans Mono", "Noto Sans Mono", monospace;
  --skribisto-book-title: "{title}";
}}
@page {{
  size: {size};
  @top-left {{
    content: "{title}";
    font-family: {fonts.sans!r}, sans-serif;
    font-size: 7.5pt;
    color: #8a8a8a;
  }}
  @top-right {{
    content: string(chapter);
    font-family: {fonts.sans!r}, sans-serif;
    font-size: 7.5pt;
    color: #8a8a8a;
  }}
  @bottom-center {{
    content: counter(page);
    font-family: {fonts.sans!r}, sans-serif;
    font-size: 8pt;
    color: #6b6b6b;
  }}
}}
@page cover {{
  margin: 0;
  @top-left {{ content: none; }}
  @top-right {{ content: none; }}
  @bottom-center {{ content: none; }}
}}
@page toc {{
  @top-right {{ content: none; }}
}}
body {{
  font-family: var(--skribisto-font-main);
}}
h1, h2, h3, h4, .toc-title, .cover-title, .part-page h1 {{
  font-family: var(--skribisto-font-sans);
}}
code, pre, kbd, .code-title {{
  font-family: var(--skribisto-font-mono);
}}
"""


def _part_page(part: Part, index: int) -> str:
    return (
        f'<section class="part-page" id="part-{index}">'
        f'<div class="part-label">{escape_html(part.name.split(".")[0])}</div>'
        f"<h1>{escape_html(part.name)}</h1>"
        "</section>"
    )


def build_document(project: Project, only: str | None = None) -> Document:
    book = project.book
    cache_dir = project.out_dir / ".cache" / "formulas"
    selected: list[tuple[Part, Chapter]] = list(project.iter_chapters())
    if only:
        selected = [_find_chapter(project, only)]

    built: list[BuiltChapter] = []
    for index, (part, chapter) in enumerate(selected, start=1):
        info = parse_chapter(project.root, chapter)
        if not info.exists:
            raise BuildError(
                f"Нет файла главы / chapter file not found: {chapter.file}"
            )
        anchor = heading_anchor(chapter.number, chapter.title, index)
        prefix = f"c{chapter.number or index}-"
        body = render_markdown(
            info.text,
            project.root,
            cache_dir=cache_dir,
            math_enabled=book.build.math,
            lang=book.lang,
            prefix=prefix,
            strip_h1=True,
        )
        sections = collect_h2(body)
        built.append(
            BuiltChapter(
                part=part,
                chapter=chapter,
                info=info,
                anchor=anchor,
                body=body,
                sections=sections,
            )
        )

    content: list[str] = []
    for index, part in enumerate(book.parts, start=1):
        part_chapters = [item for item in built if item.part is part]
        if not part_chapters:
            continue
        content.append(_part_page(part, index))
        for item in part_chapters:
            kicker = (
                f'<div class="chapter-kicker">{escape_html(item.chapter.kicker)}</div>'
                if item.chapter.kicker
                else ""
            )
            number = (
                f'<div class="chapter-number">{escape_html(item.chapter.number)}</div>'
                if item.chapter.number
                else ""
            )
            content.append(
                f'<section class="chapter" id="{item.anchor}">'
                f"{kicker}{number}"
                f"<h1>{escape_html(item.chapter.title)}</h1>"
                f"{item.body}</section>"
            )

    theme = DEFAULT_THEME.read_text(encoding="utf-8")
    theme_path = project.theme_path
    if theme_path and theme_path.is_file():
        theme = theme_path.read_text(encoding="utf-8")
    pygments_css = HtmlFormatter(style="friendly").get_style_defs(".code-block")
    subtitle = book.subtitle or ""
    html_text = f"""<!DOCTYPE html>
<html lang="{escape_html(book.lang)}">
<head>
<meta charset="utf-8">
<title>{escape_html(book.title)}</title>
<meta name="author" content="{escape_html(book.author or "")}">
<meta name="description" content="{escape_html(subtitle)}">
<meta name="generator" content="Skribisto {__version__}">
<style>
{theme}
{pygments_css}
{_override_css(project)}
</style>
</head>
<body>
{_cover(project)}
{_titlepage(project)}
{_toc(project, built)}
{"".join(content)}
</body>
</html>
"""
    words = sum(item.info.words for item in built)
    return Document(html=html_text, chapters=built, words=words, title=book.title)


def write_html(document: Document, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(document.html, encoding="utf-8", newline="\n")
    return target


def clean_title(value: str) -> str:
    return re.sub(r"[^\w.-]+", "-", value).strip("-") or "book"
