from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import build_player_turn_token, inspect_player_turn
from coc_runner.domain.models import (
    InvestigatorSkillCheckRequest,
    KeeperInvestigatorSceneRequest,
    ViewerRole,
)
from tests import test_keeper_supervised_clue_discovery_resolution as clues
from tests import test_keeper_supervised_group_skill_check as group
from tests import test_keeper_supervised_npc_social_resolution as social
from tests.test_keeper_supervised_player_turn import _submit_action
from tests.test_keeper_supervised_scene_transition import PUBLIC_ARCHIVE_ID, _start_session, _transition
from tests.test_session_import import KEEPER_ID


def _move(
    client: TestClient,
    session_id: str,
    actor_ids: list[str],
    target_scene_id: str,
    *,
    operator_id: str = KEEPER_ID,
) -> None:
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    service.move_keeper_investigators(session_id, KeeperInvestigatorSceneRequest(
        operator_id=operator_id,
        expected_state_version=session.state_version,
        actor_ids=actor_ids,
        target_scene_id=target_scene_id,
        reason="分队调查并记录所在地。",
        transition_confirmed=True,
    ))


def _view(client: TestClient, session_id: str, actor_id: str) -> str:
    return client.app.state.session_service.get_session_view(
        session_id, viewer_id=actor_id, viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump_json()


def test_split_party_free_action_and_check_stay_with_original_local_witnesses(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=4)
    service = client.app.state.session_service
    _move(client, session_id, ["investigator-1", "investigator-3"], PUBLIC_ARCHIVE_ID)
    split = service.repository.get(session_id)
    token = build_player_turn_token(split)
    secret_action = "我在档案室找到只供本组讨论的红色封蜡记号。"
    submitted = _submit_action(
        client, session_id, "investigator-1",
        expected_state_version=split.state_version,
        turn_token=token,
        action_text=secret_action,
    )
    assert submitted.status_code == 200, submitted.text

    action = inspect_player_turn(service.repository.get(session_id)).source_actions[0]
    assert action.visibility_scope.value == "shared_subset"
    assert set(action.visible_to) == {"investigator-1", "investigator-3"}
    assert secret_action in _view(client, session_id, "investigator-1")
    assert secret_action in _view(client, session_id, "investigator-3")
    assert secret_action not in _view(client, session_id, "investigator-2")
    assert secret_action not in _view(client, session_id, "investigator-4")
    assert secret_action not in client.get(f"/app/sessions/{session_id}").text

    checked = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/skill-check",
        data={
            "expected_state_version": str(service.repository.get(session_id).state_version),
            "expected_player_turn_token": token,
            "skill_name": "侦查",
            "dice_modifier": "normal",
        },
    )
    assert checked.status_code == 200, checked.text
    receipt = inspect_player_turn(service.repository.get(session_id)).rule_check_receipts[0]
    assert receipt.visibility_scope.value == "shared_subset"
    assert set(receipt.visible_to) == set(action.visible_to)
    assert receipt.action_id not in _view(client, session_id, "investigator-2")

    _move(client, session_id, ["investigator-3"], split.current_scene.scene_id)
    _move(client, session_id, ["investigator-2"], PUBLIC_ARCHIVE_ID)
    assert secret_action in _view(client, session_id, "investigator-3")
    assert secret_action not in _view(client, session_id, "investigator-2")


def test_unsplit_free_action_remains_table_visible(client: TestClient) -> None:
    session_id = _start_session(client, participant_count=2)
    session = client.app.state.session_service.repository.get(session_id)
    submitted = _submit_action(
        client, session_id, "investigator-1",
        expected_state_version=session.state_version,
        turn_token=build_player_turn_token(session),
        action_text="我请同伴一起查看门锁。",
    )
    assert submitted.status_code == 200, submitted.text
    action = inspect_player_turn(client.app.state.session_service.repository.get(session_id)).source_actions[0]
    assert action.visibility_scope.value == "public"
    assert "我请同伴一起查看门锁" in _view(client, session_id, "investigator-2")


def test_player_form_cannot_override_split_party_audience(client: TestClient) -> None:
    session_id = _start_session(client, participant_count=2)
    service = client.app.state.session_service
    _move(client, session_id, ["investigator-1"], PUBLIC_ARCHIVE_ID)
    session = service.repository.get(session_id)
    marker = "隔壁队伍不应提前看到这条声明"
    submitted = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/action",
        data={
            "expected_state_version": str(session.state_version),
            "expected_player_turn_token": build_player_turn_token(session),
            "action_text": marker,
            "visibility_scope": "public",
            "visible_to": "investigator-2",
        },
    )
    assert submitted.status_code == 200, submitted.text
    action = inspect_player_turn(service.repository.get(session_id)).source_actions[0]
    assert action.visibility_scope.value == "shared_subset"
    assert action.visible_to == ["investigator-1"]
    assert marker not in _view(client, session_id, "investigator-2")


def test_legacy_playtest_form_cannot_broadcast_split_party_action(client: TestClient) -> None:
    session_id = _start_session(client, participant_count=2)
    service = client.app.state.session_service
    _move(client, session_id, ["investigator-1"], PUBLIC_ARCHIVE_ID)
    marker = "旧版表单中的秘密调查行动"
    submitted = client.post(
        f"/playtest/sessions/{session_id}/investigator/investigator-1/actions",
        data={"action_text": marker, "visibility_scope": "public"},
    )
    assert submitted.status_code == 200, submitted.text
    source = inspect_player_turn(service.repository.get(session_id)).source_actions[0]
    assert source.visibility_scope.value == "shared_subset"
    assert source.visible_to == ["investigator-1"]
    assert marker not in _view(client, session_id, "investigator-2")
    assert marker not in client.get(
        f"/playtest/sessions/{session_id}/investigator/investigator-2"
    ).text


def test_local_action_cannot_drive_public_scene_transition(client: TestClient) -> None:
    session_id = _start_session(client, participant_count=2)
    service = client.app.state.session_service
    _move(client, session_id, ["investigator-1"], PUBLIC_ARCHIVE_ID)
    before = service.repository.get(session_id)
    submitted = _submit_action(
        client, session_id, "investigator-1",
        expected_state_version=before.state_version,
        turn_token=build_player_turn_token(before),
        action_text="我只在档案室向 Keeper 提议继续探索。",
    )
    assert submitted.status_code == 200, submitted.text
    source = inspect_player_turn(service.repository.get(session_id)).source_actions[0]
    current = service.repository.get(session_id)
    page = client.get(f"/app/sessions/{session_id}/keeper")
    assert page.status_code == 200
    transition_controls = page.text.split('<article id="keeper-scene-transition"', 1)[1].split('<section id="keeper-split-movement"', 1)[0]
    assert source.action_id not in transition_controls
    rejected = _transition(
        client, session_id,
        expected_state_version=current.state_version,
        target_scene_id=PUBLIC_ARCHIVE_ID,
        source_player_action_ids=[source.action_id],
    )
    assert rejected.status_code == 400
    assert service.repository.get(session_id).state_version == current.state_version


def test_local_group_check_requires_participants_only_result(client: TestClient) -> None:
    session_id = _start_session(client, participant_count=3)
    service = client.app.state.session_service
    _move(client, session_id, ["investigator-2"], PUBLIC_ARCHIVE_ID)
    group._use_d100_rolls(client, 20, 30)
    receipt_ids: list[str] = []
    for actor_id in ("investigator-1", "investigator-3"):
        before = service.repository.get(session_id)
        submitted = _submit_action(
            client, session_id, actor_id,
            expected_state_version=before.state_version,
            turn_token=build_player_turn_token(before),
            action_text=f"{actor_id}参与大厅内的共同调查。",
        )
        assert submitted.status_code == 200, submitted.text
        source = next(
            action for action in inspect_player_turn(service.repository.get(session_id)).source_actions
            if action.actor_id == actor_id
        )
        checked = service.perform_investigator_skill_check(
            session_id, InvestigatorSkillCheckRequest(
                actor_id=actor_id,
                skill_name="侦查",
                expected_state_version=service.repository.get(session_id).state_version,
                source_player_action_id=source.action_id,
            ),
        )
        receipt_ids.append(checked.authoritative_action.action_id)
    current = service.repository.get(session_id)
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert 'name="participants_only" value="true" checked' in keeper_page.text
    request = {
        "operator_id": KEEPER_ID,
        "expected_state_version": current.state_version,
        "rule_check_receipt_action_ids": receipt_ids,
        "skill_mode": "shared_skill",
        "resolution_mode": "any_success",
        "objective_label": "大厅中的共同线索",
        "result_narration": "这组人看到了大厅里的局部线索。",
        "resolution_confirmed": True,
    }
    rejected = client.post(f"/sessions/{session_id}/keeper/group-skill-check-resolution", json=request)
    assert rejected.status_code == 400, rejected.text
    assert service.repository.get(session_id).state_version == current.state_version
    accepted = client.post(
        f"/sessions/{session_id}/keeper/group-skill-check-resolution",
        json={**request, "participants_only": True},
    )
    assert accepted.status_code == 201, accepted.text
    assert "这组人看到了大厅里的局部线索" not in _view(client, session_id, "investigator-2")
    assert "这组人看到了大厅里的局部线索" in _view(client, session_id, "investigator-1")


def test_split_party_npc_reply_stays_local_and_closes_action(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scenario = social._scenario()
    side_scene_id = "scene.npc-side-room"
    scenario["scenes"].append({
        "scene_id": side_scene_id,
        "title": "远处库房",
        "summary": "与码头隔开的库房。",
        "phase": "investigation",
        "revealed": True,
    })
    monkeypatch.setattr(social, "_scenario", lambda: scenario)
    session_id = social._start_session(client)
    _move(client, session_id, ["investigator-2"], side_scene_id, operator_id=social.KEEPER_ID)
    service = client.app.state.session_service
    before = service.repository.get(session_id)
    submitted = _submit_action(
        client, session_id, "investigator-1",
        expected_state_version=before.state_version,
        turn_token=build_player_turn_token(before),
        action_text="我在码头向林巡官单独追问封锁时间。",
    )
    assert submitted.status_code == 200, submitted.text
    source = inspect_player_turn(service.repository.get(session_id)).source_actions[0]
    social._use_rolls(client, [20])
    checked = service.perform_investigator_skill_check(
        session_id, InvestigatorSkillCheckRequest(
            actor_id="investigator-1",
            skill_name="说服",
            expected_state_version=service.repository.get(session_id).state_version,
            source_player_action_id=source.action_id,
        ),
    )
    receipt = checked.authoritative_action
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert f'data-source-action-id="{source.action_id}"' in keeper_page.text
    assert "确认 NPC 社交裁定" in keeper_page.text

    reply = "林巡官只对码头这组说明了夜班巡查的时间。"
    resolved = social._resolve(
        client, session_id,
        source_action_id=source.action_id,
        receipt_action_id=receipt.action_id,
        public_response=reply,
    )
    assert resolved.status_code == 201, resolved.text
    assert source.action_id not in social._pending_action_ids(client, session_id)
    event = resolved.json()["authoritative_event"]
    assert event["visibility_scope"] == "shared_subset"
    assert event["visible_to"] == ["investigator-1"]
    assert reply in _view(client, session_id, "investigator-1")
    assert reply not in _view(client, session_id, "investigator-2")
    assert reply not in client.get(f"/app/sessions/{session_id}").text


def test_split_party_clue_ruling_keeps_non_share_result_local(
    client: TestClient,
) -> None:
    scenario = clues._scenario()
    side_scene_id = "scene.clue-side-room"
    scenario["scenes"].append({
        "scene_id": side_scene_id,
        "title": "楼下大厅",
        "summary": "与档案室隔开的大厅。",
        "phase": "investigation",
        "revealed": True,
    })
    session_id = clues._start_session(client, scenario=scenario)
    _move(client, session_id, ["investigator-2"], side_scene_id, operator_id=clues.KEEPER_ID)
    service = client.app.state.session_service
    before = service.repository.get(session_id)
    submitted = _submit_action(
        client, session_id, "investigator-1",
        expected_state_version=before.state_version,
        turn_token=build_player_turn_token(before),
        action_text="我独自在档案室核对夜班登记簿。",
    )
    assert submitted.status_code == 200, submitted.text
    source = inspect_player_turn(service.repository.get(session_id)).source_actions[0]
    clues._use_rolls(client, [20])
    checked = service.perform_investigator_skill_check(
        session_id, InvestigatorSkillCheckRequest(
            actor_id="investigator-1",
            skill_name="侦查",
            expected_state_version=service.repository.get(session_id).state_version,
            source_player_action_id=source.action_id,
        ),
    )
    receipt = checked.authoritative_action
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert f'data-source-action-id="{source.action_id}"' in keeper_page.text
    assert "确认线索发现裁定" in keeper_page.text
    assert '<option value="">请选择结果与可见范围</option>' in keeper_page.text

    local_text = "只在档案室这一组看到页角有污痕，尚无新信息。"
    resolved = clues._resolve(
        client, session_id,
        source_action_id=source.action_id,
        receipt_action_id=receipt.action_id,
        clue_id=clues.OPTIONAL_CLUE_ID,
        outcome="no_new_information",
        narration=local_text,
    )
    assert resolved.status_code == 201, resolved.text
    event = resolved.json()["authoritative_event"]
    assert event["visibility_scope"] == "shared_subset"
    assert event["visible_to"] == ["investigator-1"]
    assert local_text in _view(client, session_id, "investigator-1")
    assert local_text not in _view(client, session_id, "investigator-2")

    follow_up = service.repository.get(session_id)
    submitted_again = _submit_action(
        client, session_id, "investigator-1",
        expected_state_version=follow_up.state_version,
        turn_token=build_player_turn_token(follow_up),
        action_text="我决定把核对出的登记簿线索告诉全队。",
    )
    assert submitted_again.status_code == 200, submitted_again.text
    next_source = inspect_player_turn(service.repository.get(session_id)).source_actions[0]
    clues._use_rolls(client, [20])
    next_check = service.perform_investigator_skill_check(
        session_id, InvestigatorSkillCheckRequest(
            actor_id="investigator-1",
            skill_name="侦查",
            expected_state_version=service.repository.get(session_id).state_version,
            source_player_action_id=next_source.action_id,
        ),
    )
    shared_text = "Keeper 确认将登记簿的关键页码公开给全队。"
    shared = clues._resolve(
        client, session_id,
        source_action_id=next_source.action_id,
        receipt_action_id=next_check.authoritative_action.action_id,
        clue_id=clues.CORE_CLUE_ID,
        outcome="shared_with_party",
        narration=shared_text,
        audience_expansion_confirmed=True,
    )
    assert shared.status_code == 201, shared.text
    assert shared.json()["authoritative_event"]["visibility_scope"] == "public"
    assert shared_text in _view(client, session_id, "investigator-2")
    assert local_text not in _view(client, session_id, "investigator-2")
