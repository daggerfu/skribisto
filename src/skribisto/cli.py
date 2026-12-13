"""Command-line interface for Skribisto."""

from __future__ import annotations

import functools
import http.server
import json
import math
import os
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any, Callable

import click
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.tree import Tree

from skribisto import __version__
from skribisto.chapters import count_words, parse_all
from skribisto.check import check_project
from skribisto.config import Book, Chapter
from skribisto.doc_import import import_document
from skribisto.doctor import run_doctor
from skribisto.errors import BuildError, ConfigError, ProjectNotFound, SkribistoError
from skribisto.html_builder import build_document, clean_title, write_html
from skribisto.latex_builder import build_latex
from skribisto.numbering import (
    add_chapter_to_manifest,
    add_part_to_manifest,
    chapter_filename,
    chapter_map,
    is_appendix,
    next_appendix_letter,
    next_number,
    slugify,
)
from skribisto.pdf_builder import page_count, pdf_metadata, write_pdf
from skribisto.plan import sync_plan
from skribisto.project import Project
from skribisto.scaffold import (
    DEFAULT_PRESET,
    AdoptResult,
    InitResult,
    adopt_project,
    default_edition,
    init_project,
    today_text,
)
from skribisto.templating import preset_names, render
from skribisto.tex_engine import compile_pdf, find_engine

GLOBAL_CTX = {"project": None, "verbose": False, "quiet": False, "no_color": False}


class SkribistoGroup(click.Group):
    """Convert expected exceptions into clean exit codes without tracebacks."""

    def invoke(self, ctx: click.Context) -> Any:
        try:
            return super().invoke(ctx)
        except click.ClickException:
            raise
        except KeyboardInterrupt:
            click.echo("\nПрервано / interrupted.", err=True)
            raise click.exceptions.Exit(130) from None
        except (SkribistoError, OSError, ValueError) as exc:
            console = _console_with(ctx, stderr=True)
            console.print(f"[bold red]Ошибка / error:[/bold red] {escape(str(exc))}")
            raise click.exceptions.Exit(1) from None


@click.group(cls=SkribistoGroup, context_settings={"help_option_names": ["-h", "--help"]})
@click.option(
    "--project",
    "-p",
    type=click.Path(path_type=Path),
    default=None,
    help="Корень книги / book root (default: search upwards for book.yaml).",
)
@click.option("--verbose", is_flag=True, help="Подробный вывод / verbose output.")
@click.option("--quiet", is_flag=True, help="Меньше вывода / quiet output.")
@click.option("--no-color", is_flag=True, help="Отключить цвета / disable colours.")
@click.version_option(__version__, prog_name="skribisto")
@click.pass_context
def main(
    ctx: click.Context,
    project: Path | None,
    verbose: bool,
    quiet: bool,
    no_color: bool,
) -> None:
    """Create, check and build books from Markdown chapters."""
    ctx.ensure_object(dict)
    ctx.obj.update(
        project=project,
        verbose=verbose,
        quiet=quiet,
        no_color=no_color,
    )


def _console_with(ctx: click.Context | None, *, stderr: bool = False) -> Console:
    obj = (ctx.obj if ctx and isinstance(ctx.obj, dict) else {}) or {}
    return Console(
        no_color=bool(obj.get("no_color")) or bool(os.environ.get("NO_COLOR")),
        stderr=stderr,
        highlight=False,
    )


def _console(ctx: click.Context) -> Console:
    return _console_with(ctx)


def _json_echo(data: Any) -> None:
    click.echo(json.dumps(data, ensure_ascii=False, indent=2, default=str))


def _load_project(ctx: click.Context, explicit: Path | str | None = None) -> Project:
    obj = ctx.obj if isinstance(ctx.obj, dict) else {}
    return Project.load(explicit=explicit or obj.get("project"))


def _warn(console: Console, items: list[str]) -> None:
    if not items:
        return
    console.print("[bold yellow]Предупреждения / warnings[/bold yellow]")
    for item in items:
        console.print(f"  • {escape(item)}")


def _print_tree(console: Console, root: Path, files: list[str]) -> None:
    tree = Tree(f"[bold]{escape(str(root))}[/bold]")
    groups: dict[str, list[str]] = {}
    for relative in files:
        parent = str(Path(relative).parent)
        groups.setdefault("" if parent == "." else parent, []).append(Path(relative).name)
    for parent in sorted(groups):
        branch = tree if not parent else tree.add(f"[cyan]{escape(parent)}/[/cyan]")
        for name in sorted(groups[parent]):
            branch.add(escape(name))
    console.print(tree)


def _open(path: Path) -> None:
    try:
        webbrowser.open(path.resolve().as_uri())
    except Exception:
        pass


# ---------------------------------------------------------------------------
# init / adopt / import
# ---------------------------------------------------------------------------


@main.command("init")
@click.argument("directory", required=False, type=click.Path(path_type=Path))
@click.option("--here", is_flag=True, help="Создать проект в текущем каталоге / use cwd.")
@click.option("--title", default=None, help="Название книги / book title.")
@click.option("--subtitle", default=None)
@click.option("--author", default=None)
@click.option("--lang", type=click.Choice(["ru", "en"]), default="ru", show_default=True)
@click.option(
    "--preset",
    type=click.Choice(preset_names(), case_sensitive=False),
    default=DEFAULT_PRESET,
    show_default=True,
)
@click.option("--parts", type=int, default=None, help="Ограничить число частей / part count.")
@click.option("--chapters-per-part", type=int, default=None)
@click.option("--date", "date_text", default=None, help="Дата на титуле / title-page date.")
@click.option(
    "--pipeline",
    type=click.Choice(["weasyprint", "latex"]),
    default="weasyprint",
    show_default=True,
)
@click.option("--with-tex/--without-tex", "with_tex", default=None, help="Alias for --pipeline.")
@click.option("--demo", is_flag=True, help="Короткая демонстрационная книга / demo book.")
@click.option("--git/--no-git", "git", default=True, show_default=True)
@click.option("--force", is_flag=True, help="Писать в непустой каталог / overwrite.")
@click.option("--json", "as_json", is_flag=True)
@click.pass_context
def init_cmd(
    ctx: click.Context,
    directory: Path | None,
    here: bool,
    title: str | None,
    subtitle: str | None,
    author: str | None,
    lang: str,
    preset: str,
    parts: int | None,
    chapters_per_part: int | None,
    date_text: str | None,
    pipeline: str,
    with_tex: bool | None,
    demo: bool,
    git: bool,
    force: bool,
    as_json: bool,
) -> None:
    """Create a new book project."""
    if with_tex is not None and pipeline != "weasyprint":
        raise click.UsageError("Используйте либо --pipeline, либо --with-tex/--without-tex.")
    if with_tex is True:
        pipeline = "latex"
    elif with_tex is False:
        pipeline = "weasyprint"
    if here:
        root = Path.cwd()
    elif directory is not None:
        root = directory
    else:
        raise click.UsageError("Укажите DIRECTORY или --here / pass DIRECTORY or --here.")
    if demo and title is None:
        title = "Демо-книга" if lang == "ru" else "Demo book"
    try:
        result = init_project(
            root,
            title=title,
            subtitle=subtitle,
            author=author,
            lang=lang,
            preset=preset,
            parts=parts,
            chapters_per_part=chapters_per_part,
            date_text=date_text,
            pipeline=pipeline,
            demo=demo,
            git=git,
            force=force,
        )
    except ConfigError:
        raise
    console = _console(ctx)
    if as_json:
        _json_echo(result.as_dict())
        return
    console.print(
        Panel.fit(
            f"[bold green]{escape(str(result.root))}[/bold green]\n"
            f"{len(result.chapters)} глав(ы) / chapters · {len(result.files)} файлов / files",
            title="Skribisto",
        )
    )
    _print_tree(console, result.root, result.files)
    _warn(console, result.warnings)
    console.print("\n[bold]Дальше / next[/bold]")
    console.print(f"  cd {escape(str(result.root))}")
    console.print("  skribisto check")
    console.print("  skribisto build --open")


@main.command("adopt")
@click.argument("source", type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option("--copy-to", "copy_to", type=click.Path(path_type=Path), default=None)
@click.option("--in-place", is_flag=True, help="Добавить файлы в SOURCE / modify SOURCE.")
@click.option("--dry-run", is_flag=True)
@click.option("--with-plan/--no-plan", "with_plan", default=True, show_default=True)
@click.option("--with-authoring/--no-authoring", "with_authoring", default=True, show_default=True)
@click.option("--json", "as_json", is_flag=True)
@click.pass_context
def adopt_cmd(
    ctx: click.Context,
    source: Path,
    copy_to: Path | None,
    in_place: bool,
    dry_run: bool,
    with_plan: bool,
    with_authoring: bool,
    as_json: bool,
) -> None:
    """Adopt an existing book project without touching its sources."""
    if in_place and copy_to is not None:
        raise click.UsageError("Используйте либо --copy-to, либо --in-place.")
    result = adopt_project(
        source,
        target=copy_to,
        in_place=in_place,
        dry_run=dry_run,
        with_plan=with_plan,
        with_authoring=with_authoring,
    )
    console = _console(ctx)
    if as_json:
        _json_echo(result.as_dict() | {"files_created": result.files_created})
        return
    console.print(f"[bold]Источник / source:[/bold] {escape(str(result.source))}")
    console.print(f"[bold]Назначение / target:[/bold] {escape(str(result.target))}")
    for action, path in result.actions:
        console.print(f"  [cyan]{escape(action)}[/cyan] {escape(path)}")
    _warn(console, result.warnings)
    if dry_run:
        console.print("[yellow]Пробный запуск / dry run.[/yellow]")
    else:
        console.print("\n[bold]Дальше / next[/bold]")
        console.print(f"  skribisto --project {escape(str(result.target))} check")
        console.print(f"  skribisto --project {escape(str(result.target))} build")


@main.command("import")
@click.argument(
    "source",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
)
@click.option("--to", "target", type=click.Path(path_type=Path), default=None)
@click.option("--here", is_flag=True, help="Импортировать в текущий каталог / use cwd.")
@click.option("--title", default=None)
@click.option("--subtitle", default=None)
@click.option("--author", default=None)
@click.option("--lang", type=click.Choice(["ru", "en"]), default=None)
@click.option(
    "--preset",
    type=click.Choice(preset_names(), case_sensitive=False),
    default=None,
)
@click.option("--date", "date_text", default=None)
@click.option("--parts", type=int, default=None, help="Зарезервировано / reserved.")
@click.option("--chapters-per-part", type=int, default=None, help="Зарезервировано / reserved.")
@click.option("--git/--no-git", "git", default=True, show_default=True)
@click.option("--format", "output_format", type=click.Choice(["markdown", "tex"]), default="markdown")
@click.option("--with-tex", "with_tex", is_flag=True, help="Alias for --format tex.")
@click.option(
    "--split",
    type=click.Choice(["auto", "heading", "page-break", "none"]),
    default="auto",
    show_default=True,
)
@click.option("--chapter-level", type=int, default=1, show_default=True)
@click.option("--part-level", type=int, default=0, show_default=True)
@click.option("--split-regex", default=None)
@click.option("--min-words", type=int, default=50, show_default=True)
@click.option("--images", default="figures/imported", show_default=True)
@click.option("--keep-source/--no-keep-source", "keep_source", default=True, show_default=True)
@click.option("--style-map", "style_map", type=click.Path(exists=True, dir_okay=False, path_type=Path), default=None)
@click.option(
    "--engine",
    type=click.Choice(["auto", "pandoc", "python-docx", "libreoffice"]),
    default="auto",
    show_default=True,
)
@click.option("--dry-run", is_flag=True)
@click.option("--force", is_flag=True)
@click.option("--json", "as_json", is_flag=True)
@click.pass_context
def import_cmd(
    ctx: click.Context,
    source: Path,
    target: Path | None,
    here: bool,
    title: str | None,
    subtitle: str | None,
    author: str | None,
    lang: str | None,
    preset: str | None,
    date_text: str | None,
    parts: int | None,
    chapters_per_part: int | None,
    git: bool,
    output_format: str,
    with_tex: bool,
    split: str,
    chapter_level: int,
    part_level: int,
    split_regex: str | None,
    min_words: int,
    images: str,
    keep_source: bool,
    style_map: Path | None,
    engine: str,
    dry_run: bool,
    force: bool,
    as_json: bool,
) -> None:
    """Create a project from a DOCX or DOC manuscript."""
    if source.suffix.lower() not in (".docx", ".doc"):
        raise click.UsageError(
            "SOURCE должен быть .docx или .doc / SOURCE must be .docx or .doc."
        )
    if here and target is not None:
        raise click.UsageError("Используйте либо --to, либо --here.")
    if here:
        destination = Path.cwd()
    elif target is not None:
        destination = target
    else:
        raise click.UsageError("Укажите --to DIRECTORY или --here / pass --to or --here.")
    if with_tex:
        output_format = "tex"
    result = import_document(
        source,
        destination,
        title=title,
        subtitle=subtitle,
        author=author,
        lang=lang,
        preset=preset,
        date_text=date_text,
        format=output_format,
        split=split,
        chapter_level=chapter_level,
        part_level=part_level,
        split_regex=split_regex,
        min_words=min_words,
        images=images,
        keep_source=keep_source,
        style_map_path=style_map,
        engine=engine,
        git=git,
        force=force,
        dry_run=dry_run,
    )
    console = _console(ctx)
    if as_json:
        _json_echo(result.as_dict())
        return
    console.print(
        Panel.fit(
            f"[bold green]{escape(str(result.target))}[/bold green]\n"
            f"engine: {escape(result.engine)} · chapters: {len(result.chapters)} · "
            f"images: {len(result.images)}",
            title="Импорт / import",
        )
    )
    table = Table(show_header=True, header_style="bold")
    table.add_column("#", justify="right")
    table.add_column("Название / title")
    table.add_column("Слов / words", justify="right")
    table.add_column("Файл / file")
    for item in result.chapters:
        table.add_row(item.number, escape(item.title), str(item.words), f"chapters/{item.file}")
    console.print(table)
    _warn(console, result.warnings)
    if result.tex_out:
        console.print(f"[cyan]TeX:[/cyan] {escape(str(result.tex_out))}")
    if dry_run:
        console.print("[yellow]Пробный запуск, файлы не изменяются / dry run.[/yellow]")
    else:
        console.print("\n[bold]Дальше / next[/bold]")
        console.print(f"  skribisto --project {escape(str(result.target))} check")
        console.print(f"  skribisto --project {escape(str(result.target))} build")


# ---------------------------------------------------------------------------
# add
# ---------------------------------------------------------------------------


@main.group("add")
def add_group() -> None:
    """Add a chapter or a part to the manifest."""


def _find_part_index(book: Book, selector: str | None) -> int:
    if not book.parts:
        raise ConfigError("В книге нет частей / the book has no parts")
    if selector is None:
        return len(book.parts) - 1
    if selector.isdigit():
        index = int(selector) - 1
        if not 0 <= index < len(book.parts):
            raise ConfigError(f"Нет части / no part: {selector}")
        return index
    lowered = selector.lower()
    for index, part in enumerate(book.parts):
        if part.name == selector:
            return index
    for index, part in enumerate(book.parts):
        if lowered in part.name.lower():
            return index
    raise ConfigError(f"Часть не найдена / part not found: {selector}")


@add_group.command("chapter")
@click.argument("title")
@click.option("--part", default=None, help="Имя или номер части / part name or 1-based index.")
@click.option("--number", default=None)
@click.option("--file", "file_slug", default=None, help="Slug for the file name.")
@click.option("--target-words", type=int, default=None)
@click.option("--after", default=None, help="Вставить после главы / insert after chapter.")
@click.option("--dry-run", is_flag=True)
@click.pass_context
def add_chapter_cmd(
    ctx: click.Context,
    title: str,
    part: str | None,
    number: str | None,
    file_slug: str | None,
    target_words: int | None,
    after: str | None,
    dry_run: bool,
) -> None:
    """Add a chapter file and a manifest entry."""
    project = _load_project(ctx)
    book = project.book
    part_index = _find_part_index(book, part)
    part_model = book.parts[part_index]
    appendix = is_appendix(part_model.name)
    if number is None:
        number = str(next_appendix_letter(book, book.lang)) if appendix else str(next_number(book))
    existing_files = {Path(chapter.file).name for chapter in book.chapters}
    slug_source = slugify(file_slug) if file_slug else title
    file_name = chapter_filename(number, slug_source, existing_files)
    relative = f"chapters/{file_name}"
    markdown = render(
        f"{book.lang if book.lang in ('ru', 'en') else 'en'}/chapter.md.j2",
        title=title,
        number=number,
        lang=book.lang,
        skip_exercises=False,
        first_section="Проблема" if book.lang == "ru" else "Problem",
        second_section="Разбор" if book.lang == "ru" else "Analysis",
        third_section="Вывод" if book.lang == "ru" else "Takeaway",
    )
    data = chapter_map(
        relative,
        number,
        title,
        status="draft",
        target_words=target_words,
    )
    console = _console(ctx)
    path = project.root / relative
    if path.exists():
        raise ConfigError(f"Файл уже существует / file already exists: {relative}")
    if dry_run:
        try:
            _, diff = add_chapter_to_manifest(
                project.manifest,
                part=part_index + 1,
                chapter=data,
                after=after,
                dry_run=True,
            )
        except ConfigError:
            raise
        if diff:
            console.print(diff, markup=False)
        console.print(
            f"[yellow]Будет создано / would create:[/yellow] {escape(relative)}"
        )
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(markdown, encoding="utf-8", newline="\n")
    try:
        _, diff = add_chapter_to_manifest(
            project.manifest,
            part=part_index + 1,
            chapter=data,
            after=after,
        )
    except ConfigError:
        path.unlink(missing_ok=True)
        raise
    console.print(f"[green]Добавлено / added:[/green] {escape(relative)}")
    if diff:
        console.print(diff, markup=False)


@add_group.command("part")
@click.argument("name")
@click.option("--after", default=None, help="Вставить после части / insert after part.")
@click.option("--dry-run", is_flag=True)
@click.pass_context
def add_part_cmd(
    ctx: click.Context,
    name: str,
    after: str | None,
    dry_run: bool,
) -> None:
    """Add a part to the manifest."""
    project = _load_project(ctx)
    _, diff = add_part_to_manifest(
        project.manifest,
        name=name,
        after=after,
        dry_run=dry_run,
    )
    console = _console(ctx)
    if dry_run:
        if diff:
            console.print(diff, markup=False)
        console.print(f"[yellow]Будет добавлена часть / would add part:[/yellow] {escape(name)}")
        return
    console.print(f"[green]Часть добавлена / part added:[/green] {escape(name)}")
    if diff:
        console.print(diff, markup=False)


# ---------------------------------------------------------------------------
# list / status / check
# ---------------------------------------------------------------------------


def _chapter_rows(project: Project) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for part, chapter in project.iter_chapters():
        info = next(
            (
                item
                for item in parse_all(project.root, [chapter])
            ),
            None,
        )
        words = info.words if info else 0
        rows.append(
            {
                "part": part.name,
                "number": chapter.number,
                "title": chapter.title,
                "words": words,
                "target_words": chapter.target_words,
                "status": chapter.status,
                "file": chapter.file,
                "missing": bool(info and not info.exists),
            }
        )
    return rows


@main.command("list")
@click.option("--json", "as_json", is_flag=True)
@click.option("--words", "show_target", is_flag=True, help="Показать target_words / show targets.")
@click.option("--missing", "only_missing", is_flag=True)
@click.pass_context
def list_cmd(
    ctx: click.Context,
    as_json: bool,
    show_target: bool,
    only_missing: bool,
) -> None:
    """List chapters in manifest order."""
    project = _load_project(ctx)
    rows = _chapter_rows(project)
    if only_missing:
        rows = [row for row in rows if row["missing"]]
    if as_json:
        _json_echo(rows)
        return
    console = _console(ctx)
    table = Table(show_header=True, header_style="bold")
    table.add_column("PART")
    table.add_column("NUM", justify="right")
    table.add_column("TITLE")
    table.add_column("WORDS", justify="right")
    if show_target:
        table.add_column("TARGET", justify="right")
    table.add_column("STATUS")
    table.add_column("FILE")
    for row in rows:
        values = [
            escape(row["part"]),
            row["number"],
            escape(row["title"]),
            str(row["words"]),
        ]
        if show_target:
            values.append(str(row["target_words"] or "—"))
        values.extend([row["status"], escape(row["file"])])
        table.add_row(*values)
    console.print(table)


def _status_data(project: Project) -> dict[str, Any]:
    book = project.book
    rows = _chapter_rows(project)
    words = sum(row["words"] for row in rows)
    target = sum(row["target_words"] or 0 for row in rows)
    pages = math.ceil(words / max(1, book.build.words_per_page)) if words else 0
    missing = [row["file"] for row in rows if row["missing"]]
    pdf = project.out_dir / f"{book.output}.pdf"
    html_path = project.out_dir / f"{book.output}.html"
    newest = project.newest_source_mtime()
    stale = bool(pdf.is_file() and newest and pdf.stat().st_mtime < newest)
    last_build = max(
        (path.stat().st_mtime for path in (pdf, html_path) if path.is_file()),
        default=0.0,
    )
    return {
        "chapters": len(rows),
        "words": words,
        "target_words": target,
        "progress": (words / target) if target else None,
        "pages": pages,
        "missing": missing,
        "pdf": str(pdf) if pdf.is_file() else None,
        "pdf_pages": page_count(pdf) if pdf.is_file() else 0,
        "stale": stale,
        "last_build": last_build or None,
    }


@main.command("status")
@click.option("--json", "as_json", is_flag=True)
@click.pass_context
def status_cmd(ctx: click.Context, as_json: bool) -> None:
    """Show book progress and artifact freshness."""
    project = _load_project(ctx)
    data = _status_data(project)
    if as_json:
        _json_echo(data)
        return
    console = _console(ctx)
    progress = (
        f"{data['progress'] * 100:.1f}%" if data["progress"] is not None else "—"
    )
    table = Table(show_header=False, box=None)
    table.add_row("Глав / chapters", str(data["chapters"]))
    table.add_row("Слов / words", f"{data['words']:,}".replace(",", " "))
    table.add_row("Цель / target", f"{data['target_words']:,}".replace(",", " ") or "—")
    table.add_row("Прогресс / progress", progress)
    table.add_row("Страниц (оценка) / pages", str(data["pages"]))
    table.add_row("PDF", f"{data['pdf_pages']} стр." if data["pdf"] else "не собран / not built")
    table.add_row(
        "Свежесть / freshness",
        "[yellow]PDF старше исходников[/yellow]" if data["stale"] else "ok",
    )
    console.print(f"[bold]{escape(project.book.title)}[/bold]")
    console.print(table)
    if data["missing"]:
        console.print("[bold red]Нет файлов / missing:[/bold red]")
        for item in data["missing"]:
            console.print(f"  • {escape(item)}")


@main.command("check")
@click.option("--strict", is_flag=True, help="Warnings make the command fail.")
@click.option("--json", "as_json", is_flag=True)
@click.pass_context
def check_cmd(ctx: click.Context, strict: bool, as_json: bool) -> None:
    """Validate the manifest, chapters, includes, figures and import traceability."""
    project = _load_project(ctx)
    report = check_project(project, strict=strict)
    if as_json:
        _json_echo(report.as_dict())
    else:
        console = _console(ctx)
        colours = {"error": "red", "warning": "yellow", "info": "cyan"}
        for issue in report.issues:
            label = {"error": "ERROR", "warning": "WARN", "info": "INFO"}.get(
                issue.severity, issue.severity.upper()
            )
            colour = colours.get(issue.severity, "white")
            location = f"{escape(issue.path)}: " if issue.path else ""
            console.print(
                f"[{colour}]{label:<5}[/{colour}] {location}{escape(issue.message)}"
            )
        if report.ok:
            console.print(f"[green]OK[/green] — {report.summary}")
        else:
            console.print(f"[red]{report.summary}[/red]")
        if strict and report.warnings:
            console.print("[yellow]--strict: предупреждения считаются ошибкой.[/yellow]")
    if not report.ok:
        raise click.exceptions.Exit(1)


# ---------------------------------------------------------------------------
# build / tex / preview
# ---------------------------------------------------------------------------


def _target_names(book: Book, only: str | None) -> tuple[str, str]:
    if only:
        stem = clean_title(Path(only).stem if Path(only).suffix else only)
        return f"book-{stem}.html", f"book-{stem}.pdf"
    return f"{book.output}.html", f"{book.output}.pdf"


def _run_build(
    project: Project,
    *,
    pipeline: str,
    output_format: str,
    out_dir: Path,
    only: str | None,
    console: Console,
    quiet: bool = False,
) -> dict[str, Any]:
    book = project.book
    html_name, pdf_name = _target_names(book, only)
    html_path = out_dir / html_name
    pdf_path = out_dir / pdf_name
    document = None
    if output_format in ("html", "both") or pipeline == "weasyprint":
        document = build_document(project, only=only)
    if output_format in ("html", "both"):
        assert document is not None
        write_html(document, html_path)
        if not quiet:
            console.print(f"[green]HTML:[/green] {escape(str(html_path))}")
    pages = 0
    if output_format in ("pdf", "both"):
        if pipeline == "latex":
            latex = build_latex(
                project,
                only=only,
                converter=book.build.latex_converter,
            )
            compiled = compile_pdf(
                latex.out_dir,
                preferred=book.build.latex_engine,
            )
            out_dir.mkdir(parents=True, exist_ok=True)
            if compiled.pdf.resolve() != pdf_path.resolve():
                import shutil

                shutil.copy2(compiled.pdf, pdf_path)
            if not quiet:
                console.print(
                    f"[green]PDF:[/green] {escape(str(pdf_path))} "
                    f"({compiled.engine})"
                )
        else:
            assert document is not None
            write_pdf(document.html, project.root, pdf_path)
            pdf_metadata(
                pdf_path,
                book.title,
                book.author,
                book.subtitle,
            )
            if not quiet:
                console.print(f"[green]PDF:[/green] {escape(str(pdf_path))}")
        pages = page_count(pdf_path)
        if not quiet:
            console.print(f"  {pages} страниц(ы) / pages")
    return {
        "pipeline": pipeline,
        "html": str(html_path) if output_format in ("html", "both") else None,
        "pdf": str(pdf_path) if output_format in ("pdf", "both") else None,
        "pages": pages,
        "words": document.words if document else None,
    }


def _watch_loop(
    project: Project,
    console: Console,
    action: Callable[[Project], Any],
) -> None:
    console.print("[cyan]Watching for changes… Ctrl+C to stop.[/cyan]")
    last = project.newest_source_mtime()
    while True:
        time.sleep(1)
        try:
            current = Project.load(explicit=project.root)
        except (SkribistoError, OSError):
            continue
        stamp = current.newest_source_mtime()
        if stamp <= last:
            continue
        last = stamp
        try:
            action(current)
        except (SkribistoError, OSError, ValueError) as exc:
            console.print(f"[red]Ошибка сборки / build failed:[/red] {escape(str(exc))}")


@main.command("build")
@click.option(
    "--pipeline",
    type=click.Choice(["weasyprint", "latex"]),
    default=None,
    help="Override build.pipeline.",
)
@click.option("--tex/--no-tex", "tex", default=None, help="Alias for --pipeline.")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["html", "pdf", "both"]),
    default="both",
    show_default=True,
)
@click.option("--out", "out_dir", type=click.Path(path_type=Path), default=None)
@click.option("--only", default=None, help="Build a single chapter.")
@click.option("--open", "open_result", is_flag=True)
@click.option("--watch", is_flag=True)
@click.option("--strict", is_flag=True)
@click.option("--json", "as_json", is_flag=True)
@click.pass_context
def build_cmd(
    ctx: click.Context,
    pipeline: str | None,
    tex: bool | None,
    output_format: str,
    out_dir: Path | None,
    only: str | None,
    open_result: bool,
    watch: bool,
    strict: bool,
    as_json: bool,
) -> None:
    """Build HTML and/or PDF."""
    project = _load_project(ctx)
    if tex is True:
        pipeline = "latex"
    elif tex is False:
        pipeline = "weasyprint"
    resolved_pipeline = pipeline or project.book.build.pipeline
    resolved_out = (out_dir or project.out_dir).expanduser().resolve()
    console = _console(ctx)

    if strict:
        report = check_project(project, strict=True)
        if not report.ok:
            for issue in report.issues:
                console.print(f"{issue.severity.upper():<5} {escape(issue.format())}")
            raise click.exceptions.Exit(1)

    def action(current: Project) -> dict[str, Any]:
        return _run_build(
            current,
            pipeline=resolved_pipeline,
            output_format=output_format,
            out_dir=resolved_out,
            only=only,
            console=console,
            quiet=as_json,
        )

    if watch:
        try:
            action(project)
            _watch_loop(project, console, action)
        except KeyboardInterrupt:
            console.print("\nОстановлено / stopped.")
        return

    report = action(project)
    if as_json:
        _json_echo(report)
        return
    if open_result:
        target = report.get("html") or report.get("pdf")
        if target:
            _open(Path(target))


@main.command("tex")
@click.option("--pdf", "make_pdf", is_flag=True, help="Compile the generated TeX.")
@click.option(
    "--engine",
    type=click.Choice(["auto", "xelatex", "lualatex", "tectonic"]),
    default="auto",
    show_default=True,
)
@click.option(
    "--converter",
    type=click.Choice(["auto", "pypandoc", "pandoc"]),
    default="auto",
    show_default=True,
)
@click.option("--only", default=None)
@click.option("--out", "out_dir", type=click.Path(path_type=Path), default=None)
@click.option("--json", "as_json", is_flag=True)
@click.pass_context
def tex_cmd(
    ctx: click.Context,
    make_pdf: bool,
    engine: str,
    converter: str,
    only: str | None,
    out_dir: Path | None,
    as_json: bool,
) -> None:
    """Generate LaTeX, optionally compiling a PDF."""
    project = _load_project(ctx)
    console = _console(ctx)
    result = build_latex(project, out_dir=out_dir, only=only, converter=converter)
    pdf_path: Path | None = None
    pages = 0
    if make_pdf:
        compiled = compile_pdf(result.out_dir, preferred=engine)
        pdf_path = project.out_dir / f"{project.book.output}.pdf"
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        if compiled.pdf.resolve() != pdf_path.resolve():
            import shutil

            shutil.copy2(compiled.pdf, pdf_path)
        pages = page_count(pdf_path)
    if as_json:
        payload = result.as_dict()
        payload.update(
            {
                "pdf": str(pdf_path) if pdf_path else None,
                "pages": pages,
            }
        )
        _json_echo(payload)
        return
    console.print(f"[green]TeX:[/green] {escape(str(result.main_tex))}")
    console.print(f"  конвертер / converter: {result.converter}")
    if pdf_path:
        console.print(f"[green]PDF:[/green] {escape(str(pdf_path))} ({pages} стр.)")
    if not make_pdf:
        installed = find_engine(engine)
        if installed is None:
            console.print(
                "[yellow]LaTeX-движок не найден; .tex создан, PDF не собирался. "
                "Проверьте `skribisto doctor --latex`.[/yellow]"
            )


@main.command("preview")
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", type=int, default=8000, show_default=True)
@click.option("--no-open", "no_open", is_flag=True)
@click.option("--watch", is_flag=True)
@click.pass_context
def preview_cmd(
    ctx: click.Context,
    host: str,
    port: int,
    no_open: bool,
    watch: bool,
) -> None:
    """Build HTML and serve ``out/`` over HTTP."""
    project = _load_project(ctx)
    console = _console(ctx)
    out_dir = project.out_dir

    def action(current: Project) -> None:
        _run_build(
            current,
            pipeline=current.book.build.pipeline,
            output_format="html",
            out_dir=out_dir,
            only=None,
            console=console,
        )

    action(project)
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler,
        directory=str(out_dir),
    )
    try:
        server = http.server.ThreadingHTTPServer((host, port), handler)
    except OSError as exc:
        raise BuildError(f"Не удалось запустить preview на {host}:{port}: {exc}") from exc
    url = f"http://{host}:{port}/{project.book.output}.html"
    console.print(f"[green]Preview:[/green] {url}")
    console.print("Ctrl+C — остановить / stop.")
    if not no_open:
        _open(out_dir / f"{project.book.output}.html")
    if watch:
        thread = threading.Thread(
            target=_watch_loop,
            args=(project, console, action),
            daemon=True,
        )
        thread.start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        console.print("\nОстановлено / stopped.")
    finally:
        server.server_close()


# ---------------------------------------------------------------------------
# doctor / plan
# ---------------------------------------------------------------------------


@main.command("doctor")
@click.option("--json", "as_json", is_flag=True)
@click.option("--latex", "latex_only", is_flag=True, help="Проверить только TeX / TeX only.")
@click.option("--import", "import_only", is_flag=True, help="Проверить только импорт / import only.")
@click.pass_context
def doctor_cmd(
    ctx: click.Context,
    as_json: bool,
    latex_only: bool,
    import_only: bool,
) -> None:
    """Check the environment and optional dependencies."""
    project: Project | None
    try:
        project = _load_project(ctx)
    except ProjectNotFound:
        project = None
    report = run_doctor(
        project.root if project else None,
        latex_only=latex_only,
        import_only=import_only,
    )
    if as_json:
        _json_echo(report.as_dict())
        return
    console = _console(ctx)
    table = Table(show_header=True, header_style="bold")
    table.add_column("Компонент / component")
    table.add_column("Статус / status")
    table.add_column("Детали / detail")
    colours = {"OK": "green", "WARN": "yellow", "MISSING": "red"}
    for item in report.items:
        colour = colours.get(item.status, "white")
        table.add_row(
            escape(item.name),
            f"[{colour}]{item.status}[/{colour}]",
            escape(item.detail),
        )
    console.print(table)
    hints = [item.hint for item in report.items if item.hint]
    if hints:
        console.print("\n[bold]Подсказки / hints[/bold]")
        for hint in dict.fromkeys(hints):
            console.print(f"  • {escape(hint)}")
    if report.hints:
        console.print("\n[bold]Системные пакеты / system packages[/bold]")
        for hint in report.hints:
            console.print(f"  • {escape(hint)}")


@main.command("plan")
@click.option("--sync", "do_sync", is_flag=True, help="Обновить блок структуры / refresh structure.")
@click.option("--lang", type=click.Choice(["ru", "en"]), default=None)
@click.option("--json", "as_json", is_flag=True)
@click.pass_context
def plan_cmd(
    ctx: click.Context,
    do_sync: bool,
    lang: str | None,
    as_json: bool,
) -> None:
    """Show or synchronise PLAN.md."""
    project = _load_project(ctx)
    console = _console(ctx)
    if do_sync:
        result = sync_plan(project, lang)
        if as_json:
            _json_echo(result.as_dict())
            return
        action = "создан / created" if result.created else "обновлён / updated"
        console.print(f"[green]{action}:[/green] {escape(str(result.path))}")
        if not result.updated:
            console.print("Структура уже актуальна / structure is up to date.")
        return
    path = project.root / "PLAN.md"
    exists = path.is_file()
    if as_json:
        _json_echo({"path": str(path), "exists": exists})
        return
    console.print(f"PLAN.md: {escape(str(path))}")
    if exists:
        console.print("[green]есть / present[/green]")
    else:
        console.print("[yellow]нет / missing[/yellow] — запустите `skribisto plan --sync`.")


if __name__ == "__main__":
    main()
