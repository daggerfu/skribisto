"""Tests for the optional LaTeX export (M4)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from skribisto.cli import main
from skribisto.errors import BuildError
from skribisto.latex_builder import (
    _fallback_convert,
    _highlight_args,
    _inline,
    build_latex,
    convert_markdown,
    tex_escape,
)
from skribisto.project import Project
from skribisto.scaffold import ChapterSpec, init_project
from skribisto.tex_engine import compile_pdf, find_engine


def _force_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "skribisto.latex_builder.convert_markdown",
        lambda text, **kwargs: (_fallback_convert(text), "fallback"),
    )


def test_tex_escape_covers_special_characters() -> None:
    value = tex_escape(r"100% & #1 _x_ {y} ~ ^ \ end")

    assert value == (
        r"100\% \& \#1 \_x\_ \{y\} \textasciitilde{} "
        r"\textasciicircum{} \textbackslash{} end"
    )


def test_inline_protects_math_code_and_links() -> None:
    value = _inline(
        r"100% & _x_ и $x^2$ и `a_b` и **жирный** и *курсив* "
        r"и [ссылка](https://example.com/a_b%20c) ![img](foo.png)"
    )

    assert r"100\% \& \_x\_" in value
    assert "$x^2$" in value
    assert r"\texttt{a\_b}" in value
    assert r"\textbf{жирный}" in value
    assert r"\emph{курсив}" in value
    assert r"\href{https://example.com/a\_b\%20c}{ссылка}" in value
    assert "img" not in value


def test_fallback_converter_handles_contract_blocks() -> None:
    markdown = (
        "## 1.1 Раздел\n\n"
        "**Жирный** и *курсив* и `код` и $x^2$ и 100%.\n\n"
        "- один\n"
        "- два\n\n"
        "1. первый\n"
        "2. второй\n\n"
        "> Важная мысль.\n\n"
        "| Ключ | Значение |\n"
        "|---|---:|\n"
        "| A | 1 |\n\n"
        "![Рис. 1](figures/a.png)\n\n"
        "```python\nprint('ok')\n```\n"
    )

    tex = _fallback_convert(markdown)

    assert r"\section*{1.1 Раздел}" in tex
    assert r"\textbf{Жирный}" in tex
    assert r"\emph{курсив}" in tex
    assert r"\texttt{код}" in tex
    assert "$x^2$" in tex
    assert r"100\%" in tex
    assert tex.count(r"\begin{itemize}") == 1
    assert tex.count(r"\item ") == 4
    assert r"\begin{enumerate}" in tex
    assert r"\begin{quote}" in tex
    assert r"\begin{longtable}{lr}" in tex
    assert r"A & 1 \\" in tex
    assert r"\includegraphics" in tex
    assert r"\caption{Рис. 1}" in tex
    assert r"\begin{verbatim}" in tex
    assert "print('ok')" in tex


def test_build_latex_writes_complete_tree(
    demo_copy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _force_fallback(monkeypatch)
    project = Project.load(explicit=demo_copy)

    result = build_latex(project)

    assert result.converter == "fallback"
    assert result.main_tex == demo_copy.resolve() / "out" / "latex" / "main.tex"
    assert (result.out_dir / "preamble.tex").is_file()
    assert (result.out_dir / "pygments.tex").is_file()
    assert len(result.chapters) == 3
    assert {item.chapter.file for item in result.chapters} == {
        "chapters/00-preface.md",
        "chapters/01-decision-model.md",
        "chapters/02-practice.md",
    }

    main_tex = result.main_tex.read_text(encoding="utf-8")
    assert r"\input{preamble}" in main_tex
    assert r"\begin{document}" in main_tex
    assert r"\tableofcontents" in main_tex
    assert r"\mainmatter" in main_tex
    assert r"\part{I. Основы}" in main_tex
    assert r"\skribistochapter{1}{Решение как модель}" in main_tex
    assert r"\input{chapters/01-decision-model}" in main_tex
    assert r"\setcounter{chapter}{0}" in main_tex

    preamble = (result.out_dir / "preamble.tex").read_text(encoding="utf-8")
    assert r"\IfFontExistsTF{Liberation Serif}" in preamble
    assert r"\IfFontExistsTF{Liberation Sans}" in preamble
    assert r"\IfFontExistsTF{Liberation Mono}" in preamble
    assert r"\setdefaultlanguage{russian}" in preamble
    assert r"\setotherlanguage{english}" in preamble
    assert project.root.resolve().as_posix() in preamble
    assert r"\providecommand{\tightlist}" in preamble
    assert r"\providecommand{\pandocbounded}" in preamble

    chapter = (result.out_dir / "chapters" / "01-decision-model.tex").read_text(
        encoding="utf-8"
    )
    assert r"\section*{1.1 Альтернативы и признаки}" in chapter
    assert r"\begin{longtable}" in chapter
    assert r"\begin{skribistocallout}{Ловушка}" in chapter

    payload = result.as_dict()
    assert payload["converter"] == "fallback"
    assert payload["main_tex"] == str(result.main_tex)


def test_build_latex_uses_english_as_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "en-book"
    init_project(root, title="English book", lang="en", demo=True, git=False)
    _force_fallback(monkeypatch)
    project = Project.load(explicit=root)

    result = build_latex(project)

    preamble = (result.out_dir / "preamble.tex").read_text(encoding="utf-8")
    assert r"\setdefaultlanguage{english}" in preamble
    assert r"\setotherlanguage{russian}" in preamble


def test_build_latex_adds_font_fallbacks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "fonts"
    init_project(root, title="Fonts", demo=True, git=False)
    _force_fallback(monkeypatch)
    project = Project.load(explicit=root)
    project.book.fonts.main = "No Such Font"
    project.book.fonts.sans = ""
    project.book.fonts.mono = "No Such Mono"

    result = build_latex(project)

    preamble = (result.out_dir / "preamble.tex").read_text(encoding="utf-8")
    assert r"\IfFontExistsTF{No Such Font}" in preamble
    assert "DejaVu Serif" in preamble
    assert r"\IfFontExistsTF{DejaVu Sans}" in preamble
    assert r"\IfFontExistsTF{No Such Mono}" in preamble
    assert "DejaVu Sans Mono" in preamble


def test_build_latex_formula_cards_figures_and_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "figures"
    markdown = """# Формулы

<figure>
  <img src="figures/plot.png" alt="plot">
  <figcaption>Рис. 1.1. Проверка.</figcaption>
</figure>

:::formula Полезность
$$
U(x) = \\sum_i w_i f_i(x)
$$
Note: веса задаются экспертом.
:::
"""
    init_project(
        root,
        title="Формулы",
        chapter_specs=[
            ChapterSpec(
                title="Формулы",
                number="1",
                part="Книга",
                role="chapter",
                file="01-formulas.md",
                markdown=markdown,
            ),
            ChapterSpec(
                title="Вторая",
                number="2",
                part="Книга",
                role="chapter",
                file="02-second.md",
                markdown="# Вторая\n\nТекст.\n",
            ),
        ],
        git=False,
    )
    _force_fallback(monkeypatch)
    project = Project.load(explicit=root)

    result = build_latex(project, only="1")

    assert [item.chapter.number for item in result.chapters] == ["1"]
    chapter = (result.out_dir / "chapters" / "01-formulas.tex").read_text(
        encoding="utf-8"
    )
    assert r"\includegraphics[width=\linewidth]{\detokenize{figures/plot.png}}" in chapter
    assert r"\caption{Рис. 1.1. Проверка.}" in chapter
    assert r"\begin{skribistoformula}{Полезность}" in chapter
    assert r"U(x) = \sum_i w_i f_i(x)" in chapter
    assert "Note:" not in chapter


def test_build_latex_missing_chapter_is_clean_error(
    demo_copy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _force_fallback(monkeypatch)
    project = Project.load(explicit=demo_copy)

    with pytest.raises(BuildError, match="Глава не найдена"):
        build_latex(project, only="nope")


def test_highlight_flag_matches_pandoc_version() -> None:
    assert _highlight_args("3.9") == ["--syntax-highlighting=none"]
    assert _highlight_args("3.2.1") == ["--syntax-highlighting=none"]
    assert _highlight_args("3.1.3") == ["--no-highlight"]
    assert _highlight_args("2.19.2") == ["--no-highlight"]
    assert _highlight_args("") == ["--no-highlight"]


def test_convert_markdown_with_pypandoc() -> None:
    pytest.importorskip("pypandoc")
    tex, converter = convert_markdown(
        "# Заголовок\n\nТекст с формулой $x^2$.\n",
        converter="pypandoc",
    )

    assert converter == "pypandoc"
    assert "Заголовок" in tex
    assert "x^2" in tex


def test_tex_cli_json(demo_copy: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _force_fallback(monkeypatch)

    result = CliRunner().invoke(
        main,
        ["--no-color", "--project", str(demo_copy), "tex", "--json"],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["converter"] == "fallback"
    assert Path(payload["main_tex"]).is_file()
    assert len(payload["chapters"]) == 3


def test_tex_pdf_without_engine_is_clean_error(
    demo_copy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _force_fallback(monkeypatch)
    monkeypatch.setattr("skribisto.tex_engine.shutil.which", lambda name: None)

    result = CliRunner().invoke(
        main,
        ["--no-color", "--project", str(demo_copy), "tex", "--pdf"],
    )

    assert result.exit_code == 1
    assert "LaTeX" in result.output
    assert "Traceback" not in result.output


@pytest.mark.latex
def test_compile_demo_pdf_when_engine_available(demo_copy: Path) -> None:
    if find_engine() is None:
        pytest.skip("xelatex/lualatex/tectonic not installed")

    project = Project.load(explicit=demo_copy)
    result = build_latex(project)
    compiled = compile_pdf(result.out_dir)

    assert compiled.pdf.is_file()
    assert compiled.pdf.stat().st_size > 0
    assert compiled.engine in ("xelatex", "lualatex", "tectonic")


def test_build_tex_without_engine_is_clean_error(
    demo_copy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _force_fallback(monkeypatch)
    monkeypatch.setattr("skribisto.tex_engine.shutil.which", lambda name: None)

    result = CliRunner().invoke(
        main,
        [
            "--no-color",
            "--project",
            str(demo_copy),
            "build",
            "--tex",
            "--format",
            "pdf",
        ],
    )

    assert result.exit_code == 1
    assert "LaTeX" in result.output
    assert "Traceback" not in result.output
