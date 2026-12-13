"""Tests for finding and running LaTeX engines, plus `doctor --latex`."""

from __future__ import annotations

from pathlib import Path

import pytest

from skribisto.doctor import run_doctor
from skribisto.errors import BuildError, LatexUnavailable
from skribisto.tex_engine import compile_pdf, find_engine


def test_find_engine_prefers_xelatex(monkeypatch: pytest.MonkeyPatch) -> None:
    paths = {
        "xelatex": "/usr/bin/xelatex",
        "lualatex": "/usr/bin/lualatex",
    }
    monkeypatch.setattr("skribisto.tex_engine.shutil.which", paths.get)

    assert find_engine() == ("xelatex", "/usr/bin/xelatex")
    assert find_engine("lualatex") == ("lualatex", "/usr/bin/lualatex")
    assert find_engine("tectonic") is None


def test_find_engine_falls_back_to_lualatex(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "skribisto.tex_engine.shutil.which",
        lambda name: "/usr/bin/lualatex" if name == "lualatex" else None,
    )

    assert find_engine() == ("lualatex", "/usr/bin/lualatex")


def test_compile_pdf_with_fake_engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    engine = tmp_path / "xelatex"
    engine.write_text("#!/bin/sh\nprintf 'fake pdf' > main.pdf\n", encoding="utf-8")
    engine.chmod(0o755)
    directory = tmp_path / "latex"
    directory.mkdir()
    (directory / "main.tex").write_text("\\documentclass{book}\n", encoding="utf-8")
    monkeypatch.setattr(
        "skribisto.tex_engine.shutil.which",
        lambda name: str(engine) if name == "xelatex" else None,
    )

    result = compile_pdf(directory)

    assert result.engine == "xelatex"
    assert result.pdf == directory.resolve() / "main.pdf"
    assert result.pdf.read_text(encoding="utf-8") == "fake pdf"


def test_compile_pdf_reports_log_tail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = tmp_path / "xelatex"
    engine.write_text(
        "#!/bin/sh\n"
        "printf '! Undefined control sequence.\\n' > main.log\n"
        "exit 1\n",
        encoding="utf-8",
    )
    engine.chmod(0o755)
    directory = tmp_path / "latex"
    directory.mkdir()
    (directory / "main.tex").write_text("\\documentclass{book}\n", encoding="utf-8")
    monkeypatch.setattr(
        "skribisto.tex_engine.shutil.which",
        lambda name: str(engine) if name == "xelatex" else None,
    )

    with pytest.raises(BuildError, match="Undefined control sequence"):
        compile_pdf(directory)


def test_compile_pdf_without_engine_is_clean(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    directory = tmp_path / "latex"
    directory.mkdir()
    (directory / "main.tex").write_text("\\documentclass{book}\n", encoding="utf-8")
    monkeypatch.setattr("skribisto.tex_engine.shutil.which", lambda name: None)

    with pytest.raises(LatexUnavailable, match="LaTeX-движок не найден"):
        compile_pdf(directory)


def test_doctor_latex_reports_missing_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("skribisto.doctor.shutil.which", lambda name: None)

    report = run_doctor(latex_only=True)

    item = next(item for item in report.items if item.name == "LaTeX PDF")
    assert item.status == "MISSING"
    assert "xelatex" in item.detail
    assert report.ok is False


def test_doctor_latex_reports_found_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "skribisto.doctor.shutil.which",
        lambda name: "/usr/bin/xelatex" if name == "xelatex" else None,
    )

    report = run_doctor(latex_only=True)

    item = next(item for item in report.items if item.name == "LaTeX PDF")
    assert item.status == "OK"
    assert "xelatex" in item.detail


def test_tectonic_is_compiled_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    engine = tmp_path / "tectonic"
    engine.write_text(
        "#!/bin/sh\nprintf 'x' >> runs.txt\nprintf 'fake pdf' > main.pdf\n",
        encoding="utf-8",
    )
    engine.chmod(0o755)
    directory = tmp_path / "latex"
    directory.mkdir()
    (directory / "main.tex").write_text("\\documentclass{book}\n", encoding="utf-8")
    monkeypatch.setattr(
        "skribisto.tex_engine.shutil.which",
        lambda name: str(engine) if name == "tectonic" else None,
    )

    result = compile_pdf(directory, preferred="tectonic")

    assert result.engine == "tectonic"
    assert (directory / "runs.txt").read_text(encoding="utf-8") == "x"
