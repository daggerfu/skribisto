# Импорт DOC/DOCX

`skribisto import` превращает готовую рукопись в книжный проект. Это не
`adopt`: `adopt` подключает уже существующий проект, а `import` создаёт
новый из Word-файла.

Markdown — канон. TeX в `out/latex/` — производный экспорт; его правки не
попадут в книгу без обратного импорта (в 0.1 не поддержано).

## Быстрый старт

```bash
skribisto import manuscript.docx --to my-book --title "Книга" --lang ru
skribisto --project my-book check
skribisto --project my-book build
```

С экспортом TeX:

```bash
skribisto import manuscript.docx --to my-book --format tex
```

Проверить план без записи:

```bash
skribisto import manuscript.docx --to my-book --dry-run --json
```

## Движки

| Ситуация | Движок |
|---|---|
| `.docx`, `--engine auto` | Pandoc, затем `python-docx` |
| `.docx`, `--engine pandoc` | только Pandoc |
| `.docx`, `--engine python-docx` | только python-docx |
| `.doc` | LibreOffice `soffice` → временный `.docx` → обычный путь |

Pandoc даёт лучшее качество: формулы OMML, сноски, сложные таблицы,
изображения. `python-docx` — запасной путь без системных зависимостей;
сложные объекты упрощаются и попадают в предупреждения.
Для `.doc` без LibreOffice команда завершается понятной ошибкой и
подсказывает `skribisto doctor --import`.

## Разбиение

```bash
--split auto        # заголовки → разрывы страниц → одна глава
--split heading     # только заголовки; без них — ошибка
--split page-break  # каждый разрыв страницы — новая глава
--split none        # одна глава на документ
--split-regex '^Глава\s+\d+'
```

- `--chapter-level N` — уровень заголовка, который становится главой
  (полезно, если главы начинаются с `Heading 2`).
- `--part-level N` — уровень заголовка для части; `0` — без частей.
- В `--split-regex` группа 1 (если есть) становится заголовком.
- `--min-words N` — короткие главы получают предупреждение; в `auto` они
  могут сливаться с соседними.

Пример с Heading 2 и частями:

```bash
skribisto import book.docx --to my-book \
  --chapter-level 2 --part-level 1 --split heading
```

## Style map

Word-стили сопоставляются с ролями через `import/style-map.yaml`. Карта
поставляется с шаблонами; `--style-map FILE` переопределяет/дополняет её.

```yaml
styles:
  "Heading 1": { role: chapter, level: 1 }
  "Heading 2": { role: section, level: 2 }
  "Заголовок 1": { role: chapter, level: 1 }
  "Quote": { role: blockquote }
  "Code": { role: code, lang: text }
  "Figure Caption": { role: figure_caption }
```

Неизвестный стиль не ломает импорт; он обрабатывается как обычный текст,
а в отчёт попадает предупреждение. Эффективная карта сохраняется в
`import/style-map.yaml`.

## Что получается

```text
my-book/
├── book.yaml
├── PLAN.md
├── AUTHORING.md
├── README.md
├── chapters/
│   ├── 01-....md
│   └── 02-....md
├── figures/imported/<chapter>/image-01.png
└── import/
    ├── manuscript.docx      # копия исходника
    ├── style-map.yaml
    └── report.md
```

- Главы приводятся к контракту: один H1, нумерованные H2, `## Упражнения`
  при необходимости.
- Изображения копируются в `figures/imported/<chapter>/`, имена
  нормализуются, ссылки переписываются на POSIX-пути.
- Таблицы → pipe tables. Объединённые ячейки, вложенные таблицы и text
  boxes упрощаются с предупреждением.
- Сноски → Markdown footnotes при Pandoc; python-docx оставляет текст и
  предупреждение.
- Формулы Word (OMML) → `$...$`/`$$...$$` при Pandoc; иначе placeholder
  `<!-- import:unsupported formula -->` и предупреждение.
- Код определяется по style map; без карты — по моноширинному шрифту, с
  предупреждением.
- Импортированные главы получают `status: draft`, `skip_exercises: true`,
  `target_words` из фактического объёма с запасом.

В `book.yaml` появляется блок:

```yaml
import:
  source: "import/manuscript.docx"
  source_sha256: "..."
  engine: "pandoc"
  imported_at: "2026-12-13T12:00:00Z"
  split: "heading:1"
  format: "markdown"
```

`check` сверяет `source_sha256`: если Word-файл обновился после импорта,
появится предупреждение. `--no-keep-source` не копирует исходник, но
сохраняет путь и sha256.

## Ограничения 0.1

- Повторный импорт в существующий проект не поддержан: только новый проект
  или `--force` для полной перезаписи.
- Оригинал DOC/DOCX не изменяется никогда.
- TeX-файлы в `out/latex/` не являются источником истины.
- `.doc` требует LibreOffice; `.docx` — нет.
