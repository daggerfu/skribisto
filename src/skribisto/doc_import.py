"""High-level DOC/DOCX import: convert, split, scaffold, report."""

from __future__ import annotations

import hashlib
import re
import shlex
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from skribisto.chapters import count_words
from skribisto.config import dump_yaml
from skribisto.errors import BuildError, ConfigError
from skribisto.i18n import normalize_lang
from skribisto.importers.doc import convert_doc_to_docx
from skribisto.importers.docx import (
    Conversion,
    convert_with_pandoc,
    convert_with_python_docx,
    load_style_map,
)
from skribisto.importers.split import split_markdown
from skribisto.numbering import chapter_filename
from skribisto.project import Project
from skribisto.scaffold import ChapterSpec, init_project, today_text
from skribisto.templating import preset_names, render

INTRO_RE = re.compile(
    r"^\s*(введение|предисловие|introduction|preface|foreword|prologue|пролог)\b",
    re.IGNORECASE,
)
HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
FENCE_RE = re.compile(r"^(```|~~~)")
NUMBERED_HEADING_RE = re.compile(r"^(\d+)(?:\.(\d+))?[.)]?\s+")
REMOTE_RE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//)", re.IGNORECASE)
HTML_SRC_RE = re.compile(r"(\bsrc\s*=\s*[\"'])([^\"']+)([\"'])", re.IGNORECASE)
MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")
MD_IMAGE_ATTR_RE = re.compile(r"(!\[[^\]]*\]\([^)]+\))\{[^}]*\}")
PAGEBREAK_MARKERS = (
    "<!-- skribisto:pagebreak -->",
    "<!-- pagebreak -->",
    "<!-- page-break -->",
    "\\newpage",
    "\\pagebreak",
)


@dataclass(slots=True)
class ImportResult:
    target: Path
    chapters: list[ChapterSpec] = field(default_factory=list)
    images: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    engine: str = ""
    source_sha256: str = ""
    tex_out: Path | None = None
    dry_run: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "target": str(self.target),
            "engine": self.engine,
            "source_sha256": self.source_sha256,
            "chapters": [
                {
                    "file": f"chapters/{item.file}",
                    "number": item.number,
                    "title": item.title,
                    "part": item.part,
                    "words": item.words,
                    "target_words": item.target_words,
                }
                for item in self.chapters
            ],
            "images": self.images,
            "warnings": self.warnings,
            "tex_out": str(self.tex_out) if self.tex_out else None,
            "dry_run": self.dry_run,
        }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _detect_lang(text: str) -> str:
    cyrillic = len(re.findall(r"[А-Яа-яЁё]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if cyrillic == 0 and latin == 0:
        return "ru"
    return "ru" if cyrillic >= latin else "en"


def _prettify_stem(stem: str) -> str:
    value = re.sub(r"[_-]+", " ", stem).strip()
    value = re.sub(r"\s+", " ", value)
    return value[:1].upper() + value[1:] if value else stem


def _guess_title(source: Path) -> str:
    if source.suffix.lower() == ".docx":
        try:
            from docx import Document

            document = Document(str(source))
            title = (document.core_properties.title or "").strip()
            author = (document.core_properties.author or "").strip()
            if title:
                return title
            if author:
                return _prettify_stem(source.stem)
        except Exception:
            pass
    return _prettify_stem(source.stem)


def _guess_author(source: Path) -> str | None:
    if source.suffix.lower() != ".docx":
        return None
    try:
        from docx import Document

        author = (Document(str(source)).core_properties.author or "").strip()
        return author or None
    except Exception:
        return None


def _sanitize_title(title: str, fallback: str) -> str:
    value = re.sub(r"[*_`#>\[\]]+", "", title or "").strip()
    value = re.sub(r"\s+", " ", value)
    return value or fallback


def _description(body: str) -> str | None:
    for line in body.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", "|", ">", "!", "```", "<!--")):
            continue
        value = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", stripped)
        value = re.sub(r"\\([\\`*_{}\[\]()#+|<>~-])", r"\1", value)
        value = re.sub(r"[*_`]+", "", value)
        value = re.sub(r"<[^>]+>", "", value)
        value = re.sub(r"\s+", " ", value).strip()
        if value:
            return value[:180]
    return None


def _resolve_media(
    reference: str,
    *,
    media_root: Path | None,
    source_dir: Path,
) -> Path | None:
    reference = reference.strip().strip("<>")
    if not reference or REMOTE_RE.match(reference) or reference.startswith("data:"):
        return None
    raw = Path(reference)
    candidates: list[Path] = []
    if raw.is_absolute():
        candidates.append(raw)
    else:
        if media_root is not None:
            candidates.extend(
                [
                    media_root / raw,
                    media_root / "media" / raw,
                ]
            )
        candidates.extend([source_dir / raw, Path.cwd() / raw])
    for candidate in candidates:
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    if media_root is not None:
        try:
            for candidate in media_root.rglob(raw.name):
                if candidate.is_file():
                    return candidate
        except OSError:
            pass
    return None


def _copy_plan_for_image(
    reference: str,
    *,
    chapter_stem: str,
    chapter_counter: list[int],
    images_base: Path,
    media_root: Path | None,
    source_dir: Path,
    pending: dict[Path, str],
    warnings: list[str],
) -> str | None:
    resolved = _resolve_media(reference, media_root=media_root, source_dir=source_dir)
    if resolved is None:
        warnings.append(f"Изображение не найдено / image not found: {reference}")
        return None
    key = resolved.resolve()
    existing = pending.get(key)
    if existing:
        return existing
    suffix = resolved.suffix.lower() or ".png"
    name = f"image-{chapter_counter[0]:02d}{suffix}"
    chapter_counter[0] += 1
    relative = (images_base / chapter_stem / name).as_posix()
    pending[key] = relative
    return relative


def _rewrite_images(
    body: str,
    *,
    chapter_stem: str,
    images_base: Path,
    media_root: Path | None,
    source_dir: Path,
    pending: dict[Path, str],
    warnings: list[str],
) -> str:
    counter = [1]
    lines: list[str] = []
    in_fence = False

    for line in body.splitlines():
        if FENCE_RE.match(line.strip()):
            in_fence = not in_fence
            lines.append(line)
            continue
        if in_fence:
            lines.append(line)
            continue

        def markdown_image(match: re.Match[str]) -> str:
            alt = match.group(1)
            reference = match.group(2)
            if REMOTE_RE.match(reference) or reference.startswith("data:"):
                return match.group(0)
            relative = _copy_plan_for_image(
                reference,
                chapter_stem=chapter_stem,
                chapter_counter=counter,
                images_base=images_base,
                media_root=media_root,
                source_dir=source_dir,
                pending=pending,
                warnings=warnings,
            )
            if relative is None:
                return f"<!-- import:unsupported image: {reference} -->"
            return f"![{alt}]({relative})"

        def html_src(match: re.Match[str]) -> str:
            reference = match.group(2)
            if REMOTE_RE.match(reference) or reference.startswith("data:"):
                return match.group(0)
            relative = _copy_plan_for_image(
                reference,
                chapter_stem=chapter_stem,
                chapter_counter=counter,
                images_base=images_base,
                media_root=media_root,
                source_dir=source_dir,
                pending=pending,
                warnings=warnings,
            )
            if relative is None:
                return match.group(0)
            return f"{match.group(1)}{relative}{match.group(3)}"

        line = MD_IMAGE_RE.sub(markdown_image, line)
        line = HTML_SRC_RE.sub(html_src, line)
        lines.append(line)

    text = "\n".join(lines)
    return MD_IMAGE_ATTR_RE.sub(r"\1", text)


def _number_sections(body: str, number: str) -> str:
    prefix = number or "1"
    lines: list[str] = []
    in_fence = False
    section = 0
    for line in body.splitlines():
        if FENCE_RE.match(line.strip()):
            in_fence = not in_fence
            lines.append(line)
            continue
        match = None if in_fence else re.match(r"^##[ \t]+(.+?)[ \t]*#*[ \t]*$", line)
        if match:
            title = match.group(1).strip()
            numbered = NUMBERED_HEADING_RE.match(title)
            if numbered and numbered.group(2) is not None and numbered.group(1) == prefix:
                section = max(section, int(numbered.group(2)))
            else:
                section += 1
                line = f"## {prefix}.{section} {title}"
        lines.append(line)
    return "\n".join(lines)


def _normalize_body(body: str, number: str) -> str:
    body = body.replace("\r\n", "\n").replace("\r", "\n")
    for marker in PAGEBREAK_MARKERS:
        body = body.replace(marker, "")
    lines: list[str] = []
    in_fence = False
    for line in body.splitlines():
        if FENCE_RE.match(line.strip()):
            in_fence = not in_fence
            lines.append(line)
            continue
        if not in_fence and re.match(r"^#[ \t]+", line):
            # The chapter title is written from book.yaml; drop stray H1s.
            continue
        lines.append(line)
    body = "\n".join(lines).strip()
    body = _number_sections(body, number)
    return re.sub(r"\n{4,}", "\n\n\n", body).strip()


def _convert(
    source: Path,
    *,
    engine: str,
    style_map: dict[str, dict[str, Any]],
    workdir: Path,
) -> Conversion:
    media_dir = workdir / "media"
    if engine == "python-docx":
        return convert_with_python_docx(source, media_dir, style_map)
    if engine in ("pandoc", "pypandoc"):
        return convert_with_pandoc(source, media_dir)
    # auto
    try:
        return convert_with_pandoc(source, media_dir)
    except BuildError as exc:
        conversion = convert_with_python_docx(source, media_dir, style_map)
        conversion.warnings.insert(
            0,
            "Pandoc недоступен, использован python-docx / "
            f"pandoc unavailable, used python-docx: {exc}",
        )
        return conversion


def import_document(
    source: Path,
    target: Path,
    *,
    title: str | None = None,
    subtitle: str | None = None,
    author: str | None = None,
    lang: str | None = None,
    preset: str | None = None,
    date_text: str | None = None,
    format: str = "markdown",
    split: str = "auto",
    chapter_level: int = 1,
    part_level: int = 0,
    split_regex: str | None = None,
    min_words: int = 50,
    images: str = "figures/imported",
    keep_source: bool = True,
    style_map_path: Path | None = None,
    engine: str = "auto",
    git: bool = True,
    force: bool = False,
    dry_run: bool = False,
) -> ImportResult:
    source = source.expanduser().resolve()
    target = target.expanduser().resolve()
    if not source.is_file():
        raise ConfigError(f"Файл не найден / file not found: {source}")
    suffix = source.suffix.lower()
    if suffix not in (".docx", ".doc"):
        raise ConfigError(
            "Поддерживаются .docx и .doc / supported formats are .docx and .doc: "
            f"{source.name}"
        )
    if engine not in ("auto", "pandoc", "pypandoc", "python-docx", "libreoffice"):
        raise ConfigError(f"Неизвестный движок / unknown engine: {engine}")
    if preset is not None and preset not in preset_names():
        raise ConfigError(
            f"Неизвестный пресет / unknown preset: {preset}. "
            f"Доступны: {', '.join(preset_names())}"
        )
    if format not in ("markdown", "tex"):
        raise ConfigError(f"Неизвестный формат / unknown format: {format}")

    images_base = Path(images)
    if images_base.is_absolute():
        try:
            images_base = images_base.relative_to(target)
        except ValueError as exc:
            raise ConfigError(
                "Каталог изображений должен быть внутри проекта / "
                f"images directory must stay inside the project: {images}"
            ) from exc
    if not images_base.parts:
        images_base = Path("figures") / "imported"

    style_map = load_style_map(style_map_path)
    source_sha256 = sha256_file(source)
    warnings: list[str] = []
    pending: dict[Path, str] = {}

    with tempfile.TemporaryDirectory(prefix="skribisto-import-") as temporary:
        workdir = Path(temporary)
        docx_path = source
        if suffix == ".doc":
            if engine in ("pandoc", "pypandoc", "python-docx"):
                raise ConfigError(
                    f"Для .doc используйте --engine libreoffice (получено {engine}). "
                    "Другие движки работают только с .docx."
                )
            docx_path = convert_doc_to_docx(source, workdir / "source")
        elif engine == "libreoffice":
            docx_path = convert_doc_to_docx(source, workdir / "source")

        conversion = _convert(
            docx_path,
            engine="auto" if engine == "libreoffice" else engine,
            style_map=style_map,
            workdir=workdir,
        )
        warnings.extend(conversion.warnings)

        effective_lang = normalize_lang(lang) if lang else _detect_lang(conversion.markdown)
        default_part = "Книга" if effective_lang == "ru" else "Book"
        default_title = _prettify_stem(source.stem)
        try:
            split_result = split_markdown(
                conversion.markdown,
                split=split,
                chapter_level=chapter_level,
                part_level=part_level,
                regex=split_regex,
                min_words=min_words,
                default_part=default_part,
                default_title=default_title,
            )
        except ValueError as exc:
            raise ConfigError(str(exc)) from exc
        warnings.extend(split_result.warnings)
        if not split_result.chapters:
            raise BuildError(
                "После разбиения не осталось глав / no chapters after splitting"
            )

        specs: list[ChapterSpec] = []
        used_files: set[str] = set()
        numeric = 0
        for index, raw in enumerate(split_result.chapters, start=1):
            raw = raw.finalize()
            fallback_title = (
                f"Глава {index}" if effective_lang == "ru" else f"Chapter {index}"
            )
            chapter_title = _sanitize_title(raw.title, fallback_title)
            is_intro = index == 1 and bool(INTRO_RE.search(chapter_title))
            if is_intro:
                number = "0"
                role = "intro"
            else:
                numeric += 1
                number = str(numeric)
                role = "chapter"
            part = raw.part.strip() if raw.part else default_part
            if is_intro and part == default_part:
                part = "Введение" if effective_lang == "ru" else "Introduction"
            file_name = chapter_filename(number, chapter_title, used_files)
            used_files.add(file_name)
            body = _normalize_body(raw.markdown, number)
            body = _rewrite_images(
                body,
                chapter_stem=Path(file_name).stem,
                images_base=images_base,
                media_root=conversion.media_root,
                source_dir=docx_path.parent,
                pending=pending,
                warnings=warnings,
            )
            markdown = f"# {chapter_title}\n\n{body}\n" if body else f"# {chapter_title}\n"
            words = count_words(markdown)
            specs.append(
                ChapterSpec(
                    title=chapter_title,
                    number=number,
                    part=part,
                    role=role,
                    target_words=max(1, int(round(words * 1.1))),
                    skip_exercises=True,
                    description=_description(body),
                    file=file_name,
                    markdown=markdown,
                    words=words,
                )
            )

        imported_at = (
            datetime.now(UTC)
            .replace(microsecond=0)
            .isoformat()
            .replace("+00:00", "Z")
        )
        stored_source = f"import/{source.name}" if keep_source else str(source)
        import_meta = {
            "source": stored_source,
            "source_sha256": source_sha256,
            "engine": conversion.engine,
            "imported_at": imported_at,
            "split": split_result.strategy,
            "format": format,
        }
        project_title = (title or _guess_title(source)).strip() or default_title
        project_author = author if author is not None else _guess_author(source)
        project_date = date_text or today_text(effective_lang)

        result = init_project(
            target,
            title=project_title,
            subtitle=subtitle,
            author=project_author,
            lang=effective_lang,
            preset=preset or "blank",
            date_text=project_date,
            pipeline="weasyprint",
            demo=False,
            git=git,
            force=force,
            dry_run=dry_run,
            chapter_specs=specs,
            import_meta=import_meta,
            preset_label=preset or "blank",
        )
        result.warnings.extend(warnings)

        if dry_run:
            return ImportResult(
                target=target,
                chapters=specs,
                images=sorted(pending.values()),
                warnings=warnings,
                engine=conversion.engine,
                source_sha256=source_sha256,
                dry_run=True,
            )

        copied_source = target / "import" / source.name
        if keep_source and source.resolve() != copied_source.resolve():
            copied_source.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, copied_source)

        for original, relative in pending.items():
            destination = target / relative
            if original.resolve() == destination.resolve():
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.copy2(original, destination)
            except OSError as exc:
                warnings.append(
                    f"Не удалось скопировать изображение / cannot copy image "
                    f"{original}: {exc}"
                )

        dump_yaml({"styles": style_map}, target / "import" / "style-map.yaml")
        report = render(
            "import/report.md.j2",
            source=stored_source,
            source_sha256=source_sha256,
            engine=conversion.engine,
            split=split_result.strategy,
            split_mode=split,
            chapter_level=chapter_level,
            part_level=part_level,
            split_regex_arg=shlex.quote(split_regex) if split_regex else "",
            min_words=min_words,
            images_arg=shlex.quote(images_base.as_posix()),
            engine_arg="pandoc" if engine == "pypandoc" else engine,
            keep_source=keep_source,
            format=format,
            imported_at=imported_at,
            chapters=[
                {
                    "file": f"chapters/{item.file}",
                    "title": item.title,
                    "words": item.words,
                    "part": item.part,
                }
                for item in specs
            ],
            images=sorted(pending.values()),
            warnings=warnings,
            source_original=shlex.quote(str(source)),
            target_arg=shlex.quote(str(target)),
        )
        (target / "import" / "report.md").write_text(
            report, encoding="utf-8", newline="\n"
        )

        tex_out: Path | None = None
        if format == "tex":
            from skribisto.latex_builder import build_latex

            project = Project.load(explicit=target)
            latex = build_latex(project)
            tex_out = latex.main_tex

        return ImportResult(
            target=target,
            chapters=specs,
            images=sorted(pending.values()),
            warnings=warnings,
            engine=conversion.engine,
            source_sha256=source_sha256,
            tex_out=tex_out,
        )


__all__ = ["ImportResult", "import_document", "sha256_file"]
