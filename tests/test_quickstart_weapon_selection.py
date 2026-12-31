from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.campaign_setup import build_setup_character
from tests.helpers import all_sessions
from tests.test_follow_up_starting_inventory import _form as follow_up_form
from tests.test_keeper_campaign_roster import completed_source


def _create(client: TestClient, path: str, form: dict[str, str]) -> str:
    response = client.post(path, data=form, follow_redirects=False)
    assert response.status_code == 303, response.text[:300]
    return response.headers["location"].split("/")[3]


def _setup(**change: str) -> dict[str, str]:
    return {
        "keeper_name": "主持人", "scenario_template": "fog_harbor_bells", "campaign_settings_version": "1",
        "campaign_era": "auto", "financial_reference": "auto", "campaign_era_review_confirmed": "true",
        "starting_inventory_confirmed": "true", "investigator_1_name": "甲", "investigator_1_profile": "field_investigator",
        "investigator_2_name": "乙", "investigator_2_profile": "field_investigator",
    } | change


@pytest.mark.parametrize("change", [
    {"investigator_1_weapon_profile": "arbitrary-gun"},
    {"investigator_1_weapon_profile": "true"},
    {"investigator_1_profile": "field_medic", "investigator_1_weapon_profile": "field_investigator"},
    {"investigator_1_weapon_profile": "field_investigator", "investigator_1_source_id": "imported-card"},
    {"investigator_4_weapon_profile": "field_investigator"},
    {"investigator_5_name": "第五位"},
])
def test_invalid_choice_cannot_create_a_partial_session(client: TestClient, change: dict[str, str]) -> None:
    response = client.post("/app/setup", data=_setup(**change))
    assert response.status_code == 400 and 'value="甲"' in response.text
    assert all_sessions(client.app.state.session_service.repository) == []


def test_a_weapon_is_only_there_when_chosen_and_each_person_has_their_own(client: TestClient) -> None:
    repository = client.app.state.session_service.repository
    unarmed = repository.get(_create(client, "/app/setup", _setup()))
    assert all(not person.character.weapons for person in unarmed.participants)
    assert all(not state.weapon_states for state in unarmed.character_states.values())
    armed = repository.get(_create(client, "/app/setup", _setup(
        investigator_1_weapon_profile="field_investigator", investigator_2_weapon_profile="field_investigator")))
    guns = [person.character.weapons[0] for person in armed.participants]
    assert len({gun.weapon_id for gun in guns}) == 2 and {gun.starting_reserve_ammo for gun in guns} == {6}
    assert all(len(state.weapon_states) == 1 for state in armed.character_states.values())


def test_four_people_can_sit_down_and_names_are_escaped(client: TestClient) -> None:
    names = {f"investigator_{seat}_name": f"<b>{seat}</b>" for seat in range(1, 5)}
    sid = _create(client, "/app/setup", _setup(**names))
    session = client.app.state.session_service.repository.get(sid)
    assert [person.display_name for person in session.participants] == list(names.values())
    page = client.get(f"/app/sessions/{sid}").text
    assert "<b>1</b>" not in page and "&lt;b&gt;1&lt;/b&gt;" in page
    refused = client.post("/app/setup", data=_setup(**names, investigator_1_luck="100"))
    assert refused.status_code == 400 and "<b>1</b>" not in refused.text


def test_creation_page_offers_a_weapon_unchecked_and_only_to_its_role(client: TestClient) -> None:
    page = client.get("/app/setup")
    assert page.status_code == 200
    for slot in range(1, 5):
        control, = re.findall(rf'<label[^>]*data-when="investigator_{slot}_profile=field_investigator"><input[^>]*>', page.text)
        assert f'name="investigator_{slot}_weapon_profile"' in control and "checked" not in control.replace("checkbox", "")
    assert "装 6 发，备用 6 发" in page.text


def test_trying_it_out_takes_one_press(client: TestClient) -> None:
    page = client.get("/app/setup?sample=1").text
    form = dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)" />', page))
    sid = _create(client, "/app/setup", form)
    session = client.app.state.session_service.repository.get(sid)
    assert [person.display_name for person in session.participants] == ["林晚", "周叙"]
    assert _create(client, "/app/setup", form) == sid


@pytest.mark.parametrize("mode", ["template", "authored"])
def test_follow_up_pages_offer_a_separate_unarmed_newcomer_default(client: TestClient, mode: str) -> None:
    source = completed_source(client)
    path = f'/app/sessions/{source["session_id"]}/keeper'
    if mode == "authored":
        path += "/follow-up/scenario"
    response = client.get(path)
    assert response.status_code == 200
    for slot in range(1,5):
        assert f'name="replacement_{slot}_weapon_profile"' in response.text
    assert 'name="investigator_1_weapon_profile"' not in response.text


@pytest.mark.parametrize("mode", ["template", "authored"])
@pytest.mark.parametrize("armed", [False, True])
def test_follow_up_newcomer_choice_does_not_change_the_original_case(
    client: TestClient, mode: str, armed: bool,
) -> None:
    source = completed_source(client)
    path, form = follow_up_form(source, mode)
    form["replacement_3_profile"] = "field_investigator"
    if armed:
        form["replacement_3_weapon_profile"] = "field_investigator"
    sid = _create(client, path, form)
    service = client.app.state.session_service
    child = service.repository.get(sid)
    fresh_id, = child.continuity.new_actor_ids
    newcomer = next(p for p in child.participants if p.actor_id == fresh_id)
    assert bool(newcomer.character.weapons) is armed
    assert bool(child.character_states[fresh_id].weapon_states) is armed
    assert service.snapshot_session(source["session_id"]) == source
    assert _create(client, path, form) == sid


def test_weapon_choice_without_a_newcomer_is_not_ignored(client: TestClient) -> None:
    source = completed_source(client)
    path, form = follow_up_form(source, "template")
    form = {key:value for key,value in form.items() if not key.startswith("replacement_")}
    response = client.post(path, data=form | {"replacement_2_weapon_profile":"field_investigator"})
    assert response.status_code == 400
    assert len(client.app.state.session_service.repository.list_session_ids()) == 1


def test_preset_builder_does_not_mutate_the_shared_weapon_template() -> None:
    armed = build_setup_character("甲", include_preset_weapons=True)
    armed["weapons"][0]["starting_reserve_ammo"] = 0
    assert build_setup_character("乙")["weapons"] == []
    assert build_setup_character("丙", include_preset_weapons=True)["weapons"][0]["starting_reserve_ammo"] == 6
