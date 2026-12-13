"""Tests for chapter parsing, word counts and references."""

from __future__ import annotations

from pathlib import Path

from skribisto.chapters import (
    ChapterInfo,
    count_words,
    heading_anchor,
    parse_all,
    parse_attrs,
    parse_chapter,
    strip_fences,
)
from skribisto.config import Chapter


def _chapter(file: str = "chapters/01.md", title: str = "Глава") -> Chapter:
    return Chapter(file=file, number="1", title=title)


def _write(root: Path, relative: str, text: str, newline: str = "\n") -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline=newline)
    return path


def test_count_words_ignores_markup_and_code() -> None:
    assert count_words("Hello world") == 2
    assert count_words("Привет, мир!") == 2
    assert count_words("```python\nprint('hello')\n```\n\nТекст.") == 1
    assert count_words("`inline code` остаётся") == 1
    assert count_words("[ссылка](https://example.com) и текст") == 3
    assert count_words("![подпись](figures/a.png)") == 0
    assert count_words("<!-- include: code/a.py -->\n<!-- snippet: data/a.md -->") == 0
    assert count_words("- один\n- два\n1. три") == 3
    assert count_words("<div class='x'>привет</div>") == 1


def test_strip_fences_keeps_line_structure() -> None:
    text = "before\n```\n# not a heading\n```\nafter"
    stripped = strip_fences(text)
    assert "# not a heading" not in stripped
    assert stripped.count("\n") == text.count("\n")


def test_parse_chapter_collects_structure(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "chapters/01.md",
        """# Название

Вступление.

```md
# Не заголовок
```

## 1.1 Раздел

<!-- include: code/example.py lang=python -->
<!-- snippet: data/table.md -->

![Рисунок](figures/a.png)
<img src="figures/b.png" alt="B">

## Упражнения

1. Сделайте TODO.
""",
    )
    _write(tmp_path, "code/example.py", "print('ok')\n")
    _write(tmp_path, "data/table.md", "|a|b|\n")
    _write(tmp_path, "figures/a.png", "png")
    _write(tmp_path, "figures/b.png", "png")

    info = parse_chapter(tmp_path, _chapter(title="Название"))

    assert info.exists is True
    assert info.h1 == ["Название"]
    assert info.h2 == ["1.1 Раздел", "Упражнения"]
    assert info.has_exercises is True
    assert info.todos == 1
    assert [(item.kind, item.path, item.attrs) for item in info.includes] == [
        ("include", "code/example.py", {"lang": "python"}),
        ("snippet", "data/table.md", {}),
    ]
    assert info.images == ["figures/b.png", "figures/a.png"]
    assert info.words > 0
    assert info.crlf is False
    assert info.unknown_tags == set()


def test_parse_chapter_missing_file(tmp_path: Path) -> None:
    info = parse_chapter(tmp_path, _chapter(file="chapters/nope.md"))

    assert isinstance(info, ChapterInfo)
    assert info.exists is False
    assert info.words == 0
    assert info.h1 == []


def test_parse_chapter_detects_crlf_and_unknown_tags(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "chapters/01.md",
        "# Глава\r\n\r\n<custom-tag>Текст</custom-tag>\r\n",
        newline="",
    )

    info = parse_chapter(tmp_path, _chapter(title="Глава"))

    assert info.crlf is True
    assert "custom-tag" in info.unknown_tags


def test_parse_all_preserves_manifest_order(tmp_path: Path) -> None:
    _write(tmp_path, "chapters/01.md", "# One\n")
    _write(tmp_path, "chapters/02.md", "# Two\n")
    chapters = [
        Chapter(file="chapters/02.md", number="2", title="Two"),
        Chapter(file="chapters/01.md", number="1", title="One"),
    ]

    infos = parse_all(tmp_path, chapters)

    assert [info.title for info in infos] == ["Two", "One"]
    assert [info.h1 for info in infos] == [["Two"], ["One"]]


def test_parse_attrs() -> None:
    assert parse_attrs(' lang=python title="A B"') == {
        "lang": "python",
        "title": "A B",
    }
    assert parse_attrs("option") == {}


def test_heading_anchor_is_stable() -> None:
    assert heading_anchor("1", "Решения и модели", 1) == "chapter-1-решения-и-модели"
    assert heading_anchor("", "!!!", 3) == "chapter-3"
    assert heading_anchor("A", "Glossary", 1) == "chapter-a-glossary"
