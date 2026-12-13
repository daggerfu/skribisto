"""Tests for validation rules in ``check.py``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from skribisto.check import check_project
from skribisto.config import Book, ImportMeta
from skribisto.project import Project


def _project(
    tmp_path: Path,
    chapters: list[dict[str, Any]],
    bodies: dict[str, str] | None = None,
) -> Project:
    root = tmp_path / "book"
    (root / "chapters").mkdir(parents=True)
    bodies = bodies or {}
    for chapter in chapters:
        relative = str(chapter["file"])
        if relative not in bodies:
            bodies[relative] = f"# {chapter.get('title', 'Chapter')}\n\nText.\n"
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(bodies[relative], encoding="utf-8")
    book = Book.model_validate(
        {
            "title": "Book",
            "lang": "ru",
            "parts": [{"name": "Part", "chapters": chapters}],
        }
    )
    return Project(root=root, manifest=root / "book.yaml", book=book)


def _chapter(
    file: str = "chapters/01.md",
    number: str = "1",
    title: str = "Chapter",
    **extra: Any,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "file": file,
        "number": number,
        "title": title,
        "skip_exercises": True,
        **extra,
    }
    return data


def _rules(project: Project, strict: bool = False) -> list[str]:
    return [issue.rule for issue in check_project(project, strict=strict).issues]


def test_clean_chapter_has_no_errors(tmp_path: Path) -> None:
    project = _project(tmp_path, [_chapter()])

    report = check_project(project)

    assert report.errors == []
    assert report.ok is True


def test_missing_chapter_file(tmp_path: Path) -> None:
    project = _project(tmp_path, [_chapter(file="chapters/missing.md")])
    (project.root / "chapters/missing.md").unlink()

    report = check_project(project)

    assert "chapter.exists" in [issue.rule for issue in report.errors]
    assert report.ok is False


def test_duplicate_number_and_file(tmp_path: Path) -> None:
    project = _project(
        tmp_path,
        [
            _chapter(file="chapters/01.md", number="1"),
            _chapter(file="chapters/02.md", number="1"),
            _chapter(file="chapters/02.md", number="2"),
        ],
    )

    rules = _rules(project)

    assert "chapter.number.duplicate" in rules
    assert "chapter.file.duplicate" in rules


def test_missing_include_and_snippet(tmp_path: Path) -> None:
    project = _project(
        tmp_path,
        [_chapter()],
        {
            "chapters/01.md": (
                "# Chapter\n\n"
                "<!-- include: code/missing.py -->\n"
                "<!-- snippet: data/missing.md -->\n"
            )
        },
    )

    report = check_project(project)

    missing = [issue for issue in report.errors if "missing" in issue.rule]
    assert {issue.rule for issue in missing} == {
        "chapter.include.missing",
        "chapter.snippet.missing",
    }
    assert all(issue.severity == "error" for issue in missing)


def test_existing_include_is_allowed(tmp_path: Path) -> None:
    project = _project(
        tmp_path,
        [_chapter()],
        {"chapters/01.md": "# Chapter\n\n<!-- include: code/a.py -->\n"},
    )
    (project.root / "code").mkdir()
    (project.root / "code/a.py").write_text("print('ok')\n", encoding="utf-8")

    assert "chapter.include.missing" not in _rules(project)


def test_h1_rules(tmp_path: Path) -> None:
    many = _project(
        tmp_path / "many",
        [_chapter()],
        {"chapters/01.md": "# Chapter\n\n# Second\n"},
    )
    missing = _project(
        tmp_path / "missing",
        [_chapter()],
        {"chapters/01.md": "No heading.\n"},
    )
    mismatch = _project(
        tmp_path / "mismatch",
        [_chapter()],
        {"chapters/01.md": "# Other\n"},
    )

    assert "chapter.h1.count" in _rules(many)
    assert "chapter.h1.missing" in _rules(missing)
    assert "chapter.h1.mismatch" in _rules(mismatch)


def test_exercises_h2_prefix_and_words(tmp_path: Path) -> None:
    project = _project(
        tmp_path,
        [_chapter(skip_exercises=False, target_words=1000)],
        {"chapters/01.md": "# Chapter\n\n## 2.1 Wrong\n\nshort\n"},
    )

    rules = _rules(project)

    assert "chapter.exercises" in rules
    assert "chapter.h2.prefix" in rules
    assert "chapter.words.target" in rules
    assert "chapter.words.min" in rules


def test_todo_and_unlisted_file(tmp_path: Path) -> None:
    project = _project(
        tmp_path,
        [_chapter()],
        {"chapters/01.md": "# Chapter\n\nTODO: finish.\n"},
    )
    (project.root / "chapters/extra.md").write_text("# Extra\n", encoding="utf-8")

    rules = _rules(project)

    assert "chapter.todo" in rules
    assert "chapter.unlisted" in rules


def test_missing_figure_and_raw_html(tmp_path: Path) -> None:
    project = _project(
        tmp_path,
        [_chapter()],
        {
            "chapters/01.md": (
                "# Chapter\n\n"
                "![A](figures/missing.png)\n\n"
                "<video src=\"movie.mp4\"></video>\n"
            )
        },
    )

    report = check_project(project)

    assert "chapter.figure.missing" in [issue.rule for issue in report.errors]
    assert "chapter.html.raw" in [issue.rule for issue in report.warnings]


def test_path_traversal_is_an_error(tmp_path: Path) -> None:
    project = _project(tmp_path, [_chapter(file="../outside.md")])
    (project.root.parent / "outside.md").write_text("# Outside\n", encoding="utf-8")

    report = check_project(project)

    assert "chapter.file.traversal" in [issue.rule for issue in report.errors]


def test_strict_promotes_warnings_to_failure(tmp_path: Path) -> None:
    project = _project(
        tmp_path,
        [_chapter()],
        {"chapters/01.md": "No H1.\n"},
    )

    normal = check_project(project)
    strict = check_project(project, strict=True)

    assert normal.ok is True
    assert normal.warnings
    assert strict.ok is False


def test_import_source_and_report(tmp_path: Path) -> None:
    project = _project(tmp_path, [_chapter()])
    project.book.import_meta = ImportMeta.model_validate(
        {"source": "import/source.docx", "source_sha256": "deadbeef"}
    )

    rules = _rules(project)

    assert "import.source" in rules
    assert "import.report" in rules
