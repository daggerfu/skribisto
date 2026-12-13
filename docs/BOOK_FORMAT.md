# Формат книги

## `book.yaml`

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

import:                     # необязательно
  source: "import/manuscript.docx"
  source_sha256: "..."
  engine: "pandoc"
  imported_at: "2026-12-13T12:00:00Z"
  split: "heading:1"
  format: "markdown"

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
  latex_engine: "auto"
  latex_converter: "auto"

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
      - file: "chapters/01-decision-model.md"
        number: "1"
        title: "Что такое decision model"
        status: "draft"
        target_words: 3000
```

### Поля главы

| Поле | Обяз. | Значение |
|---|---|---|
| `file` | да | путь к Markdown относительно корня |
| `number` | да | `"0"`, `"1"`, `"A"`; строка |
| `title` | да | заголовок для TOC и PDF |
| `kicker` | нет | надпись над заголовком |
| `status` | нет | `planned`, `draft`, `review`, `final` |
| `target_words` | нет | цель по словам |
| `skip_exercises` | нет | не требовать `## Упражнения` |
| `description` | нет | краткий бриф для `PLAN.md` |

### Совместимость

- `cover_image`, `cover_kicker`, `cover_image_credit` отображаются на `cover`;
- `output` на верхнем уровне поддерживается;
- отсутствие `build`, `theme`, `fonts` допустимо;
- неизвестные ключи сохраняются;
- `parts[].chapters[].file` может указывать в `src/`;
- дубликаты ключей YAML запрещены.

## Контракт главы

````markdown
# Заголовок главы

## 1.1 Первый раздел

Текст.

> **Ловушка.** Конкретная проблема.

```python
print("hello")
```

<figure>
  <img src="figures/foo.png" alt="...">
  <figcaption>Рис. 1.1. Подпись.</figcaption>
</figure>

## Упражнения

1. ...
````

Правила:

1. Ровно один H1.
2. H1 совпадает с `title` (в `check` — warning, в `--strict` — error).
3. H2 с номером `<number>.<k>` попадает в оглавление.
4. `## Упражнения` / `## Exercises` — последний раздел, если не
   `skip_exercises`.
5. Код — fenced blocks с языком.
6. Таблицы — pipe tables.
7. Сырой HTML разрешён для фигур, формул и include.
8. Формулы — `$...$`, `$$...$$`, `:::formula ... :::`.
9. Пути — POSIX, относительно корня проекта.

## Include и snippet

```markdown
<!-- include: code/python/example.py -->
<!-- include: code/python/example.py lang=python title="example.py" -->
<!-- snippet: data/ch01-overview.md -->
```

Include вставляет код с подсветкой, snippet — Markdown с рекурсивной
обработкой. Циклы и выход за корень проекта запрещены.

## Рисунки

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

Оба варианта дают `.figure`/`.figure-caption` в HTML и `figure` в LaTeX.

## Формулы

```markdown
In text: $p_i = \frac{e^{z_i}}{\sum_j e^{z_j}}$.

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

В HTML/PDF формулы рендерятся matplotlib mathtext в PNG с кэшем в
`out/.cache/formulas`. При ошибке остаётся `<code>` с исходным LaTeX.
В LaTeX используются нативные `\(...\)`/`\[...\]`.

## Статусы и объём

`target_words` — ориентир для `status`, `plan` и предупреждений `check`.
Слова считаются без кода, директив, URL и HTML-тегов.
