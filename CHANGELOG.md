# Changelog

Все заметные изменения проекта. Формат — [Keep a Changelog](https://keepachangelog.com/),
версии — [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `uv.lock` для воспроизводимой установки зависимостей.
- Тесты `init`/`scaffold`: demo, ru/en, пресеты, dry-run, `--force`,
  кастомные главы.
- Тесты M2: разбор глав, правила `check`, CLI `add`/`list`/`status`/`check`/
  `plan --sync`, сохранение комментариев YAML.
- Тесты M3: Markdown (include/snippet/формулы/callout/код), сборка HTML,
  demo PDF, TOC с номерами страниц, `build --only/--format/--no-tex/--open`,
  `preview`.

### Fixed

- CI: устранены ошибки `ruff` и `mypy` (неиспользуемые импорты, типы,
  область видимости `code_language`, затенение `report` в `build --strict`).
- `heading_anchor`: корректный fallback для главы без номера и заголовка
  (раньше получалось `chapter-chapter-N`).
- Оглавление PDF теперь содержит номера страниц (`target-counter`).

## [0.1.0] — 2026-12-13

### Added

- `init` с пресетами (12 штук), шаблонами ru/en и демо-книгой.
- `adopt` для существующих проектов с сохранением `src/`, `figures/`,
  `data/`, `theme/` и без перезаписи `book.yaml`.
- `import` для `.docx` и `.doc`: разбиение по заголовкам, разрывам страниц
  или регулярному выражению, извлечение изображений, таблицы, отчёт
  `import/report.md`, экспорт TeX.
- `add chapter`, `add part`, `list`, `status`, `check`, `plan --sync`.
- Сборка HTML/PDF через WeasyPrint; TOC, callout, формулы, код, рисунки.
- Опциональная сборка LaTeX (`build --tex`, `tex`, `tex --pdf`).
- `preview` с локальным HTTP-сервером и `--watch`.
- `doctor` для Python, WeasyPrint, шрифтов, Pandoc, python-docx, LibreOffice,
  TeX, Git и прав записи.
- Тесты, CI, документация и эталонная демо-книга.

### Known limitations

- Повторный импорт в существующий проект не поддерживается (только новый
  проект или `--force`).
- `.doc` требует LibreOffice; `.docx` работает без него.
- Сложные объекты DOCX (text boxes, merged cells, OMML без Pandoc)
  упрощаются и попадают в предупреждения отчёта.
- Компиляция LaTeX и импорт `.doc` в CI — необязательные job.
