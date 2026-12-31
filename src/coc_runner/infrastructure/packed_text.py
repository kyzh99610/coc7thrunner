"""Every step of a campaign keeps a whole copy of the table. Packed, a long evening stays a small file."""
from __future__ import annotations

import zlib

from sqlalchemy import ColumnElement, Text, func
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator


def unpack(value: str | bytes | None) -> str | None:
    """The text of a stored copy; copies made before packing are still plain. A damaged one reads as empty."""
    if not isinstance(value, bytes):
        return value
    try:
        return zlib.decompress(value).decode("utf-8")
    except (zlib.error, UnicodeDecodeError):
        return ""


class PackedText(TypeDecorator[str]):
    impl = Text
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect: Dialect) -> str | bytes | None:
        # SQLite keeps bytes in a text column as they are, so the table itself does not change.
        if value is None or dialect.name != "sqlite":
            return value
        return zlib.compress(value.encode("utf-8"), 1)

    def process_result_value(self, value: str | bytes | None, dialect: Dialect) -> str | None:
        return unpack(value)


def plain(column: ColumnElement[str]) -> ColumnElement[str]:
    """The same column as text inside a query; every SQLite connection knows this function."""
    return func.saved_text(column, type_=Text)
