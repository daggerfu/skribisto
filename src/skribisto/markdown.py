"""Markdown preprocessing and rendering shared by both PDF pipelines."""

from __future__ import annotations

import hashlib
import html
import re
import warnings
from pathlib import Path
from typing import Any

from markdown_it import MarkdownIt
from mdit_py_plugins.dollarmath import dollarmath_plugin
from pygments import highlight as pygments_highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

from skribisto.chapters import FENCE_RE, HEADING_RE, INCLUDE_RE, SNIPPET_RE
from skribisto.errors import BuildError
from skribisto.project import resolve_inside

LANG_BY_EXT = {
    ".py": "python", ".sh": "bash", ".bash": "bash", ".zsh": "bash",
    ".js": "javascript", ".ts": "typescript", ".tsx": "tsx", ".jsx": "jsx",
    ".json": "json", ".yaml": "yaml", ".yml": "yaml", ".toml": "toml",
    ".sql": "sql", ".html": "html", ".css": "css", ".xml": "xml",
    ".c": "c", ".h": "c", ".cpp": "cpp", ".hpp": "cpp", ".rs": "rust",
    ".go": "go", ".java": "java", ".kt": "kotlin", ".swift": "swift",
    ".r": "r", ".jl": "julia", ".m": "matlab", ".tex": "latex",
    ".dockerfile": "docker", ".ini": "ini", ".cfg": "ini", ".diff": "diff",
    ".patch": "diff", ".txt": "text", ".md": "markdown",
}

FORMULA_CARD_RE = re.compile(
    r"(?ms)^[ \t]*:::formula[ \t]*(.*?)[ \t]*\n(.*?)^[ \t]*:::[ \t]*$"
)
NOTE_RE = re.compile(r"(?im)^[ \t]*(?:note|примечание|прим\.)\s*:\s*(.+?)[ \t]*$")
DISPLAY_MATH_RE = re.compile(r"\$\$(.+?)\$\$", re.DOTALL)
INLINE_MATH_RE = re.compile(r"\$(.+?)\$", re.DOTALL)

CALLOUTS: dict[str, tuple[str, ...]] = {
    "trap": ("ловушка", "trap", "pitfall", "warning", "внимание"),
    "practice": ("практика", "practice", "упражнение", "exercise", "попробуйте"),
    "internals": ("под капотом", "under the hood", "internals", "внутри"),
    "source": ("источник", "source", "данные", "data"),
    "record": ("рекорд", "record", "максимум"),
    "number": ("цифра", "number", "число", "статистика"),
    "oddity": ("странность", "oddity", "аномалия", "anomaly"),
    "summary": ("резюме", "summary", "итог", "takeaway"),
    "definition": ("определение", "definition", "ключевое понятие"),
    "rule": ("правило", "rule", "эвристика", "heuristic"),
    "caveat": ("оговорка", "caveat", "ограничение", "limitation"),
}

BLOCKQUOTE_LABEL_RE = re.compile(r"^\s*\*\*(.+?)[.:]?\*\*")


def escape_html(value: str) -> str:
    return html.escape(value, quote=True)


def language_for(path: Path, explicit: str | None = None) -> str:
    if explicit:
        return explicit
    if path.name.lower() == "dockerfile":
        return "docker"
    return LANG_BY_EXT.get(path.suffix.lower(), "text")


def fence_for(content: str) -> str:
    longest = max((len(match) for match in re.findall(r"`+", content)), default=0)
    return "`" * max(3, longest + 1)


def expand_snippets(text: str, root: Path, stack: tuple[Path, ...] = ()) -> str:
    """Recursively inline ``<!-- snippet: path -->`` Markdown fragments."""
    def replace(match: re.Match[str]) -> str:
        rel = match.group(1)
        path = resolve_inside(root, rel)
        if not path.is_file():
            raise BuildError(f"Не найден snippet / snippet not found: {rel}")
        if path in stack:
            chain = " -> ".join(item.name for item in (*stack, path))
            raise BuildError(f"Цикл snippet / snippet cycle: {chain}")
        content = path.read_text(encoding="utf-8")
        return expand_snippets(content, root, (*stack, path))

    previous = None
    current = text
    depth = 0
    while previous != current:
        if depth > 20:
            raise BuildError("Слишком глубокая вложенность snippet / snippet nesting too deep")
        previous = current
        current = SNIPPET_RE.sub(replace, current)
        depth += 1
    return current


def expand_includes(text: str, root: Path) -> str:
    """Inline ``<!-- include: path -->`` as a fenced code block."""
    def replace(match: re.Match[str]) -> str:
        rel = match.group(1)
        attrs = dict(
            re.findall(r"(\w+)=(\"[^\"]*\"|'[^']*'|\S+)", match.group(2))
        )
        attrs = {key: value.strip("\"'") for key, value in attrs.items()}
        path = resolve_inside(root, rel)
        if not path.is_file():
            raise BuildError(f"Не найден include / include not found: {rel}")
        content = path.read_text(encoding="utf-8")
        if not content.endswith("\n"):
            content += "\n"
        language = language_for(path, attrs.get("lang"))
        fence = fence_for(content)
        title = attrs.get("title") or rel
        heading = f'<div class="code-title">{escape_html(title)}</div>\n\n'
        return f"{heading}{fence}{language}\n{content}{fence}\n"

    return INCLUDE_RE.sub(replace, text)


class FormulaRenderer:
    """Render LaTeX formulas to cached PNG files via matplotlib mathtext."""

    def __init__(self, root: Path, cache_dir: Path, enabled: bool = True, dpi: int = 220):
        self.root = root
        self.cache_dir = cache_dir
        self.enabled = enabled
        self.dpi = dpi
        self._memory: dict[str, str | None] = {}

    def _latex(self, source: str) -> str:
        source = " ".join(source.split())
        if not source.startswith("$"):
            source = f"${source}$"
        return source

    def render(self, source: str, display: bool = False) -> str | None:
        if not self.enabled or not source.strip():
            return None
        latex = self._latex(source)
        key = hashlib.sha1(f"{latex}|{self.dpi}".encode("utf-8")).hexdigest()[:20]
        if key in self._memory:
            return self._memory[key]
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        target = self.cache_dir / f"{key}.png"
        if not target.is_file():
            try:
                import matplotlib

                matplotlib.use("Agg")
                from matplotlib import mathtext

                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    mathtext.math_to_image(
                        latex, str(target), dpi=self.dpi, format="png", color="#141414"
                    )
            except Exception:
                target.unlink(missing_ok=True)
                self._memory[key] = None
                return None
        try:
            relative = target.relative_to(self.root).as_posix()
        except ValueError:
            relative = target.as_posix()
        self._memory[key] = relative
        return relative

    def html(self, source: str, display: bool = False) -> str:
        relative = self.render(source, display)
        cls = "math-display" if display else "math-inline"
        if relative:
            return f'<img class="{cls}" src="{escape_html(relative)}" alt="{escape_html(source)}">'
        return f'<code class="math-source">{escape_html(source.strip())}</code>'


def replace_formula_cards(text: str, renderer: FormulaRenderer) -> str:
    def replace(match: re.Match[str]) -> str:
        title = match.group(1).strip() or "Формула"
        body = match.group(2)
        note_match = NOTE_RE.search(body)
        note = note_match.group(1).strip() if note_match else ""
        if note_match:
            body = body[: note_match.start()]
        math_match = DISPLAY_MATH_RE.search(body) or INLINE_MATH_RE.search(body)
        source = math_match.group(1).strip() if math_match else body.strip()
        formula = renderer.html(source, display=True)
        note_html = f'<div class="formula-note">{escape_html(note)}</div>' if note else ""
        return (
            '\n\n<div class="formula-card">'
            f'<div class="formula-title">{escape_html(title)}</div>'
            f'<div class="formula-body">{formula}</div>'
            f"{note_html}</div>\n\n"
        )

    return FORMULA_CARD_RE.sub(replace, text)


def prepare_markdown(
    text: str,
    root: Path,
    *,
    cache_dir: Path,
    math_enabled: bool = True,
    lang: str = "ru",
) -> str:
    text = expand_snippets(text, root)
    text = expand_includes(text, root)
    renderer = FormulaRenderer(root, cache_dir, enabled=math_enabled)
    return replace_formula_cards(text, renderer)


def strip_first_h1(text: str) -> str:
    match = re.search(r"(?m)^#\s+.*\n?", text)
    if not match:
        return text
    return text[: match.start()] + text[match.end() :]


def slug_text(text: str) -> str:
    value = re.sub(r"[^\w]+", "-", text.lower(), flags=re.UNICODE).strip("-")
    return value or "section"


def callout_kind(label: str) -> str:
    lowered = label.lower().strip(" .:—-")
    for kind, aliases in CALLOUTS.items():
        if any(lowered.startswith(alias) for alias in aliases):
            return kind
    return "default"


def _blockquote_label(tokens: list[Any], idx: int) -> str:
    level = 0
    for token in tokens[idx + 1 :]:
        if token.type == "blockquote_open":
            level += 1
        elif token.type == "blockquote_close":
            if level == 0:
                return ""
            level -= 1
        elif token.type == "inline" and level == 0:
            content = str(token.content)
            match = BLOCKQUOTE_LABEL_RE.match(content)
            return match.group(1) if match else ""
    return ""


def highlight_code(code: str, lang: str, attrs: str) -> str:
    language = (lang or "").strip().split()[0] if lang else ""
    try:
        lexer = get_lexer_by_name(language) if language else None
    except ClassNotFound:
        lexer = None
    if lexer is None:
        return f'<pre class="code-block"><code>{escape_html(code)}</code></pre>'
    try:
        highlighted = pygments_highlight(code, lexer, HtmlFormatter(nowrap=True))
    except Exception:
        return f'<pre class="code-block"><code>{escape_html(code)}</code></pre>'
    return (
        f'<pre class="code-block language-{escape_html(language)}">'
        f"<code>{highlighted}</code></pre>"
    )


def create_engine(renderer: FormulaRenderer, lang: str) -> MarkdownIt:
    md = MarkdownIt(
        "commonmark",
        {"html": True, "linkify": False, "typographer": False, "highlight": highlight_code},
    )
    md.enable("table")
    md.enable("strikethrough")
    md.use(
        dollarmath_plugin,
        allow_space=True,
        allow_digits=False,
        double_inline=True,
        renderer=lambda content, meta: renderer.html(content, meta.get("display_mode", False)),
    )

    def heading_open(self: Any, tokens: list[Any], idx: int, options: Any, env: dict[str, Any]) -> str:
        token = tokens[idx]
        level = int(token.tag[1:])
        content = tokens[idx + 1].content if idx + 1 < len(tokens) else ""
        used = env.setdefault("used_ids", set())
        base = f"{env.get('prefix', '')}{slug_text(content)}"
        candidate = base
        counter = 2
        while candidate in used:
            candidate = f"{base}-{counter}"
            counter += 1
        used.add(candidate)
        return f'<h{level} id="{candidate}">'

    def blockquote_open(self: Any, tokens: list[Any], idx: int, options: Any, env: dict[str, Any]) -> str:
        label = _blockquote_label(tokens, idx)
        kind = callout_kind(label) if label else "default"
        return f'<blockquote class="callout callout-{kind}">\n'

    md.add_render_rule("heading_open", heading_open)
    md.add_render_rule("blockquote_open", blockquote_open)
    return md


def render_markdown(
    text: str,
    root: Path,
    *,
    cache_dir: Path,
    math_enabled: bool = True,
    lang: str = "ru",
    prefix: str = "",
    strip_h1: bool = True,
) -> str:
    if strip_h1:
        text = strip_first_h1(text)
    text = prepare_markdown(text, root, cache_dir=cache_dir, math_enabled=math_enabled, lang=lang)
    renderer = FormulaRenderer(root, cache_dir, enabled=math_enabled)
    md = create_engine(renderer, lang)
    env: dict[str, Any] = {"prefix": prefix}
    return md.render(text, env)


def collect_h2(html_text: str, limit: int = 40) -> list[tuple[str, str]]:
    """Extract ``(id, plain title)`` pairs for level-2 headings."""
    entries: list[tuple[str, str]] = []
    for match in re.finditer(r'<h2 id="([^"]+)">(.*?)</h2>', html_text, re.DOTALL):
        title = re.sub(r"<[^>]+>", "", match.group(2))
        title = html.unescape(title).strip()
        title = re.sub(r"^\d+(?:\.\d+)*\.?\s*", "", title)
        entries.append((match.group(1), title))
        if len(entries) >= limit:
            break
    return entries


def remove_h1_headings(markdown_text: str) -> str:
    return re.sub(r"(?m)^#[ \t]+.*(?:\n|$)", "", markdown_text)


def demote_headings(markdown_text: str) -> str:
    def replace(match: re.Match[str]) -> str:
        marks = match.group(1)
        return f"{marks[1:]} {match.group(2)}"

    return re.sub(r"(?m)^(#{2,6})[ \t]+(.+)$", replace, markdown_text)


__all__ = [
    "FENCE_RE",
    "HEADING_RE",
    "FormulaRenderer",
    "collect_h2",
    "create_engine",
    "demote_headings",
    "escape_html",
    "expand_includes",
    "expand_snippets",
    "highlight_code",
    "prepare_markdown",
    "remove_h1_headings",
    "render_markdown",
    "strip_first_h1",
]
