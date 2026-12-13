"""Project discovery and paths."""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from skribisto.config import Book, Chapter, Part, load_book
from skribisto.errors import ConfigError, ProjectNotFound

MANIFEST = "book.yaml"


def find_manifest(start: Path | str | None = None) -> Path:
    """Walk upwards from *start* looking for ``book.yaml``."""
    env = os.environ.get("SKRIBISTO_PROJECT")
    current = Path(env).expanduser() if env else Path(start or Path.cwd())
    current = current.resolve()
    if current.is_file():
        return current
    for candidate in (current, *current.parents):
        manifest = candidate / MANIFEST
        if manifest.is_file():
            return manifest
    raise ProjectNotFound(
        "book.yaml не найден / no book.yaml found. "
        "Запустите из каталога книги или укажите --project PATH."
    )


def resolve_inside(root: Path, relative: str | Path) -> Path:
    """Resolve *relative* against *root* and reject path traversal."""
    root = root.resolve()
    raw = Path(relative)
    candidate = (root / raw).resolve() if not raw.is_absolute() else raw.resolve()
    if candidate != root and root not in candidate.parents:
        raise ConfigError(
            f"Путь выходит за пределы проекта / path escapes project root: {relative}"
        )
    return candidate


@dataclass(slots=True)
class Project:
    root: Path
    manifest: Path
    book: Book

    @classmethod
    def load(cls, start: Path | str | None = None, explicit: Path | str | None = None) -> Project:
        if explicit:
            target = Path(explicit).expanduser()
            if target.is_dir():
                manifest = target / MANIFEST
                if not manifest.is_file():
                    raise ProjectNotFound(f"Нет {MANIFEST} в / no manifest in {target}")
            else:
                manifest = target
        else:
            manifest = find_manifest(start)
        manifest = manifest.resolve()
        return cls(root=manifest.parent, manifest=manifest, book=load_book(manifest))

    @property
    def out_dir(self) -> Path:
        return resolve_inside(self.root, self.book.build.out_dir)

    @property
    def theme_path(self) -> Path | None:
        if not self.book.theme:
            return None
        return resolve_inside(self.root, self.book.theme)

    @property
    def chapters_dir(self) -> Path:
        for name in ("chapters", "src"):
            candidate = self.root / name
            if candidate.is_dir():
                return candidate
        return self.root / "chapters"

    def iter_chapters(self) -> Iterator[tuple[Part, Chapter]]:
        for part in self.book.parts:
            for chapter in part.chapters:
                yield part, chapter

    def chapter_path(self, chapter: Chapter) -> Path:
        return resolve_inside(self.root, chapter.file)

    def rel(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return path.as_posix()

    def source_files(self) -> list[Path]:
        """Files whose change should trigger ``--watch`` rebuilds."""
        files: list[Path] = [self.manifest]
        theme = self.theme_path
        if theme and theme.is_file():
            files.append(theme)
        for _, chapter in self.iter_chapters():
            path = self.chapter_path(chapter)
            if path.is_file():
                files.append(path)
        for name in ("assets", "figures", "data", "code", "theme"):
            folder = self.root / name
            if folder.is_dir():
                files.extend(path for path in folder.rglob("*") if path.is_file())
        return files

    def newest_source_mtime(self) -> float:
        mtimes = [path.stat().st_mtime for path in self.source_files() if path.is_file()]
        return max(mtimes, default=0.0)


def default_project(explicit: Path | str | None = None) -> Project:
    return Project.load(explicit=explicit)
