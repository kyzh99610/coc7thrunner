"""Small helpers for reading browser forms."""

from __future__ import annotations

from urllib.parse import parse_qsl

from fastapi import Request


def normalize_form_text(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip()


async def read_form_payload(
    request: Request, *, unique: tuple[str, ...] = (), reject_duplicates: bool = False,
) -> dict[str, str]:
    body = (await request.body()).decode("utf-8")
    form: dict[str, str] = {}
    for key, value in parse_qsl(body, keep_blank_values=True):
        if reject_duplicates and key in form:
            raise ValueError("duplicate_form_field")
        if key in unique and key in form:
            # Leave ambiguous confirmations invalid for the setup validator.
            form[key] = ""
        else:
            form[key] = value
    return form
