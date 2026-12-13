# Skribisto — детальный план проекта

Статус: **план, реализация не начата**
Версия плана: 0.1
Дата: 2026-12-13
Репозиторий: `/content/skribisto`
Целевая версия инструмента: `0.1.0`

---

## 1. Кратко

**Skribisto** — Python-инструмент и CLI для создания и сборки книг из отдельных
Markdown-глав. Он воспроизводит и обобщает два существующих пайплайна:

- `/content/kev/book` — большая техническая книга с HTML/PDF через WeasyPrint
  и LaTeX-сборкой через XeLaTeX;
- `/content/girls_analys/book` — исследовательская книга с HTML/PDF через
  WeasyPrint, figures, data-сниппетами и скриптами.

Skribisto должен одной командой создавать новый книжный проект, генерировать
`book.yaml`, `PLAN.md`, `AUTHORING.md`, скелеты глав и тему, а затем собирать
книгу напрямую в PDF или через промежуточный LaTeX.

Ключевой принцип: **Markdown — источник истины, `out/` — только артефакты.**
Сборщик никогда не изменяет главы и не переписывает авторские файлы.

---

## 2. Анализ существующих пайплайнов

### 2.1. `kev/book`

Что есть:

| Компонент | Назначение |
|---|---|
| `book.yaml` | части → главы; номер, `file`, `title`, `kicker` |
| `src/*.md` | 60+ глав и приложений |
| `build.py` | Markdown → HTML → PDF через WeasyPrint |
| `texbuild.py` | Markdown → LaTeX → XeLaTeX |
| `tex/preamble.tex` | оформление A4, шрифты, callout, formula, code |
| `theme/book.css` | HTML/PDF-тема |
| `PLAN.md` | содержание книги, объём, решения, статус |
| `AUTHORING.md` | конвенции для авторов и агентов |
| `code/`, `data/`, `assets/` | include/snippet, данные, рисунки |

Особенности, которые нужно сохранить:

- `book.yaml` задаёт линейный порядок книги;
- заголовок главы берётся из YAML, H1 в Markdown — только контракт;
- H2 с номером (`12.3 ...`) попадают в оглавление, `## Упражнения` — нет;
- callout-блоки: `> **Ловушка.**`, `> **Практика.**`, `> **Под капотом.**`;
- include/snippet:
  `<!-- include: code/python/example.py -->`,
  `<!-- snippet: data/table.md -->`;
- formula-карточки `:::formula ... :::`;
- рисунки через `<div class="figure">` и `<figure>`;
- Pygments для кода;
- два независимых выхода: WeasyPrint и XeLaTeX.

### 2.2. `girls_analys/book`

Что есть:

| Компонент | Назначение |
|---|---|
| `book.yaml` | части → главы, обложка, `output` |
| `src/*.md` | главы |
| `build.py` | Markdown → HTML → PDF через WeasyPrint |
| `figures/` | PNG/DOT-рисунки |
| `data/` | сгенерированные Markdown-таблицы |
| `scripts/` | генераторы данных и рисунков |
| `theme/book.css` | тема |
| `PLAN.md` | структура и бюджет |
| `AUTHORING.md` | конвенции |

Особенности:

- проще, чем `kev`: нет LaTeX;
- обложка с фото и credit;
- рисунки в `<figure><figcaption>`;
- данные и текст разделены: числа приходят из `data/*.md`;
- `src/` — исторически сложившееся имя каталога глав.

### 2.3. Общие инварианты

1. `book.yaml` — единственный источник состава и порядка книги.
2. Каждая глава — отдельный Markdown-файл.
3. Один H1 на главу.
4. Нумерованные H2 образуют оглавление.
5. В конце главы — упражнения (кроме предисловия и особых случаев).
6. Include/snippet не копируют код и таблицы в Markdown.
7. Сборка генерирует HTML/PDF, но не меняет исходники.
8. `PLAN.md` описывает содержание, `AUTHORING.md` — правила письма.
9. Оформление вынесено в тему и preamble.
10. Числа и факты имеют источник; выдуманные числа запрещены.

### 2.4. Что улучшает Skribisto

- единая CLI вместо двух самописных `build.py`;
- генерация `PLAN.md` и `AUTHORING.md` из шаблонов (ru/en);
- `add chapter` с round-trip обновлением YAML без потери комментариев;
- `check` как отдельная проверка контракта;
- `status` с прогрессом по словам и целям;
- `adopt` для существующих книг без переименования `src/`;
- выбор пайплайна: `--tex` или `--no-tex`;
- `doctor` с подсказками для macOS и Linux;
- тесты и CI на обеих платформах;
- переносимые шаблоны путей и шрифтов.

---

## 3. Цели и не-цели

### 3.1. Цели

1. Создать новый книжный проект одной командой.
2. Генерировать `book.yaml`, `PLAN.md`, `AUTHORING.md`, главы, тему, README.
3. Вести главы: добавлять, переименовывать, проверять, считать слова.
4. Собирать единый HTML и PDF напрямую через WeasyPrint.
5. Опционально конвертировать главы в LaTeX и собирать PDF через XeLaTeX,
   LuaLaTeX или Tectonic.
6. Давать пользователю явный выбор «с TeX / без TeX» в CLI.
7. Подключать существующие книги `kev` и `girls_analys`, сохраняя их
   структуру (`src/`, `figures/`, `data/`, `scripts/`).
8. Работать на macOS и Linux из коробки после установки системных
   зависимостей.
9. Иметь тесты, документацию, demo-книгу и воспроизводимую сборку.

### 3.2. Не-цели версии 0.1

- Генерация текста книги нейросетью.
- GUI или веб-редактор.
- DOCX/EPUB/MOBI — не входят в 0.1 и не планируются без отдельного запроса.
- Автоматическая проверка фактов.
- Публикация в магазины и на хостинг.
- Встроенный дистрибутив TeX.
- Переписывание структуры существующих книг.
- Полноценный WYSIWYG.

---

## 4. Пользователи и сценарии

### 4.1. Автор новой книги

```bash
skribisto init books/my-book \
  --title "Название" \
  --subtitle "Подзаголовок" \
  --author "Автор" \
  --lang ru \
  --preset textbook \
  --with-tex

cd books/my-book
skribisto check
skribisto build --open
```

Ожидание: проект создан, главы-скелеты есть, PDF собирается сразу.

### 4.2. Автор существующей книги

```bash
skribisto adopt /content/kev/book --copy-to books/kev --dry-run
skribisto adopt /content/kev/book --copy-to books/kev
cd books/kev
skribisto check
skribisto build --tex
```

Ожидание: `src/`, `figures/`, `data/` не переименованы; добавлены только
недостающие файлы; оригинальный репозиторий не изменён.

### 4.3. Редактор

```bash
skribisto list
skribisto status
skribisto check --strict
skribisto add chapter "Калибровка" --part "II. Практика" --target-words 3000
skribisto build --only 28-calibration-eval
```

Ожидание: видно прогресс, новые главы появляются в YAML и в файловой системе,
можно собрать одну главу для проверки.

### 4.4. CI

```bash
skribisto init demo --demo --no-git
skribisto check --strict
skribisto build
skribisto tex
```

Ожидание: одинаковое поведение на Ubuntu и macOS.

---

## 5. Принципы

1. **Один источник истины.** Состав книги — только `book.yaml`.
2. **Не перезаписывать авторское.** `adopt` и `init` не трогают существующие
   главы, `PLAN.md`, `AUTHORING.md`, `book.yaml`.
3. **Явные ошибки.** Лучше упасть с понятным сообщением, чем собрать битую PDF.
4. **Переносимость.** `pathlib`, UTF-8, LF, никакого `shell=True`, никаких
   платформенных путей в конфиге.
5. **Опциональность TeX.** Базовый путь работает без TeX; LaTeX — явный выбор.
6. **Проверяемость.** Каждая команда имеет `--json` для автоматизации.
7. **Расширяемость.** Шаблоны, темы и конвертеры можно заменить, не меняя CLI.

---

## 6. Архитектура

### 6.1. Поток данных

```text
book.yaml
   │
   ├── config.py ──► Book (валидированная модель)
   │
   ├── chapters.py ──► ChapterInfo (H1, H2, слова, include, рисунки)
   │
   ├── markdown.py ──► preprocessing (snippet, include, formula, figure)
   │        │
   │        ├── build_html.py ──► HTML ──► WeasyPrint ──► out/book.pdf
   │        │
   │        └── build_latex.py ──► .tex ──► XeLaTeX ──► out/book.pdf
   │
   └── check.py ──► errors/warnings
```

### 6.2. Модули

| Модуль | Ответственность |
|---|---|
| `cli.py` | Click-команды, глобальные опции, exit codes |
| `config.py` | загрузка/валидация `book.yaml`, модели Pydantic |
| `project.py` | поиск корня проекта, пути, статус, файловая система |
| `scaffold.py` | `init`, `adopt`, генерация файлов из шаблонов |
| `chapters.py` | парсинг Markdown, слова, H1/H2, include, figure |
| `numbering.py` | номера глав, slug, имена файлов, вставка в YAML |
| `markdown.py` | preprocessing, includes, snippets, формулы, рисунки |
| `html_builder.py` | HTML-документ, TOC, главы, CSS |
| `pdf_builder.py` | WeasyPrint, метаданные, page count |
| `latex_builder.py` | Markdown → LaTeX, main.tex, preamble, pygments |
| `tex_engine.py` | поиск и запуск XeLaTeX/LuaLaTeX/Tectonic |
| `check.py` | правила валидации |
| `doctor.py` | проверка окружения и подсказки |
| `templates/` | Jinja2-шаблоны ru/en, CSS, preamble |
| `i18n.py` | строки CLI и шаблонов |

### 6.3. Зависимости между модулями

- `cli.py` зависит от всех командных модулей, но не наоборот.
- `config.py` не знает про HTML/LaTeX.
- `markdown.py` не знает про PDF.
- `html_builder.py` и `latex_builder.py` используют общий `markdown.py`.
- `doctor.py` не импортирует тяжёлые модули без необходимости.
- `adopt` использует `config.py` + `scaffold.py`, не меняя исходники.

---

## 7. Структура репозитория

```text
skribisto/
├── pyproject.toml
├── uv.lock
├── README.md
├── LICENSE
├── CHANGELOG.md
├── .gitignore
├── .github/
│   └── workflows/ci.yml
├── docs/
│   ├── PLAN.md                 ← этот файл
│   ├── ARCHITECTURE.md
│   ├── BOOK_FORMAT.md
│   ├── CLI.md
│   ├── MIGRATION.md
│   └── TROUBLESHOOTING.md
├── src/skribisto/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   ├── config.py
│   ├── project.py
│   ├── scaffold.py
│   ├── chapters.py
│   ├── numbering.py
│   ├── markdown.py
│   ├── html_builder.py
│   ├── pdf_builder.py
│   ├── latex_builder.py
│   ├── tex_engine.py
│   ├── check.py
│   ├── doctor.py
│   ├── i18n.py
│   ├── templates/
│   │   ├── ru/
│   │   │   ├── PLAN.md.j2
│   │   │   ├── AUTHORING.md.j2
│   │   │   ├── chapter.md.j2
│   │   │   ├── preface.md.j2
│   │   │   └── README.md.j2
│   │   ├── en/
│   │   │   └── ...
│   │   ├── book.yaml.j2
│   │   ├── book.css.j2
│   │   ├── preamble.tex.j2
│   │   └── gitignore.j2
│   └── resources/
│       └── demo/
├── tests/
│   ├── fixtures/
│   │   ├── legacy-kev/book.yaml
│   │   ├── legacy-girls/book.yaml
│   │   └── demo-book/              ← эталон, коммитится
│   ├── test_config.py
│   ├── test_scaffold.py
│   ├── test_chapters.py
│   ├── test_numbering.py
│   ├── test_markdown.py
│   ├── test_build_html.py
│   ├── test_build_latex.py
│   ├── test_adopt.py
│   ├── test_doctor.py
│   └── test_cli.py
└── examples/
    └── demo-book/               ← коммитится целиком как эталонный проект
```

---

## 8. CLI

### 8.1. Глобальные опции

```text
skribisto [--project PATH] [--verbose] [--quiet] [--no-color] [--version] COMMAND
```

- `--project/-p` — корень книги; по умолчанию ищется `book.yaml` вверх от cwd.
- `SKRIBISTO_PROJECT` — переменная окружения.
- `--json` — у команд, где есть машинный вывод.
- Exit codes: `0` успех, `1` ошибка книги/сборки, `2` ошибка использования.

### 8.2. `init`

```text
skribisto init [DIRECTORY]
  --here
  --title TEXT
  --subtitle TEXT
  --author TEXT
  --lang ru|en                  (default: ru)
  --preset research|textbook|nonfiction|blank|bachelor-thesis|master-thesis|
           phd-thesis|coursework|essay|article|report|lab-report
  --parts N
  --chapters-per-part N
  --date TEXT
  --pipeline weasyprint|latex   (default: weasyprint)
  --with-tex / --without-tex    (алиас для --pipeline)
  --demo
  --git / --no-git
  --force
  --json
```

Поведение:

- создаёт каталог, если его нет;
- отказывается работать в непустом каталоге без `--force`;
- `--here` использует текущий каталог;
- `--demo` создаёт короткую книгу с реальным текстом, которая сразу собирается;
- `--with-tex` записывает `build.pipeline: latex` в `book.yaml`;
- `--no-git` не вызывает `git init`;
- в конце печатает дерево и следующие команды.

Создаваемые файлы:

```text
book.yaml
PLAN.md
AUTHORING.md
README.md
.gitignore
chapters/00-preface.md
chapters/01-....md
...
theme/book.css
assets/.gitkeep
figures/.gitkeep
data/.gitkeep
code/.gitkeep
out/.gitkeep
```

### 8.3. `adopt`

```text
skribisto adopt SOURCE
  --copy-to DEST
  --in-place
  --dry-run
  --with-plan / --no-plan
  --with-authoring / --no-authoring
  --json
```

Поведение:

- `SOURCE` — каталог с `book.yaml` (например, `/content/kev/book`);
- `--in-place` добавляет недостающее в `SOURCE`;
- `--copy-to` копирует проект и добавляет недостающее в копию;
- по умолчанию ничего не перезаписывает;
- `PLAN.md`/`AUTHORING.md` создаются только если их нет;
- `src/`, `figures/`, `data/`, `scripts/`, `images/`, `theme/` сохраняются как есть;
- `--dry-run` показывает список действий без записи;
- после `adopt` рекомендуется `skribisto check` и `skribisto build`.

### 8.4. `add`

```text
skribisto add chapter TITLE
  --part NAME|INDEX
  --number N
  --file SLUG
  --target-words N
  --after CHAPTER
  --dry-run

skribisto add part NAME
  --after PART
  --dry-run
```

Поведение:

- номер по умолчанию — следующий свободный целый номер;
- для части «Приложения»/«Appendices» — следующая буква;
- файл: `NN-slug.md` или `app-X-slug.md`;
- YAML обновляется через `ruamel.yaml` с сохранением комментариев;
- создаётся глава с H1, нумерованными H2, `## Упражнения`;
- `--dry-run` печатает unified diff.

### 8.5. `list`

```text
skribisto list [--json] [--words] [--missing]
```

Таблица:

```text
PART             NUM  TITLE                         WORDS  STATUS   FILE
Введение         0    Как читать эту книгу          1 420  draft    chapters/00-preface.md
I. Основы        1    Что такое decision model      3 210  final    chapters/01-....md
```

### 8.6. `status`

```text
skribisto status [--json]
```

Показывает:

- число глав, общий объём слов;
- оценку страниц (`words_per_page`, по умолчанию 450);
- прогресс к `target_words`;
- отсутствующие файлы;
- устаревшие артефакты (`out/book.pdf` старше глав);
- последнюю сборку.

### 8.7. `check`

```text
skribisto check [--strict] [--json]
```

`--strict` делает предупреждения ошибками. Полный список правил — раздел 11.

### 8.8. `build`

```text
skribisto build
  --pipeline weasyprint|latex   (default: из book.yaml, иначе weasyprint)
  --tex / --no-tex              (алиасы)
  --format html|pdf|both        (default: both)
  --out DIR
  --only CHAPTER
  --open
  --watch
  --strict
  --verbose
  --json
```

Поведение:

- `--no-tex` — HTML + PDF через WeasyPrint;
- `--tex` — HTML + PDF через LaTeX (WeasyPrint для HTML, TeX для PDF);
- `--only` собирает одну главу в `out/book-<stem>.pdf` для быстрой проверки;
- `--watch` пересобирает при изменении `book.yaml`, глав, темы, assets;
- `--open` открывает результат в браузере/системном просмотрщике;
- `--strict` запускает `check --strict` перед сборкой.

Важно: при `--tex` PDF делает TeX, а не WeasyPrint. Это явный выбор
пользователя, а не скрытая магия.

### 8.9. `tex`

```text
skribisto tex
  --pdf
  --engine auto|xelatex|lualatex|tectonic
  --converter auto|pypandoc|pandoc
  --only CHAPTER
  --out DIR
  --json
```

Поведение:

- без `--pdf` только генерирует `out/latex/…`;
- с `--pdf` компилирует и копирует результат в `out/book.pdf`;
- `auto` ищет движок в порядке: `xelatex`, `lualatex`, `tectonic`;
- `auto` для конвертера: `pypandoc` (extra `[latex]`), затем системный `pandoc`;
- если движка нет, `--pdf` завершается ошибкой с подсказкой `doctor`;
- если конвертера нет, ошибка с командой установки.

### 8.10. `preview`

```text
skribisto preview
  --host 127.0.0.1
  --port 8000
  --no-open
  --watch
```

Собирает HTML и поднимает локальный HTTP-сервер над `out/`.
Auto-reload не входит в 0.1 (согласовано): `--watch` пересобирает файлы,
страницу пользователь обновляет сам.

### 8.11. `doctor`

```text
skribisto doctor [--json] [--latex]
```

Проверяет:

- Python и версию пакета;
- импорт WeasyPrint и системные библиотеки Pango/Cairo;
- доступные шрифты (serif/sans/mono);
- Pandoc/pypandoc;
- XeLaTeX/LuaLaTeX/Tectonic;
- LaTeX-пакеты через `kpsewhich`;
- Git;
- права на запись в `out/`.

Печатает готовность пайплайнов:

```text
WeasyPrint PDF   OK
LaTeX PDF        MISSING (xelatex not found)
Pandoc           OK (pypandoc 3.9)
Fonts            OK (Liberation Serif/Sans/Mono)
```

И подсказки по ОС.

### 8.12. `plan`

```text
skribisto plan [--sync] [--lang ru|en] [--json]
```

- без `--sync` показывает путь и наличие `PLAN.md`;
- `--sync` обновляет автоматический блок структуры между маркерами:
  `<!-- skribisto:structure:start -->` и `<!-- skribisto:structure:end -->`;
- если `PLAN.md` нет, создаёт его из шаблона;
- текст вне маркеров не трогает.

---

## 9. Формат книжного проекта

### 9.1. Дерево проекта

```text
my-book/
├── book.yaml
├── PLAN.md
├── AUTHORING.md
├── README.md
├── .gitignore
├── chapters/              # новые проекты
│   ├── 00-preface.md
│   └── 01-....md
├── src/                   # допускается; сохраняется при adopt
├── assets/                # обложка, логотипы
├── figures/               # рисунки
├── data/                  # сгенерированные таблицы/сниппеты
├── code/                  # включаемый код
├── theme/
│   └── book.css
└── out/                   # артефакты, в git не коммитится
```

Skribisto не требует переименовывать `src/` в `chapters/`. Новые проекты
получают `chapters/`, старые сохраняют `src/`.

### 9.2. `book.yaml`

Новый формат:

```yaml
skribisto: 1

title: "Название книги"
subtitle: "Подзаголовок"
author: "Автор"
date: "13 декабря 2026"
edition: "Черновик"
lang: "ru"

output: "book"
theme: "theme/book.css"

cover:
  image: "assets/cover.png"
  kicker: "Книга"
  credit: "Фото: ..."

build:
  pipeline: "weasyprint"     # weasyprint | latex
  out_dir: "out"
  html: true
  pdf: true
  papersize: "A4"
  toc_depth: 2
  words_per_page: 450
  math: true
  formula_cache: true
  latex_engine: "auto"       # auto | xelatex | lualatex | tectonic
  latex_converter: "auto"    # auto | pypandoc | pandoc

fonts:
  main: "Liberation Serif"
  sans: "Liberation Sans"
  mono: "Liberation Mono"

parts:
  - name: "Введение"
    chapters:
      - file: "chapters/00-preface.md"
        number: "0"
        kicker: "Предисловие"
        title: "Как читать эту книгу"
        status: "draft"
        target_words: 1500
        skip_exercises: true

  - name: "I. Основы"
    chapters:
      - file: "chapters/01-....md"
        number: "1"
        title: "..."
        status: "draft"
        target_words: 3000
```

Поля главы:

| Поле | Обяз. | Значение |
|---|---|---|
| `file` | да | путь к Markdown относительно корня |
| `number` | да | `"0"`, `"1"`, `"A"`; строка |
| `title` | да | заголовок для TOC и PDF |
| `kicker` | нет | надпись над заголовком |
| `status` | нет | `planned`, `draft`, `review`, `final` |
| `target_words` | нет | цель по словам |
| `skip_exercises` | нет | не требовать `## Упражнения` |
| `description` | нет | краткий бриф для PLAN |

Совместимость:

- старые ключи `cover_image`, `cover_kicker`, `cover_image_credit`
  поддерживаются и отображаются на `cover`;
- `output` на верхнем уровне поддерживается;
- отсутствие `build`, `theme`, `fonts` допустимо;
- неизвестные ключи сохраняются при round-trip и не ломают чтение;
- `parts[].chapters[].file` может указывать в `src/`;
- YAML читается безопасно, дубликаты ключей запрещены.

### 9.3. Контракт главы

```markdown
# Заголовок главы

## 1.1 Первый раздел

Текст.

> **Ловушка.** Конкретная проблема.

```python
print("hello")
```

## 1.2 Второй раздел

<figure>
  <img src="figures/foo.png" alt="...">
  <figcaption>Рис. 1.1. Подпись. Источник: ...</figcaption>
</figure>

## Упражнения

1. ...
```

Правила:

1. Ровно один H1.
2. H1 должен совпадать с `title` из YAML (в `check`: warning; в `--strict`: error).
3. H2 с номером `<number>.<k>` попадает в оглавление.
4. `## Упражнения` / `## Exercises` — последний раздел, если не
   `skip_exercises`.
5. Код — fenced blocks с языком.
6. Таблицы — pipe tables, без merged cells.
7. Ссылки на главы — по номеру и названию, не относительными ссылками.
8. Сырой HTML разрешён только для фигур, формул и include.
9. Формулы — `$...$`, `$$...$$`, `:::formula ... :::`.
10. Пути — POSIX, относительно корня проекта.

### 9.4. Include и snippet

```markdown
<!-- include: code/python/example.py -->
<!-- include: code/python/example.py lang=python title="example.py" -->
<!-- snippet: data/ch01-overview.md -->
```

- `include` вставляет код с подсветкой;
- `snippet` вставляет Markdown и рекурсивно обрабатывает;
- защита от циклов и выхода за пределы проекта;
- отсутствующий файл — ошибка сборки и `check`.

### 9.5. Рисунки

Поддерживаются оба варианта:

```html
<figure>
  <img src="figures/ch01.png" alt="...">
  <figcaption>Рис. 1.1. Подпись.</figcaption>
</figure>
```

```html
<div class="figure">
  <img src="figures/ch01.png" alt="...">
  <div class="figure-caption">Рис. 1.1. Подпись.</div>
</div>
```

В HTML оба получают классы `.figure`, `.figure-caption`.
В LaTeX оба превращаются в `figure` + `\includegraphics` + `\caption`.

### 9.6. Callout

```markdown
> **Ловушка.** Текст.
```

Поддерживаемые метки:

- ru: `Ловушка`, `Практика`, `Под капотом`, `Источник`, `Рекорд`,
  `Цифра`, `Странность`, `Резюме`, `Определение`, `Правило`, `Оговорка`;
- en: `Trap`, `Practice`, `Under the hood`, `Source`, `Record`, `Number`,
  `Oddity`, `Summary`, `Definition`, `Rule`, `Caveat`.

Цвет выбирается по категории; неизвестная метка — accent.

### 9.7. Формулы

```markdown
Inline: $p_i = \frac{e^{z_i}}{\sum_j e^{z_j}}$.

$$
\mathrm{ECE} = \sum_m \frac{|B_m|}{n} |\mathrm{acc}(B_m) - \mathrm{conf}(B_m)|
$$

:::formula Negative log-likelihood
$$
\mathrm{NLL} = -\log p_\theta(y \mid x)
$$
Note: штраф растёт, когда правильному ответу дают малую вероятность.
:::
```

- HTML/PDF: matplotlib mathtext → PNG, кэш в `out/.cache/formulas`;
- если mathtext не смог — fallback на `<code>` с исходным LaTeX;
- LaTeX: нативный `\(...\)` / `\[...\]`, formula-карточка в tcolorbox.

---

## 10. Шаблоны

### 10.1. `PLAN.md`

Структура (ru):

```markdown
# План книги «...»

Статус, дата, автор, язык.

## 1. Результат
## 2. Решения по книге
## 3. Структура
<!-- skribisto:structure:start -->
| Часть | Глава | Стр. | Статус | Что внутри |
...
<!-- skribisto:structure:end -->
## 4. Брифы глав
## 5. Источники и факты
## 6. Визуальный материал
## 7. Сборка и релиз
## 8. Чек-лист
## 9. Риски и открытые вопросы
```

Английская версия — те же разделы с английскими заголовками.

### 10.2. `AUTHORING.md`

Структура (ru/en):

```markdown
# Book: authoring brief

## Voice and language
## Chapter file contract
## Includes
## Figures
## Callouts and formulas
## Length and depth
## Facts and sources
## Coordination rules
```

Шаблон подставляет:

- название и язык;
- путь к главам (`chapters/` или `src/`);
- целевой объём;
- список поддерживаемых include/snippet;
- правила цитирования и источников.

### 10.3. Скелет главы

```markdown
# <Название>

## <N>.1 <Первый раздел>

TODO: проблема, артефакт или вопрос в первых 2–3 абзацах.

## <N>.2 <Второй раздел>

TODO.

## Упражнения

1. TODO
```

Для предисловия — без нумерованных H2 и без упражнений, если
`skip_exercises: true`.

### 10.4. Пресеты

| Пресет | Назначение | Каркас |
|---|---|---|
| `textbook` | учебник | Введение; I. Основы; II. Практика; III. Справочник; Приложения |
| `research` | исследовательская монография | Введение; I. Данные и метод; II. Анализ; III. Выводы; Приложения |
| `nonfiction` | нон-фикшн | Введение; I–III; Заключение |
| `bachelor-thesis` | бакалаврская ВКР | Введение; 1. Обзор; 2. Метод; 3. Результаты; Заключение; Источники; Приложения |
| `master-thesis` | магистерская диссертация | Введение; 1. Теоретическая часть; 2. Методология; 3. Результаты; 4. Обсуждение; Заключение; Источники; Приложения |
| `phd-thesis` | кандидатская / PhD диссертация | Введение; 1. Обзор литературы; 2. Теория; 3. Метод; 4. Результаты; 5. Обсуждение; Заключение; Источники; Приложения |
| `coursework` | курсовая работа | Введение; 1. Теория; 2. Метод; 3. Результаты; Заключение; Источники |
| `essay` | эссе / academic essay | Введение; 1. Аргумент; 2. Контраргумент; 3. Синтез; Заключение; Источники |
| `article` | научная статья | Аннотация; 1. Введение; 2. Обзор; 3. Метод; 4. Результаты; 5. Обсуждение; 6. Заключение; Источники |
| `report` | отчёт по НИР / практике | Введение; 1. Постановка; 2. Ход работы; 3. Результаты; Заключение; Приложения |
| `lab-report` | лабораторная работа | Цель; 1. Теория; 2. Установка; 3. Методика; 4. Результаты; 5. Выводы; Приложения |
| `blank` | пустой проект | Введение + пустые части |

Пресеты — это данные в `templates/presets/<name>.yaml`, а не код. Каждый
пресет задаёт части, главы, роли глав (`intro`, `theory`, `method`,
`results`, `discussion`, `conclusion`, `sources`, `appendix`), цели по
словам и подсказки для скелета главы. Добавление нового пресета — новый YAML
без правки Python.

Учебные пресеты дополнительно включают:

- титульный лист (`titlepage`), аннотацию/abstract, оглавление;
- ГОСТ-подобные поля: вуз, кафедра, направление, научный руководитель,
  город и год;
- `sources` как отдельную главу с `skip_exercises` и стилем библиографии;
- `appendix` с буквенной нумерацией (`А`, `Б`, `В`);
- `--student`-опросник в `init` (или интерактивный режим) для заполнения
  титульного листа.

`--parts` и `--chapters-per-part` подстраивают размер для не-учебных пресетов.

---

## 11. Проверки (`check`)

| Проверка | Severity |
|---|---|
| YAML синтаксис | error |
| Схема YAML, обязательные поля | error |
| Дубликаты `number` | error |
| Дубликаты `file` | error |
| Файл главы отсутствует | error |
| Путь выходит за корень проекта | error |
| Include/snippet не найден | error |
| Рисунок в `<img src>` не найден | error |
| Более одного H1 | error |
| H1 не совпадает с `title` | warning (error в `--strict`) |
| Нет `## Упражнения` при `skip_exercises != true` | warning |
| H2 с неверным префиксом номера | warning |
| Нумерация глав с пропусками | warning |
| Слова ниже 60% `target_words` | warning |
| Слова ниже 500 | warning |
| TODO/placeholder в главе | warning |
| Сырой HTML вне разрешённых блоков | warning |
| CRLF | warning |
| Файлы в каталоге глав, не указанные в YAML | warning |
| `out/book.pdf` старше исходников | info |
| Тема не найдена (используется встроенная) | info |

Вывод:

```text
ERROR  chapters/12.md: include not found: code/missing.py
WARN   chapters/03.md: no ## Упражнения
WARN   chapters/07.md: 840 words (target 3000)
2 errors, 2 warnings
```

---

## 12. Сборка HTML/PDF (WeasyPrint)

### 12.1. Порядок обработки

1. Прочитать `book.yaml`.
2. Проверить существование глав.
3. Для каждой главы:
   - убрать H1;
   - развернуть `snippet` (рекурсивно);
   - заменить `include` на HTML-код с Pygments;
   - обработать `:::formula`;
   - обработать `$$...$$` и `$...$`;
   - отрендерить Markdown через `markdown-it-py`;
   - добавить id заголовкам;
   - собрать TOC;
   - вставить kicker и H1 из YAML.
4. Собрать документ: обложка → TOC → части → главы.
5. Подключить тему и Pygments CSS.
6. Записать `out/book.html`.
7. `HTML(string=..., base_url=project_root).write_pdf(...)`.
8. Записать метаданные PDF (title/author/subject/creator).
9. Посчитать страницы через `pypdf` и вернуть отчёт.

### 12.2. Оформление

- A4, поля 20/21/19 мм;
- обложка: изображение или типографская;
- TOC с номерами страниц через CSS `target-counter`;
- колонтитулы: название книги слева, глава справа, номер страницы снизу;
- части — отдельная страница;
- главы — с новой страницы;
- callout, таблицы, код, формулы, рисунки — как в `kev`;
- шрифтовые стеки:
  - serif: `Liberation Serif`, `DejaVu Serif`, `Noto Serif`, `Times New Roman`;
  - sans: `Liberation Sans`, `DejaVu Sans`, `Noto Sans`, `Helvetica Neue`;
  - mono: `Liberation Mono`, `DejaVu Sans Mono`, `Noto Sans Mono`, `Menlo`.

### 12.3. Выход

```text
out/
├── book.html
├── book.pdf
└── .cache/formulas/*.png
```

`--only`:

```text
out/book-12-tokenization.html
out/book-12-tokenization.pdf
```

---

## 13. Сборка LaTeX (опционально)

### 13.1. Выбор

Пользователь явно выбирает:

```bash
skribisto build --no-tex     # WeasyPrint
skribisto build --tex        # LaTeX PDF
skribisto tex                # только .tex
skribisto tex --pdf          # .tex + PDF
```

`init --with-tex` записывает `build.pipeline: latex`; `init --without-tex` —
`weasyprint`.

### 13.2. Конвертация

- Приоритет: `pypandoc` из extra `[latex]`, затем системный `pandoc`.
- Preprocess до pandoc:
  - include/snippet;
  - fenced code → Pygments + `skribistocodebox`;
  - `:::formula` → `skribistoformula`;
  - `<figure>`/`<div class="figure">` → `figure`;
  - H2 → `\section`/`\section*` с учётом номера;
  - H1 удаляется.
- Pandoc:
  - `-f markdown+pipe_tables+tex_math_dollars+raw_html`;
  - `-t latex`;
  - `--wrap=none`;
  - `--no-highlight`.
- Postprocess:
  - blockquote с жирным лидом → `skribistocallout`;
  - замена placeholders;
  - нормализация `\\` в формулах.

### 13.3. Файлы

```text
out/latex/
├── main.tex
├── preamble.tex
├── pygments.tex
├── chapters/
│   ├── 00-preface.tex
│   └── 01-....tex
├── main.pdf
├── main.aux
├── main.log
└── main.toc
```

`main.tex` собирается из YAML; `preamble.tex` — из шаблона и `book.yaml`.

### 13.4. Preamble

- `book`, 11pt, A4, oneside;
- `fontspec` + `polyglossia`;
- шрифты через `\IfFontExistsTF` (конфиг → Liberation → DejaVu → Noto →
  Times New Roman → Latin Modern);
- `geometry`, `graphicx`, `booktabs`, `longtable`, `array`, `enumitem`,
  `caption`, `tcolorbox`, `fvextra`, `tocloft`, `titlesec`, `fancyhdr`,
  `hyperref`;
- цвета и заголовки;
- `\graphicspath` на корень, `assets/`, `figures/`, `chapters/`;
- команды `\skribistochapter{kicker}{title}`, `\skribistocallout`,
  `\skribistoformula`, `\skribistocodebox`.

### 13.5. Движки

- `xelatex` — приоритет;
- `lualatex` — fallback;
- `tectonic` — fallback, один проход;
- для xelatex/lualatex — два прохода (TOC);
- при ошибке — последние 40 строк `main.log`;
- при отсутствии движка — понятная ошибка и `skribisto doctor --latex`.

### 13.6. Системные зависимости LaTeX

TeX Live / MacTeX должны содержать:

- `fontspec`, `polyglossia`, `xcolor`, `geometry`, `graphicx`;
- `booktabs`, `longtable`, `array`, `calc`, `ragged2e`;
- `enumitem`, `caption`, `etoolbox`, `microtype`;
- `tcolorbox`, `fvextra`, `tocloft`, `titlesec`, `fancyhdr`;
- `amsmath`, `amssymb`, `hyperref`;
- языковые пакеты (для русского — `texlive-lang-cyrillic`).

`doctor` проверяет их через `kpsewhich`.

---

## 14. `adopt` и миграция

### 14.1. Что сохраняется

- `src/` не переименовывается;
- `figures/`, `data/`, `scripts/`, `images/`, `assets/`, `theme/` не трогаются;
- `book.yaml` не переписывается;
- существующие `PLAN.md` и `AUTHORING.md` не перезаписываются;
- существующие `build.py`/`texbuild.py` остаются (Skribisto их игнорирует).

### 14.2. Что добавляется

- `README.md`, если нет;
- `.gitignore`, если нет;
- `theme/book.css`, если нет;
- `out/.gitkeep`;
- `PLAN.md`, если нет и `--with-plan`;
- `AUTHORING.md`, если нет и `--with-authoring`.

### 14.3. Отчёт

```text
Adopted /content/kev/book -> books/kev
  kept    src/ (61 chapters)
  kept    PLAN.md
  kept    AUTHORING.md
  added   README.md
  added   .gitignore
  added   theme/book.css
  added   out/.gitkeep
Warnings:
  - H1 mismatch in src/44-glossary.md
Run: skribisto check && skribisto build --tex
```

### 14.4. Проверка на реальных книгах

Тесты используют **копии**:

- `tests/fixtures/legacy-kev/book.yaml` — урезанный конфиг;
- `tests/fixtures/legacy-girls/book.yaml` — урезанный конфиг;
- интеграционный прогон на копии `/content/kev/book` и
  `/content/girls_analys/book` вручную, без изменения оригиналов.

---

## 15. Кроссплатформенность

### 15.1. Python

- `requires-python >= 3.11`;
- CI: 3.11 и 3.13;
- `.python-version` — 3.12 или 3.13 (решение при реализации);
- никаких `distutils`, `pkg_resources`, `os.system`.

### 15.2. Системные зависимости

| Компонент | macOS | Debian/Ubuntu | Fedora |
|---|---|---|---|
| WeasyPrint | `brew install pango libffi` | `libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b libffi-dev` | `pango cairo gdk-pixbuf2` |
| Pandoc | `brew install pandoc` | `pandoc` | `pandoc` |
| XeLaTeX | MacTeX | `texlive-xetex texlive-lang-cyrillic texlive-latex-extra` | `texlive-xetex texlive-lang-cyrillic` |
| Tectonic | `brew install tectonic` | `tectonic` | `tectonic` |

`doctor` печатает именно эти команды для текущей ОС.

### 15.3. Шрифты

- HTML: CSS-стек с fallback;
- LaTeX: `\IfFontExistsTF`;
- `doctor` показывает, какие шрифты найдены;
- кириллица проверяется smoke-сборкой.

### 15.4. Пути и файлы

- `pathlib.Path` и POSIX-пути в YAML/HTML/TeX;
- UTF-8 и LF при записи;
- проверка выхода за корень через `resolve()` + `is_relative_to()`;
- subprocess — только списком аргументов, без shell;
- `webbrowser.open` для `--open`;
- `http.server` для preview.

---

## 16. Зависимости и упаковка

### 16.1. Основные

| Пакет | Зачем |
|---|---|
| `click` | CLI |
| `rich` | таблицы, статусы, ошибки |
| `pydantic` | валидация `book.yaml` |
| `ruamel.yaml` | round-trip YAML |
| `jinja2` | шаблоны |
| `markdown-it-py` | Markdown |
| `mdit-py-plugins` | footnotes, deflist и др. |
| `pygments` | подсветка кода |
| `weasyprint` | HTML → PDF |
| `python-slugify` | slug с транслитерацией |
| `pypdf` | число страниц, метаданные |
| `matplotlib` | формулы через mathtext |

### 16.2. Extras

```toml
[project.optional-dependencies]
latex = ["pypandoc-binary>=1.15"]
dev = [
  "pytest", "pytest-cov", "ruff", "mypy", "build", "twine",
]
```

`uv sync --all-extras` ставит всё, что можно поставить из Python.
Системные Pango/TeX остаются на пользователе и проверяются `doctor`.

### 16.3. `pyproject.toml`

- build backend: `hatchling`;
- `[project.scripts] skribisto = "skribisto.cli:main"`;
- `src/` layout;
- шаблоны включены в wheel;
- версия `0.1.0`;
- лицензия MIT;
- README и docs в sdist.

### 16.4. Воспроизводимость

- `uv.lock` коммитится;
- `python -m build` проверяется в CI;
- `pip install .` и `uv sync` проверяются на чистом окружении.

---

## 17. Тестирование

### 17.1. Unit

- `config.py`: новый и legacy YAML, дубликаты, path traversal;
- `numbering.py`: следующий номер, буквы приложений, slug;
- `chapters.py`: H1/H2, слова, include, figure, exercises;
- `markdown.py`: snippet, include, formula, callout, защита от циклов;
- `scaffold.py`: init ru/en, состав файлов, demo;
- `adopt.py`: копия legacy, отсутствие перезаписи;
- `check.py`: каждое правило и severity;
- `tex_engine.py`: выбор движка, отсутствие движка.

### 17.2. Integration

- `init` → `check` → `build` в tmp;
- `init --demo` → PDF > 0 страниц;
- `add chapter` → YAML с комментариями сохранился;
- `build --only` → отдельный PDF;
- `tex` → `main.tex`, `preamble.tex`, главы;
- `tex --pdf` — только если есть движок (иначе skip);
- `adopt` копии legacy → build.

### 17.3. CLI

`click.testing.CliRunner`:

- коды возврата;
- `--json`;
- ошибки без traceback;
- `--dry-run` ничего не пишет.

### 17.4. Golden

- `book.yaml` для ru/en;
- `PLAN.md` для research/textbook;
- `AUTHORING.md` для ru/en;
- фрагмент HTML (TOC, главы);
- `main.tex` (структура, не побайтово).

### 17.5. CI

```yaml
matrix:
  os: [ubuntu-latest, macos-latest]
  python: ["3.11", "3.13"]
steps:
  - install pango (apt/brew)
  - uv sync --all-extras
  - uv run ruff check
  - uv run mypy src
  - uv run pytest
  - uv run skribisto init demo --demo --no-git
  - uv run skribisto build
  - uv run skribisto tex
```

LaTeX-компиляция — отдельная необязательная job (TeX Live/Tectonic),
не блокирует основной CI.

### 17.6. Производительность

- demo build < 5 c на CI;
- формульный кэш;
- `--only` для больших книг;
- большая книга (500+ страниц) — приемлемое время, замер в docs.

---

## 18. Документация

| Файл | Содержание |
|---|---|
| `README.md` | что это, quick start, установка, CLI, пример |
| `docs/PLAN.md` | этот план |
| `docs/ARCHITECTURE.md` | модули и поток данных |
| `docs/BOOK_FORMAT.md` | схема `book.yaml`, контракт главы |
| `docs/CLI.md` | все команды и опции |
| `docs/MIGRATION.md` | `adopt` для `kev` и `girls_analys` |
| `docs/TROUBLESHOOTING.md` | Pango, шрифты, TeX, Pandoc |

README должен содержать:

```bash
uv sync
uv run skribisto init my-book --title "..." --lang ru
cd my-book
uv run skribisto check
uv run skribisto build --open
```

и раздел «macOS/Linux system dependencies».

---

## 19. Этапы реализации

### M0. План

- [x] Изучить `kev/book` и `girls_analys/book`.
- [x] Зафиксировать требования.
- [x] Написать этот план.
- [ ] Согласовать план с пользователем.

### M1. Каркас и генерация проекта

- `pyproject.toml`, `uv.lock`, `src/skribisto`.
- `config.py`: схемы, legacy-совместимость.
- `scaffold.py`: `init`, шаблоны ru/en, пресеты, demo.
- `cli.py`: `init`, `doctor`, `version`.
- Тесты: config, scaffold.

**Готово, когда:** `skribisto init demo --demo` создаёт валидный проект,
`book.yaml` читается, `PLAN.md`/`AUTHORING.md` на месте.

### M2. Главы и проверки

- `chapters.py`, `numbering.py`.
- `add chapter`, `add part`, `list`, `status`, `check`.
- `plan --sync`.
- Round-trip YAML без потери комментариев.
- Тесты: numbering, chapters, check, CLI.

**Готово, когда:** новая глава добавляется, YAML не теряет комментарии,
`check` ловит missing include и дубликаты.

### M3. HTML/PDF через WeasyPrint

- `markdown.py`, `html_builder.py`, `pdf_builder.py`.
- Includes, snippets, формулы, рисунки, TOC, callouts.
- Тема по умолчанию + пользовательская.
- `build --no-tex`, `--only`, `--open`, `--watch`.
- `preview`.
- Тесты: demo PDF, TOC, page count.

**Готово, когда:** demo-книга собирается в PDF, TOC с номерами страниц,
кириллица и код выглядят корректно.

### M4. LaTeX

- `latex_builder.py`, `tex_engine.py`.
- `build --tex`, `tex`, `tex --pdf`.
- Шаблон preamble, шрифты, polyglossia.
- `doctor --latex`.
- Тесты: генерация `.tex`; компиляция — при наличии движка.

**Готово, когда:** `skribisto tex` создаёт полный `out/latex/`,
`skribisto tex --pdf` собирает PDF при установленном XeLaTeX.

### M5. `adopt` и реальные книги

- `adopt` с `--in-place`, `--copy-to`, `--dry-run`.
- Сохранение `src/`, `figures/`, `data/`.
- Прогон на копиях `kev/book` и `girls_analys/book`.
- Отчёт о предупреждениях.
- Тесты: legacy fixtures.

**Готово, когда:** копия `kev/book` проходит `check` и собирается без
изменения исходной структуры; оригиналы не изменены.

### M6. Полировка и релиз 0.1.0

- README, docs, CHANGELOG, LICENSE.
- CI Ubuntu/macOS.
- `ruff`, `mypy`, `pytest`.
- `python -m build`.
- Demo-книга.
- Проверка `pip install` в чистом venv.

**Готово, когда:** CI зелёный, demo собирается на Ubuntu и macOS,
документация полная, тег `v0.1.0`.

---

## 20. Риски и меры

| Риск | Мера |
|---|---|
| Pango/WeasyPrint не ставится на macOS | `doctor`, README, CI на macOS, точные brew-команды |
| TeX отсутствует или неполный | LaTeX опционален, `doctor --latex`, понятная ошибка, `[latex]` extra |
| Pandoc недоступен | `pypandoc-binary` в extra, затем системный pandoc, затем ошибка с инструкцией |
| Кириллица/шрифты | CSS fallback, `\IfFontExistsTF`, smoke-тест с русским текстом |
| Старые книги используют `src/` и raw HTML | `adopt` сохраняет структуру, preprocessing поддерживает оба формата |
| YAML теряет комментарии | `ruamel.yaml` round-trip + тест |
| Формулы плохо рендерятся | matplotlib mathtext + fallback + LaTeX-путь для качества |
| Долгая сборка большой книги | формульный кэш, `--only`, `--watch`, отсутствие лишних зависимостей |
| Path traversal через include | `resolve()` + `is_relative_to()` + тесты |
| Разные версии pandoc/TeX дают разный вывод | документировать, golden-тесты только на структуру |
| Слишком большой scope | non-goals, MVP 0.1, поэтапные milestones |

---

## 21. Критерии готовности 0.1.0

1. `uv sync` на чистой macOS и Linux проходит (с системным Pango).
2. `skribisto init` создаёт проект, который сразу собирается в PDF.
3. `skribisto init --with-tex` создаёт проект с `pipeline: latex`.
4. `skribisto add chapter` обновляет YAML без потери комментариев.
5. `skribisto check` ловит ошибки из раздела 11.
6. `skribisto build --no-tex` даёт HTML + PDF.
7. `skribisto build --tex` даёт PDF через TeX.
8. `skribisto tex` работает без TeX (только `.tex`).
9. `skribisto adopt` на копиях `kev` и `girls_analys` не меняет исходную
   структуру и собирает книгу.
10. `skribisto doctor` объясняет, чего не хватает, для macOS и Linux.
11. Тесты и CI зелёные на Ubuntu и macOS.
12. README, `docs/BOOK_FORMAT.md`, `docs/MIGRATION.md` написаны.
13. Demo-книга собирается в CI.
14. Тег `v0.1.0`.

---

## 22. Принятые решения

| Вопрос | Решение |
|---|---|
| Имя | `skribisto` |
| Пресеты | 12 штук, данные в YAML, включая учебные работы |
| Preview | без auto-reload, только `--watch` |
| EPUB | не нужен |
| Demo-книга | коммитится в `examples/demo-book/` |
| Языки шаблонов | русский и английский, по умолчанию русский |
| LaTeX | опциональный; выбор `--tex` / `--no-tex` / `--pipeline` |
| Структура существующих книг | сохраняется, `src/` не переименовывается |
| Базовый PDF | WeasyPrint |
| LaTeX PDF | XeLaTeX/LuaLaTeX/Tectonic |
| YAML | `ruamel.yaml` + Pydantic |
| CLI | Click + Rich |
| Шаблоны | Jinja2 |
| Python | >= 3.11 |
| Лицензия | MIT |

---

## 23. Согласованные решения (2026-12-13)

1. Пресетов — **не меньше 10**. Утверждён набор из 12, включая
   `master-thesis`, `bachelor-thesis`, `phd-thesis`, `coursework`,
   `essay`, `article`, `report`, `lab-report`.
2. `preview` — без auto-reload; достаточно `--watch`, страницу обновляет
   пользователь.
3. EPUB не нужен и в 0.1 не входит.
4. `examples/demo-book/` коммитится целиком.

Следующий шаг — M1: каркас пакета, `init`, шаблоны ru/en, каталог пресетов.
