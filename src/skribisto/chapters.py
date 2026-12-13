"""Chapter parsing: headings, word counts and include references."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from skribisto.config import Chapter
from skribisto.project import resolve_inside

FENCE_RE = re.compile(r"^```.*?^```[ \t]*$|^~~~.*?^~~~[ \t]*$", re.MULTILINE | re.DOTALL)
HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$", re.MULTILINE)
INCLUDE_RE = re.compile(r"<!--\s*include:\s*([^\s>]+)([^>]*)-->")
SNIPPET_RE = re.compile(r"<!--\s*snippet:\s*([^\s>]+)([^>]*)-->")
IMG_RE = re.compile(r"<img\b[^>]*?\bsrc\s*=\s*[\"']([^\"']+)[\"']", re.IGNORECASE)
MD_IMG_RE = re.compile(
    r"!\[[^\]]*\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)"
)
TAG_RE = re.compile(r"</?([A-Za-z][A-Za-z0-9-]*)\b[^>]*>")
TODO_RE = re.compile(r"\b(TODO|TBD|FIXME)\b|заполнить позже", re.IGNORECASE)
EXERCISE_RE = re.compile(
    r"^##[ \t]+(Упражнения|Задания|Exercises|Practice|Tasks)[ \t]*$",
    re.MULTILINE | re.IGNORECASE,
)
WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9]+(?:[-'][A-Za-zА-Яа-яЁё0-9]+)*")

ALLOWED_TAGS = {
    "a", "b", "blockquote", "br", "code", "del", "div", "em", "figcaption", "figure",
    "h1", "h2", "h3", "h4", "hr", "i", "img", "kbd", "li", "mark", "ol", "p", "pre",
    "s", "small", "span", "strong", "sub", "sup", "table", "tbody", "td", "tfoot",
    "th", "thead", "tr", "u", "ul", "var",
}


@dataclass(slots=True)
class IncludeRef:
    kind: str
    path: str
    attrs: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class ChapterInfo:
    chapter: Chapter
    path: Path
    exists: bool
    text: str = ""
    h1: list[str] = field(default_factory=list)
    h2: list[str] = field(default_factory=list)
    words: int = 0
    includes: list[IncludeRef] = field(default_factory=list)
    images: list[str] = field(default_factory=list)
    has_exercises: bool = False
    todos: int = 0
    crlf: bool = False
    unknown_tags: set[str] = field(default_factory=set)

    @property
    def title(self) -> str:
        return self.chapter.title

    @property
    def status(self) -> str:
        return self.chapter.status


def strip_fences(text: str) -> str:
    return FENCE_RE.sub(lambda match: "\n" * match.group(0).count("\n"), text)


def count_words(text: str) -> int:
    """Count prose words, excluding code, directives, URLs and HTML tags."""
    text = FENCE_RE.sub(" ", text)
    text = INCLUDE_RE.sub(" ", text)
    text = SNIPPET_RE.sub(" ", text)
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.DOTALL)
    text = re.sub(r"`[^`]*`", " ", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = TAG_RE.sub(" ", text)
    text = re.sub(r"^[ \t]*(?:[-*+>]|\d+[.)])[ \t]+", " ", text, flags=re.MULTILINE)
    text = re.sub(r"[|*_~#>=\[\]{}]+", " ", text)
    return len(WORD_RE.findall(text))


def parse_attrs(raw: str) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for match in re.finditer(r"(\w+)=(\"[^\"]*\"|'[^']*'|\S+)", raw):
        key = match.group(1)
        value = match.group(2).strip("\"'")
        attrs[key] = value
    return attrs


def parse_chapter(root: Path, chapter: Chapter) -> ChapterInfo:
    path = resolve_inside(root, chapter.file)
    if not path.is_file():
        return ChapterInfo(chapter=chapter, path=path, exists=False)
    raw = path.read_bytes()
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8", errors="replace")
    scan = strip_fences(text)
    headings = [(len(m.group(1)), m.group(2).strip()) for m in HEADING_RE.finditer(scan)]
    h1 = [value for level, value in headings if level == 1]
    h2 = [value for level, value in headings if level == 2]
    includes = [
        IncludeRef("include", match.group(1), parse_attrs(match.group(2)))
        for match in INCLUDE_RE.finditer(text)
    ]
    includes.extend(
        IncludeRef("snippet", match.group(1), parse_attrs(match.group(2)))
        for match in SNIPPET_RE.finditer(text)
    )
    tags = {tag.lower() for tag in TAG_RE.findall(scan)}
    return ChapterInfo(
        chapter=chapter,
        path=path,
        exists=True,
        text=text,
        h1=h1,
        h2=h2,
        words=count_words(text),
        includes=includes,
        images=[
            *[match.group(1) for match in IMG_RE.finditer(scan)],
            *[match.group(1) for match in MD_IMG_RE.finditer(scan)],
        ],
        has_exercises=bool(EXERCISE_RE.search(scan)),
        todos=len(TODO_RE.findall(scan)),
        crlf=crlf,
        unknown_tags=tags - ALLOWED_TAGS,
    )


def parse_all(root: Path, chapters: list[Chapter]) -> list[ChapterInfo]:
    return [parse_chapter(root, chapter) for chapter in chapters]


def heading_anchor(number: str, title: str, index: int) -> str:
    """Anchor used by the HTML builder for a chapter title."""
    clean = re.sub(r"[^\w]+", "-", title.lower(), flags=re.UNICODE).strip("-")
    prefix = re.sub(r"[^\w]+", "-", number.lower(), flags=re.UNICODE).strip("-")
    parts = [part for part in (prefix, clean) if part]
    if not parts:
        return f"chapter-{index}"
    return f"chapter-{'-'.join(parts)}"
