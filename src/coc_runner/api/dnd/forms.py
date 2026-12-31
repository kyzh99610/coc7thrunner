"""Reading what people typed. Anything wrong becomes one plain sentence that names the box."""

from __future__ import annotations

from collections.abc import Mapping

from coc_runner.dnd.rules import Refusal, read_amount

Form = Mapping[str, str]


def words(form: Form, key: str, label: str = "", *, limit: int = 200, needed: bool = False) -> str:
    text = form.get(key, "").replace("\r\n", "\n").strip()
    if needed and not text:
        raise Refusal(f"“{label}”还没写。")
    if len(text) > limit:
        raise Refusal(f"“{label or '这一段'}”最多 {limit} 个字，现在有 {len(text)} 个。")
    return text


def line(form: Form, key: str, label: str = "", *, limit: int = 200, needed: bool = False) -> str:
    return " ".join(words(form, key, label, limit=limit, needed=needed).split())


def number(form: Form, key: str, label: str, low: int, high: int, default: int | None = None) -> int:
    text = form.get(key, "").strip().replace("−", "-").replace("＋", "+").replace("－", "-")
    if not text and default is not None:
        return default
    try:
        value = int(text)
    except ValueError:
        raise Refusal(f"“{label}”要填一个整数。") from None
    if not low <= value <= high:
        raise Refusal(f"“{label}”要在 {low} 到 {high} 之间。")
    return value


def maybe(form: Form, key: str, label: str, low: int, high: int) -> int | None:
    return number(form, key, label, low, high) if form.get(key, "").strip() else None


def ticked(form: Form, key: str) -> bool:
    return form.get(key, "") not in {"", "0", "false"}


def picked(form: Form, prefix: str) -> list[str]:
    """Names of the boxes ticked in one group: ``target_<id>``."""
    return [key.removeprefix(prefix) for key, value in form.items() if key.startswith(prefix) and value]


def one_of(form: Form, key: str, label: str, options: object, default: str = "") -> str:
    value = form.get(key, "").strip() or default
    if value not in options:  # type: ignore[operator]
        raise Refusal(f"“{label}”先选一项。")
    return value


def amount(form: Form, key: str, label: str, *, needed: bool = False) -> str:
    text = line(form, key, label, limit=60, needed=needed)
    return str(read_amount(text, what=label)) if text else ""
