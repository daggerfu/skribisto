"""Finding and running a LaTeX engine."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from skribisto.errors import BuildError, LatexUnavailable

ENGINES = ("xelatex", "lualatex", "tectonic")


@dataclass(slots=True)
class CompileResult:
    engine: str
    pdf: Path
    log_tail: str = ""


def find_engine(preferred: str = "auto") -> tuple[str, str] | None:
    """Return ``(name, path)`` for the first available engine."""
    if preferred and preferred != "auto":
        path = shutil.which(preferred)
        return (preferred, path) if path else None
    for name in ENGINES:
        path = shutil.which(name)
        if path:
            return name, path
    return None


def _log_tail(directory: Path, limit: int = 40) -> str:
    log = directory / "main.log"
    if not log.is_file():
        return ""
    try:
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(lines[-limit:])


def compile_pdf(
    directory: Path,
    *,
    preferred: str = "auto",
    main: str = "main.tex",
    timeout: int = 300,
) -> CompileResult:
    """Compile ``main.tex`` and return the produced PDF."""
    found = find_engine(preferred)
    if found is None:
        raise LatexUnavailable(
            "LaTeX-движок не найден / LaTeX engine not found "
            f"({', '.join(ENGINES)}). Установите TeX или запустите "
            "`skribisto doctor --latex`."
        )
    name, path = found
    directory = directory.resolve()
    source = directory / main
    if not source.is_file():
        raise BuildError(f"Нет {main} / missing {main}: {directory}")
    if name == "tectonic":
        commands = [[path, "--keep-logs", main]]
    else:
        commands = [
            [path, "-interaction=nonstopmode", "-halt-on-error", main],
            [path, "-interaction=nonstopmode", "-halt-on-error", main],
        ]
    output = ""
    for command in commands:
        try:
            completed = subprocess.run(
                command,
                cwd=directory,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise BuildError(f"Не удалось запустить {name}: {exc}") from exc
        output = (completed.stdout or "") + (completed.stderr or "")
        if completed.returncode != 0:
            tail = _log_tail(directory) or "\n".join(output.splitlines()[-40:])
            raise BuildError(
                f"{name} завершился с ошибкой / {name} failed "
                f"(exit {completed.returncode}).\n{tail}"
            )
    pdf = directory / "main.pdf"
    if not pdf.is_file() or pdf.stat().st_size == 0:
        tail = _log_tail(directory) or "\n".join(output.splitlines()[-40:])
        raise BuildError(f"{name} не создал PDF / no PDF produced.\n{tail}")
    return CompileResult(engine=name, pdf=pdf, log_tail=_log_tail(directory))
