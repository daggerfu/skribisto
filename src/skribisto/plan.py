"""Generating and synchronising ``PLAN.md``."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from skribisto.chapters import parse_chapter
from skribisto.i18n import normalize_lang
from skribisto.project import Project
from skribisto.scaffold import default_edition, today_text
from skribisto.templating import render

START = "<!-- skribisto:structure:start -->"
END = "<!-- skribisto:structure:end -->"


@dataclass(slots=True)
class PlanResult:
    path: Path
    created: bool = False
    updated: bool = False
    block: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "created": self.created,
            "updated": self.updated,
        }


def _cell(value: Any) -> str:
    text = str(value or "").replace("|", "\\|").replace("\n", " ")
    return text.strip() or "—"


def structure_block(project: Project, lang: str | None = None) -> str:
    book = project.book
    lang = normalize_lang(lang or book.lang)
    words_per_page = max(1, book.build.words_per_page)
    if lang == "ru":
        header = "| Часть | Глава | Стр. | Статус | Что внутри |"
        separator = "|---|---|---|---|---|"
    else:
        header = "| Part | Chapter | Pages | Status | What is inside |"
        separator = "|---|---|---|---|---|"
    rows: list[str] = [START, header, separator]
    for part in book.parts:
        for chapter in part.chapters:
            info = parse_chapter(project.root, chapter)
            words = chapter.target_words or info.words
            pages = max(1, math.ceil(words / words_per_page)) if words else 1
            rows.append(
                "| "
                + " | ".join(
                    [
                        _cell(part.name),
                        _cell(f"{chapter.number}. {chapter.title}" if chapter.number else chapter.title),
                        f"~{pages}",
                        _cell(chapter.status),
                        _cell(chapter.description),
                    ]
                )
                + " |"
            )
    rows.append(END)
    return "\n".join(rows)


def _context(project: Project, lang: str) -> dict[str, Any]:
    book = project.book
    chapters: list[dict[str, Any]] = []
    total_words = 0
    for part in book.parts:
        for chapter in part.chapters:
            info = parse_chapter(project.root, chapter)
            target = chapter.target_words or info.words
            total_words += target
            pages = max(1, math.ceil(target / max(1, book.build.words_per_page))) if target else 1
            chapters.append(
                {
                    "part": part.name,
                    "number": chapter.number,
                    "title": chapter.title,
                    "status": chapter.status,
                    "pages": pages,
                    "description": chapter.description or "",
                    "file": chapter.file,
                    "role": chapter.role or "chapter",
                    "target_words": target,
                }
            )
    return {
        "title": book.title,
        "subtitle": book.subtitle or "",
        "author": book.author or "",
        "lang": lang,
        "date": book.date or today_text(lang),
        "edition": book.edition or default_edition(lang),
        "preset": "",
        "chapters": chapters,
        "chapters_dir": project.chapters_dir.name if project.chapters_dir else "chapters",
        "total_words": total_words,
        "average_words": round(total_words / len(chapters)) if chapters else 0,
        "import_meta": book.import_meta,
        "audience": "",
        "voice": "",
        "format_hint": "",
        "sources_hint": "",
    }


def sync_plan(project: Project, lang: str | None = None) -> PlanResult:
    lang = normalize_lang(lang or project.book.lang)
    path = project.root / "PLAN.md"
    block = structure_block(project, lang)
    if not path.is_file():
        text = render(f"{lang}/PLAN.md.j2", **_context(project, lang))
        path.write_text(text, encoding="utf-8", newline="\n")
        return PlanResult(path=path, created=True, updated=True, block=block)

    original = path.read_text(encoding="utf-8")
    start = original.find(START)
    end = original.find(END)
    if start != -1 and end != -1 and end > start:
        updated = original[:start] + block + original[end + len(END) :]
    else:
        suffix = "" if original.endswith("\n") else "\n"
        title = "## Структура" if lang == "ru" else "## Structure"
        updated = f"{original}{suffix}\n{title}\n\n{block}\n"
    changed = updated != original
    if changed:
        path.write_text(updated, encoding="utf-8", newline="\n")
    return PlanResult(path=path, created=False, updated=changed, block=block)


__all__ = ["PlanResult", "START", "END", "structure_block", "sync_plan"]
