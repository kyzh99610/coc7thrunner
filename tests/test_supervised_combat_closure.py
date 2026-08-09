from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.domain.chase import ChaseDifficulty, ChaseStatus
from coc_runner.domain.combat import CombatEndReason, CombatStatus
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    CombatContext,
    EndCombatContextRequest,
    KeeperChaseDecision,
    KeeperChaseDecisionRequest,
    LanguagePreference,
    PendingDamageContext,
    StartCombatContextRequest,
    StartChaseRequest,
)
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot, _import_snapshot


def _start_active_combat_session(client: TestClient) -> tuple[str, int]:
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "keeper_id": KEEPER_ID,
            "scenario": make_scenario(
                npcs=[
                    {
                        "npc_id": "npc.runner",
                        "name": "持箱逃客",
                        "role": "公开身份",
                        "keeper_notes": ["SECRET_COMBAT_TRUTH"],
                    }
                ]
            ),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("investigator-2", "周岚"),
            ],
        },
    )
    assert response.status_code == 201
    session_id = response.json()["session_id"]
    activate = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activate.status_code == 200
    started = client.app.state.session_service.start_combat_context(
        session_id,
        StartCombatContextRequest(operator_id=KEEPER_ID),
    )
    return session_id, started.state_version


def _end_combat(
    client: TestClient,
    session_id: str,
    version: int,
    *,
    reason: CombatEndReason = CombatEndReason.THREAT_NEUTRALIZED,
):
    return client.app.state.session_service.end_combat_context(
        session_id,
        EndCombatContextRequest(
            operator_id=KEEPER_ID,
            end_reason=reason,
            expected_state_version=version,
        ),
    )


def test_legacy_combat_context_defaults_to_active_and_resolution_is_complete() -> None:
    legacy = CombatContext.model_validate(
        {
            "participant_actor_ids": ["investigator-1"],
            "turn_order": [
                {
                    "actor_id": "investigator-1",
                    "display_name": "林舟",
                    "dexterity": 60,
                }
            ],
            "current_actor_id": "investigator-1",
        }
    )

    assert legacy.status == CombatStatus.ACTIVE
    assert legacy.end_reason is None
    with pytest.raises(ValidationError, match="complete resolution metadata"):
        CombatContext.model_validate(
            {
                **legacy.model_dump(mode="json"),
                "status": "resolved",
                "end_reason": "threat_neutralized",
            }
        )


def test_keeper_ends_combat_with_public_safe_terminal_context_and_event(
    client: TestClient,
) -> None:
    session_id, version = _start_active_combat_session(client)

    response = _end_combat(client, session_id, version)

    assert response.message == "战斗已结束：威胁已解除"
    assert response.combat_context.status == CombatStatus.RESOLVED
    assert response.combat_context.end_reason == CombatEndReason.THREAT_NEUTRALIZED
    assert response.combat_context.resolved_by_operator_id == KEEPER_ID
    assert response.combat_context.resolved_at is not None
    snapshot = _get_snapshot(client, session_id)
    public_event = next(
        event
        for event in reversed(snapshot["timeline"])
        if (event.get("structured_payload") or {}).get("control_type") == "combat_end"
    )
    assert public_event["visibility_scope"] == "public"
    assert public_event["structured_payload"] == {
        "control_type": "combat_end",
        "end_reason": "threat_neutralized",
        "round_number": 1,
    }
    investigator_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-1"},
    ).json()
    assert investigator_view["combat_context"]["status"] == "resolved"
    assert investigator_view["combat_context"]["end_reason"] == "threat_neutralized"
    assert any(event["text"] == response.message for event in investigator_view["visible_events"])
    assert "SECRET_COMBAT_TRUTH" not in str(investigator_view)
    context_pack = client.app.state.session_service.build_keeper_context_pack(session_id)
    assert context_pack.combat.in_combat is False
    assert context_pack.combat.current_actor_id is None
    assert context_pack.combat.summary_line == "上一场战斗已结束：威胁已解除。"


def test_combat_end_rejects_wrong_keeper_stale_page_duplicate_and_paused_session(
    client: TestClient,
) -> None:
    session_id, version = _start_active_combat_session(client)
    service = client.app.state.session_service
    before = _get_snapshot(client, session_id)

    with pytest.raises(PermissionError):
        service.end_combat_context(
            session_id,
            EndCombatContextRequest(
                operator_id="not-the-keeper",
                end_reason=CombatEndReason.DEESCALATED,
                expected_state_version=version,
            ),
        )
    with pytest.raises(ConflictError, match="重新加载"):
        _end_combat(client, session_id, version - 1)
    assert _get_snapshot(client, session_id) == before

    paused = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "paused"},
    )
    assert paused.status_code == 200
    paused_snapshot = _get_snapshot(client, session_id)
    with pytest.raises(ValueError, match="进行中的会话"):
        _end_combat(client, session_id, paused_snapshot["state_version"])
    assert _get_snapshot(client, session_id) == paused_snapshot
    resumed = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert resumed.status_code == 200
    current_version = _get_snapshot(client, session_id)["state_version"]
    resolved = _end_combat(client, session_id, current_version)
    resolved_snapshot = _get_snapshot(client, session_id)
    with pytest.raises(ConflictError, match="已经结束"):
        _end_combat(client, session_id, resolved.state_version)
    assert _get_snapshot(client, session_id) == resolved_snapshot


def test_pending_deterministic_damage_must_be_resolved_before_combat_end(
    client: TestClient,
) -> None:
    session_id, version = _start_active_combat_session(client)
    service = client.app.state.session_service
    session = service._load_session(session_id, language=LanguagePreference.ZH_CN)
    session.character_states["investigator-1"].pending_damage_context = PendingDamageContext(
        source_actor_id="investigator-1",
        target_actor_id="investigator-2",
        target_display_name="周岚",
        attack_mode="melee",
        attack_label="拳击",
        created_at=datetime.now(timezone.utc),
    )
    session.state_version += 1
    service.repository.save(
        session,
        reason="test_pending_damage_fixture",
        expected_version=version,
    )
    before = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="待结算伤害"):
        _end_combat(client, session_id, before["state_version"])

    assert _get_snapshot(client, session_id) == before


def test_resolved_combat_unlocks_chase_and_allows_a_later_new_combat(
    client: TestClient,
) -> None:
    session_id, version = _start_active_combat_session(client)
    service = client.app.state.session_service
    resolved = _end_combat(
        client,
        session_id,
        version,
        reason=CombatEndReason.OPPONENTS_WITHDREW,
    )

    chase = service.start_chase_context(
        session_id,
        StartChaseRequest(
            operator_id=KEEPER_ID,
            quarry_id="npc.runner",
            quarry_movement_rate=7,
            pursuer_actor_ids=["investigator-1", "investigator-2"],
            starting_lead=3,
            escape_threshold=8,
            difficulty=ChaseDifficulty.REGULAR,
            obstacle_label="冲出仓库",
            max_rounds=3,
            expected_state_version=resolved.state_version,
        ),
    )
    assert chase.chase_context.status == ChaseStatus.ACTIVE
    aborted = service.decide_chase_outcome(
        session_id,
        KeeperChaseDecisionRequest(
            operator_id=KEEPER_ID,
            decision=KeeperChaseDecision.ABORT,
            expected_state_version=chase.state_version,
        ),
    )
    assert aborted.chase_context.status == ChaseStatus.ABORTED

    restarted = service.start_combat_context(
        session_id,
        StartCombatContextRequest(operator_id=KEEPER_ID),
    )
    assert restarted.combat_context.status == CombatStatus.ACTIVE
    assert restarted.combat_context.end_reason is None
    with pytest.raises(ConflictError, match="仍在进行"):
        service.start_combat_context(
            session_id,
            StartCombatContextRequest(operator_id=KEEPER_ID),
        )


def test_resolved_combat_round_trips_and_renders_in_both_human_workspaces(
    client: TestClient,
) -> None:
    session_id, version = _start_active_combat_session(client)
    resolved = _end_combat(
        client,
        session_id,
        version,
        reason=CombatEndReason.INVESTIGATORS_WITHDREW,
    )
    snapshot = _get_snapshot(client, session_id)

    imported = _import_snapshot(client, snapshot)
    restored = _get_snapshot(client, imported["new_session_id"])
    assert restored["combat_context"] == snapshot["combat_context"]
    assert restored["combat_context"]["status"] == "resolved"
    assert restored["combat_context"]["end_reason"] == "investigators_withdrew"

    keeper_main = client.get(f"/app/sessions/{session_id}/keeper")
    keeper_legacy = client.get(f"/playtest/sessions/{session_id}/keeper")
    investigator_main = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    investigator_legacy = client.get(
        f"/playtest/sessions/{session_id}/investigator/investigator-1"
    )
    for response in (keeper_main, keeper_legacy, investigator_main, investigator_legacy):
        assert response.status_code == 200
        assert "战斗已结束" in response.text
        assert "调查员已撤离" in response.text
        assert "SECRET_COMBAT_TRUTH" not in response.text
    assert "/keeper/combat/end" not in keeper_main.text
    assert "/keeper/combat/end" not in keeper_legacy.text
    assert "开始战斗顺序" in keeper_main.text
    assert "开始战斗顺序" in keeper_legacy.text
    assert "开始追逐" in keeper_main.text
    assert "当前战斗顺序尚未结束" not in keeper_main.text
    assert resolved.state_version == snapshot["state_version"]


def test_main_keeper_workspace_ends_active_combat_with_version_gate(
    client: TestClient,
) -> None:
    session_id, version = _start_active_combat_session(client)
    active_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert active_page.status_code == 200
    assert "结束战斗并返回调查" in active_page.text
    assert f'name="expected_state_version" value="{version}"' in active_page.text

    response = client.post(
        f"/app/sessions/{session_id}/keeper/combat/end",
        data={
            "operator_id": KEEPER_ID,
            "end_reason": "deescalated",
            "expected_state_version": version,
        },
    )

    assert response.status_code == 200
    assert "战斗已结束：局势已缓和" in response.text
    assert "结束战斗并返回调查" not in response.text
    snapshot = _get_snapshot(client, session_id)
    assert snapshot["combat_context"]["status"] == "resolved"
    assert snapshot["combat_context"]["end_reason"] == "deescalated"
