# Демо-книга

Книга, собранная из Markdown-глав.

Автор: — · Язык: ru

## Быстрый старт

```bash
skribisto check
skribisto list
skribisto build --open
```

Если установлен TeX:

```bash
skribisto tex --pdf
```

## Структура

- `book.yaml` — структура книги и настройки сборки.
- `chapters/` — главы Markdown.
- `figures/` — рисунки, `assets/` — обложка и логотипы.
- `theme/book.css` — оформление PDF/HTML.
- `out/` — артефакты сборки, не коммитится.
## Полезные команды

```bash
skribisto add chapter "Название" --part 1 --target-words 3000
skribisto plan --sync
skribisto status
skribisto doctor
```
