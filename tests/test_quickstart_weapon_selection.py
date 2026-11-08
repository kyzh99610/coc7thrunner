from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.routes.playtest_setup import _build_playtest_setup_character
from coc_runner.main import create_app
from tests.test_follow_up_starting_inventory import _form as follow_up_form
from tests.test_keeper_campaign_roster import completed_source
from tests.test_original_scenario_authoring import form_payload


def _form(mode: str) -> tuple[str, dict[str, str]]:
    if mode == "authored":
        return "/app/scenarios/create", form_payload(count=1)
    path = "/app/setup" if mode == "app" else "/playtest/sessions/create"
    return path, {"keeper_name": "武器复核 Keeper", "scenario_template": "fog_harbor_bells",
                  "investigator_1_name": "林越"}


def _create(client: TestClient, path: str, form: dict[str, str]) -> str:
    response = client.post(path, data=form, follow_redirects=False)
    assert response.status_code == 303, response.text[:300]
    return response.headers["location"].split("/")[3]


@pytest.mark.parametrize("mode", ["app", "legacy", "authored"])
def test_quick_character_has_no_silent_weapon_or_ammo(client: TestClient, mode: str) -> None:
    path, form = _form(mode)
    sid = _create(client, path, form)
    saved = client.app.state.session_service.repository.get(sid)
    assert saved.participants[0].character.weapons == []
    assert saved.character_states["investigator-1"].weapon_states == {}
    card = client.get(f"/app/sessions/{sid}/investigator/investigator-1/character-card.json")
    assert card.status_code == 200 and card.json()["weapons"] == []
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert resumed.app.state.session_service.repository.get(sid) == saved


@pytest.mark.parametrize("mode", ["app", "legacy", "authored"])
def test_explicit_matching_choice_grants_only_the_selected_loadout(client: TestClient, mode: str) -> None:
    path, form = _form(mode)
    form["investigator_1_weapon_profile"] = "field_investigator"
    sid = _create(client, path, form)
    service = client.app.state.session_service
    saved = service.repository.get(sid)
    weapon, = saved.participants[0].character.weapons
    assert weapon.name == ".32 左轮手枪" and weapon.damage_expression == "1d8"
    runtime = saved.character_states["investigator-1"].weapon_states[weapon.weapon_id]
    assert (runtime.loaded_ammo, runtime.reserve_ammo, runtime.malfunctioned) == (6, 6, False)
    if mode == "authored":
        assert _create(client, path, form) == sid
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert resumed.app.state.session_service.repository.get(sid) == saved


@pytest.mark.parametrize("mode", ["app", "legacy", "authored"])
@pytest.mark.parametrize("change", [
    {"investigator_1_weapon_profile": "arbitrary-gun"},
    {"investigator_1_weapon_profile": "true"},
    {"investigator_1_profile": "field_medic", "investigator_1_weapon_profile": "field_investigator"},
    {"investigator_1_weapon_profile": "field_investigator", "investigator_1_source_id": "imported-card"},
    {"investigator_4_weapon_profile": "field_investigator"},
])
def test_invalid_weapon_choice_cannot_create_a_partial_session(
    client: TestClient, mode: str, change: dict[str, str],
) -> None:
    path, form = _form(mode)
    service = client.app.state.session_service
    before = [s.model_dump_json() for s in service.repository.list_sessions()]
    response = client.post(path, data=form | change)
    assert response.status_code == 400
    assert "武器" in response.text and "Traceback" not in response.text
    assert [s.model_dump_json() for s in service.repository.list_sessions()] == before


@pytest.mark.parametrize("path", ["/app/setup", "/playtest/sessions/create", "/app/scenarios/new"])
def test_creation_pages_show_unarmed_default_and_actual_ammo(client: TestClient, path: str) -> None:
    page = client.get(path)
    assert page.status_code == 200
    assert "默认不发放武器或弹药" in page.text
    assert ".32 左轮手枪 · 装填 6 · 备用 6" in page.text
    for slot in range(1,5):
        control = re.search(r'<select name="investigator_' + str(slot) + r'_weapon_profile">(.*?)</select>', page.text, re.S)
        assert control is not None and 'value=""' in control[1]
        assert 'selected' not in control[1]


def test_choice_is_per_character_and_duplicate_presets_have_distinct_weapon_ids(client: TestClient) -> None:
    path, form = _form("app")
    form.update(start_request_id="a" * 32, investigator_2_name="宋安",
                investigator_2_profile="field_investigator", investigator_3_name="许宁",
                investigator_1_weapon_profile="field_investigator",
                investigator_2_weapon_profile="field_investigator")
    sid = _create(client, path, form)
    session = client.app.state.session_service.repository.get(sid)
    guns = [p.character.weapons for p in session.participants]
    assert [len(items) for items in guns] == [1,1,0]
    assert guns[0][0].weapon_id != guns[1][0].weapon_id
    assert _create(client, path, form) == sid
    changed = client.post(path, data=form | {"investigator_2_weapon_profile":""})
    assert changed.status_code == 409
    assert client.app.state.session_service.repository.get(sid) == session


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
    assert "默认不发放武器或弹药" in response.text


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
    assert len(client.app.state.session_service.repository.list_sessions()) == 1


def test_preset_builder_does_not_mutate_the_shared_weapon_template() -> None:
    armed = _build_playtest_setup_character("甲", include_preset_weapons=True)
    armed["weapons"][0]["starting_reserve_ammo"] = 0
    assert _build_playtest_setup_character("乙")["weapons"] == []
    assert _build_playtest_setup_character("丙", include_preset_weapons=True)["weapons"][0]["starting_reserve_ammo"] == 6
