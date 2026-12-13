# CLI

```text
skribisto [--project PATH] [--verbose] [--quiet] [--no-color] [--version] COMMAND
```

- `--project/-p` — корень книги; иначе `book.yaml` ищется вверх от cwd.
- `SKRIBISTO_PROJECT` — переменная окружения с тем же смыслом.
- `--json` есть у команд с машинным выводом.
- Коды возврата: `0` успех, `1` ошибка книги/сборки, `2` ошибка использования.

## `init`

```text
skribisto init [DIRECTORY]
  --here
  --title TEXT  --subtitle TEXT  --author TEXT
  --lang ru|en                  (default: ru)
  --preset research|textbook|nonfiction|blank|bachelor-thesis|master-thesis|
           phd-thesis|coursework|essay|article|report|lab-report
  --parts N  --chapters-per-part N  --date TEXT
  --pipeline weasyprint|latex
  --with-tex / --without-tex
  --demo  --git/--no-git  --force  --json
```

Создаёт `book.yaml`, `PLAN.md`, `AUTHORING.md`, `README.md`, `.gitignore`,
главы, `theme/book.css`, `assets/`, `figures/`, `data/`, `code/`, `out/`.
В непустом каталоге требует `--force`. `--demo` создаёт короткую книгу с
реальным текстом.

## `adopt`

```text
skribisto adopt SOURCE
  --copy-to DEST | --in-place
  --dry-run
  --with-plan/--no-plan
  --with-authoring/--no-authoring
  --json
```

Добавляет недостающие файлы, не перезаписывая `book.yaml`, `PLAN.md`,
`AUTHORING.md`, `src/`, `figures/`, `data/`, `scripts/`, `images/`,
`theme/`. DOC/DOCX не импортирует — для этого есть `import`.

## `import`

```text
skribisto import SOURCE
  --to DIRECTORY | --here
  --title/--subtitle/--author/--lang/--preset/--date
  --git/--no-git
  --format markdown|tex      (default: markdown)
  --with-tex
  --split auto|heading|page-break|none
  --chapter-level N          (default: 1)
  --part-level N             (default: 0)
  --split-regex PATTERN
  --min-words N              (default: 50)
  --images DIR               (default: figures/imported)
  --keep-source/--no-keep-source
  --style-map FILE
  --engine auto|pandoc|python-docx|libreoffice
  --dry-run  --force  --json
```

Создаёт новый проект из `.docx`/`.doc`. Markdown — канон; `--format tex`
дополнительно пишет `out/latex/`. Исходник копируется в `import/` и не
изменяется. Подробности — [IMPORT.md](IMPORT.md).

## `add`

```text
skribisto add chapter TITLE [--part NAME|INDEX] [--number N] [--file SLUG]
                            [--target-words N] [--after CHAPTER] [--dry-run]
skribisto add part NAME [--after PART] [--dry-run]
```

Номер — следующий свободный; для приложений — следующая буква. Файл —
`NN-slug.md` или `app-X-slug.md`. YAML правится с сохранением комментариев.
`--dry-run` печатает unified diff.

## `list`, `status`, `check`

```text
skribisto list [--json] [--words] [--missing]
skribisto status [--json]
skribisto check [--strict] [--json]
```

`list` показывает главы в порядке манифеста. `status` — слова, оценку
страниц, прогресс к `target_words`, отсутствующие файлы и устаревший PDF.
`check` возвращает `1`, если есть ошибки; `--strict` делает ошибками и
предупреждения.

## `build`

```text
skribisto build
  --pipeline weasyprint|latex
  --tex/--no-tex
  --format html|pdf|both
  --out DIR  --only CHAPTER  --open  --watch  --strict  --json
```

`--no-tex` — HTML + PDF через WeasyPrint. `--tex` — HTML через WeasyPrint,
PDF через TeX. `--only` собирает одну главу в `out/book-<stem>.*`.
`--watch` пересобирает при изменении манифеста, глав, темы, assets,
figures, data и code.

## `tex`

```text
skribisto tex [--pdf] [--engine auto|xelatex|lualatex|tectonic]
              [--converter auto|pypandoc|pandoc] [--only CHAPTER]
              [--out DIR] [--json]
```

Без `--pdf` создаёт `out/latex/main.tex`, `preamble.tex`, `pygments.tex` и
`chapters/*.tex`. С `--pdf` компилирует и копирует результат в `out/book.pdf`.
`auto` ищет движок в порядке XeLaTeX → LuaLaTeX → Tectonic.

## `preview`

```text
skribisto preview [--host 127.0.0.1] [--port 8000] [--no-open] [--watch]
```

Собирает HTML и поднимает HTTP-сервер над `out/`. Auto-reload не входит в
0.1: `--watch` пересобирает файлы, страницу обновляет пользователь.

## `doctor`

```text
skribisto doctor [--json] [--latex] [--import]
```

Проверяет Python, WeasyPrint/Pango, шрифты, Pandoc, python-docx,
LibreOffice, TeX-движки и пакеты, Git, права записи. `--latex` ограничивает
проверку TeX-стеком, `--import` — импортом.

## `plan`

```text
skribisto plan [--sync] [--lang ru|en] [--json]
```

`--sync` обновляет блок между маркерами
`<!-- skribisto:structure:start -->` и `<!-- skribisto:structure:end -->`,
создаёт `PLAN.md` при отсутствии и не трогает текст вне маркеров.
