"""Small pieces of HTML that the D&D pages share."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from html import escape

from coc_runner.api.web_app_layout import local_time
from coc_runner.api.web_keeper_page import fill_with
from coc_runner.dnd.rules import MODES
from coc_runner.table_address import seat_path, table_path

Options = Sequence[tuple[str, str]]


def e(value: object) -> str:
    return escape(str(value), quote=True)


class Forms:
    """Forms of one page. Each carries a key that counts only once, so a double click is one action."""

    def __init__(self, base: str, *, version: int, actor: str) -> None:
        self._base, self._key, self._made = base, f"{version}:{actor}", 0

    def __call__(
        self, what: str, body: str, button: str = "", *, hidden: Mapping[str, object] | None = None, css: str = "form-stack", look: str = "",
        confirm: str = "", anchor: str = "", extra: str = "",
    ) -> str:
        self._made += 1
        fixed = "".join(f'<input type="hidden" name="{e(key)}" value="{e(value)}" />' for key, value in (hidden or {}).items())
        press = (f'<button class="button-button {e(look)}" type="submit"' + (f' data-confirm="{e(confirm)}"' if confirm else "") + f">{e(button)}</button>"
                 if button else "")
        return (f'<form method="post" action="{e(self._base)}/do/{e(what)}" class="{e(css)}"{f" id={chr(34)}{e(anchor)}{chr(34)}" if anchor else ""}>'
                f'<input type="hidden" name="request_id" value="{e(self._key)}:{self._made}" />{fixed}{body}'
                + (f'<div class="toolbar">{press}{extra}</div>' if extra else press) + "</form>")

    def other(self, what: str, button: str, *, look: str = "ghost") -> str:
        """A second button of the same form that does something else."""
        return f'<button class="button-button {e(look)}" type="submit" formaction="{e(self._base)}/do/{e(what)}" formnovalidate>{e(button)}</button>'


def desk_forms(table_id: str, version: int) -> Forms:
    return Forms(table_path(table_id), version=version, actor="dm")


def seat_forms(table_id: str, hero_id: str, version: int) -> Forms:
    return Forms(seat_path(table_id, hero_id), version=version, actor=hero_id)


def pick(name: str, label: str, options: Options, value: object = "", *, blank: str = "", needed: bool = False, when: str = "", hint: str = "",
         aims: bool = False) -> str:
    """``aims``: touching somebody in the turn order or on the map chooses them here."""
    head = f'<option value="">{e(blank)}</option>' if blank else ""
    rows = "".join(f'<option value="{e(key)}"{" selected" if str(key) == str(value) else ""}>{e(text)}</option>' for key, text in options)
    return (f'<label{f" data-when={chr(34)}{e(when)}{chr(34)}" if when else ""}>{e(label)}<select name="{e(name)}"{" required" if needed else ""}{" data-aims" if aims else ""}>{head}{rows}</select>'
            + (f'<span class="helper">{e(hint)}</span>' if hint else "") + "</label>")


def write(name: str, label: str, value: object = "", *, limit: int = 200, needed: bool = False, hint: str = "", example: str = "", when: str = "") -> str:
    return (f'<label{f" data-when={chr(34)}{e(when)}{chr(34)}" if when else ""}>{e(label)}<input name="{e(name)}" value="{e(value)}" maxlength="{limit}"'
            f'{" required" if needed else ""}{f" placeholder={chr(34)}{e(example)}{chr(34)}" if example else ""} autocomplete="off" />'
            + (f'<span class="helper">{e(hint)}</span>' if hint else "") + "</label>")


def count(name: str, label: str, value: object = "", *, low: int = 0, high: int = 9999, needed: bool = False, hint: str = "") -> str:
    return (f'<label>{e(label)}<input type="number" inputmode="numeric" name="{e(name)}" value="{e(value)}" min="{low}" max="{high}"{" required" if needed else ""} />'
            + (f'<span class="helper">{e(hint)}</span>' if hint else "") + "</label>")


def prose(name: str, label: str, value: str = "", *, rows: int = 3, limit: int = 6000, needed: bool = False, example: str = "", hint: str = "",
          anchor: str = "") -> str:
    """``anchor`` marks the box where one speaks: "/" goes there, and quick phrases land in it."""
    return (f'<label>{e(label)}<textarea{f" id={chr(34)}{e(anchor)}{chr(34)} data-say" if anchor else ""} name="{e(name)}" rows="{rows}" maxlength="{limit}"{" required" if needed else ""}'
            f'{f" placeholder={chr(34)}{e(example)}{chr(34)}" if example else ""}>{e(value)}</textarea>'
            + (f'<span class="helper">{e(hint)}</span>' if hint else "") + "</label>")


def tick(name: str, label: str, *, on: bool = False, value: str = "1", hint: str = "") -> str:
    return (f'<label class="checkbox-row"><input type="checkbox" name="{e(name)}" value="{e(value)}"{" checked" if on else ""} />'
            f'<span>{e(label)}{f"<span class={chr(34)}helper{chr(34)}>{e(hint)}</span>" if hint else ""}</span></label>')


def ticks(prefix: str, legend: str, people: Iterable[tuple[str, str]], *, on: Iterable[str] = ()) -> str:
    """Every box has its own name: the players' entrance refuses repeated ones."""
    chosen = set(on)
    boxes = "".join(tick(f"{prefix}{key}", text, on=key in chosen) for key, text in people)
    return f'<fieldset class="people-choice"><legend>{e(legend)}</legend>{boxes}</fieldset>' if boxes else ""


def phrases(into: str, starts: Iterable[tuple[str, str]], lead: str = "") -> str:
    """Words that go into a box with one tap, as (what the button says, what it writes). Dots are where one goes on writing."""
    buttons = "".join(f'<button type="button" data-put="{e(text)}" data-into="{e(into)}">{e(label)}</button>' for label, text in starts)
    return f'<div class="quick scrolls">{f"<span class={chr(34)}quick-lead{chr(34)}>{e(lead)}</span>" if lead else ""}{buttons}</div>'


def filled(anchor: str, text: str, **values: str) -> str:
    """A link that opens a form with these fields already chosen."""
    return f'<a href="#{e(anchor)}"{fill_with(**values)}>{e(text)}</a>'


def pips(name: str, left: int, most: int) -> str:
    """What one has left, as marks one can count at a glance."""
    marks = "●" * left + "○" * (most - left) if most <= 6 else f"{left}/{most}"
    return f'<span class="pips" aria-label="{e(name)} 剩 {left}，一共 {most}">{e(name)} <b>{marks}</b></span>'


def more(title: str, body: str, *, is_open: bool = False) -> str:
    return f'<details class="action-extras"{" open" if is_open else ""}><summary>{e(title)}</summary><div class="form-stack">{body}</div></details>' if body else ""


def drawer(title: str, body: str, *, hint: str = "", is_open: bool = False, anchor: str = "", fuller: bool = False) -> str:
    """``fuller``: put away at the simple level of detail."""
    return (f'<details class="keeper-tool{" fuller" if fuller else ""}"{f" id={chr(34)}{e(anchor)}{chr(34)}" if anchor else ""}{" open" if is_open else ""}><summary><strong>{e(title)}</strong>'
            + (f'<span class="helper">{e(hint)}</span>' if hint else "") + f'</summary><div class="keeper-tool-body">{body}</div></details>')


def card(title: str, body: str, *, anchor: str = "", css: str = "") -> str:
    return (f'<section class="surface {e(css)}"{f" id={chr(34)}{e(anchor)}{chr(34)}" if anchor else ""}>'
            + (f"<h2>{e(title)}</h2>" if title else "") + f"{body}</section>")


def tag(text: str, tone: str = "") -> str:
    return f'<span class="tag {e(tone)}">{e(text)}</span>'


def lines(text: str, css: str = "") -> str:
    return f'<div class="preserve-lines {e(css)}">{e(text)}</div>' if text else ""


def table_talk(forms: Forms, *, dm: bool = False, lately: str = "") -> str:
    """One line across the table: a question to the Dungeon Master, a word to the others. Never anybody's turn."""
    example = "例如 今天先到这一仗为止" if dm else "例如 这座桥有多宽？我能过个察觉吗？"
    return card("", (f'<ul class="event-list">{lately}</ul>' if lately else "") + forms("talk", write("text", "桌边说一句（不算行动）", limit=300, needed=True, example=example) + ("" if dm else tick("private", "只问主持人")), "说"),
                anchor="table-talk")


MODE_OPTIONS: Options = tuple(MODES.items())


def result_card(roll_id: str, title: str, details: Sequence[str], *, face: int | None, good: bool | None) -> str:
    tone = "" if good is None else "success" if good else "warn"
    die = f'<p class="die" data-sides="20" aria-label="骰面 {face}">{face}</p>' if face is not None else ""
    body = "".join(f"<p>{e(one)}</p>" for one in details if one)
    return (f'<section class="feedback-panel roll-result {tone}" role="status" data-result data-roll-id="{e(roll_id)}">{die}'
            f"<div><h2>{e(title)}</h2>{body}</div></section>")


def record_line(*, kind: str, name: str, text: str, at: str, private: bool, note: str = "", mark: str = "") -> str:
    when = " · ".join(one for one in (local_time(at) if at else "", e(mark)) if one)
    when = f' <span class="helper">{when}</span>' if when else ""
    if kind == "scene":
        return f'<li class="scene-mark"><h3>{e(text)}</h3></li>'
    who = f"<b>{e(name)}</b>：" if kind in {"say", "deed", "talk"} and name else ""
    text = f"（{text}）" if kind == "talk" else text
    whisper = f"{tag('私下')} " if private else ""
    behind = f'<span class="helper">{e(note)}</span>' if note else ""
    return f'<li class="said-{e(kind)}"><div class="preserve-lines">{whisper}{who}{e(text)}</div>{behind}{when}</li>'
