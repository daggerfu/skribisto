"""Validation rules for a book project.

Every rule returns a :class:`CheckIssue`.  The CLI decides whether warnings
are fatal (``--strict``); the module itself only classifies them.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from skribisto.chapters import EXERCISE_RE, ChapterInfo, parse_chapter
from skribisto.config import Book
from skribisto.errors import ConfigError
from skribisto.project import Project, resolve_inside

SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}
IMPORT_PLACEHOLDER_RE = re.compile(r"<!--\s*import:unsupported\b", re.IGNORECASE)
REMOTE_RE = re.compile(r"^(?:[a-z]+:|//|#)", re.IGNORECASE)


@dataclass(slots=True)
class CheckIssue:
    severity: str
    path: str
    message: str
    rule: str = ""

    def as_dict(self) -> dict[str, str]:
        return {
            "severity": self.severity,
            "path": self.path,
            "message": self.message,
            "rule": self.rule,
        }

    def format(self) -> str:
        label = {"error": "ERROR", "warning": "WARN", "info": "INFO"}.get(
            self.severity, self.severity.upper()
        )
        location = f"{self.path}: " if self.path else ""
        return f"{label:<5} {location}{self.message}"


@dataclass(slots=True)
class CheckReport:
    issues: list[CheckIssue] = field(default_factory=list)
    strict: bool = False

    @property
    def errors(self) -> list[CheckIssue]:
        return [issue for issue in self.issues if issue.severity == "error"]

    @property
    def warnings(self) -> list[CheckIssue]:
        return [issue for issue in self.issues if issue.severity == "warning"]

    @property
    def infos(self) -> list[CheckIssue]:
        return [issue for issue in self.issues if issue.severity == "info"]

    @property
    def ok(self) -> bool:
        if self.errors:
            return False
        return not (self.strict and self.warnings)

    @property
    def summary(self) -> str:
        error_count = len(self.errors)
        warning_count = len(self.warnings)
        info_count = len(self.infos)
        parts = [f"{error_count} error{'s' if error_count != 1 else ''}",
                 f"{warning_count} warning{'s' if warning_count != 1 else ''}"]
        if info_count:
            parts.append(f"{info_count} info")
        return ", ".join(parts)

    def as_dict(self) -> dict[str, object]:
        return {
            "ok": self.ok,
            "strict": self.strict,
            "summary": self.summary,
            "errors": len(self.errors),
            "warnings": len(self.warnings),
            "infos": len(self.infos),
            "issues": [issue.as_dict() for issue in self.issues],
        }


def _add(report: CheckReport, severity: str, path: str, message: str, rule: str = "") -> None:
    report.issues.append(CheckIssue(severity, path, message, rule))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _check_import(project: Project, report: CheckReport) -> None:
    meta = project.book.import_meta
    if meta is None:
        return
    source: Path | None = None
    if meta.source:
        try:
            source = resolve_inside(project.root, meta.source)
        except ConfigError:
            # ``--no-keep-source`` may store an absolute path outside the
            # project.  It is still a valid traceability record.
            candidate = Path(meta.source).expanduser()
            source = candidate if candidate.is_absolute() else None
    if source is None or not source.is_file():
        _add(
            report,
            "warning",
            "book.yaml",
            f"import.source не найден / source not found: {meta.source}",
            "import.source",
        )
    elif meta.source_sha256:
        try:
            actual = _sha256(source)
        except OSError as exc:
            _add(report, "warning", meta.source, f"не удалось прочитать источник: {exc}", "import.sha256")
        else:
            if actual.lower() != meta.source_sha256.lower():
                _add(
                    report,
                    "warning",
                    meta.source,
                    "sha256 исходника не совпадает / source changed since import",
                    "import.sha256",
                )
    report_path = project.root / "import" / "report.md"
    if not report_path.is_file():
        _add(
            report,
            "info",
            "import/report.md",
            "блок import есть, а отчёт отсутствует / import report missing",
            "import.report",
        )


def _check_chapters(project: Project, report: CheckReport) -> list[ChapterInfo]:
    book = project.book
    seen_numbers: dict[str, str] = {}
    seen_files: dict[str, str] = {}
    for part in book.parts:
        for chapter in part.chapters:
            if chapter.number:
                previous = seen_numbers.get(chapter.number)
                if previous is not None:
                    _add(
                        report,
                        "error",
                        "book.yaml",
                        f"дубликат номера {chapter.number!r}: {previous} и {chapter.file}",
                        "chapter.number.duplicate",
                    )
                seen_numbers[chapter.number] = chapter.file
            previous_file = seen_files.get(chapter.file)
            if previous_file is not None:
                _add(
                    report,
                    "error",
                    "book.yaml",
                    f"дубликат файла {chapter.file!r}",
                    "chapter.file.duplicate",
                )
            seen_files[chapter.file] = chapter.title

    infos: list[ChapterInfo] = []
    for chapter in book.chapters:
        try:
            info = parse_chapter(project.root, chapter)
        except ConfigError as exc:
            _add(
                report,
                "error",
                chapter.file,
                f"путь выходит за корень проекта / path escapes project: {exc}",
                "chapter.file.traversal",
            )
            continue
        infos.append(info)
    for info in infos:
        chapter = info.chapter
        if not info.exists:
            _add(report, "error", chapter.file, "файл главы отсутствует / chapter file missing", "chapter.exists")
            continue

        if info.crlf:
            _add(report, "warning", chapter.file, "CRLF line endings", "chapter.crlf")
        if len(info.h1) > 1:
            _add(
                report,
                "error",
                chapter.file,
                f"больше одного H1 / more than one H1 ({len(info.h1)})",
                "chapter.h1.count",
            )
        elif not info.h1:
            _add(report, "warning", chapter.file, "нет H1 / no H1", "chapter.h1.missing")
        elif info.h1[0].strip() != chapter.title.strip():
            _add(
                report,
                "warning",
                chapter.file,
                f"H1 {info.h1[0]!r} не совпадает с title {chapter.title!r}",
                "chapter.h1.mismatch",
            )

        if not chapter.skip_exercises and not info.has_exercises:
            _add(
                report,
                "warning",
                chapter.file,
                "нет ## Упражнения / no exercises section",
                "chapter.exercises",
            )

        numeric = chapter.number.isdigit()
        for heading in info.h2:
            if EXERCISE_RE.match(f"## {heading}"):
                continue
            if numeric and not heading.startswith(f"{chapter.number}."):
                _add(
                    report,
                    "warning",
                    chapter.file,
                    f"H2 {heading!r} не начинается с {chapter.number}.",
                    "chapter.h2.prefix",
                )

        if chapter.target_words and info.words < int(chapter.target_words * 0.6):
            _add(
                report,
                "warning",
                chapter.file,
                f"{info.words} слов, цель {chapter.target_words} (< 60%)",
                "chapter.words.target",
            )
        if info.words < 500 and not chapter.skip_exercises:
            _add(
                report,
                "warning",
                chapter.file,
                f"{info.words} слов — короче 500",
                "chapter.words.min",
            )
        if info.todos:
            _add(
                report,
                "warning",
                chapter.file,
                f"TODO/placeholder: {info.todos}",
                "chapter.todo",
            )

        for include in info.includes:
            try:
                target = resolve_inside(project.root, include.path)
            except ConfigError:
                _add(
                    report,
                    "error",
                    chapter.file,
                    f"{include.kind} выходит за корень проекта / escapes project: {include.path}",
                    f"chapter.{include.kind}.traversal",
                )
                continue
            if not target.is_file():
                _add(
                    report,
                    "error",
                    chapter.file,
                    f"{include.kind} не найден / not found: {include.path}",
                    f"chapter.{include.kind}.missing",
                )

        for image in info.images:
            if REMOTE_RE.match(image):
                continue
            try:
                target = resolve_inside(project.root, image)
            except ConfigError:
                _add(
                    report,
                    "error",
                    chapter.file,
                    f"рисунок выходит за корень проекта / image escapes project: {image}",
                    "chapter.figure.traversal",
                )
                continue
            if not target.is_file():
                _add(
                    report,
                    "error",
                    chapter.file,
                    f"рисунок не найден / image not found: {image}",
                    "chapter.figure.missing",
                )

        if IMPORT_PLACEHOLDER_RE.search(info.text):
            _add(
                report,
                "warning",
                chapter.file,
                "placeholder import:unsupported — объект не сконвертирован",
                "chapter.import.placeholder",
            )
        if info.unknown_tags:
            tags = ", ".join(sorted(info.unknown_tags))
            _add(
                report,
                "warning",
                chapter.file,
                f"сырой HTML вне разрешённых блоков / unsupported tags: {tags}",
                "chapter.html.raw",
            )

    numbers = sorted(int(chapter.number) for chapter in book.chapters if chapter.number.isdigit())
    positive = [number for number in numbers if number > 0]
    if positive and positive != list(range(1, max(positive) + 1)):
        missing = sorted(set(range(1, max(positive) + 1)) - set(positive))
        if missing:
            _add(
                report,
                "warning",
                "book.yaml",
                f"пропуски в нумерации глав / numbering gaps: {missing}",
                "chapter.number.gaps",
            )

    chapters_dir = project.chapters_dir
    if chapters_dir.is_dir():
        listed = {Path(item.file) for item in book.chapters}
        for path in sorted(chapters_dir.rglob("*.md")):
            relative = path.relative_to(project.root)
            if relative not in listed:
                _add(
                    report,
                    "warning",
                    relative.as_posix(),
                    "файл не указан в book.yaml / file is not listed in book.yaml",
                    "chapter.unlisted",
                )
    return infos


def _check_artifacts(project: Project, report: CheckReport) -> None:
    try:
        theme = project.theme_path
    except ConfigError as exc:
        _add(
            report,
            "error",
            project.book.theme or "theme",
            f"тема выходит за корень проекта / theme escapes project: {exc}",
            "build.theme.traversal",
        )
        theme = None
    if theme and not theme.is_file():
        _add(
            report,
            "info",
            project.book.theme or "theme",
            "тема не найдена, используется встроенная / theme missing",
            "build.theme",
        )
    try:
        pdf = project.out_dir / f"{project.book.output}.pdf"
    except ConfigError as exc:
        _add(
            report,
            "error",
            project.book.build.out_dir,
            f"out_dir выходит за корень проекта / out_dir escapes project: {exc}",
            "build.out_dir.traversal",
        )
        return
    if pdf.is_file():
        newest = project.newest_source_mtime()
        if newest and pdf.stat().st_mtime < newest:
            _add(
                report,
                "info",
                project.rel(pdf),
                "PDF старше исходников / PDF is older than sources",
                "build.stale",
            )


def check_project(project: Project, strict: bool = False) -> CheckReport:
    report = CheckReport(strict=strict)
    _check_import(project, report)
    _check_chapters(project, report)
    _check_artifacts(project, report)
    report.issues.sort(key=lambda issue: (SEVERITY_ORDER.get(issue.severity, 9), issue.path, issue.message))
    return report


def check_book(book: Book, root: Path, strict: bool = False) -> CheckReport:
    """Convenience wrapper used by tests and ``adopt``."""
    from skribisto.project import Project

    return check_project(Project(root=root, manifest=root / "book.yaml", book=book), strict=strict)
