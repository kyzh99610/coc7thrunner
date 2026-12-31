from __future__ import annotations

import hashlib
import json
from html.parser import HTMLParser
from typing import Any

import pytest

from coc_runner.api.web_keeper_page import default_keeper_tab, render_keeper_tool
from tests.test_keeper_clock_resource_refresh import Table, _state, _submit, table
from tests.test_web_session_role_access import LOCAL_ORIGIN
from tests.test_wound_consciousness import _injure


TABS = {f"keeper-tools-{key}" for key in (
    "investigation", "checks", "npcs", "party", "combat", "wounds", "time", "ending", "module", "saves",
)}


class Desk(HTMLParser):
    def __init__(self, html: str) -> None:
        super().__init__()
        self.default = ""
        self.panels: list[str] = []
        self.form_actions: list[str] = []
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if values.get("id") == "keeper-tools":
            self.default = str(values.get("data-tab-default"))
        if values.get("data-tab-panel"):
            self.panels.append(str(values["data-tab-panel"]))
        if tag == "form":
            self.form_actions.append(str(values.get("action") or ""))


@pytest.mark.parametrize("snapshot,tab", [
    ({"status": "planned"}, "investigation"), ({"status": "active"}, "investigation"),
    ({"status": "completed"}, "ending"),
    ({"status": "active", "combat_context": {"status": "active"}}, "investigation"),
    ({"status": "active", "combat_context": {"status": "resolved"}}, "investigation"),
    ({"status": "active", "chase_context": {"status": "setup"}}, "investigation"),
    ({"status": "active", "chase_context": {"status": "awaiting_keeper_resolution"}}, "investigation"),
    ({"status": "active", "chase_context": {"status": "resolved"}}, "investigation"),
])
def test_the_desk_opens_on_what_the_table_is_doing(snapshot: dict[str, Any], tab: str) -> None:
    assert default_keeper_tab(snapshot) == f"keeper-tools-{tab}"


@pytest.mark.parametrize("field,value", [
    ("current_hit_points", 0), ("is_unconscious", True), ("is_dying", True),
    ("rescue_window_open", True), ("pending_damage_context", {"source": "hit"}),
])
def test_an_urgent_wound_opens_first(field: str, value: Any) -> None:
    snapshot = {"status": "active", "character_states": {"a": {field: value}}}
    assert default_keeper_tab(snapshot) == "keeper-tools-wounds"
    snapshot["character_states"]["a"]["death_confirmed"] = True
    assert default_keeper_tab(snapshot) == "keeper-tools-investigation"


def test_a_refused_form_opens_its_own_tab_even_during_combat() -> None:
    snapshot = {"status": "active", "combat_context": {"status": "active"}}
    assert default_keeper_tab(snapshot, npc_feedback=True) == "keeper-tools-npcs"
    assert default_keeper_tab(snapshot, time_feedback=True) == "keeper-tools-time"
    assert default_keeper_tab({"status": "active"}, pending_checks=True) == "keeper-tools-checks"


def test_a_drawer_escapes_its_title_and_disappears_when_empty() -> None:
    form = '<form method="post" action="/original"></form>'
    drawer = render_keeper_tool("<script>标题</script>", form, hint="说明<img>", anchor='x"')
    assert "<script>" not in drawer and "说明&lt;img&gt;" in drawer
    assert 'id="x&quot;"' in drawer and form in drawer and " open" not in drawer.split(">", 1)[0]
    assert " open" in render_keeper_tool("检定", form, count=2).split(">", 1)[0]
    assert render_keeper_tool("检定", "  ") == ""


def test_reading_the_desk_never_writes_and_players_never_get_it(table: Table) -> None:
    _, keeper, players, sid, db = table
    before = _state(table).model_dump(mode="json")
    digest = hashlib.sha256(db.read_bytes()).hexdigest()
    page = keeper.get(f"/app/sessions/{sid}/keeper")
    assert page.status_code == 200 and page.headers["cache-control"] == "no-store"
    desk = Desk(page.text)
    assert desk.default == "keeper-tools-investigation"
    assert set(desk.panels) >= TABS and len(desk.panels) == len(set(desk.panels))
    assert any(action.endswith("/keeper/narration") for action in desk.form_actions)
    for index, player in enumerate(players, 1):
        assert player.get(f"/app/sessions/{sid}/keeper").status_code == 403
        own = player.get(f"/app/sessions/{sid}/investigator/investigator-{index}")
        assert own.status_code == 200
        assert "keeper-tools" not in own.text
        assert not any("/keeper/" in action for action in Desk(own.text).form_actions)
    assert _state(table).model_dump(mode="json") == before
    assert hashlib.sha256(db.read_bytes()).hexdigest() == digest


def test_actual_combat_wound_and_stale_submission_remain_safe(table: Table, monkeypatch: pytest.MonkeyPatch) -> None:
    prompt_id = _injure(table, monkeypatch)
    before = _state(table).model_dump(mode="json")
    page = table[1].get(f"/app/sessions/{table[3]}/keeper")
    assert Desk(page.text).default == "keeper-tools-investigation"
    assert f'value="{prompt_id}"' in page.text
    assert _submit(table, "wounds/investigator-1/consciousness", {
        "prompt_id": prompt_id, "check_confirmed": "true", "expected_state_version": 1,
    }).status_code == 409
    assert _state(table).model_dump(mode="json") == before


def test_refused_narration_keeps_the_text_on_the_page(table: Table, monkeypatch: pytest.MonkeyPatch) -> None:
    _injure(table, monkeypatch)
    before = _state(table).model_dump(mode="json")
    text = "尚未提交的主持文字，不应丢失。"
    response = table[1].post(f"/app/sessions/{table[3]}/keeper/narration", data={
        "operator_id": _state(table).keeper_id, "expected_state_version": _state(table).state_version,
        "narration_text": text, "visibility_scope": "public", "narration_confirmed": "false",
    }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
    assert response.status_code == 400
    assert _state(table).model_dump(mode="json") == before
