"""Tests for splitting imported Markdown into parts and chapters."""

from __future__ import annotations

import pytest

from skribisto.importers.split import split_markdown


def test_heading_split_with_parts() -> None:
    text = (
        "# Часть I\n\n"
        "## Глава 1\n\nПервый текст.\n\n"
        "## Глава 2\n\nВторой текст.\n\n"
        "# Часть II\n\n"
        "## Глава 3\n\nТретий текст.\n"
    )

    result = split_markdown(
        text,
        split="heading",
        chapter_level=2,
        part_level=1,
        min_words=0,
    )

    assert result.strategy == "heading:2"
    assert [(item.part, item.title) for item in result.chapters] == [
        ("Часть I", "Глава 1"),
        ("Часть I", "Глава 2"),
        ("Часть II", "Глава 3"),
    ]
    assert [item.markdown for item in result.chapters] == [
        "Первый текст.",
        "Второй текст.",
        "Третий текст.",
    ]


def test_auto_split_keeps_text_before_first_heading() -> None:
    result = split_markdown(
        "Вступление.\n\n# Глава 1\n\nТекст.",
        split="auto",
        min_words=0,
    )

    assert result.strategy == "heading:1"
    assert [item.title for item in result.chapters] == ["Импортированная рукопись", "Глава 1"]
    assert any("до первого заголовка" in warning for warning in result.warnings)


def test_page_break_split_understands_latex_markers() -> None:
    text = "# Первая\n\nТекст один.\n\n\\newpage\n\n# Вторая\n\nТекст два.\n"

    result = split_markdown(text, split="page-break", min_words=0)

    assert result.strategy == "page-break"
    assert [item.title for item in result.chapters] == ["Первая", "Вторая"]
    assert result.warnings == []


def test_split_none_ignores_page_break_markers() -> None:
    text = "# Одна глава\n\nТекст до.\n\n\\newpage\n\nТекст после.\n"

    result = split_markdown(text, split="none", min_words=0)

    assert result.strategy == "none"
    assert len(result.chapters) == 1
    assert "Текст после." in result.chapters[0].markdown
    assert "<!-- skribisto:pagebreak -->" not in result.chapters[0].markdown


def test_headings_inside_code_fences_are_ignored() -> None:
    text = "# Глава\n\n```bash\n# не заголовок\n```\n\nТекст.\n"

    result = split_markdown(text, split="heading", min_words=0)

    assert len(result.chapters) == 1
    assert result.chapters[0].title == "Глава"
    assert "# не заголовок" in result.chapters[0].markdown


def test_heading_split_without_headings_fails_cleanly() -> None:
    with pytest.raises(ValueError, match="нет заголовков"):
        split_markdown("Просто текст.", split="heading")


def test_regex_split_uses_capture_group_as_title() -> None:
    text = "Глава 1\n\nТекст один.\n\nГлава 2\n\nТекст два.\n"

    result = split_markdown(
        text,
        split="heading",
        regex=r"^Глава\s+(\d+)$",
        min_words=0,
    )

    assert result.strategy == "regex"
    assert [item.title for item in result.chapters] == ["1", "2"]
    assert [item.markdown for item in result.chapters] == ["Текст один.", "Текст два."]


def test_invalid_regex_is_reported_as_value_error() -> None:
    with pytest.raises(ValueError, match="Некорректное регулярное выражение"):
        split_markdown("# Глава\n\nТекст.", regex="[")


def test_regex_without_match_fails_cleanly() -> None:
    with pytest.raises(ValueError, match="Regex не нашёл"):
        split_markdown("# Глава\n\nТекст.", regex=r"^Chapter\s+\d+$")


def test_short_chapters_are_merged_in_auto_mode() -> None:
    text = "# Один\n\nКоротко.\n\n# Два\n\nТоже коротко.\n"

    result = split_markdown(text, split="auto", min_words=50)

    assert len(result.chapters) == 1
    assert result.chapters[0].title == "Один"
    assert any("объединена" in warning for warning in result.warnings)


def test_explicit_split_mode_only_warns_about_short_chapters() -> None:
    text = "# Один\n\nКоротко.\n\n# Два\n\nТоже коротко.\n"

    result = split_markdown(text, split="heading", min_words=50)

    assert len(result.chapters) == 2
    assert len(result.warnings) == 2
    assert all("короче 50 слов" in warning for warning in result.warnings)


def test_unknown_split_mode_is_rejected() -> None:
    with pytest.raises(ValueError, match="Неизвестный режим"):
        split_markdown("# Глава\n\nТекст.", split="chapters")
