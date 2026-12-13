"""Converting legacy ``.doc`` files through LibreOffice."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from skribisto.errors import BuildError


def find_soffice() -> str | None:
    for name in ("soffice", "libreoffice"):
        path = shutil.which(name)
        if path:
            return path
    return None


def convert_doc_to_docx(
    source: Path,
    out_dir: Path,
    *,
    timeout: int = 240,
) -> Path:
    """Convert ``source`` to ``.docx`` inside *out_dir*.

    The original file is opened read-only by LibreOffice and is never
    modified.  Returns the generated ``.docx`` path.
    """
    soffice = find_soffice()
    if soffice is None:
        raise BuildError(
            "Для .doc нужен LibreOffice / LibreOffice is required for .doc. "
            "Установите soffice (macOS: brew install --cask libreoffice; "
            "Debian/Ubuntu: sudo apt install libreoffice-writer) "
            "или сконвертируйте файл в .docx вручную. Проверка: "
            "`skribisto doctor --import`."
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    command = [
        soffice,
        "--headless",
        "--norestore",
        "--convert-to",
        "docx",
        "--outdir",
        str(out_dir),
        str(source),
    ]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise BuildError(f"Не удалось запустить LibreOffice / soffice failed: {exc}") from exc
    target = out_dir / f"{source.stem}.docx"
    if completed.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
        detail = (completed.stderr or completed.stdout or "").strip()[-2000:]
        raise BuildError(
            "LibreOffice не смог конвертировать .doc / soffice conversion failed.\n"
            f"{detail}"
        )
    return target


__all__ = ["convert_doc_to_docx", "find_soffice"]
