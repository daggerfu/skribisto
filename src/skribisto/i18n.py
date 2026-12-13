"""Tiny message catalogue used by the CLI and generated files.

Skribisto supports Russian and English templates.  Runtime messages choose
the book language when it is known and fall back to English otherwise.  The
catalogue is intentionally small: generated documents carry most of the
localised text.
"""

from __future__ import annotations

MESSAGES: dict[str, dict[str, str]] = {
    "book_created": {
        "ru": "Книга создана: {path}",
        "en": "Book created: {path}",
    },
    "project_not_found": {
        "ru": "book.yaml не найден. Запустите из каталога книги или укажите --project PATH.",
        "en": "book.yaml not found. Run from a book directory or pass --project PATH.",
    },
    "warnings": {"ru": "Предупреждения", "en": "Warnings"},
    "next_steps": {"ru": "Дальше", "en": "Next steps"},
    "nothing_to_do": {"ru": "Нечего делать.", "en": "Nothing to do."},
    "dry_run": {"ru": "Пробный запуск, файлы не изменяются.", "en": "Dry run, no files changed."},
    "missing": {"ru": "отсутствует", "en": "missing"},
    "kept": {"ru": "сохранено", "en": "kept"},
    "added": {"ru": "добавлено", "en": "added"},
    "skipped": {"ru": "пропущено", "en": "skipped"},
    "errors": {"ru": "Ошибки", "en": "Errors"},
    "chapter": {"ru": "Глава", "en": "Chapter"},
    "part": {"ru": "Часть", "en": "Part"},
}


def normalize_lang(lang: str | None) -> str:
    return "ru" if (lang or "").lower().startswith("ru") else "en"


def t(key: str, lang: str | None = None, **values: object) -> str:
    """Return a localised message, formatting values when supplied."""
    entry = MESSAGES.get(key, {})
    template = entry.get(normalize_lang(lang)) or entry.get("en") or entry.get("ru") or key
    try:
        return template.format(**values)
    except (KeyError, IndexError):
        return template


def month_name(month: int, lang: str = "ru") -> str:
    ru = (
        "января", "февраля", "марта", "апреля", "мая", "июня",
        "июля", "августа", "сентября", "октября", "ноября", "декабря",
    )
    en = (
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    )
    names = ru if normalize_lang(lang) == "ru" else en
    return names[max(1, min(12, month)) - 1]
