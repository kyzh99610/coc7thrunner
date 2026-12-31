"""People who press whatever is in front of them and type nonsense: nothing may break, leak or be saved unreadable."""
from __future__ import annotations

from itertools import count
import logging
from pathlib import Path
import random
import re

import pytest

from coc_runner.config import Settings
from coc_runner.domain import dice
from tests.table import Control, Form, Page
from tests.test_full_campaign import Campaign, _SeededDice

NONSENSE = ("<script>alert(1)</script>", '"><img src=x onerror=alert(2)>', "第一行\n第二行", "😀 笑一下", "  空格  ",
            "\u200b零宽", "O'Brien & Co. {x} %s ${y}", "１２３", "a", "好" * 60, "我看看门后面。")
#: Leaving, throwing a campaign away or starting another one would end the evening early.
NOT_TONIGHT = re.compile(r"/(delete|join|lifecycle|scenario-resolution|follow-up|pictures|restore)$|/access/|/import|workcop")
ALLOWED = {200, 400, 403, 404, 409}


def _answer(control: Control, chance: random.Random, number: count[int]) -> str:
    given = control.given
    if control.kind == "select":
        options = [option for option in control.options if option or not control.required] or [control.value]
        return chance.choice(options)
    if control.kind == "number":
        low = int(float(given.get("min") or 0))
        return control.value or str(chance.randint(low, max(low, int(float(given.get("max") or 99)))))
    if control.kind == "time":
        return control.value or f"{chance.randint(0, 23):02d}:{chance.randint(0, 59):02d}"
    if control.kind not in {"text", "textarea", "search"}:
        return control.value
    value = chance.choice(NONSENSE)
    value = value + str(next(number)) if len(value) > 5 else value
    if given.get("pattern") and not re.fullmatch(str(given["pattern"]), value):
        return control.value
    return value[:int(given.get("maxlength") or 4000)]


def _fill(form: Form, chance: random.Random, number: count[int]) -> dict[str, str | list[str]]:
    sent: dict[str, list[str]] = {}
    for control in form.controls:
        if control.disabled:
            continue
        if control.kind == "hidden":
            sent.setdefault(control.name, []).append(control.value)
        elif control.kind == "checkbox":
            if control.required or chance.random() < .5:
                sent.setdefault(control.name, []).append(control.value)
        elif control.kind == "radio":
            if control.name not in sent or chance.random() < .5:
                sent[control.name] = [control.value]
        elif control.required or chance.random() < .7:
            sent.setdefault(control.name, []).append(_answer(control, chance, number))
        else:
            sent.setdefault(control.name, []).append(control.value)
    return {name: values[0] if len(values) == 1 else values for name, values in sent.items()}


def _kept_from_players(table: Campaign) -> list[str]:
    scenario = table.state().scenario
    hidden = [clue.text for clue in scenario.clues if clue.status == "undiscovered"]
    notes = [note for owner in (*scenario.scenes, *scenario.npcs) for note in owner.keeper_notes]
    return [text for text in hidden + notes if len(text) > 12]


@pytest.mark.parametrize(("template", "players"), [
    ("fog_harbor_bells", 3), ("midnight_archive", 2), ("last_empty_car", 1), ("missing_rainfall", 4),
])
def test_random_buttons_never_break_the_table(
    template: str, players: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(dice, "random", _SeededDice(template))
    chance, number = random.Random(template), count(1)
    table = Campaign(Settings(db_url=f"sqlite:///{(tmp_path / 'table.db').as_posix()}"), template, players)
    table.keeper.press("/keeper/lifecycle")
    pressed: dict[str, int] = {}
    try:
        for _ in range(90):
            actor = chance.choice(list(table.seats))
            seat = chance.choice((table.keeper, table.seats[actor]))
            page = table.desk() if seat is table.keeper else table.own_page(actor)
            if seat is not table.keeper:
                assert not [text for text in _kept_from_players(table) if text in page.html]
            assert "<script>alert" not in page.html and "<img src=x" not in page.html
            offered = [form for form in page.forms if form.method == "post" and form.buttons and not NOT_TONIGHT.search(form.action)]
            # Whatever has been tried least comes first, so that a short evening still sees many different forms.
            form = min(offered, key=lambda one: (pressed.get(re.sub(r"[^/]*\d[^/]*", "", one.action), 0), chance.random()))
            button = chance.choice([one for one in form.buttons if not one.disabled] or [None])
            address = button.kind if button and button.kind.startswith("/") else form.action
            name = re.sub(r"[^/]*\d[^/]*", "", form.action)
            pressed[name] = pressed.get(name, 0) + 1
            if button is None or NOT_TONIGHT.search(address):
                continue
            answers = _fill(form, chance, number) | ({button.name: button.value} if button.name else {})
            origin = re.match(r"https?://[^/]+", page.url)[0]
            response = seat.browser.post(address, data=answers, headers={"origin": origin})
            assert response.status_code in ALLOWED, f"{seat.name} {address} {answers} → {response.status_code}"
            assert not (wrong := Page(response.text, str(response.url)).problems()), f"{seat.name} {address} {answers}: {wrong}"
        assert len(pressed) > 30
        assert not [record for record in caplog.records if record.levelno >= logging.ERROR]
    finally:
        table.leave()
