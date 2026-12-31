"""The one way to look for something on a page."""

from __future__ import annotations

from collections.abc import Mapping
from html import escape


def render_search(
    action: str, query: str, *, label: str, placeholder: str = "", name: str = "q", anchor: str = "",
    keep: Mapping[str, object] | None = None, clear_href: str = "", more: str = "",
) -> str:
    """`keep` are other conditions already in force, `more` is anything that belongs in the same form."""
    hidden = "".join(
        f'<input type="hidden" name="{escape(key, quote=True)}" value="{escape(str(value), quote=True)}">'
        for key, value in (keep or {}).items()
    )
    mark = f"#{anchor}" if anchor else ""
    clear = (
        f'<a class="button-link ghost" href="{escape(clear_href + mark, quote=True)}">看全部</a>'
        if clear_href else ""
    )
    return (
        f'<form method="get" action="{escape(action + mark, quote=True)}" role="search" aria-label="{escape(label, quote=True)}">'
        f'{hidden}<div class="search-line"><input name="{name}" type="search" maxlength="120" value="{escape(query, quote=True)}"'
        f' aria-label="{escape(label, quote=True)}" placeholder="{escape(placeholder, quote=True)}">'
        f'<button class="button-button secondary" type="submit">查找</button>{clear}</div>{more}</form>'
    )
