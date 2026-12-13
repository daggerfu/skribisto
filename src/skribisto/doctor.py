"""Environment diagnostics.

The module imports optional dependencies lazily so that ``skribisto doctor``
works even when TeX, Pandoc, LibreOffice, or WeasyPrint are missing.
"""

from __future__ import annotations

import importlib.util
import platform
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from skribisto import __version__

LATEX_PACKAGES = (
    "fontspec.sty",
    "polyglossia.sty",
    "xcolor.sty",
    "geometry.sty",
    "graphicx.sty",
    "booktabs.sty",
    "longtable.sty",
    "enumitem.sty",
    "caption.sty",
    "tcolorbox.sty",
    "fvextra.sty",
    "tocloft.sty",
    "titlesec.sty",
    "fancyhdr.sty",
    "amsmath.sty",
    "hyperref.sty",
)


@dataclass(slots=True)
class CheckItem:
    name: str
    status: str
    detail: str = ""
    hint: str = ""

    def as_dict(self) -> dict[str, str]:
        return {
            "name": self.name,
            "status": self.status,
            "detail": self.detail,
            "hint": self.hint,
        }


@dataclass(slots=True)
class DoctorReport:
    items: list[CheckItem] = field(default_factory=list)
    hints: list[str] = field(default_factory=list)

    def add(self, name: str, status: str, detail: str = "", hint: str = "") -> None:
        self.items.append(CheckItem(name, status, detail, hint))

    @property
    def ok(self) -> bool:
        return all(item.status != "MISSING" for item in self.items)

    def as_dict(self) -> dict[str, object]:
        return {
            "ok": self.ok,
            "python": sys.version.split()[0],
            "skribisto": __version__,
            "items": [item.as_dict() for item in self.items],
            "hints": self.hints,
        }


def _version(module: str) -> str:
    try:
        from importlib.metadata import version

        return version(module)
    except Exception:
        return ""


def _check_python(report: DoctorReport) -> None:
    major, minor = sys.version_info[:2]
    status = "OK" if (major, minor) >= (3, 11) else "MISSING"
    report.add(
        "Python",
        status,
        f"{platform.python_version()} (skribisto {__version__})",
        "Требуется Python >= 3.11 / Python >= 3.11 is required" if status != "OK" else "",
    )


def _check_weasyprint(report: DoctorReport) -> None:
    try:
        import weasyprint  # noqa: F401

        detail = f"weasyprint {_version('weasyprint')}"
        try:
            from weasyprint import HTML  # noqa: F401

            report.add("WeasyPrint PDF", "OK", detail)
        except Exception as exc:
            report.add(
                "WeasyPrint PDF",
                "MISSING",
                f"import failed: {exc}",
                "Установите Pango/Cairo: brew install pango libffi (macOS) "
                "или sudo apt install libpango-1.0-0 libpangoft2-1.0-0 (Debian/Ubuntu).",
            )
    except Exception as exc:
        report.add(
            "WeasyPrint PDF",
            "MISSING",
            f"weasyprint not installed: {exc}",
            "pip install weasyprint; затем системные Pango/Cairo.",
        )


def _check_fonts(report: DoctorReport) -> None:
    names: set[str] = set()
    try:
        from matplotlib import font_manager

        names = {entry.name for entry in font_manager.fontManager.ttflist}
    except Exception:
        pass
    if not names and shutil.which("fc-list"):
        try:
            output = subprocess.run(
                ["fc-list", ":", "family"],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            ).stdout
            names = {line.split(",")[0].strip() for line in output.splitlines() if line.strip()}
        except (OSError, subprocess.SubprocessError):
            names = set()
    wanted = ("Liberation Serif", "Liberation Sans", "Liberation Mono")
    found = [name for name in wanted if name in names]
    if len(found) == len(wanted):
        report.add("Fonts", "OK", ", ".join(wanted))
    elif found:
        missing = [name for name in wanted if name not in names]
        report.add(
            "Fonts",
            "WARN",
            f"found {', '.join(found)}; missing {', '.join(missing)}",
            "Установите Liberation fonts или задайте свои в book.yaml: fonts.main/sans/mono.",
        )
    else:
        report.add(
            "Fonts",
            "WARN",
            "Liberation fonts not detected",
            "macOS: brew install --cask font-liberation; Debian: apt install fonts-liberation.",
        )


def _pandoc_version() -> str:
    if shutil.which("pandoc"):
        try:
            output = subprocess.run(
                ["pandoc", "--version"],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            ).stdout
            return output.splitlines()[0] if output else "pandoc"
        except (OSError, subprocess.SubprocessError):
            return "pandoc"
    return ""


def _check_pandoc(report: DoctorReport) -> None:
    system = _pandoc_version()
    pypandoc = _version("pypandoc")
    if pypandoc:
        report.add("Pandoc", "OK", f"pypandoc {pypandoc}" + (f"; {system}" if system else ""))
    elif system:
        report.add("Pandoc", "OK", system)
    else:
        report.add(
            "Pandoc",
            "MISSING",
            "pandoc not found",
            "Установите pypandoc-binary (extra [import]/[latex]) или системный pandoc: "
            "brew install pandoc / apt install pandoc.",
        )


def _check_python_docx(report: DoctorReport) -> None:
    try:
        import docx  # noqa: F401

        report.add("DOCX fallback", "OK", f"python-docx {_version('python-docx') or 'installed'}")
    except Exception as exc:
        report.add(
            "DOCX fallback",
            "MISSING",
            f"python-docx not installed: {exc}",
            "pip install python-docx (входит в основные зависимости Skribisto).",
        )


def _check_soffice(report: DoctorReport) -> None:
    path = shutil.which("soffice") or shutil.which("libreoffice")
    if path:
        report.add("DOC import", "OK", path)
    else:
        report.add(
            "DOC import",
            "MISSING",
            "LibreOffice soffice not found",
            "Нужен только для старого .doc: brew install --cask libreoffice "
            "или apt install libreoffice-writer. .docx работает без него.",
        )


def _check_latex(report: DoctorReport) -> None:
    engines = []
    for name in ("xelatex", "lualatex", "tectonic"):
        path = shutil.which(name)
        if path:
            engines.append((name, path))
    if engines:
        report.add("LaTeX PDF", "OK", ", ".join(name for name, _ in engines))
    else:
        report.add(
            "LaTeX PDF",
            "MISSING",
            "xelatex/lualatex/tectonic not found",
            "Установите TeX Live/MacTeX: texlive-xetex texlive-lang-cyrillic "
            "texlive-latex-extra, или tectonic.",
        )
    kpsewhich = shutil.which("kpsewhich")
    if not kpsewhich:
        report.add(
            "LaTeX packages",
            "MISSING",
            "kpsewhich not found",
            "kpsewhich входит в TeX Live; проверка пакетов недоступна.",
        )
        return
    missing: list[str] = []
    for package in LATEX_PACKAGES:
        result = subprocess.run(
            [kpsewhich, package],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        if not result.stdout.strip():
            missing.append(package)
    if missing:
        report.add(
            "LaTeX packages",
            "WARN",
            f"missing: {', '.join(missing)}",
            "Установите texlive-latex-extra и texlive-lang-cyrillic.",
        )
    else:
        report.add("LaTeX packages", "OK", f"{len(LATEX_PACKAGES)} packages")


def _check_git(report: DoctorReport) -> None:
    path = shutil.which("git")
    if path:
        report.add("Git", "OK", path)
    else:
        report.add("Git", "WARN", "git not found", "git нужен только для init --git.")


def _check_write(report: DoctorReport, root: Path | None) -> None:
    target = root if root and root.is_dir() else Path(tempfile.gettempdir())
    try:
        target.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target, prefix=".skribisto-", delete=True):
            pass
        report.add("Write access", "OK", str(target))
    except OSError as exc:
        report.add(
            "Write access",
            "MISSING",
            f"cannot write to {target}: {exc}",
            "Проверьте права на каталог проекта и out/.",
        )


def os_hints() -> list[str]:
    system = platform.system()
    if system == "Darwin":
        return [
            "macOS: brew install pango libffi pandoc",
            "macOS .doc: brew install --cask libreoffice",
            "macOS TeX: MacTeX, затем skribisto doctor --latex",
        ]
    if system == "Linux":
        return [
            "Debian/Ubuntu: sudo apt install libpango-1.0-0 libpangoft2-1.0-0 "
            "libharfbuzz0b libffi-dev pandoc",
            "Debian/Ubuntu .doc: sudo apt install libreoffice-writer",
            "Debian/Ubuntu TeX: sudo apt install texlive-xetex texlive-lang-cyrillic "
            "texlive-latex-extra",
        ]
    return [
        "Установите Pango/Cairo для WeasyPrint, Pandoc, LibreOffice (для .doc) "
        "и TeX Live (опционально)."
    ]


def run_doctor(
    root: Path | None = None,
    *,
    latex_only: bool = False,
    import_only: bool = False,
) -> DoctorReport:
    report = DoctorReport()
    if not latex_only and not import_only:
        _check_python(report)
        _check_weasyprint(report)
        _check_fonts(report)
        _check_pandoc(report)
        _check_python_docx(report)
        _check_soffice(report)
        _check_latex(report)
        _check_git(report)
        _check_write(report, root)
    elif latex_only:
        _check_latex(report)
        _check_write(report, root)
    else:
        _check_pandoc(report)
        _check_python_docx(report)
        _check_soffice(report)
        _check_write(report, root)
    report.hints = os_hints()
    return report
