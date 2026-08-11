from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.demo_play_loop import FOG_HARBOR_SCENARIO_ID
from coc_runner.application.player_turn_resolution import (
    build_player_turn_token,
    inspect_player_turn,
)
from coc_runner.config import Settings
from coc_runner.domain.models import KPDraftRequest
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot


def _start_session(client: TestClient, *, participant_count: int = 4) -> str:
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "通用回合 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": make_scenario(),
            "participants": [
                make_participant(f"investigator-{index}", f"调查员{index}")
                for index in range(1, participant_count + 1)
            ],
        },
    )
    assert response.status_code == 201, response.text
    session_id = response.json()["session_id"]
    activated = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activated.status_code == 200, activated.text
    assert _session(client, session_id).scenario.scenario_id != FOG_HARBOR_SCENARIO_ID
    return session_id


def _session(client: TestClient, session_id: str):
    session, _, _, _ = client.app.state.session_service.get_keeper_workspace(session_id)
    return session


def _submit_action(
    client: TestClient,
    session_id: str,
    actor_id: str,
    *,
    expected_state_version: int,
    turn_token: str,
    action_text: str,
):
    return client.post(
        f"/app/sessions/{session_id}/investigator/{actor_id}/action",
        data={
            "expected_state_version": str(expected_state_version),
            "expected_player_turn_token": turn_token,
            "action_text": action_text,
        },
    )


def _gameplay_state(snapshot: dict) -> dict:
    canonical = snapshot["canonical_state"]
    return {
        "status": snapshot["status"],
        "current_scene": snapshot["current_scene"],
        "scenario": snapshot["scenario"],
        "character_states": snapshot["character_states"],
        "combat_context": snapshot["combat_context"],
        "chase_context": snapshot["chase_context"],
        "active_development_phase": snapshot["active_development_phase"],
        "progress_state": snapshot["progress_state"],
        "active_scene_id": canonical["active_scene_id"],
        "active_beat_id": canonical["active_beat_id"],
        "world_time_state": canonical["world_time_state"],
        "threat_clock_state": canonical["threat_clock_state"],
    }


@pytest.mark.parametrize("participant_count", [1, 2, 3, 4])
def test_keeper_can_close_one_to_four_investigator_declarations(
    client: TestClient,
    participant_count: int,
) -> None:
    session_id = _start_session(client, participant_count=participant_count)
    initial = _session(client, session_id)
    token = build_player_turn_token(initial)
    for index in range(1, participant_count + 1):
        submitted = _submit_action(
            client,
            session_id,
            f"investigator-{index}",
            expected_state_version=initial.state_version,
            turn_token=token,
            action_text=f"第 {index} 名调查员提交公开调查声明。",
        )
        assert submitted.status_code == 200
    batch = inspect_player_turn(_session(client, session_id))
    assert len(batch.source_actions) == participant_count

    current = _session(client, session_id)
    resolved = client.post(
        f"/sessions/{session_id}/keeper/narration",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": current.state_version,
            "narration_text": f"Keeper 已逐项裁定本轮 {participant_count} 条公开声明。",
            "visibility_scope": "public",
            "source_player_action_ids": list(batch.source_action_ids),
            "narration_confirmed": True,
        },
    )
    assert resolved.status_code == 201, resolved.text
    assert not inspect_player_turn(_session(client, session_id)).source_actions


def test_four_investigators_submit_from_one_turn_token_and_keeper_resolves_batch(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    initial = _session(client, session_id)
    initial_version = initial.state_version
    turn_token = build_player_turn_token(initial)
    action_texts = {
        "investigator-1": "我询问前台昨夜值班人员，并核对访客登记。",
        "investigator-2": "我检查窗台的潮湿痕迹，判断水迹来自室内还是室外。",
        "investigator-3": "我在走廊观察门锁和脚印，寻找被撬动的痕迹。",
        "investigator-4": "我与旅店住客交谈，比较他们对钟声时间的说法。",
    }

    for actor_id, action_text in action_texts.items():
        page_before = client.get(f"/app/sessions/{session_id}/investigator/{actor_id}")
        assert page_before.status_code == 200
        assert 'name="expected_player_turn_token"' in page_before.text
        submitted = _submit_action(
            client,
            session_id,
            actor_id,
            expected_state_version=initial_version,
            turn_token=turn_token,
            action_text=action_text,
        )
        assert submitted.status_code == 200, submitted.text
        assert "等待 Keeper" in submitted.text
        assert build_player_turn_token(_session(client, session_id)) == turn_token

    session_after_actions = _session(client, session_id)
    batch = inspect_player_turn(session_after_actions)
    assert len(batch.source_actions) == 4
    assert batch.waiting_actor_ids == ()
    source_by_actor = {action.actor_id: action for action in batch.source_actions}

    checked = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/skill-check",
        data={
            "expected_state_version": str(session_after_actions.state_version),
            "expected_player_turn_token": turn_token,
            "skill_name": "侦查",
            "dice_modifier": "normal",
        },
    )
    assert checked.status_code == 200, checked.text
    after_check = _session(client, session_id)
    checked_batch = inspect_player_turn(after_check)
    assert checked_batch.rule_check_source_ids == (
        source_by_actor["investigator-1"].action_id,
    )

    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    for expected in (
        "待裁定调查员声明",
        "调查员1",
        "调查员4",
        "确定性检定",
        "公开叙事可一次裁定多名调查员",
    ):
        assert expected in keeper_page.text

    before_resolution = _get_snapshot(client, session_id)
    before_gameplay = _gameplay_state(before_resolution)
    resolution_text = "Keeper 裁定：四人的并行调查都完成，公开信息已逐项说明；现在可以继续声明下一轮。"
    data = {
        "operator_id": KEEPER_ID,
        "expected_state_version": str(before_resolution["state_version"]),
        "narration_text": resolution_text,
        "visibility_scope": "public",
        "narration_confirmed": "true",
    }
    data.update(
        {
            f"resolve_player_action__{action.action_id}": "true"
            for action in checked_batch.source_actions
        }
    )
    resolved = client.post(
        f"/app/sessions/{session_id}/keeper/narration",
        data=data,
    )
    assert resolved.status_code == 200, resolved.text
    assert "裁定 4 条调查员声明" in resolved.text

    after_resolution = _get_snapshot(client, session_id)
    assert _gameplay_state(after_resolution) == before_gameplay
    action = after_resolution["authoritative_actions"][-1]
    assert action["structured_action"] == {
        "type": "keeper_narration",
        "resolves_player_actions": True,
        "source_player_action_ids": list(checked_batch.source_action_ids),
    }
    assert action["applied_effects"] == []
    assert inspect_player_turn(_session(client, session_id)).source_actions == ()

    for actor_id in action_texts:
        investigator_page = client.get(
            f"/app/sessions/{session_id}/investigator/{actor_id}"
        )
        assert investigator_page.status_code == 200
        assert "Keeper 已确认你的行动结果" in investigator_page.text
        assert resolution_text in investigator_page.text
        assert "提交行动给 Keeper" in investigator_page.text

    next_turn_session = _session(client, session_id)
    next_turn = _submit_action(
        client,
        session_id,
        "investigator-1",
        expected_state_version=next_turn_session.state_version,
        turn_token=build_player_turn_token(next_turn_session),
        action_text="我根据上一轮结果继续追查登记簿的缺页。",
    )
    assert next_turn.status_code == 200
    next_batch = inspect_player_turn(_session(client, session_id))
    assert next_batch.submitted_actor_ids == ("investigator-1",)


def test_private_resolution_is_target_scoped_and_standalone_narration_does_not_resolve(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    initial = _session(client, session_id)
    turn_token = build_player_turn_token(initial)
    for index in (1, 2):
        response = _submit_action(
            client,
            session_id,
            f"investigator-{index}",
            expected_state_version=initial.state_version,
            turn_token=turn_token,
            action_text=f"调查员{index}检查自己负责的房间。",
        )
        assert response.status_code == 200

    batch = inspect_player_turn(_session(client, session_id))
    source_by_actor = {action.actor_id: action.action_id for action in batch.source_actions}
    before_invalid = _get_snapshot(client, session_id)
    mismatch = client.post(
        f"/sessions/{session_id}/keeper/narration",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": before_invalid["state_version"],
            "narration_text": "不应写入的错配私密裁定。",
            "visibility_scope": "investigator_private",
            "recipient_actor_id": "investigator-1",
            "source_player_action_ids": [source_by_actor["investigator-2"]],
            "narration_confirmed": True,
        },
    )
    assert mismatch.status_code == 400
    assert _get_snapshot(client, session_id) == before_invalid

    duplicate_ids = client.post(
        f"/sessions/{session_id}/keeper/narration",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": before_invalid["state_version"],
            "narration_text": "重复来源不得写入。",
            "visibility_scope": "public",
            "source_player_action_ids": [
                source_by_actor["investigator-1"],
                source_by_actor["investigator-1"],
            ],
            "narration_confirmed": True,
        },
    )
    assert duplicate_ids.status_code == 422
    assert _get_snapshot(client, session_id) == before_invalid

    private_text = "只有调查员2确认，房门内侧留下了一道新鲜划痕。"
    private = client.post(
        f"/sessions/{session_id}/keeper/narration",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": before_invalid["state_version"],
            "narration_text": private_text,
            "visibility_scope": "investigator_private",
            "recipient_actor_id": "investigator-2",
            "source_player_action_ids": [source_by_actor["investigator-2"]],
            "narration_confirmed": True,
        },
    )
    assert private.status_code == 201, private.text
    remaining = inspect_player_turn(_session(client, session_id))
    assert remaining.source_action_ids == (source_by_actor["investigator-1"],)

    first_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()
    second_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-2", "viewer_role": "investigator"},
    ).json()
    assert private_text not in json.dumps(first_view, ensure_ascii=False)
    assert private_text in json.dumps(second_view, ensure_ascii=False)
    second_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    )
    assert "Keeper 已确认你的行动结果" in second_page.text
    first_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "等待 Keeper 裁定" in first_page.text
    assert private_text not in first_page.text

    already_resolved = client.post(
        f"/sessions/{session_id}/keeper/narration",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": _get_snapshot(client, session_id)["state_version"],
            "narration_text": "同一声明不得再次关闭。",
            "visibility_scope": "public",
            "source_player_action_ids": [source_by_actor["investigator-2"]],
            "narration_confirmed": True,
        },
    )
    assert already_resolved.status_code == 400

    before_standalone = _get_snapshot(client, session_id)
    standalone = client.post(
        f"/sessions/{session_id}/keeper/narration",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": before_standalone["state_version"],
            "narration_text": "走廊尽头的灯光短暂暗了一下。",
            "visibility_scope": "public",
            "source_player_action_ids": [],
            "narration_confirmed": True,
        },
    )
    assert standalone.status_code == 201
    assert inspect_player_turn(_session(client, session_id)).source_action_ids == (
        source_by_actor["investigator-1"],
    )

    keeper_only = client.post(
        f"/sessions/{session_id}/keeper/narration",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": _get_snapshot(client, session_id)["state_version"],
            "narration_text": "Keeper-only 不得关闭玩家声明。",
            "visibility_scope": "kp_only",
            "source_player_action_ids": [source_by_actor["investigator-1"]],
            "narration_confirmed": True,
        },
    )
    assert keeper_only.status_code == 422


def test_pending_draft_and_stale_turn_token_fail_closed_without_partial_resolution(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    initial = _session(client, session_id)
    initial_token = build_player_turn_token(initial)
    first = _submit_action(
        client,
        session_id,
        "investigator-1",
        expected_state_version=initial.state_version,
        turn_token=initial_token,
        action_text="我核对门锁与登记簿上的时间。",
    )
    assert first.status_code == 200
    after_first = _session(client, session_id)
    first_action_id = inspect_player_turn(after_first).source_action_ids[0]

    standalone = client.post(
        f"/sessions/{session_id}/keeper/narration",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": after_first.state_version,
            "narration_text": "大厅里的旧钟又慢了两分钟。",
            "visibility_scope": "public",
            "narration_confirmed": True,
        },
    )
    assert standalone.status_code == 201
    changed = _session(client, session_id)
    assert build_player_turn_token(changed) != initial_token
    before_stale_resolution = _get_snapshot(client, session_id)
    stale_resolution = client.post(
        f"/sessions/{session_id}/keeper/narration",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": after_first.state_version,
            "narration_text": "陈旧 Keeper 页面不得关闭声明。",
            "visibility_scope": "public",
            "source_player_action_ids": [first_action_id],
            "narration_confirmed": True,
        },
    )
    assert stale_resolution.status_code == 409
    assert _get_snapshot(client, session_id) == before_stale_resolution
    stale_peer = _submit_action(
        client,
        session_id,
        "investigator-2",
        expected_state_version=initial.state_version,
        turn_token=initial_token,
        action_text="这条陈旧页面声明不得写入。",
    )
    assert stale_peer.status_code == 409
    assert "这条陈旧页面声明不得写入" not in json.dumps(
        _get_snapshot(client, session_id),
        ensure_ascii=False,
    )

    service = client.app.state.session_service
    session_before_draft = _session(client, session_id)
    draft = service.submit_kp_draft(
        session_id,
        KPDraftRequest(
            draft_text="待审的叙事草稿。",
            expected_state_version=session_before_draft.state_version,
            structured_action={
                "type": "generic_supervised_outcome",
                "source_player_action_ids": [first_action_id],
            },
        ),
    )
    assert draft.draft_action is not None
    with_draft = _get_snapshot(client, session_id)
    before_rejected_resolution = json.loads(json.dumps(with_draft))
    blocked = client.post(
        f"/sessions/{session_id}/keeper/narration",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": with_draft["state_version"],
            "narration_text": "不得绕过待审草稿重复关闭。",
            "visibility_scope": "public",
            "source_player_action_ids": [first_action_id],
            "narration_confirmed": True,
        },
    )
    assert blocked.status_code == 409
    assert _get_snapshot(client, session_id) == before_rejected_resolution
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert "已有待审 AI 草稿" in keeper_page.text
    assert f'name="resolve_player_action__{first_action_id}" value="true" disabled' in keeper_page.text


def test_resolution_rollback_and_sqlite_reload_restore_pending_turn(client: TestClient) -> None:
    session_id = _start_session(client, participant_count=1)
    initial = _session(client, session_id)
    submitted = _submit_action(
        client,
        session_id,
        "investigator-1",
        expected_state_version=initial.state_version,
        turn_token=build_player_turn_token(initial),
        action_text="我仔细检查床下是否藏着失踪住客留下的物品。",
    )
    assert submitted.status_code == 200
    pending = _session(client, session_id)
    action_id = inspect_player_turn(pending).source_action_ids[0]
    rollback_target_version = pending.state_version
    resolved = client.post(
        f"/sessions/{session_id}/keeper/narration",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": pending.state_version,
            "narration_text": "Keeper 确认床板下找到一枚旧房门钥匙。",
            "visibility_scope": "public",
            "source_player_action_ids": [action_id],
            "narration_confirmed": True,
        },
    )
    assert resolved.status_code == 201
    assert not inspect_player_turn(_session(client, session_id)).source_actions

    rolled_back = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": rollback_target_version},
    )
    assert rolled_back.status_code == 200, rolled_back.text
    restored_batch = inspect_player_turn(_session(client, session_id))
    assert restored_batch.source_action_ids == (action_id,)

    db_url = str(client.app.state.settings.db_url)
    restarted_app = create_app(Settings(db_url=db_url))
    with TestClient(restarted_app) as restarted:
        restarted_session, _, _, _ = (
            restarted.app.state.session_service.get_keeper_workspace(session_id)
        )
        assert inspect_player_turn(restarted_session).source_action_ids == (action_id,)
        page = restarted.get(
            f"/app/sessions/{session_id}/investigator/investigator-1"
        )
        assert page.status_code == 200
        assert "行动已提交，等待 Keeper 裁定" in page.text
