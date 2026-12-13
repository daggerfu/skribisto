"""Tests for Markdown preprocessing and HTML rendering (M3)."""

from __future__ import annotations

from pathlib import Path

import pytest

from skribisto.errors import BuildError, ConfigError
from skribisto.markdown import (
    FormulaRenderer,
    callout_kind,
    collect_h2,
    demote_headings,
    escape_html,
    expand_includes,
    expand_snippets,
    fence_for,
    highlight_code,
    language_for,
    prepare_markdown,
    remove_h1_headings,
    render_markdown,
    strip_first_h1,
)


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_language_for_and_fence_for(tmp_path: Path) -> None:
    assert language_for(Path("script.py")) == "python"
    assert language_for(Path("Dockerfile")) == "docker"
    assert language_for(Path("notes.unknown")) == "text"
    assert language_for(Path("a.txt"), "custom") == "custom"
    assert fence_for("plain") == "```"
    assert fence_for("```\ncode\n```") == "````"


def test_expand_includes_with_title_and_language(tmp_path: Path) -> None:
    _write(tmp_path, "code/example.py", "```\nprint('ok')\n```\n")

    result = expand_includes(
        '<!-- include: code/example.py lang=python title="Example" -->',
        tmp_path,
    )

    assert '<div class="code-title">Example</div>' in result
    assert "````python" in result
    assert "print('ok')" in result
    assert result.rstrip().endswith("````")


def test_expand_includes_errors(tmp_path: Path) -> None:
    with pytest.raises(BuildError, match="include"):
        expand_includes("<!-- include: code/missing.py -->", tmp_path)

    with pytest.raises(ConfigError):
        expand_includes("<!-- include: ../outside.py -->", tmp_path)


def test_expand_snippets_recursively(tmp_path: Path) -> None:
    _write(tmp_path, "data/one.md", "One\n<!-- snippet: data/two.md -->\n")
    _write(tmp_path, "data/two.md", "Two\n")

    result = expand_snippets("Before\n<!-- snippet: data/one.md -->\nAfter\n", tmp_path)

    assert "One" in result
    assert "Two" in result
    assert "After" in result
    assert "snippet:" not in result


def test_expand_snippets_cycle_and_missing(tmp_path: Path) -> None:
    _write(tmp_path, "data/a.md", "<!-- snippet: data/b.md -->\n")
    _write(tmp_path, "data/b.md", "<!-- snippet: data/a.md -->\n")

    with pytest.raises(BuildError, match="Цикл"):
        expand_snippets("<!-- snippet: data/a.md -->", tmp_path)
    with pytest.raises(BuildError, match="not found"):
        expand_snippets("<!-- snippet: data/missing.md -->", tmp_path)


def test_render_markdown_core_constructs(tmp_path: Path) -> None:
    text = """# Chapter title

Intro with *emphasis* and `code`.

## 1.1 Section

> **Ловушка.** Do not trust it.

> **Практика.** Try it.

```python
print("hello")
```

| A | B |
|---|---|
| 1 | 2 |
"""
    html_text = render_markdown(
        text,
        tmp_path,
        cache_dir=tmp_path / ".cache",
        prefix="c1-",
    )

    assert "<h1" not in html_text
    assert 'id="c1-1-1-section"' in html_text
    assert 'class="callout callout-trap"' in html_text
    assert 'class="callout callout-practice"' in html_text
    assert "language-python" in html_text
    assert "<table>" in html_text
    assert "<em>emphasis</em>" in html_text


def test_render_markdown_without_strip_h1(tmp_path: Path) -> None:
    html_text = render_markdown(
        "# Keep me\n\n## Section\n",
        tmp_path,
        cache_dir=tmp_path / ".cache",
        strip_h1=False,
    )

    assert "<h1" in html_text
    assert "Keep me" in html_text


def test_formula_card_and_math(tmp_path: Path) -> None:
    text = """:::formula Полезность
$$ U(x) = \\sum_i w_i f_i(x) $$
note: веса задаются экспертно
:::
"""
    html_text = prepare_markdown(
        text,
        tmp_path,
        cache_dir=tmp_path / ".cache",
        math_enabled=True,
    )

    assert 'class="formula-card"' in html_text
    assert "Полезность" in html_text
    assert "веса задаются экспертно" in html_text
    assert "math-display" in html_text or "math-source" in html_text


def test_math_disabled_falls_back_to_source(tmp_path: Path) -> None:
    renderer = FormulaRenderer(tmp_path, tmp_path / ".cache", enabled=False)

    assert renderer.render("x^2") is None
    assert 'class="math-source"' in renderer.html("x^2")


def test_collect_h2_strips_numbers_and_html() -> None:
    html_text = """
<h2 id="a">1.1 First <em>section</em></h2>
<h2 id="b">Second</h2>
"""

    assert collect_h2(html_text) == [("a", "First section"), ("b", "Second")]


def test_heading_ids_are_unique(tmp_path: Path) -> None:
    html_text = render_markdown(
        "## Same\n\n## Same\n",
        tmp_path,
        cache_dir=tmp_path / ".cache",
    )

    assert 'id="same"' in html_text
    assert 'id="same-2"' in html_text


def test_callout_kind_aliases() -> None:
    assert callout_kind("Ловушка") == "trap"
    assert callout_kind("Under the hood") == "internals"
    assert callout_kind("takeaway") == "summary"
    assert callout_kind("что-то ещё") == "default"


def test_highlight_code_known_and_unknown() -> None:
    known = highlight_code("print('x')\n", "python", "")
    assert "language-python" in known
    assert "print" in known
    unknown = highlight_code("<tag>\n", "no-such-lexer", "")
    assert "code-block" in unknown
    assert "&lt;tag&gt;" in unknown


def test_text_helpers() -> None:
    assert strip_first_h1("# One\n\nText\n") == "\nText\n"
    assert remove_h1_headings("# One\n## Two\n") == "## Two\n"
    assert demote_headings("## Two\n### Three\n") == "# Two\n## Three\n"
    assert escape_html('<a href="x">') == "&lt;a href=&quot;x&quot;&gt;"
