"""CLI integration tests for manifest editing, list/status/check and plan."""

from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner
from pypdf import PdfReader

from skribisto.chapters import parse_chapter
from skribisto.cli import main
from skribisto.config import load_book
from skribisto.plan import END, START


def _run(project: Path, *args: str):
    return CliRunner().invoke(main, ["--no-color", "--project", str(project), *args])


def _json(result) -> object:
    assert result.exit_code == 0, result.output
    return json.loads(result.output)


def test_version() -> None:
    result = CliRunner().invoke(main, ["--version"])

    assert result.exit_code == 0
    assert "0.1.0" in result.output


def test_add_chapter_preserves_comments(demo_copy: Path) -> None:
    manifest = demo_copy / "book.yaml"
    before = manifest.read_text(encoding="utf-8")

    result = _run(
        demo_copy,
        "add",
        "chapter",
        "Новая глава",
        "--part",
        "1",
        "--number",
        "3",
        "--target-words",
        "1200",
    )

    assert result.exit_code == 0, result.output
    stored = manifest.read_text(encoding="utf-8")
    assert before.splitlines()[0] in stored
    assert "# Порядок частей" in stored
    assert "# Chapter order" in stored

    book = load_book(manifest)
    chapter = next(
        item
        for item in book.chapters
        if item.number == "3" and item.title == "Новая глава"
    )
    assert (chapter.number, chapter.title, chapter.target_words) == ("3", "Новая глава", 1200)
    assert (demo_copy / chapter.file).is_file()
    assert parse_chapter(demo_copy, chapter).h1 == ["Новая глава"]


def test_add_chapter_after_existing(demo_copy: Path) -> None:
    result = _run(
        demo_copy,
        "add",
        "chapter",
        "Вставка",
        "--part",
        "2",
        "--number",
        "4",
        "--after",
        "1",
    )

    assert result.exit_code == 0, result.output
    book = load_book(demo_copy / "book.yaml")
    numbers = [chapter.number for chapter in book.parts[1].chapters]
    assert numbers == ["1", "4"]


def test_add_chapter_dry_run(demo_copy: Path) -> None:
    manifest = demo_copy / "book.yaml"
    before = manifest.read_text(encoding="utf-8")

    result = _run(demo_copy, "add", "chapter", "Черновик", "--part", "1", "--dry-run")

    assert result.exit_code == 0, result.output
    assert "03-" in result.output
    assert manifest.read_text(encoding="utf-8") == before
    assert not list((demo_copy / "chapters").glob("03-*.md"))


def test_add_part_after(demo_copy: Path) -> None:
    result = _run(demo_copy, "add", "part", "Новая часть", "--after", "I. Основы")

    assert result.exit_code == 0, result.output
    book = load_book(demo_copy / "book.yaml")
    assert [part.name for part in book.parts] == [
        "Введение",
        "I. Основы",
        "Новая часть",
        "II. Практика",
    ]


def test_list_json(demo_copy: Path) -> None:
    rows = _json(_run(demo_copy, "list", "--json", "--words"))

    assert isinstance(rows, list)
    assert len(rows) == 3
    assert rows[0]["number"] == "0"
    assert rows[0]["part"] == "Введение"
    assert rows[0]["words"] > 0
    assert rows[0]["missing"] is False
    assert rows[-1]["file"].startswith("chapters/")


def test_list_missing(demo_copy: Path) -> None:
    book = load_book(demo_copy / "book.yaml")
    (demo_copy / book.chapters[1].file).unlink()

    rows = _json(_run(demo_copy, "list", "--json", "--missing"))

    assert [row["file"] for row in rows] == [book.chapters[1].file]


def test_status_json(demo_copy: Path) -> None:
    data = _json(_run(demo_copy, "status", "--json"))

    assert data["chapters"] == 3
    assert data["words"] > 0
    assert data["target_words"] > 0
    assert 0 < data["progress"] < 1
    assert data["pages"] > 0
    assert data["missing"] == []
    assert data["pdf"] is None


def test_check_json_and_strict(demo_copy: Path) -> None:
    normal = _json(_run(demo_copy, "check", "--json"))
    assert normal["ok"] is True
    assert normal["errors"] == 0
    assert normal["warnings"] > 0

    strict = _run(demo_copy, "check", "--strict", "--json")
    assert strict.exit_code == 1
    payload = json.loads(strict.output)
    assert payload["ok"] is False


def test_check_reports_missing_include(demo_copy: Path) -> None:
    book = load_book(demo_copy / "book.yaml")
    path = demo_copy / book.chapters[1].file
    path.write_text(
        path.read_text(encoding="utf-8") + "\n<!-- include: code/missing.py -->\n",
        encoding="utf-8",
    )

    result = _run(demo_copy, "check", "--json")

    assert result.exit_code == 1
    report = json.loads(result.output)
    assert report["ok"] is False
    assert any(issue["rule"] == "chapter.include.missing" for issue in report["issues"])


def test_plan_sync_updates_structure(demo_copy: Path) -> None:
    _run(demo_copy, "add", "chapter", "Планируемая глава", "--part", "1", "--number", "3")

    result = _run(demo_copy, "plan", "--sync", "--json")
    payload = _json(result)
    assert payload["updated"] is True

    plan = (demo_copy / "PLAN.md").read_text(encoding="utf-8")
    assert plan.count(START) == 1
    assert plan.count(END) == 1
    assert "Планируемая глава" in plan

    second = _json(_run(demo_copy, "plan", "--sync", "--json"))
    assert second["updated"] is False


def test_plan_sync_creates_missing_plan(demo_copy: Path) -> None:
    (demo_copy / "PLAN.md").unlink()

    payload = _json(_run(demo_copy, "plan", "--sync", "--json"))

    assert payload["created"] is True
    assert (demo_copy / "PLAN.md").is_file()


def test_project_not_found_is_clean_error(tmp_path: Path) -> None:
    result = _run(tmp_path, "check")

    assert result.exit_code != 0
    assert "Traceback" not in result.output
    assert "book.yaml" in result.output


def test_build_demo_writes_html_and_pdf(demo_copy: Path) -> None:
    payload = _json(_run(demo_copy, "build", "--json"))

    html_path = Path(payload["html"])
    pdf_path = Path(payload["pdf"])
    assert payload["pipeline"] == "weasyprint"
    assert payload["pages"] > 0
    assert payload["words"] > 0
    assert html_path.is_file()
    assert pdf_path.is_file()
    assert len(PdfReader(str(pdf_path)).pages) == payload["pages"]


def test_build_html_only(demo_copy: Path) -> None:
    payload = _json(_run(demo_copy, "build", "--format", "html", "--json"))

    assert payload["html"] is not None
    assert payload["pdf"] is None
    assert payload["pages"] == 0
    assert Path(payload["html"]).is_file()
    assert not (demo_copy / "out" / "book.pdf").exists()


def test_build_only_chapter(demo_copy: Path) -> None:
    payload = _json(_run(demo_copy, "build", "--only", "1", "--json"))

    assert Path(payload["html"]).name == "book-1.html"
    assert Path(payload["pdf"]).name == "book-1.pdf"
    assert payload["pages"] > 0
    html_text = Path(payload["html"]).read_text(encoding="utf-8")
    assert "Решение как модель" in html_text
    assert "Практика" not in html_text


def test_build_no_tex_alias(demo_copy: Path) -> None:
    payload = _json(_run(demo_copy, "build", "--no-tex", "--format", "html", "--json"))

    assert payload["pipeline"] == "weasyprint"
    assert Path(payload["html"]).is_file()


def test_build_strict_blocks_on_warnings(demo_copy: Path) -> None:
    result = _run(demo_copy, "build", "--strict", "--format", "html")

    assert result.exit_code == 1
    assert "WARN" in result.output
    assert not (demo_copy / "out" / "book.html").exists()


def test_build_open_calls_browser(demo_copy: Path, monkeypatch) -> None:
    opened: list[Path] = []
    monkeypatch.setattr("skribisto.cli._open", opened.append)

    result = _run(demo_copy, "build", "--format", "html", "--open")

    assert result.exit_code == 0, result.output
    assert opened == [demo_copy / "out" / "book.html"]


def test_preview_builds_and_serves(demo_copy: Path, monkeypatch) -> None:
    class FakeServer:
        def __init__(self, address, handler) -> None:
            self.address = address
            self.handler = handler

        def serve_forever(self) -> None:
            raise KeyboardInterrupt

        def server_close(self) -> None:
            pass

    monkeypatch.setattr("http.server.ThreadingHTTPServer", FakeServer)

    result = _run(demo_copy, "preview", "--no-open")

    assert result.exit_code == 0, result.output
    assert (demo_copy / "out" / "book.html").is_file()
    assert "Preview:" in result.output
