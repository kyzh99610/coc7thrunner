"""Once the book is burnt, nobody reads it aloud any more: one big thing that has happened shuts the door on another."""
from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.scenario_form import draft_form_values, parse_draft
from coc_runner.domain import auto_table
from coc_runner.domain.belongings import undoes
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from tests.test_authored_alternative_outcome_routes import confirm, start
from tests.test_authored_ending_exclusions import tide_payload
from tests.test_authored_keeper_outcome import record
from tests.test_authored_npc_schedule import state

BURNT, READ = 16, 7


def burnt_payload() -> dict[str, Any]:
    data = tide_payload()
    for row in data["keeper_outcomes"]:
        row.pop("requires_player_declaration", None)
        if row["key"] == READ:
            row["ruled_out_by"] = [BURNT]
    return data


@pytest.mark.parametrize("refs", [[READ], [33], [BURNT, BURNT], ["16"], [31]])
def test_it_names_other_outcomes_that_exist(refs: list[object]) -> None:
    data = burnt_payload()
    next(row for row in data["keeper_outcomes"] if row["key"] == READ)["ruled_out_by"] = refs
    with pytest.raises(ValidationError, match="1 validation error for Scenari"):
        ScenarioAuthoringDraft.model_validate(data)


def test_the_editor_keeps_it(client: TestClient) -> None:
    authored = ScenarioAuthoringDraft.model_validate(burnt_payload())
    fields = draft_form_values(authored)
    assert fields[f"result_{READ}_ruled_out_by"] == str(BURNT) and parse_draft(fields) == authored
    with pytest.raises(ValueError, match="办不成”读不出来"):
        parse_draft(fields | {f"result_{READ}_ruled_out_by": "十六"})
    page = client.post("/app/scenarios/import", files={"scenario_file": ("burnt.json", authored.model_dump_json().encode(), "application/json")})
    assert page.status_code == 200 and "这些做成了，这一件就办不成" in page.text


def test_what_is_burnt_is_not_read_aloud(client: TestClient) -> None:
    sid = start(client, data=burnt_payload())
    read = f"{state(client, sid).scenario.scenario_id}.outcome.{READ}"
    assert read in {beat.beat_id for beat in auto_table._undecided(state(client, sid))}
    confirm(client, state(client, sid), BURNT)
    now = state(client, sid)
    assert read not in {beat.beat_id for beat in auto_table._undecided(now)}
    assert "别的事已经做成，这一件办不成了" in client.get(f"/app/sessions/{sid}/keeper").text
    refused = record(client, now, confirmed_beat_id=read, visibility_scope="investigator_private", recipient_actor_id="investigator-1", recipient_actor_ids=[])
    assert refused.status_code in {400, 409}


def test_a_book_burns_in_any_stove(client: TestClient) -> None:
    data = burnt_payload()
    burnt = next(row for row in data["keeper_outcomes"] if row["key"] == BURNT)
    burnt.update(title="把名册烧掉", anywhere=True, scene=2)
    authored = ScenarioAuthoringDraft.model_validate(data)
    assert parse_draft(draft_form_values(authored)) == authored
    sid = start(client, data=data)
    now = state(client, sid)
    beat = f"{now.scenario.scenario_id}.outcome.{BURNT}"
    assert now.current_scene.scene_id != next(one for one in now.scenario.beats if one.beat_id == beat).keeper_outcome.scene_id
    assert beat in {one.beat_id for one in auto_table.decisions_here(now, "我从怀里掏出名册，把名册塞进炉子。")}
    assert beat not in {one.beat_id for one in auto_table.decisions_here(now, "我翻开名册，一行行看。")}
    confirm(client, now, BURNT)
    assert beat in state(client, sid).progress_state.completed_beats
    with pytest.raises(ValidationError, match="在哪儿都算"):
        ScenarioAuthoringDraft.model_validate({**data, "keeper_outcomes": [{**burnt, "requires_player_declaration": True}]})


@pytest.mark.parametrize("said, title, is_it", [
    ("我把旧秤砸碎，沉进河里。", "把旧秤砸碎沉进河里", True), ("我把秤扔进江里。", "把旧秤砸碎沉进河里", True), ("我从鞋里抽出名册，把名册点着。", "把乘客名册烧掉", True),
    ("我把旧秤擦干净。", "把旧秤砸碎沉进河里", False), ("我把信烧掉。", "把乘客名册烧掉", False), ("我把名册烧掉。", "拿名册当面对质", False)])
def test_undoing_what_the_ending_hangs_on(said: str, title: str, is_it: bool) -> None:
    assert undoes(said, title) is is_it


def test_what_counts_as_undone_stands_in_the_note() -> None:
    title, note = "把乘客名册烧掉或撕碎", "写着姓名的名册、名单真的毁了，拼不回来。登记联藏起来、撕下一角都不算。"
    assert undoes("我夺过周叙手里的名单，撕碎了。", title, note, ["周叙"])
    assert not undoes("我夺过周叙手里的名单。", title, note, ["周叙"]) and not undoes("我把登记联撕碎。", title, note)
