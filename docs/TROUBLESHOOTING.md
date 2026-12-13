# Troubleshooting

Сначала всегда:

```bash
skribisto doctor
skribisto doctor --latex
skribisto doctor --import
```

## WeasyPrint не ставится или PDF пустой

WeasyPrint требует Pango/Cairo/HarfBuzz.

- macOS: `brew install pango libffi`
- Debian/Ubuntu: `sudo apt install libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b libffi-dev`
- Fedora: `sudo dnf install pango cairo gdk-pixbuf2`

Проверка: `python -c "import weasyprint; print(weasyprint.__version__)"`.

## Кириллица выглядит квадратами

Задайте установленные шрифты в `book.yaml`:

```yaml
fonts:
  main: "DejaVu Serif"
  sans: "DejaVu Sans"
  mono: "DejaVu Sans Mono"
```

`doctor` показывает, какие шрифты найдены. В CI/контейнерах часто нужен
`fonts-liberation` или `fonts-dejavu`. В LaTeX `preamble.tex` проверяет
шрифт через `\IfFontExistsTF` и откатывается на DejaVu/Liberation/TeX Gyre,
поэтому книга собирается даже без точного шрифта из `book.yaml`.

## Pandoc не найден

Для импорта `.docx` это не фатально — сработает `python-docx`. Для TeX
экспорта Pandoc обязателен.

```bash
pip install 'skribisto[import]'   # pypandoc-binary
# или
brew install pandoc
sudo apt install pandoc
```

## LibreOffice не найден (`.doc`)

Нужен только для старого `.doc`. `.docx` импортируется без него.

- macOS: `brew install --cask libreoffice`
- Debian/Ubuntu: `sudo apt install libreoffice-writer`

Либо сконвертируйте файл в `.docx` вручную и импортируйте его.

## Нет LaTeX-движка

`skribisto tex` создаёт `.tex` и без TeX. Для PDF нужен XeLaTeX, LuaLaTeX
или Tectonic:

- macOS: MacTeX
- Debian/Ubuntu: `sudo apt install texlive-xetex texlive-lang-cyrillic texlive-latex-extra`
- Tectonic: `brew install tectonic` / `sudo apt install tectonic`

`skribisto doctor --latex` подскажет, каких пакетов не хватает.

## Ошибка TeX-компиляции

Смотрите `out/latex/main.log`; CLI печатает последние 40 строк. Частые
причины: отсутствующий пакет `tcolorbox`/`fvextra`, неверный шрифт,
незакрытая формула.

## `check` не видит главу

Проверьте `file` в `book.yaml`: путь относительно корня проекта, POSIX,
без выхода за корень. Файлы в `chapters/`/`src/`, не указанные в манифесте,
дают предупреждение.

## `import` требует `--force`

Каталог назначения не пуст. Skribisto не перезаписывает существующие
проекты без явного `--force`. Это защита от потери рукописи.

## Warning «sha256 исходника не совпадает»

DOC/DOCX обновился после импорта. Создайте новый проект или вручную
перенесите изменения: автоматический повторный импорт в 0.1 не поддержан.

## `--watch` не пересобирает

`--watch` следит за `book.yaml`, главами, `theme/`, `assets/`, `figures/`,
`data/`, `code/`. Изменения вне проекта игнорируются. `preview --watch`
пересобирает файлы, но страницу нужно обновить вручную — auto-reload не
входит в 0.1.
