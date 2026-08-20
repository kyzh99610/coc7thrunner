from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.character_state_adjustment import (
    CHARACTER_STATE_ADJUSTMENT_HOUSE_RULE_REFERENCE,
    COC7_CHARACTER_STATE_RULE_REFERENCE,
    COC7_CHARACTER_STATE_SHEET_REFERENCE,
    KEEPER_CHARACTER_STATE_ADJUSTMENT_ACTION_TYPE,
    character_state_label_is_reserved,
)
from coc_runner.domain.models import LanguagePreference, PendingDamageContext
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot


TARGET_ID = "investigator-1"
PEER_ID = "investigator-2"


def _start_session(
    client: TestClient,
    *,
    participant_count: int = 2,
    activate: bool = True,
    include_ai: bool = False,
    cthulhu_mythos: int = 0,
) -> str:
    participants = [
        make_participant(f"investigator-{index}", f"调查员{index}")
        for index in range(1, participant_count + 1)
    ]
    if include_ai:
        participants.append(make_participant("ai-investigator", "AI 调查员", kind="ai"))
    if cthulhu_mythos:
        participants[0]["character"]["skills"]["克苏鲁神话"] = cthulhu_mythos
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "状态修正 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": make_scenario(),
            "participants": participants,
        },
    )
    assert response.status_code == 201, response.text
    session_id = response.json()["session_id"]
    if activate:
        activated = client.post(
            f"/playtest/sessions/{session_id}/keeper/lifecycle",
            data={"operator_id": KEEPER_ID, "target_status": "active"},
        )
        assert activated.status_code == 200, activated.text
    return session_id


def _payload(
    snapshot: dict,
    *,
    actor_id: str = TARGET_ID,
    operator_id: str = KEEPER_ID,
    confirmed: bool = True,
    reason: str = "按桌面人工裁定修正人物卡当前值。",
    **updates: object,
) -> dict:
    state = snapshot["character_states"][actor_id]
    payload = {
        "operator_id": operator_id,
        "expected_state_version": snapshot["state_version"],
        "target_hit_points": state["current_hit_points"],
        "target_magic_points": state["current_magic_points"],
        "target_sanity": state["current_sanity"],
        "target_luck": state["current_luck"],
        "reason": reason,
        "adjustment_confirmed": confirmed,
    }
    payload.update(updates)
    return payload


def _adjust(
    client: TestClient,
    session_id: str,
    payload: dict,
    *,
    actor_id: str = TARGET_ID,
):
    return client.post(
        f"/sessions/{session_id}/keeper/investigators/{actor_id}/character-state",
        json=payload,
    )


def _investigator_state(client: TestClient, session_id: str, actor_id: str) -> dict:
    response = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": actor_id},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_reserved_character_state_labels_cover_wound_and_san_workflows() -> None:
    for label in (
        "重伤",
        "已死亡",
        "昏迷",
        "濒死",
        "已稳定",
        "短时可救",
        "理智后续：临时疯狂（3 回合）",
    ):
        assert character_state_label_is_reserved(label) is True
    assert character_state_label_is_reserved("脚踝扭伤") is False


def test_keeper_adjusts_character_state_with_private_auditable_before_after(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=4)
    before = _get_snapshot(client, session_id)
    target_before = before["character_states"][TARGET_ID]
    reason = "线下纸面记录少扣了 1 HP，并补记雨夜追逐造成的状态。"
    response = _adjust(
        client,
        session_id,
        _payload(
            before,
            target_hit_points=target_before["current_hit_points"] - 1,
            target_magic_points=target_before["current_magic_points"] - 1,
            target_sanity=target_before["current_sanity"] - 2,
            target_luck=target_before["current_luck"] + 1,
            add_status_effect="脚踝扭伤",
            add_temporary_condition="被雨水浸透",
            reason=reason,
        ),
    )

    assert response.status_code == 201, response.text
    result = response.json()
    assert result["changed_fields"] == [
        "current_hit_points",
        "current_magic_points",
        "current_sanity",
        "current_luck",
        "status_effects",
        "temporary_conditions",
    ]
    assert result["before"]["actor_id"] == TARGET_ID
    assert result["after"]["current_hit_points"] == target_before["current_hit_points"] - 1
    assert result["after"]["current_magic_points"] == target_before["current_magic_points"] - 1
    assert result["after"]["current_sanity"] == target_before["current_sanity"] - 2
    assert result["after"]["current_luck"] == target_before["current_luck"] + 1
    assert result["after"]["status_effects"] == ["脚踝扭伤"]
    assert result["after"]["temporary_conditions"] == ["被雨水浸透"]
    event = result["authoritative_event"]
    assert event["visibility_scope"] == "investigator_private"
    assert event["visible_to"] == [TARGET_ID]
    assert reason in event["text"]
    assert event["structured_payload"]["type"] == KEEPER_CHARACTER_STATE_ADJUSTMENT_ACTION_TYPE
    assert event["structured_payload"]["manual_operator_confirmed"] is True
    assert event["structured_payload"]["rules_reference"] == COC7_CHARACTER_STATE_RULE_REFERENCE
    assert (
        event["structured_payload"]["character_sheet_reference"]
        == COC7_CHARACTER_STATE_SHEET_REFERENCE
    )
    assert (
        event["structured_payload"]["house_rule_reference"]
        == CHARACTER_STATE_ADJUSTMENT_HOUSE_RULE_REFERENCE
    )

    after = _get_snapshot(client, session_id)
    action = next(
        item
        for item in after["authoritative_actions"]
        if item["structured_action"].get("type")
        == KEEPER_CHARACTER_STATE_ADJUSTMENT_ACTION_TYPE
    )
    assert action["source_type"] == "manual_operator"
    assert action["effect_contract_origin"] == "explicit"
    assert action["draft_id"] is None
    assert action["review_id"] is None
    assert action["effects"]["character_stat_effects"] == [
        {
            "actor_id": TARGET_ID,
            "current_hit_points": target_before["current_hit_points"] - 1,
            "current_magic_points": target_before["current_magic_points"] - 1,
            "current_sanity": target_before["current_sanity"] - 2,
            "current_luck": target_before["current_luck"] + 1,
            "hp_delta": None,
            "mp_delta": None,
            "san_delta": None,
            "luck_delta": None,
        }
    ]
    assert action["effects"]["status_effects"] == [
        {
            "actor_id": TARGET_ID,
            "add_status_effects": ["脚踝扭伤"],
            "remove_status_effects": [],
            "add_temporary_conditions": ["被雨水浸透"],
            "remove_temporary_conditions": [],
            "add_private_notes": [],
            "remove_private_notes": [],
            "add_secret_state_refs": [],
            "remove_secret_state_refs": [],
        }
    ]
    assert after["audit_log"][-1]["action"] == "keeper_live_control"
    assert after["audit_log"][-1]["subject_id"] == TARGET_ID

    target_view = _investigator_state(client, session_id, TARGET_ID)
    target_actions = target_view["visible_authoritative_actions"]
    assert any(
        item["structured_action"].get("type")
        == KEEPER_CHARACTER_STATE_ADJUSTMENT_ACTION_TYPE
        for item in target_actions
    )
    assert reason in json.dumps(target_view, ensure_ascii=False)
    for index in range(2, 5):
        peer_view = _investigator_state(client, session_id, f"investigator-{index}")
        serialized = json.dumps(peer_view, ensure_ascii=False)
        assert reason not in serialized
        assert "脚踝扭伤" not in serialized
        assert all(
            item["structured_action"].get("type")
            != KEEPER_CHARACTER_STATE_ADJUSTMENT_ACTION_TYPE
            for item in peer_view["visible_authoritative_actions"]
        )


@pytest.mark.parametrize("participant_count", [1, 2, 3, 4])
def test_keeper_character_state_adjustment_supports_one_to_four_investigators(
    client: TestClient,
    participant_count: int,
) -> None:
    session_id = _start_session(client, participant_count=participant_count)
    actor_id = f"investigator-{participant_count}"
    before = _get_snapshot(client, session_id)
    target_before = before["character_states"][actor_id]
    response = _adjust(
        client,
        session_id,
        _payload(
            before,
            actor_id=actor_id,
            target_luck=target_before["current_luck"] + 1,
        ),
        actor_id=actor_id,
    )
    assert response.status_code == 201, response.text
    assert response.json()["after"]["current_luck"] == target_before["current_luck"] + 1


def test_invalid_unconfirmed_stale_and_ai_target_adjustments_are_atomic(
    client: TestClient,
) -> None:
    session_id = _start_session(client, include_ai=True)
    before = _get_snapshot(client, session_id)
    state = before["character_states"][TARGET_ID]
    valid_change = {"target_luck": state["current_luck"] + 1}

    attempts = [
        _adjust(client, session_id, _payload(before, confirmed=False, **valid_change)),
        _adjust(
            client,
            session_id,
            _payload(before, operator_id=TARGET_ID, **valid_change),
        ),
        _adjust(
            client,
            session_id,
            _payload(before, **valid_change),
            actor_id="missing-investigator",
        ),
        _adjust(
            client,
            session_id,
            _payload(before, actor_id="ai-investigator", target_luck=51),
            actor_id="ai-investigator",
        ),
        _adjust(client, session_id, _payload(before)),
        _adjust(client, session_id, _payload(before, target_hit_points=999)),
        _adjust(client, session_id, _payload(before, target_magic_points=999)),
        _adjust(client, session_id, _payload(before, target_hit_points=0)),
    ]
    assert attempts[2].status_code == 404, attempts[2].text
    assert [item.status_code for item in attempts] == [400, 403, 404, 400, 400, 400, 400, 400]
    assert _get_snapshot(client, session_id) == before

    first = _adjust(client, session_id, _payload(before, **valid_change))
    assert first.status_code == 201
    after = _get_snapshot(client, session_id)
    stale = _adjust(
        client,
        session_id,
        _payload(before, target_luck=state["current_luck"] + 2),
    )
    assert stale.status_code == 409
    assert _get_snapshot(client, session_id) == after


@pytest.mark.parametrize(
    ("field", "label"),
    [
        ("add_status_effect", "重伤"),
        ("remove_status_effect", "已死亡"),
        ("add_temporary_condition", "昏迷"),
        ("remove_temporary_condition", "理智后续：临时疯狂（3 回合）"),
    ],
)
def test_reserved_workflow_labels_cannot_be_changed_through_generic_control(
    client: TestClient,
    field: str,
    label: str,
) -> None:
    session_id = _start_session(client)
    before = _get_snapshot(client, session_id)
    response = _adjust(client, session_id, _payload(before, **{field: label}))
    assert response.status_code == 400
    assert "专用流程" in response.text
    assert _get_snapshot(client, session_id) == before


def test_custom_statuses_can_be_added_and_removed_without_silent_noops(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    before = _get_snapshot(client, session_id)
    added = _adjust(
        client,
        session_id,
        _payload(
            before,
            add_status_effect="脚踝扭伤",
            add_temporary_condition="被雨水浸透",
        ),
    )
    assert added.status_code == 201, added.text
    after_add = _get_snapshot(client, session_id)

    duplicate = _adjust(
        client,
        session_id,
        _payload(after_add, add_status_effect="脚踝扭伤"),
    )
    missing = _adjust(
        client,
        session_id,
        _payload(after_add, remove_status_effect="并不存在的状态"),
    )
    contradictory = _adjust(
        client,
        session_id,
        _payload(
            after_add,
            add_status_effect="脚踝扭伤",
            remove_status_effect="脚踝扭伤",
        ),
    )
    assert [duplicate.status_code, missing.status_code, contradictory.status_code] == [
        400,
        400,
        400,
    ]
    assert _get_snapshot(client, session_id) == after_add

    removed = _adjust(
        client,
        session_id,
        _payload(
            after_add,
            remove_status_effect="脚踝扭伤",
            remove_temporary_condition="被雨水浸透",
        ),
    )
    assert removed.status_code == 201, removed.text
    assert removed.json()["changed_fields"] == [
        "status_effects",
        "temporary_conditions",
    ]
    assert removed.json()["after"]["status_effects"] == []
    assert removed.json()["after"]["temporary_conditions"] == []


def test_sanity_correction_respects_cthulhu_mythos_maximum(
    client: TestClient,
) -> None:
    session_id = _start_session(client, cthulhu_mythos=10)
    before = _get_snapshot(client, session_id)
    rejected = _adjust(client, session_id, _payload(before, target_sanity=90))
    assert rejected.status_code == 400
    assert "89" in rejected.json()["detail"]["message"]
    assert _get_snapshot(client, session_id) == before

    accepted = _adjust(client, session_id, _payload(before, target_sanity=89))
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["after"]["maximum_sanity"] == 89
    assert accepted.json()["after"]["current_sanity"] == 89


def test_pending_damage_active_wound_and_pending_san_lock_only_their_stats(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    service = client.app.state.session_service
    session = service._load_session(session_id, language=LanguagePreference.ZH_CN)
    expected_version = session.state_version
    session.character_states[PEER_ID].pending_damage_context = PendingDamageContext(
        source_actor_id=PEER_ID,
        target_actor_id=TARGET_ID,
        target_display_name="调查员1",
        attack_mode="melee",
        attack_label="拳击",
        created_at=datetime.now(timezone.utc),
    )
    session.state_version += 1
    service.repository.save(
        session,
        reason="test_character_adjustment_pending_damage",
        expected_version=expected_version,
    )
    pending_damage = _get_snapshot(client, session_id)
    hp_response = _adjust(
        client,
        session_id,
        _payload(
            pending_damage,
            target_hit_points=(
                pending_damage["character_states"][TARGET_ID]["current_hit_points"] - 1
            ),
        ),
    )
    assert hp_response.status_code == 400
    assert "待结算" in hp_response.json()["detail"]["message"]
    assert _get_snapshot(client, session_id) == pending_damage

    session = service._load_session(session_id, language=LanguagePreference.ZH_CN)
    expected_version = session.state_version
    session.character_states[PEER_ID].pending_damage_context = None
    session.character_states[TARGET_ID].heavy_wound_active = True
    session.character_states[TARGET_ID].status_effects.append("重伤")
    session.state_version += 1
    service.repository.save(
        session,
        reason="test_character_adjustment_active_wound",
        expected_version=expected_version,
    )
    active_wound = _get_snapshot(client, session_id)
    wound_response = _adjust(
        client,
        session_id,
        _payload(
            active_wound,
            target_hit_points=(
                active_wound["character_states"][TARGET_ID]["current_hit_points"] - 1
            ),
        ),
    )
    assert wound_response.status_code == 400
    assert "专用伤势/恢复控件" in wound_response.json()["detail"]["message"]
    assert _get_snapshot(client, session_id) == active_wound

    session = service._load_session(session_id, language=LanguagePreference.ZH_CN)
    expected_version = session.state_version
    session.character_states[TARGET_ID].heavy_wound_active = False
    session.character_states[TARGET_ID].status_effects.remove("重伤")
    session.state_version += 1
    service.repository.save(
        session,
        reason="test_character_adjustment_clear_wound_fixture",
        expected_version=expected_version,
    )
    before_prompt = _get_snapshot(client, session_id)
    prompted = client.post(
        f"/app/sessions/{session_id}/keeper/san-check-prompts",
        data={
            "operator_id": KEEPER_ID,
            "target_actor_id": TARGET_ID,
            "source_label": "雾中不自然的回声",
            "success_loss": "0",
            "failure_loss": "1d4",
            "expected_state_version": before_prompt["state_version"],
        },
        follow_redirects=False,
    )
    assert prompted.status_code == 303, prompted.text
    pending_san = _get_snapshot(client, session_id)
    san_response = _adjust(
        client,
        session_id,
        _payload(
            pending_san,
            target_sanity=(
                pending_san["character_states"][TARGET_ID]["current_sanity"] - 1
            ),
        ),
    )
    assert san_response.status_code == 400
    assert "待执行的 SAN 检定" in san_response.json()["detail"]["message"]
    assert _get_snapshot(client, session_id) == pending_san

    luck_response = _adjust(
        client,
        session_id,
        _payload(
            pending_san,
            target_luck=(
                pending_san["character_states"][TARGET_ID]["current_luck"] + 1
            ),
        ),
    )
    assert luck_response.status_code == 201, luck_response.text


def test_paused_session_allows_adjustment_but_planned_and_completed_do_not(
    client: TestClient,
) -> None:
    planned_id = _start_session(client, participant_count=1, activate=False)
    planned = _get_snapshot(client, planned_id)
    planned_response = _adjust(
        client,
        planned_id,
        _payload(
            planned,
            target_luck=planned["character_states"][TARGET_ID]["current_luck"] + 1,
        ),
    )
    assert planned_response.status_code == 400
    assert _get_snapshot(client, planned_id) == planned

    session_id = _start_session(client, participant_count=1)
    paused = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "paused"},
    )
    assert paused.status_code == 200
    paused_snapshot = _get_snapshot(client, session_id)
    adjusted = _adjust(
        client,
        session_id,
        _payload(
            paused_snapshot,
            target_luck=(
                paused_snapshot["character_states"][TARGET_ID]["current_luck"] + 1
            ),
        ),
    )
    assert adjusted.status_code == 201, adjusted.text
    completed = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "completed"},
    )
    assert completed.status_code == 200
    completed_snapshot = _get_snapshot(client, session_id)
    completed_response = _adjust(
        client,
        session_id,
        _payload(
            completed_snapshot,
            target_luck=(
                completed_snapshot["character_states"][TARGET_ID]["current_luck"] + 1
            ),
        ),
    )
    assert completed_response.status_code == 400
    assert _get_snapshot(client, session_id) == completed_snapshot


def test_keeper_workspace_form_is_safe_target_bound_and_rollback_restores_state(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    before = _get_snapshot(client, session_id)
    target_before = before["character_states"][TARGET_ID]
    peer_before = before["character_states"][PEER_ID]
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    for expected in (
        "人物当前状态修正",
        "确认人物状态修正",
        "修正原因（目标调查员可见）",
        "重伤、死亡、昏迷、濒死与“理智后续”由专用流程管理",
        COC7_CHARACTER_STATE_RULE_REFERENCE,
        COC7_CHARACTER_STATE_SHEET_REFERENCE,
        CHARACTER_STATE_ADJUSTMENT_HOUSE_RULE_REFERENCE,
    ):
        assert expected in keeper_page.text
    assert f'name="expected_state_version" value="{before["state_version"]}"' in keeper_page.text
    assert f"/keeper/investigators/{TARGET_ID}/character-state" in keeper_page.text
    assert 'class="list-card keeper-character-state-control"' in keeper_page.text
    assert 'class="card-list keeper-character-state-grid"' in keeper_page.text
    assert "grid-column: 1 / -1;" in keeper_page.text
    assert "私人笔记" not in keeper_page.text

    hostile_reason = '<script>alert("state-reason")</script> 纸面纠错'
    hostile_status = '<img src=x onerror="alert(1)">'
    web_response = client.post(
        f"/app/sessions/{session_id}/keeper/investigators/{TARGET_ID}/character-state",
        data={
            "operator_id": KEEPER_ID,
            "actor_id": PEER_ID,
            "expected_state_version": str(before["state_version"]),
            "target_hit_points": str(target_before["current_hit_points"]),
            "target_magic_points": str(target_before["current_magic_points"]),
            "target_sanity": str(target_before["current_sanity"]),
            "target_luck": str(target_before["current_luck"] + 1),
            "add_status_effect": hostile_status,
            "reason": hostile_reason,
            "adjustment_confirmed": "true",
        },
    )
    assert web_response.status_code == 200, web_response.text
    assert "人物当前状态已由 Keeper 修正" in web_response.text
    assert hostile_reason not in web_response.text
    assert "&lt;script&gt;alert" in web_response.text
    assert "<script>alert" not in web_response.text
    after = _get_snapshot(client, session_id)
    assert after["character_states"][TARGET_ID]["current_luck"] == target_before["current_luck"] + 1
    assert hostile_status in after["character_states"][TARGET_ID]["status_effects"]
    assert after["character_states"][PEER_ID] == peer_before

    target_page = client.get(f"/app/sessions/{session_id}/investigator/{TARGET_ID}")
    peer_page = client.get(f"/app/sessions/{session_id}/investigator/{PEER_ID}")
    assert target_page.status_code == 200
    assert peer_page.status_code == 200
    assert "&lt;script&gt;alert" in target_page.text
    assert "<img src=x" not in target_page.text
    assert "&lt;img src=x" in target_page.text
    assert hostile_reason not in target_page.text
    assert hostile_reason not in peer_page.text
    assert "state-reason" not in peer_page.text

    rollback = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": before["state_version"]},
    )
    assert rollback.status_code == 200, rollback.text
    restored = _get_snapshot(client, session_id)
    assert restored["character_states"][TARGET_ID] == target_before
    assert all(
        item["structured_action"].get("type")
        != KEEPER_CHARACTER_STATE_ADJUSTMENT_ACTION_TYPE
        for item in restored["authoritative_actions"]
    )
