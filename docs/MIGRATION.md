# Миграция и `adopt`

`adopt` подключает существующий книжный проект к Skribisto, не меняя его
структуру. Для готовой рукописи DOC/DOCX используйте
[`import`](IMPORT.md).

## Что сохраняется

- `book.yaml` не переписывается;
- `src/` не переименовывается в `chapters/`;
- `figures/`, `data/`, `scripts/`, `images/`, `assets/`, `theme/` не
  трогаются;
- существующие `PLAN.md`, `AUTHORING.md`, `README.md`, `.gitignore`,
  `theme/book.css` не перезаписываются;
- существующие `build.py`/`texbuild.py` остаются, Skribisto их игнорирует.

## Что добавляется

- `README.md`, если нет;
- `.gitignore`, если нет;
- `theme/book.css`, если нет;
- `out/.gitkeep`;
- `PLAN.md`, если нет и `--with-plan`;
- `AUTHORING.md`, если нет и `--with-authoring`.

## Варианты запуска

```bash
# копия проекта
skribisto adopt /content/kev/book --copy-to books/kev

# добавить недостающее прямо в существующий каталог
skribisto adopt /content/girls_analys/book --in-place

# посмотреть действия без записи
skribisto adopt /content/kev/book --copy-to books/kev --dry-run
```

Отчёт:

```text
Adopted /content/kev/book -> books/kev
  kept    src/ (61 chapters)
  kept    PLAN.md
  added   README.md
  added   .gitignore
  added   theme/book.css
  added   out/.gitkeep
```

После `adopt`:

```bash
skribisto --project books/kev check
skribisto --project books/kev build
```

## Legacy-ключи

Старые манифесты `kev/book` и `girls_analys/book` загружаются как есть:

- `cover_image`, `cover_kicker`, `cover_image_credit` отображаются на
  `cover`;
- отсутствие `build`, `theme`, `fonts` допустимо;
- главы могут лежать в `src/`;
- неизвестные ключи сохраняются при round-trip.

## Проверка на реальных книгах

Тесты используют уменьшенные копии конфигов:
`tests/fixtures/legacy-kev/book.yaml` и
`tests/fixtures/legacy-girls/book.yaml`. Полный прогон на копиях
`/content/kev/book` и `/content/girls_analys/book` выполняется вручную;
оригиналы не изменяются.
