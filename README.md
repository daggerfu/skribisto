# Skribisto

**Skribisto** — инструмент для книг, где каноном является Markdown, а HTML,
PDF и LaTeX — производные артефакты. Одна команда создаёт структуру книги,
проверяет её и собирает PDF с обложкой, оглавлением, сносками, формулами,
кодом и рисунками.

- Python ≥ 3.11, Click + Rich, Pydantic, Jinja2, `markdown-it-py`, WeasyPrint.
- `book.yaml` — единственный источник структуры; порядок частей и глав
  задаётся списком.
- DOCX/DOC можно преобразовать в проект: главы, изображения, таблицы,
  отчёт о конвертации.
- PDF собирается через WeasyPrint или, опционально, через XeLaTeX/LuaLaTeX/
  Tectonic.
- Исходные DOC/DOCX никогда не изменяются.

## Установка

```bash
uv sync                 # базовые зависимости
uv sync --all-extras    # + Pandoc-binary для импорта и LaTeX
```

Или через pip:

```bash
pip install skribisto
pip install 'skribisto[import,latex]'   # высокое качество импорта и TeX
```

### Системные зависимости

| Компонент | macOS | Debian/Ubuntu |
|---|---|---|
| WeasyPrint (Pango/Cairo) | `brew install pango libffi` | `sudo apt install libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b libffi-dev` |
| Pandoc (импорт, TeX) | `brew install pandoc` | `sudo apt install pandoc` |
| LibreOffice (только `.doc`) | `brew install --cask libreoffice` | `sudo apt install libreoffice-writer` |
| XeLaTeX (опционально) | MacTeX | `sudo apt install texlive-xetex texlive-lang-cyrillic texlive-latex-extra` |

Проверка окружения:

```bash
skribisto doctor
skribisto doctor --latex
skribisto doctor --import
```

## Быстрый старт

```bash
uv run skribisto init my-book --title "Название книги" --lang ru
cd my-book
uv run skribisto check
uv run skribisto build --open
```

Демонстрационная книга, которая собирается сразу:

```bash
uv run skribisto init demo --demo --no-git
cd demo
uv run skribisto build
```

Импорт готовой рукописи DOCX/DOC:

```bash
uv run skribisto import manuscript.docx --to my-book --title "Название" --lang ru
uv run skribisto --project my-book check
uv run skribisto --project my-book build
```

С экспортом TeX:

```bash
uv run skribisto import manuscript.docx --to my-book --format tex
```

## Команды

```text
skribisto init [DIRECTORY]        создать проект
skribisto adopt SOURCE            подключить существующий проект
skribisto import SOURCE           создать проект из DOC/DOCX
skribisto add chapter TITLE       добавить главу
skribisto add part NAME           добавить часть
skribisto list                    список глав
skribisto status                  прогресс и свежесть сборки
skribisto check [--strict]        проверки
skribisto plan [--sync]           обновить PLAN.md
skribisto build [--tex]           HTML/PDF
skribisto tex [--pdf]             LaTeX-экспорт
skribisto preview                 локальный просмотр
skribisto doctor                  диагностика
```

Глобальные опции: `--project/-p PATH`, `--verbose`, `--quiet`,
`--no-color`, `--version`. Машинный вывод доступен через `--json`.
Коды возврата: `0` — успех, `1` — ошибка книги/сборки, `2` — ошибка
использования.

## Структура книги

```text
my-book/
├── book.yaml          структура и настройки
├── PLAN.md            план и авто-блок структуры
├── AUTHORING.md       правила для автора/ИИ
├── README.md
├── chapters/          главы Markdown
├── figures/           рисунки
├── assets/            обложка и логотипы
├── theme/book.css     оформление
├── import/            исходник DOC/DOCX и report.md
└── out/               артефакты (не коммитится)
```

Минимальная глава:

```markdown
# Заголовок главы

## 1.1 Первый раздел

Текст.

## Упражнения

1. Задание.
```

Подробности: [docs/BOOK_FORMAT.md](docs/BOOK_FORMAT.md),
[docs/CLI.md](docs/CLI.md), [docs/IMPORT.md](docs/IMPORT.md).

## Пайплайны

- **WeasyPrint** (по умолчанию): `skribisto build --no-tex` → `out/book.html`
  и `out/book.pdf`. Кириллица, TOC с номерами страниц, callout, код, формулы.
- **LaTeX**: `skribisto build --tex` или `skribisto tex --pdf`. Сначала
  создаётся `out/latex/main.tex` и главы, затем PDF компилируется XeLaTeX/
  LuaLaTeX/Tectonic. Markdown остаётся каноном, TeX — производный экспорт.

## Разработка

```bash
uv sync --all-extras
uv run ruff check
uv run mypy src
uv run pytest
uv run python -m build
```

Демо-книга для проверки лежит в [`examples/demo-book/`](examples/demo-book/).
Лицензия — MIT, см. [LICENSE](LICENSE).
