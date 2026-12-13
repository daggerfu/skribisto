"""Splitting an imported manuscript into parts and chapters."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from skribisto.chapters import count_words

PAGEBREAK = "<!-- skribisto:pagebreak -->"
HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
FENCE_RE = re.compile(r"^(```|~~~)")


@dataclass(slots=True)
class RawChapter:
    part: str
    title: str
    markdown: str
    level: int = 1
    index: int = 0
    words: int = 0

    def finalize(self) -> RawChapter:
        self.words = count_words(self.markdown)
        return self


@dataclass(slots=True)
class SplitResult:
    chapters: list[RawChapter] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    strategy: str = "auto"

    @property
    def total_words(self) -> int:
        return sum(chapter.words for chapter in self.chapters)


def _clean_body(lines: list[str]) -> str:
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines).strip()


def _title_from_body(body: str) -> str | None:
    for line in body.splitlines():
        match = HEADING_RE.match(line)
        if match:
            return match.group(2).strip()
    return None


def _strip_first_heading(body: str) -> tuple[str | None, str]:
    lines = body.splitlines()
    for index, line in enumerate(lines):
        match = HEADING_RE.match(line)
        if match:
            title = match.group(2).strip()
            del lines[index]
            return title, _clean_body(lines)
    return None, body


def _split_regex(
    text: str,
    pattern: str,
    *,
    default_part: str,
    default_title: str,
) -> SplitResult:
    try:
        regex = re.compile(pattern)
    except re.error as exc:
        raise ValueError(f"Некорректное регулярное выражение / invalid regex: {exc}") from exc
    result = SplitResult(strategy="regex")
    chunks: list[tuple[str | None, list[str]]] = []
    current_title: str | None = None
    current: list[str] = []
    in_fence = False
    matched = 0
    for line in text.splitlines():
        if FENCE_RE.match(line.strip()):
            in_fence = not in_fence
        match = None if in_fence else regex.search(line)
        if match:
            matched += 1
            if current or current_title is not None:
                chunks.append((current_title, current))
            current_title = (match.group(1) if match.groups() else None) or line.strip()
            current = []
            continue
        current.append(line)
    if matched == 0:
        raise ValueError(f"Regex не нашёл ни одной главы / regex matched no chapters: {pattern}")
    chunks.append((current_title, current))
    for index, (title, lines) in enumerate(chunks, start=1):
        body = _clean_body(lines)
        if not body and title is None:
            continue
        result.chapters.append(
            RawChapter(
                part=default_part,
                title=title or f"{default_title} {index}",
                markdown=body,
                level=1,
                index=index,
            ).finalize()
        )
    return result


def _split_headings(
    text: str,
    *,
    chapter_level: int,
    part_level: int,
    default_part: str,
    default_title: str,
) -> SplitResult:
    result = SplitResult(strategy=f"heading:{chapter_level}")
    chapters: list[RawChapter] = []
    current_part = default_part
    current_title: str | None = None
    current: list[str] = []
    preface: list[str] = []
    in_fence = False

    def push() -> None:
        nonlocal current_title, current
        body = _clean_body(current)
        if current_title is None and not body:
            current = []
            return
        title = current_title or _title_from_body(body) or default_title
        if current_title is None:
            stripped_title, body = _strip_first_heading(body)
            title = stripped_title or title
        chapters.append(
            RawChapter(
                part=current_part,
                title=title,
                markdown=body,
                level=chapter_level,
                index=len(chapters) + 1,
            ).finalize()
        )
        current_title = None
        current = []

    for line in text.splitlines():
        if FENCE_RE.match(line.strip()):
            in_fence = not in_fence
        match = None if in_fence else HEADING_RE.match(line)
        if match:
            level = len(match.group(1))
            title = match.group(2).strip()
            if part_level and level == part_level and part_level != chapter_level:
                push()
                current_part = title
                continue
            if level == chapter_level:
                push()
                current_title = title
                continue
        if current_title is None and not chapters:
            preface.append(line)
        else:
            current.append(line)
    push()

    preface_text = _clean_body(preface)
    if preface_text and (chapters or preface_text):
        title, body = _strip_first_heading(preface_text)
        chapters.insert(
            0,
            RawChapter(
                part=default_part,
                title=title or default_title,
                markdown=body if title else preface_text,
                level=1,
                index=0,
            ).finalize(),
        )
        if body or title:
            result.warnings.append(
                "Текст до первого заголовка выделен в отдельную главу / "
                "text before the first heading became a chapter"
            )
    result.chapters = chapters
    return result


def _split_page_breaks(
    text: str,
    *,
    default_part: str,
    default_title: str,
) -> SplitResult:
    result = SplitResult(strategy="page-break")
    chunks = text.split(PAGEBREAK)
    for index, chunk in enumerate(chunks, start=1):
        body = chunk.strip()
        if not body:
            continue
        title, body = _strip_first_heading(body)
        result.chapters.append(
            RawChapter(
                part=default_part,
                title=title or f"{default_title} {index}",
                markdown=body,
                level=1,
                index=index,
            ).finalize()
        )
    return result


def _merge_short(result: SplitResult, minimum: int) -> SplitResult:
    if minimum <= 0 or len(result.chapters) < 2:
        return result
    merged: list[RawChapter] = []
    for chapter in result.chapters:
        if merged and chapter.words < minimum:
            previous = merged[-1]
            previous.markdown = f"{previous.markdown}\n\n{chapter.markdown}".strip()
            previous.finalize()
            result.warnings.append(
                f"Короткая глава «{chapter.title}» объединена с предыдущей / "
                f"short chapter merged: {chapter.title}"
            )
        elif not merged and chapter.words < minimum and len(result.chapters) > 1:
            merged.append(chapter)
        else:
            merged.append(chapter)
    if len(merged) >= 2 and merged[0].words < minimum:
        first = merged.pop(0)
        merged[0].markdown = f"{first.markdown}\n\n{merged[0].markdown}".strip()
        merged[0].finalize()
        result.warnings.append(
            f"Короткая глава «{first.title}» объединена со следующей / "
            f"short chapter merged: {first.title}"
        )
    result.chapters = merged
    for index, chapter in enumerate(result.chapters, start=1):
        chapter.index = index
    return result


def split_markdown(
    markdown: str,
    *,
    split: str = "auto",
    chapter_level: int = 1,
    part_level: int = 0,
    regex: str | None = None,
    min_words: int = 50,
    default_part: str = "Книга",
    default_title: str = "Импортированная рукопись",
) -> SplitResult:
    """Split Markdown by headings, page breaks, regex, or not at all."""
    text = markdown.replace("\r\n", "\n").replace("\r", "\n")
    for marker in ("\\newpage", "\\pagebreak", "<!-- pagebreak -->", "<!-- page-break -->"):
        text = text.replace(marker, PAGEBREAK)
    text = re.sub(
        r'(?is)<div[^>]*style\s*=\s*["\'][^"\']*page-break[^"\']*["\'][^>]*>\s*</div>',
        PAGEBREAK,
        text,
    )

    if regex:
        result = _split_regex(text, regex, default_part=default_part, default_title=default_title)
        if not result.chapters:
            raise ValueError(f"Regex не нашёл ни одной главы / regex matched no chapters: {regex}")
        return result

    mode = split
    if mode == "auto":
        heading = _split_headings(
            text,
            chapter_level=chapter_level,
            part_level=part_level,
            default_part=default_part,
            default_title=default_title,
        )
        if len(heading.chapters) > 1 or (
            len(heading.chapters) == 1 and heading.chapters[0].title != default_title
        ):
            mode = "heading"
            result = heading
        elif PAGEBREAK in text:
            mode = "page-break"
            result = _split_page_breaks(
                text,
                default_part=default_part,
                default_title=default_title,
            )
        else:
            result = _split_page_breaks(
                text,
                default_part=default_part,
                default_title=default_title,
            )
            result.strategy = "none"
    elif mode == "heading":
        result = _split_headings(
            text,
            chapter_level=chapter_level,
            part_level=part_level,
            default_part=default_part,
            default_title=default_title,
        )
        heading_count = sum(
            1
            for line in text.splitlines()
            if (match := HEADING_RE.match(line)) and len(match.group(1)) == chapter_level
        )
        if heading_count == 0:
            raise ValueError(
                "В документе нет заголовков нужного уровня / no headings at "
                f"level {chapter_level}. Используйте --split-regex или --chapter-level."
            )
    elif mode == "page-break":
        result = _split_page_breaks(
            text,
            default_part=default_part,
            default_title=default_title,
        )
        if len(result.chapters) <= 1:
            result.warnings.append(
                "Разрывы страниц не найдены / no page breaks found; получилась одна глава."
            )
    elif mode == "none":
        result = _split_page_breaks(
            text.replace(PAGEBREAK, "\n\n"),
            default_part=default_part,
            default_title=default_title,
        )
        result.strategy = "none"
    else:
        raise ValueError(f"Неизвестный режим разбиения / unknown split mode: {split}")

    if min_words > 0:
        if split == "auto":
            result = _merge_short(result, min_words)
        else:
            for chapter in result.chapters:
                if chapter.words < min_words:
                    result.warnings.append(
                        f"Глава «{chapter.title}» короче {min_words} слов / short chapter"
                    )
    for index, chapter in enumerate(result.chapters, start=1):
        chapter.index = index
    return result
