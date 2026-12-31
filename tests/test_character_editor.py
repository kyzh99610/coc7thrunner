"""The page where a character card is made: what it fills in, what it says is missing, and what it leaves alone."""
from __future__ import annotations

import re

from fastapi.testclient import TestClient
import pytest

from coc_runner.api.character_form import (
    apply_preset, card_so_far, correct_skill_bases, default_form_values, draft_from_form, normalize_form_values, skill_grid_rows,
    values_from_draft,
)
from coc_runner.application.investigator_creation import build_manual_investigator_source
from tests.test_manual_investigator_creation import _create_session, _form, _grid_form, _save_manual_card
from tests.test_standard_investigator_rolls import _input

NEW = "/app/investigators/new"
DRAFTS = "/app/investigators/workcopies"


def _said(values: dict[str, str]) -> list[str]:
    return [item.text for item in card_so_far(normalize_form_values(values)).problems]


def test_a_blank_page_says_what_is_missing_and_where_to_write_it(client: TestClient) -> None:
    card = card_so_far(default_form_values())
    assert {item.anchor for item in card.problems} == {"character-name", "character-background"}
    page = client.get(NEW).text
    for item in card.problems:
        assert item.text in page and f'<a href="#{item.anchor}">去填</a>' in page and f'id="{item.anchor}"' in page


def test_every_place_a_problem_points_to_is_on_the_page(client: TestClient) -> None:
    broken = _grid_form(_form()) | {
        "investigator_name": "", "occupation": "", "age": "8", "attribute_strength": "", "core_motivation": "",
        "weapons_text": "左轮手枪 | 射击（手枪） |  | 不知道 | 15 | 否 | 1 | 6 | 100 | 0",
    }
    anchors = {item.anchor for item in card_so_far(normalize_form_values(broken)).problems}
    anchors |= {item.anchor for item in card_so_far(normalize_form_values(broken | {"attribute_strength": "50"})).problems}
    assert anchors == {
        "character-name", "character-occupation", "character-age", "character-attributes", "character-background", "character-gear",
        "character-skills"}
    page = client.post(NEW, data=broken | {"intent": "recount"}).text
    assert all(f'id="{anchor}"' in page for anchor in anchors | {"character-age-adjustment"})


def test_a_complete_card_is_ready_exactly_when_it_can_be_saved(client: TestClient) -> None:
    values = _form(confirmed=True)
    assert _said(values) == []
    build_manual_investigator_source(draft_from_form(normalize_form_values(values)))
    assert client.post(NEW, data=values | {"intent": "save"}, follow_redirects=False).status_code == 303


def test_bases_that_follow_an_attribute_change_with_it() -> None:
    values = normalize_form_values(_grid_form(_form()))
    row = next(index for index, item in enumerate(skill_grid_rows(values)) if item["name"] == "闪避")
    values["attribute_dexterity"] = "80"
    values["skill_row_1_base"] = "26"
    correct_skill_bases(values, only_derived=True)
    assert values[f"skill_row_{row}_base"] == "40"
    # A fixed base somebody typed is only put right when they ask for it.
    assert values["skill_row_1_base"] == "26"
    correct_skill_bases(values)
    assert values["skill_row_1_base"] == "25"


def test_correcting_bases_keeps_skills_that_came_as_plain_text() -> None:
    values = normalize_form_values(_form())
    before = skill_grid_rows(values)
    correct_skill_bases(values)
    assert [row for row in skill_grid_rows(values) if row["name"]] == [row for row in before if row["name"]]


def test_choosing_another_start_keeps_who_the_person_is() -> None:
    values = normalize_form_values(_form())
    kept = ("investigator_name", "age", "core_motivation", "keeper_secret", "player_private_notes")
    before = {name: values[name] for name in kept}
    apply_preset(values, "field_medic")
    assert {name: values[name] for name in kept} == before
    assert values["preset_id"] == "field_medic" and any(row["name"] == "急救" for row in skill_grid_rows(values))


def test_an_empty_weapon_chance_follows_the_skill() -> None:
    values = _form() | {"weapons_text": "", "melee_weapons_text": "小刀 | 格斗（斗殴） |  | 1d4+DB | 是"}
    draft = draft_from_form(normalize_form_values(values))
    assert draft.melee_weapons[0].card_skill_value == draft.skills["格斗（斗殴）"]


def test_a_written_reason_is_enough_for_an_exception(client: TestClient) -> None:
    values = _grid_form(_form(confirmed=True)) | {"skill_row_1_base": "40"}
    assert client.post(NEW, data=values | {"intent": "save"}).status_code == 400
    values["keeper_skill_rule_override_reason"] = "主持人同意这项从四十开始。"
    page = client.post(NEW, data=values | {"intent": "recount"}).text
    assert "主持人破例 1 处" in page and _input(page, "skill_row_1_base") == "40"
    assert client.post(NEW, data=values | {"intent": "save"}, follow_redirects=False).status_code == 303


def _start(client: TestClient) -> dict[str, str]:
    page = client.get(NEW).text
    return _form(confirmed=True) | {
        key: _input(page, key) for key in ("creation_request_id", "character_workcopy_id", "character_workcopy_revision")}


def test_a_draft_saves_itself_and_goes_away_with_the_finished_card(client: TestClient) -> None:
    values = _start(client)
    quiet = {"X-CoC-Autosave": "1"}
    first = client.post(DRAFTS + "/save", data=values, headers=quiet).json()
    assert first == {"id": values["character_workcopy_id"], "revision": 1}
    stale = client.post(DRAFTS + "/save", data=values | {"traits": "旧窗口"}, headers=quiet)
    assert stale.status_code == 409 and stale.json()["message"]
    values["character_workcopy_revision"] = "1"
    assert "沈砚" in client.get(DRAFTS).text
    saved = client.post(NEW, data=values | {"intent": "save"}, follow_redirects=False)
    assert saved.status_code == 303 and "沈砚" not in client.get(DRAFTS).text
    # The button pressed twice.
    again = client.post(NEW, data=values | {"intent": "save"}, follow_redirects=False)
    assert again.status_code == 303 and again.headers["location"] == saved.headers["location"]


def test_a_draft_can_be_deleted_only_from_its_own_browser(client: TestClient) -> None:
    values = _start(client)
    client.post(DRAFTS + "/save", data=values)
    here = f"{DRAFTS}/{values['character_workcopy_id']}"
    with TestClient(client.app) as other:
        other.get(NEW)
        assert other.post(here + "/delete").status_code == 404
    assert client.get(here).status_code == 200
    assert client.post(here + "/delete", follow_redirects=False).status_code == 303
    assert client.get(here).status_code == 404 and client.post(here + "/delete").status_code == 404


def test_an_old_draft_written_as_text_opens_as_a_table() -> None:
    fields = {key: value for key, value in _grid_form(_form()).items()} | {
        "skill_entry_mode": "text", "skills_text": "侦查=25+10+0\n历史=5+0+20", "skill_row_0_name": "表格里的旧内容"}
    values = values_from_draft(fields)
    assert [(row["name"], row["occupation"], row["interest"]) for row in skill_grid_rows(values) if row["name"]] == [
        ("侦查", "10", "0"), ("历史", "0", "20")]


@pytest.mark.parametrize("card", [True, False])
def test_what_is_in_the_library_can_be_deleted(client: TestClient, card: bool) -> None:
    if card:
        source_id = _save_manual_card(client)
    else:
        client.post("/app/knowledge/notes", data={"note_title": "房规", "note_kind": "house_rule", "note_text": "暗骰只由主持人掷。"})
        source_id = client.app.state.knowledge_service.list_sources()[0].source_id
    game = _create_session(client, {
        "keeper_name": "主持人", "scenario_template": "fog_harbor_bells", "investigator_1_source_id": source_id}) if card else ""
    before = client.app.state.session_service.snapshot_session(game) if card else None
    page = client.get(f"/app/knowledge/{source_id}").text
    assert re.search(rf'action="/app/knowledge/{source_id}/delete"', page)
    gone = client.post(f"/app/knowledge/{source_id}/delete", follow_redirects=False)
    assert gone.status_code == 303 and client.app.state.knowledge_service.list_sources() == []
    assert client.get(f"/app/knowledge/{source_id}").status_code == 404
    assert client.post(f"/app/knowledge/{source_id}/delete").status_code == 404
    if card:
        assert client.app.state.session_service.snapshot_session(game) == before
        assert client.get(f"/app/sessions/{game}/keeper").status_code == 200
