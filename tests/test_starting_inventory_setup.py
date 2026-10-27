from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.session_continuity import build_follow_up_character_states
from coc_runner.domain.models import (
    KeeperFollowUpSessionRequest,
    ScenarioResolutionRecord,
    SessionParticipant,
    SessionStartRequest,
    ViewerRole,
)
from tests.helpers import make_participant, make_scenario


def _participant(items: list[str], *, confirmed: bool = True) -> dict:
    return {**make_participant("investigator-1", "林舟"),
            "starting_inventory": items, "starting_inventory_confirmed": confirmed}


def _payload(count: int = 1) -> dict:
    return {"session_id": "session-starting-inventory", "keeper_name": "开局物品主持人",
            "keeper_id": "keeper-starting-inventory",
            "scenario": {**make_scenario(), "scenario_id": "scenario.starting-inventory"},
            "participants": [{**make_participant(f"investigator-{i}", f"调查员{i}"),
                "starting_inventory": [f"调查员{i}的私人物品"], "starting_inventory_confirmed": True}
                for i in range(1, count + 1)]}


def test_starting_inventory_requires_explicit_confirmation() -> None:
    with pytest.raises(ValidationError, match="确认"):
        SessionParticipant.model_validate(_participant(["手电"], confirmed=False))
    with pytest.raises(ValidationError, match="确认"):
        SessionParticipant.model_validate(_participant([]))
    participant = SessionParticipant.model_validate(_participant([" 手电 ", "记录本"]))
    assert participant.starting_inventory == ["手电", "记录本"]


@pytest.mark.parametrize("items", [
    [" "], ["a" * 121], ["手电", " 手电 "], ["Camera", "camera"],
    ["手电\n绳索"], ["电池\x00"], [str(i) for i in range(61)],
])
def test_invalid_starting_inventory_is_rejected(items: list[str]) -> None:
    with pytest.raises(ValidationError):
        SessionParticipant.model_validate(_participant(items))


def test_imported_card_inventory_cannot_be_silently_overridden() -> None:
    with pytest.raises(ValidationError, match="导入"):
        SessionStartRequest.model_validate({**_payload(), "participants": [
            {**_participant(["手电"]), "imported_character_source_id": "reviewed-card"},
        ]})


def test_later_card_import_keeps_original_setup_provenance_loadable() -> None:
    participant = SessionParticipant.model_validate(_participant(["旧手电"]))
    participant.imported_character_source_id = "later-reviewed-card"
    restored = SessionParticipant.model_validate_json(participant.model_dump_json())
    assert restored.starting_inventory == ["旧手电"]
    assert restored.imported_character_source_id == "later-reviewed-card"


def test_follow_up_new_imported_member_cannot_override_gear_source() -> None:
    with pytest.raises(ValidationError, match="导入"):
        KeeperFollowUpSessionRequest.model_validate({
            "operator_id": "keeper", "expected_state_version": 1,
            "scenario": _payload()["scenario"], "carryover_confirmed": True,
            "roster_change_confirmed": True,
            "new_participants": [{**_participant(["手电"]),
                                  "imported_character_source_id": "reviewed-card"}],
        })


def test_unconfirmed_api_request_creates_no_partial_session(client: TestClient) -> None:
    payload = _payload(4)
    payload["participants"][2]["starting_inventory_confirmed"] = False
    before = len(client.app.state.session_service.list_sessions())
    assert client.post("/sessions/start", json=payload).status_code == 422
    assert len(client.app.state.session_service.list_sessions()) == before


def test_legacy_participants_keep_empty_inventory_metadata_absent() -> None:
    participant = SessionParticipant.model_validate(make_participant("investigator-1", "林舟"))
    assert participant.starting_inventory == []
    assert "starting_inventory" not in participant.model_dump(mode="json")
    assert "starting_inventory_confirmed" not in participant.model_dump(mode="json")


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_start_initializes_each_owners_inventory_once_and_keeps_it_private(
    client: TestClient, count: int,
) -> None:
    payload = _payload(count)
    response = client.post("/sessions/start", json=payload)
    assert response.status_code == 201, response.text
    sid = response.json()["session_id"]
    service = client.app.state.session_service
    before = service.snapshot_session(sid)
    for index in range(1, count + 1):
        role = f"investigator-{index}"
        state = service.repository.get(sid).character_states[role]
        assert state.inventory == [f"调查员{index}的私人物品"]
        assert not state.weapon_states and not state.skill_development_marks
        view = service.get_session_view(sid, viewer_id=role, viewer_role=ViewerRole.INVESTIGATOR)
        encoded = json.dumps(view.model_dump(mode="json"), ensure_ascii=False)
        html = client.get(f"/app/sessions/{sid}/investigator/{role}").text
        for other in range(1, count + 1):
            if other != index:
                assert f"调查员{other}的私人物品" not in encoded + html
        assert f"调查员{index}的私人物品" in html
    repeated = client.post("/sessions/start", json=payload)
    assert repeated.status_code == 201
    assert service.snapshot_session(sid) == before
    changed = {**payload, "participants": [{**payload["participants"][0],
               "starting_inventory": ["另一份装备"]}, *payload["participants"][1:]]}
    assert client.post("/sessions/start", json=changed).status_code == 409
    assert service.snapshot_session(sid) == before


def test_consumed_starting_gear_is_not_regranted_in_follow_up(client: TestClient) -> None:
    response = client.post("/sessions/start", json=_payload())
    assert response.status_code == 201
    state = client.app.state.session_service.repository.get(response.json()["session_id"])
    state.character_states["investigator-1"].inventory.clear()
    state.scenario_resolution = ScenarioResolutionRecord(
        conclusion_id="conclusion.test", conclusion_title="测试结案", outcome="resolved",
        public_epilogue="已确认的测试案件结束。", eligibility_met=True,
        resolved_by_operator_id=state.keeper_id, resolved_at=state.updated_at,
        resolved_at_state_version=state.state_version, house_rule_reference="house_rules.md 11.3",
        development_rule_reference="COC7th核心规则书v1.2.1.pdf 5.11",
        character_sheet_reference="COC七版规则空白卡.xlsx 随身物品",
    )
    carried = build_follow_up_character_states(state, current_time=state.updated_at)
    assert carried["investigator-1"].inventory == []


@pytest.mark.parametrize("path", ["/app/setup", "/playtest/sessions/create"])
def test_setup_displays_optional_gear_fields_without_granting_defaults(client: TestClient, path: str) -> None:
    html = client.get(path).text
    for index in range(1, 5):
        assert f'name="investigator_{index}_inventory"' in html
    assert 'name="starting_inventory_confirmed"' in html
    assert "开局随身物品" in html
    assert "不代替购买、武器或规则数值确认" in html


def _form() -> dict[str, str]:
    return {"keeper_name": "开局物品主持人", "scenario_template": "fog_harbor_bells",
            "investigator_3_name": "第三席调查员", "investigator_3_inventory": "手电\r\n\r\n记录本",
            "starting_inventory_confirmed": "true"}


def test_setup_keeps_gear_with_its_seat_when_empty_seats_are_compacted(client: TestClient) -> None:
    response = client.post("/app/setup", data=_form(), follow_redirects=False)
    assert response.status_code == 303, response.text
    sid = response.headers["location"].split("/")[-1]
    state = client.app.state.session_service.repository.get(sid)
    assert len(state.participants) == 1 and state.participants[0].display_name == "第三席调查员"
    assert state.character_states["investigator-1"].inventory == ["手电", "记录本"]


@pytest.mark.parametrize("path", ["/app/setup", "/playtest/sessions/create"])
@pytest.mark.parametrize("change", [
    {"starting_inventory_confirmed": ""},
    {"investigator_1_inventory": "遗落在空席的物品"},
    {"investigator_3_source_id": "imported-card"},
    {"investigator_3_inventory": "手电\n手电"},
])
def test_invalid_setup_preserves_form_and_does_not_create_partial_sessions(
    client: TestClient, change: dict[str, str], path: str,
) -> None:
    before = len(client.app.state.session_service.list_sessions())
    response = client.post(path, data={**_form(), **change})
    assert response.status_code == 400
    assert "第三席调查员" in response.text
    assert "validation error" not in response.text
    assert "input_value=" not in response.text
    assert "errors.pydantic.dev" not in response.text
    assert len(client.app.state.session_service.list_sessions()) == before


def test_gear_errors_are_escaped_and_gear_does_not_create_weapon_stats(client: TestClient) -> None:
    form = {**_form(), "investigator_3_inventory": '<img src=x onerror=alert(1)>',
            "starting_inventory_confirmed": ""}
    response = client.post("/app/setup", data=form)
    assert response.status_code == 400
    assert '&lt;img src=x onerror=alert(1)&gt;' in response.text
    assert '<img src=x onerror=alert(1)>' not in response.text
    payload = _payload()
    payload["participants"][0]["starting_inventory"] = ["手枪（仅物品名称）"]
    created = client.post("/sessions/start", json=payload)
    assert created.status_code == 201
    state = client.app.state.session_service.repository.get(created.json()["session_id"])
    assert not state.character_states["investigator-1"].weapon_states
    assert not state.participants[0].character.weapons
