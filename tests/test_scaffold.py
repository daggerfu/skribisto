"""Tests for project scaffolding (M1)."""

from __future__ import annotations

from pathlib import Path

import pytest

from skribisto.config import load_book
from skribisto.errors import ConfigError
from skribisto.scaffold import (
    ChapterSpec,
    default_edition,
    demo_chapters,
    init_project,
    preset_chapters,
    today_text,
)


def _assert_common_files(root: Path) -> None:
    for relative in (
        "book.yaml",
        "PLAN.md",
        "AUTHORING.md",
        "README.md",
        ".gitignore",
        "theme/book.css",
        "assets/.gitkeep",
        "figures/.gitkeep",
        "data/.gitkeep",
        "code/.gitkeep",
        "out/.gitkeep",
    ):
        assert (root / relative).is_file(), relative


def test_init_demo_project_is_valid(tmp_path: Path) -> None:
    root = tmp_path / "demo"
    result = init_project(root, demo=True, git=False)

    assert result.root == root.resolve()
    assert result.warnings == []
    _assert_common_files(root)

    book = load_book(root / "book.yaml")
    assert book.title == "Новая книга"
    assert book.lang == "ru"
    assert book.build.pipeline == "weasyprint"
    assert [chapter.number for chapter in book.chapters] == ["0", "1", "2"]
    assert all((root / chapter.file).is_file() for chapter in book.chapters)
    assert "Демо" not in (root / "book.yaml").read_text(encoding="utf-8")

    plan = (root / "PLAN.md").read_text(encoding="utf-8")
    authoring = (root / "AUTHORING.md").read_text(encoding="utf-8")
    assert "Как устроена эта книга" in plan
    assert "book.yaml" in authoring
    assert "Markdown" in authoring


def test_init_demo_english(tmp_path: Path) -> None:
    root = tmp_path / "demo-en"
    init_project(root, demo=True, lang="en", author="Ada", git=False)

    book = load_book(root / "book.yaml")
    assert book.lang == "en"
    assert book.author == "Ada"
    assert book.chapters[0].title == "How this book works"
    assert "How this book works" in (root / "PLAN.md").read_text(encoding="utf-8")


def test_init_dry_run_writes_nothing(tmp_path: Path) -> None:
    root = tmp_path / "dry"
    result = init_project(root, demo=True, dry_run=True, git=False)

    assert not root.exists()
    assert result.dry_run is True
    assert "book.yaml" in result.files
    assert "chapters/00-preface.md" in result.files
    assert [spec.file for spec in result.chapters] == [
        "00-preface.md",
        "01-decision-model.md",
        "02-practice.md",
    ]


def test_init_refuses_non_empty_directory(tmp_path: Path) -> None:
    root = tmp_path / "busy"
    root.mkdir()
    (root / "notes.txt").write_text("keep me", encoding="utf-8")

    with pytest.raises(ConfigError):
        init_project(root, demo=True, git=False)

    assert (root / "notes.txt").read_text(encoding="utf-8") == "keep me"


def test_init_force_allows_non_empty_directory(tmp_path: Path) -> None:
    root = tmp_path / "busy"
    root.mkdir()
    (root / "notes.txt").write_text("keep me", encoding="utf-8")

    init_project(root, demo=True, git=False, force=True)

    assert (root / "notes.txt").read_text(encoding="utf-8") == "keep me"
    _assert_common_files(root)


def test_init_latex_pipeline(tmp_path: Path) -> None:
    root = tmp_path / "tex"
    init_project(root, demo=True, pipeline="latex", git=False)

    book = load_book(root / "book.yaml")
    assert book.build.pipeline == "latex"


def test_unknown_preset_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        init_project(tmp_path / "book", preset="does-not-exist", git=False)


def test_preset_chapters_are_numbered_and_unique() -> None:
    specs = preset_chapters("nonfiction", "ru")

    assert specs
    assert specs[0].number == "0"
    assert [spec.number for spec in specs[:3]] == ["0", "1", "2"]
    files = [spec.file for spec in specs]
    assert len(files) == len(set(files))
    assert all(file.endswith(".md") for file in files)
    assert all(spec.part for spec in specs)


def test_preset_limit_options() -> None:
    specs = preset_chapters("blank", "ru", parts=2, chapters_per_part=2)

    parts = {spec.part for spec in specs}
    assert len(parts) == 2
    assert len(specs) == 4


def test_init_from_custom_chapter_specs(tmp_path: Path) -> None:
    specs = [
        ChapterSpec(
            title="Только глава",
            number="1",
            part="Часть",
            markdown="# Только глава\n\nТекст.\n",
            file="01-only.md",
        )
    ]
    root = tmp_path / "custom"
    result = init_project(root, chapter_specs=specs, git=False)

    assert result.chapters[0].file == "01-only.md"
    assert (root / "chapters" / "01-only.md").read_text(encoding="utf-8") == "# Только глава\n\nТекст.\n"
    assert load_book(root / "book.yaml").chapters[0].title == "Только глава"


def test_demo_chapters_contain_prose() -> None:
    specs = demo_chapters("ru")

    assert len(specs) == 3
    assert all(spec.words > 10 for spec in specs)
    assert all(spec.markdown and spec.markdown.startswith("# ") for spec in specs)


def test_localised_helpers() -> None:
    assert default_edition("ru") == "Черновик"
    assert default_edition("en") == "Draft"
    assert "2026" in today_text("ru")
