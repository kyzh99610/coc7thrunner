from __future__ import annotations

from html import escape
import re

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.routes.scenario_authoring import draft_form_values
from coc_runner.domain.models import SessionStatus, UpdateSessionLifecycleRequest, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from tests.test_keeper_campaign_roster import completed_source, seed_state
from tests.test_original_scenario_authoring import draft_payload
from tests.test_original_scenario_follow_up import _counts


def _form(source: dict, mode: str) -> tuple[str, dict[str, str]]:
    form = {"operator_id": source["keeper_id"], "expected_state_version": str(source["state_version"]),
            "carryover_confirmed": "true", "roster_investigator-1": "retire",
            "retirement_reason_investigator-1": "个人隐私退场依据：回原单位工作。",
            "replacement_3_name": "新记者", "replacement_3_profile": "archive_researcher",
            "replacement_3_luck": "37", "replacement_3_inventory": "新人相机\r\n\r\n新人笔记本",
            "replacement_inventory_confirmed": "true", "roster_change_confirmed": "true"}
    prefix = f'/app/sessions/{source["session_id"]}/keeper/follow-up'
    if mode == "authored":
        form.pop("operator_id")
        form.update(draft_form_values(ScenarioAuthoringDraft.model_validate(draft_payload())))
        form["authoring_confirmed"] = "true"
        return prefix + "/scenario/create", form
    form["scenario_template"] = "midnight_archive"
    return prefix, form


def _post(client: TestClient, path: str, form: dict[str, str]) -> str:
    response = client.post(path, data=form, follow_redirects=False)
    assert response.status_code == 303, response.status_code
    return response.headers["location"].split("/")[3]


@pytest.mark.parametrize("mode", ["template", "authored"])
def test_both_follow_up_pages_offer_separate_newcomer_gear_confirmation(client: TestClient, mode: str) -> None:
    source = completed_source(client)
    path = f'/app/sessions/{source["session_id"]}/keeper' + ("/follow-up/scenario" if mode == "authored" else "")
    html = client.get(path).text
    for slot in range(1, 5):
        assert f'name="replacement_{slot}_inventory"' in html
    assert 'name="replacement_inventory_confirmed"' in html
    assert "不从退场角色复制装备或秘密" in html
    assert 'name="investigator_1_inventory"' not in html


@pytest.mark.parametrize("mode", ["template", "authored"])
@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_replacement_gear_belongs_only_to_new_identity(client: TestClient, mode: str, count: int) -> None:
    source = seed_state(client, completed_source(client, count),
                        inventory=["旧角色钥匙"], private_notes=["旧角色医疗秘密"])
    service = client.app.state.session_service
    path, form = _form(source, mode)
    child_id = _post(client, path, form)
    child = service.repository.get(child_id)
    assert child.status == SessionStatus.PLANNED and len(child.participants) == count
    assert child.continuity.retired_actor_ids == ["investigator-1"]
    new_id, = child.continuity.new_actor_ids
    fresh = child.character_states[new_id]
    assert fresh.inventory == ["新人相机", "新人笔记本"]
    assert fresh.current_luck == 37
    assert fresh.private_notes == [] and fresh.case_memory_history == [] and not fresh.clue_ids
    assert new_id.startswith("investigator-new-") and new_id != "investigator-1"
    for participant in child.participants:
        role = participant.actor_id
        view = service.get_session_view(child_id, viewer_id=role, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert ("新人相机" in view) == (role == new_id)
        for secret in ("旧角色钥匙", "旧角色医疗秘密", "绝不可继承的旧角色笔记1", "个人隐私退场依据"):
            assert secret not in view
    assert service.snapshot_session(source["session_id"]) == source
    assert _post(client, path, form) == child_id
    assert service.repository.get(child_id) == child
    conflict = client.post(path, data=form | {"replacement_3_inventory": "不同物品"})
    assert conflict.status_code == 409 and service.repository.get(child_id) == child


@pytest.mark.parametrize("mode", ["template", "authored"])
@pytest.mark.parametrize("change", [
    {"replacement_inventory_confirmed": ""},
    {"roster_change_confirmed": ""},
    {"replacement_3_source_id": "imported-card"},
    {"replacement_3_inventory": "相机\n相机"},
    {"replacement_3_inventory": "X" * 121},
    {"replacement_3_inventory": "物品\x01不可见字符"},
    {"replacement_3_inventory": "\n".join(str(i) for i in range(61))},
    {"replacement_1_inventory": "空席不应领用"},
    {"replacement_5_inventory": "第五席不受支持"},
])
def test_invalid_new_gear_does_not_create_or_change_campaign(client: TestClient, mode: str, change: dict[str, str]) -> None:
    source = completed_source(client)
    path, form = _form(source, mode)
    counts = _counts(client)
    response = client.post(path, data=form | change)
    assert response.status_code == 400
    assert client.app.state.session_service.snapshot_session(source["session_id"]) == source
    assert _counts(client) == counts
    assert "validation error" not in response.text and "input_value=" not in response.text


def test_inventory_without_any_newcomer_is_not_silently_ignored(client: TestClient) -> None:
    source = completed_source(client)
    path, form = _form(source, "template")
    form = {k: v for k, v in form.items() if not k.startswith("replacement_")}
    form["replacement_2_inventory"] = "无归属的物品"
    response = client.post(path, data=form)
    assert response.status_code == 400
    assert len(client.app.state.session_service.repository.list_sessions()) == 1


def test_failed_template_submission_preserves_inputs_but_not_confirmations(client: TestClient) -> None:
    source = completed_source(client)
    path, form = _form(source, "template")
    form.update(replacement_inventory_confirmed="", replacement_3_inventory='<img src=x onerror="secret()">',
                **{"retirement_reason_investigator-1": "私密理由 <script>secret()</script>"})
    response = client.post(path, data=form)
    assert response.status_code == 400
    assert 'value="新记者"' in response.text and 'value="37"' in response.text
    assert '<option value="midnight_archive" selected>' in response.text
    assert 'value="retire" selected' in response.text
    assert escape(form["replacement_3_inventory"]) in response.text
    assert escape(form["retirement_reason_investigator-1"], quote=True) in response.text
    assert '<script>secret()' not in response.text and '<img src=x onerror="secret()">' not in response.text
    for field in ("replacement_inventory_confirmed", "roster_change_confirmed", "carryover_confirmed"):
        control = re.search(r'<input[^>]*name="' + field + r'"[^>]*>', response.text)
        assert control is not None and "checked" not in control.group()
    assert client.app.state.session_service.snapshot_session(source["session_id"]) == source


def test_idempotent_follow_up_does_not_restore_consumed_newcomer_gear(client: TestClient) -> None:
    source = completed_source(client)
    path, form = _form(source, "template")
    child_id = _post(client, path, form)
    service = client.app.state.session_service
    child = service.repository.get(child_id)
    new_id, = child.continuity.new_actor_ids
    service.update_keeper_session_lifecycle(child_id, UpdateSessionLifecycleRequest(
        operator_id=source["keeper_id"], target_status=SessionStatus.ACTIVE, expected_state_version=1,
    ))
    version = service.repository.get(child_id).state_version
    removed = client.post(f"/sessions/{child_id}/keeper/investigators/{new_id}/inventory", json={
        "operator_id": source["keeper_id"], "expected_state_version": version,
        "operation": "remove", "item_name": "新人相机", "reason": "Keeper 确认相机交回借用处。", "adjustment_confirmed": True,
    })
    assert removed.status_code == 201, removed.text
    before = service.repository.get(child_id)
    assert before.character_states[new_id].inventory == ["新人笔记本"]
    assert _post(client, path, form) == child_id
    assert service.repository.get(child_id) == before
