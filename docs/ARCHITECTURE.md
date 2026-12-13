# Архитектура

## Поток данных

```text
book.yaml ──► Project ──► chapters/*.md ──► markdown.py ──► HTML
                   │                                          │
                   ├──► latex_builder.py ──► out/latex/*.tex   └──► WeasyPrint PDF
                   │
                   └──► check.py ──► отчёт (error/warning/info)
```

Markdown — единственный авторский источник. `out/` содержит только
производные артефакты и не читается обратно. Импорт DOC/DOCX создаёт
Markdown сразу, поэтому после импорта книга живёт по тем же правилам, что
и созданная вручную.

## Модули

| Модуль | Ответственность |
|---|---|
| `config.py` | Pydantic-схема `book.yaml`, чтение YAML, legacy-ключи, блок `import` |
| `project.py` | поиск `book.yaml`, пути, `resolve_inside`, список исходников |
| `scaffold.py` | `init`, пресеты, demo, `adopt` |
| `numbering.py` | номера, буквы приложений, slug, round-trip правки YAML |
| `chapters.py` | H1/H2, слова, include/snippet, рисунки, TODO, CRLF |
| `check.py` | правила проверки и severity |
| `doctor.py` | диагностика окружения |
| `markdown.py` | snippet/include, формулы, callout, HTML-рендер |
| `html_builder.py` | обложка, титул, TOC, части, главы, тема |
| `pdf_builder.py` | WeasyPrint, метаданные, число страниц |
| `tex_engine.py` | поиск XeLaTeX/LuaLaTeX/Tectonic и компиляция |
| `latex_builder.py` | Markdown → LaTeX, `main.tex`, `preamble.tex` |
| `plan.py` | генерация и синхронизация `PLAN.md` |
| `doc_import.py` | высокоуровневый импорт DOC/DOCX |
| `importers/docx.py` | Pandoc и python-docx конвертеры |
| `importers/doc.py` | `.doc` → `.docx` через LibreOffice |
| `importers/split.py` | разбиение Markdown на части и главы |
| `cli.py` | Click-команды, Rich-вывод, коды возврата |

## Инварианты

1. Любой пользовательский путь проходит через `resolve_inside` — выход за
   корень проекта запрещён.
2. Запись файлов — UTF-8 и LF.
3. `subprocess` получает список аргументов, без `shell=True`.
4. Импорт работает во временном каталоге; исходник копируется, но не
   изменяется.
5. TeX-файлы никогда не участвуют в `check` как авторские главы.
6. Неизвестные ключи `book.yaml` сохраняются при round-trip.

## Ошибки и коды возврата

Исключения наследуются от `SkribistoError`. CLI печатает сообщение без
traceback и возвращает `1`. Ошибки использования Click (`UsageError`) дают
код `2`. `KeyboardInterrupt` — `130`.
