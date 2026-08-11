from __future__ import annotations

import json

from fastapi.testclient import TestClient

from coc_runner.domain.models import StartCombatContextRequest
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot


PUBLIC_START_ID = "scene.public-lobby"
PUBLIC_ARCHIVE_ID = "scene.public-archive"
PRIVATE_VAULT_ID = "scene.private-vault-marker"
PRIVATE_TITLE = "绝密潮汐祭坛"
PRIVATE_SUMMARY = "只有 Keeper 知道的祭坛真相。"
PRIVATE_NOTE = "绝密：钟声会唤醒海底之物。"
PRIVATE_OBJECTIVE = "绝密目标：完成潮汐献祭。"


def _scenario() -> dict:
    return make_scenario(
        start_scene_id=PUBLIC_START_ID,
        scenes=[
            {
                "scene_id": PUBLIC_START_ID,
                "title": "雾港旅店前厅",
                "summary": "调查员在前厅整理刚取得的公开信息。",
                "phase": "investigation",
                "revealed": True,
            },
            {
                "scene_id": PUBLIC_ARCHIVE_ID,
                "title": "港务档案室",
                "summary": "发潮的航运记录堆满木架。",
                "phase": "investigation",
                "revealed": True,
            },
            {
                "scene_id": PRIVATE_VAULT_ID,
                "title": PRIVATE_TITLE,
                "summary": PRIVATE_SUMMARY,
                "phase": "ritual",
                "visibility_scope": "kp_only",
                "revealed": False,
                "keeper_notes": [PRIVATE_NOTE],
                "scene_objectives": [
                    {
                        "objective_id": "objective.private-vault-marker",
                        "text": PRIVATE_OBJECTIVE,
                    }
                ],
            },
        ],
    )


def _start_session(client: TestClient, *, participant_count: int = 3) -> str:
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "keeper_id": KEEPER_ID,
            "scenario": _scenario(),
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
    assert activated.status_code == 200
    return session_id


def _transition(
    client: TestClient,
    session_id: str,
    *,
    expected_state_version: int,
    target_scene_id: str,
    operator_id: str = KEEPER_ID,
    confirmed: bool = True,
    override: bool = False,
    reason: str = "调查员前往新的调查地点",
    public_title: str | None = None,
    public_summary: str | None = None,
) -> object:
    return client.post(
        f"/sessions/{session_id}/keeper/scene-transition",
        json={
            "operator_id": operator_id,
            "expected_state_version": expected_state_version,
            "target_scene_id": target_scene_id,
            "reason": reason,
            "public_title": public_title,
            "public_summary": public_summary,
            "transition_confirmed": confirmed,
            "keeper_override_confirmed": override,
        },
    )


def _view(client: TestClient, session_id: str, *, viewer_role: str, viewer_id: str) -> dict:
    response = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": viewer_role, "viewer_id": viewer_id},
    )
    assert response.status_code == 200
    return response.json()


def _runtime_stats(snapshot: dict) -> dict:
    keys = (
        "current_hit_points",
        "current_magic_points",
        "current_sanity",
        "current_luck",
        "status_effects",
        "temporary_conditions",
        "pending_damage_context",
    )
    return {
        actor_id: {key: state.get(key) for key in keys}
        for actor_id, state in snapshot["character_states"].items()
    }


def test_keeper_transitions_between_available_authored_scenes_without_implicit_effects(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    before = _get_snapshot(client, session_id)
    before_stats = _runtime_stats(before)
    before_time = before["canonical_state"]["world_time_state"]
    before_clues = before["scenario"]["clues"]
    before_beat = before["progress_state"]["current_beat"]

    response = _transition(
        client,
        session_id,
        expected_state_version=before["state_version"],
        target_scene_id=PUBLIC_ARCHIVE_ID,
        reason="全员决定查阅港务记录",
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["gate_status_before"] == "available"
    assert payload["keeper_override_used"] is False
    assert payload["current_scene"]["scene_id"] == PUBLIC_ARCHIVE_ID
    assert payload["applied_effect"]["effect_type"] == "scene_transition"
    assert payload["authoritative_event"]["visibility_scope"] == "public"
    assert payload["authoritative_event"]["is_authoritative"] is True

    after = _get_snapshot(client, session_id)
    assert after["current_scene"]["scene_id"] == PUBLIC_ARCHIVE_ID
    assert after["canonical_state"]["active_scene_id"] == PUBLIC_ARCHIVE_ID
    assert after["canonical_state"]["current_location_ref"] == PUBLIC_ARCHIVE_ID
    assert after["canonical_state"]["scene_gate_runtime"][PUBLIC_START_ID]["status"] == "available"
    assert _runtime_stats(after) == before_stats
    after_time = after["canonical_state"]["world_time_state"]
    for field in (
        "clock_configured",
        "game_day",
        "minute_of_day",
        "elapsed_minutes_total",
        "last_advance_minutes",
        "clock_last_changed_at",
        "last_advance_reason",
        "last_advanced_at",
    ):
        assert after_time[field] == before_time[field]
    assert after_time["scene_transition_count"] == before_time["scene_transition_count"] + 1
    assert after["canonical_state"]["scene_runtime"][PUBLIC_START_ID]["status"] == "suspended"
    assert after["canonical_state"]["scene_runtime"][PUBLIC_START_ID]["last_exited_at"] is not None
    assert after["canonical_state"]["scene_runtime"][PUBLIC_ARCHIVE_ID]["entry_count"] == 1
    assert after["canonical_state"]["scene_runtime"][PUBLIC_ARCHIVE_ID]["last_entered_at"] is not None
    assert after["scenario"]["clues"] == before_clues
    assert after["progress_state"]["current_beat"] == before_beat

    for index in range(1, 4):
        view = _view(
            client,
            session_id,
            viewer_role="investigator",
            viewer_id=f"investigator-{index}",
        )
        assert view["current_scene"]["scene_id"] == PUBLIC_ARCHIVE_ID
        assert view["canonical_projection"]["active_scene_id"] == PUBLIC_ARCHIVE_ID
        assert any("全员决定查阅港务记录" in event["text"] for event in view["visible_events"])

    returned = _transition(
        client,
        session_id,
        expected_state_version=after["state_version"],
        target_scene_id=PUBLIC_START_ID,
        reason="全员返回旅店核对证词",
    )
    assert returned.status_code == 201, returned.text
    assert returned.json()["gate_status_before"] == "available"
    assert returned.json()["keeper_override_used"] is False


def test_scene_transition_failures_are_atomic_and_require_explicit_override(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    before = _get_snapshot(client, session_id)
    version = before["state_version"]

    attempts = [
        _transition(
            client,
            session_id,
            expected_state_version=version,
            target_scene_id=PUBLIC_ARCHIVE_ID,
            operator_id="investigator-1",
        ),
        _transition(
            client,
            session_id,
            expected_state_version=version,
            target_scene_id=PUBLIC_ARCHIVE_ID,
            confirmed=False,
        ),
        _transition(
            client,
            session_id,
            expected_state_version=version,
            target_scene_id=PUBLIC_START_ID,
        ),
        _transition(
            client,
            session_id,
            expected_state_version=version,
            target_scene_id=PRIVATE_VAULT_ID,
        ),
        _transition(
            client,
            session_id,
            expected_state_version=version,
            target_scene_id=PRIVATE_VAULT_ID,
            override=True,
        ),
        _transition(
            client,
            session_id,
            expected_state_version=version - 1,
            target_scene_id=PUBLIC_ARCHIVE_ID,
        ),
    ]
    assert [response.status_code for response in attempts] == [403, 400, 400, 400, 400, 409]
    details = json.dumps([response.json() for response in attempts], ensure_ascii=False)
    assert "明确确认" in details
    assert "override" in details
    assert "公开标题和公开描述" in details
    assert _get_snapshot(client, session_id) == before

    service = client.app.state.session_service
    combat = service.start_combat_context(
        session_id,
        StartCombatContextRequest(operator_id=KEEPER_ID),
    )
    combat_snapshot = _get_snapshot(client, session_id)
    blocked = _transition(
        client,
        session_id,
        expected_state_version=combat.state_version,
        target_scene_id=PUBLIC_ARCHIVE_ID,
    )
    assert blocked.status_code == 400
    assert "战斗" in json.dumps(blocked.json(), ensure_ascii=False)
    assert _get_snapshot(client, session_id) == combat_snapshot


def test_private_scene_transition_uses_public_framing_without_projection_leaks(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    before = _get_snapshot(client, session_id)
    safe_title = "潮湿石室"
    safe_summary = "石墙渗水，远处传来低沉钟声。"
    safe_reason = "众人沿潮湿脚印进入石室"

    response = _transition(
        client,
        session_id,
        expected_state_version=before["state_version"],
        target_scene_id=PRIVATE_VAULT_ID,
        override=True,
        public_title=safe_title,
        public_summary=safe_summary,
        reason=safe_reason,
    )
    assert response.status_code == 201, response.text
    assert response.json()["gate_status_before"] == "locked"
    assert response.json()["keeper_override_used"] is True

    keeper_view = _view(
        client,
        session_id,
        viewer_role="keeper",
        viewer_id=KEEPER_ID,
    )
    keeper_json = json.dumps(keeper_view, ensure_ascii=False)
    assert PRIVATE_VAULT_ID in keeper_json
    assert PRIVATE_TITLE in keeper_json
    assert PRIVATE_SUMMARY in keeper_json
    assert PRIVATE_NOTE in keeper_json
    assert keeper_view["current_scene"]["title"] == safe_title

    for index in range(1, 4):
        view = _view(
            client,
            session_id,
            viewer_role="investigator",
            viewer_id=f"investigator-{index}",
        )
        projection = view["canonical_projection"]
        assert view["current_scene"] == {
            "scene_id": "scene.current-public-view",
            "title": safe_title,
            "summary": safe_summary,
            "phase": "investigation",
        }
        assert projection["active_scene_id"] == "scene.current-public-view"
        assert projection["active_scene_title"] == safe_title
        assert projection["current_location_ref"] == "scene.current-public-view"
        assert projection["world_time_state"]["current_phase"] == "investigation"
        projected_scene = next(
            scene
            for scene in projection["scenes"]
            if scene["scene_id"] == "scene.current-public-view"
        )
        assert projected_scene["title"] == safe_title
        assert projected_scene["phase"] == "investigation"
        assert projected_scene["is_active"] is True
        assert any(safe_reason in event["text"] for event in view["visible_events"])
        investigator_json = json.dumps(view, ensure_ascii=False)
        for forbidden in (
            PRIVATE_VAULT_ID,
            PRIVATE_TITLE,
            PRIVATE_SUMMARY,
            PRIVATE_NOTE,
            PRIVATE_OBJECTIVE,
            "ritual",
        ):
            assert forbidden not in investigator_json


def test_scene_transition_rollback_restores_scene_gate_objective_and_event(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=1)
    before = _get_snapshot(client, session_id)
    target_version = before["state_version"]

    transitioned = _transition(
        client,
        session_id,
        expected_state_version=target_version,
        target_scene_id=PRIVATE_VAULT_ID,
        override=True,
        public_title="潮湿石室",
        public_summary="石墙渗水，远处传来低沉钟声。",
    )
    assert transitioned.status_code == 201, transitioned.text
    after = _get_snapshot(client, session_id)
    assert after["current_scene"]["scene_id"] == PRIVATE_VAULT_ID
    assert after["scenario"]["scenes"][2]["revealed"] is True
    assert after["canonical_state"]["scene_gate_runtime"][PRIVATE_VAULT_ID]["status"] == "completed"
    assert (
        after["canonical_state"]["objective_runtime"]["objective.private-vault-marker"]["status"]
        == "active"
    )

    rollback = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": target_version},
    )
    assert rollback.status_code == 200, rollback.text
    restored = _get_snapshot(client, session_id)
    assert restored["current_scene"] == before["current_scene"]
    assert restored["scenario"]["scenes"][2]["revealed"] is False
    assert restored["canonical_state"]["scene_gate_runtime"][PRIVATE_VAULT_ID]["status"] == "locked"
    assert (
        restored["canonical_state"]["objective_runtime"]["objective.private-vault-marker"]["status"]
        != "active"
    )
    restored_events = json.dumps(restored["timeline"], ensure_ascii=False)
    assert "调查员前往新的调查地点" not in restored_events


def test_main_and_legacy_keeper_ui_submit_escaped_scene_transitions(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    main_page = client.get(f"/app/sessions/{session_id}/keeper")
    legacy_page = client.get(f"/playtest/sessions/{session_id}/keeper")
    for page in (main_page, legacy_page):
        assert page.status_code == 200
        assert "场景切换" in page.text
        assert "Keeper-only 真相" in page.text
        assert "不会自动推进" in page.text or "不会自动推进时钟" in page.text
        assert "keeper_override_confirmed" in page.text
        assert PUBLIC_ARCHIVE_ID in page.text

    before = _get_snapshot(client, session_id)
    hostile_reason = '<script>alert("scene")</script>'
    main_submit = client.post(
        f"/app/sessions/{session_id}/keeper/scene-transition",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(before["state_version"]),
            "target_scene_id": PUBLIC_ARCHIVE_ID,
            "reason": hostile_reason,
            "transition_confirmed": "true",
        },
    )
    assert main_submit.status_code == 200
    assert "当前场景已由 Keeper 明确切换" in main_submit.text
    assert hostile_reason not in main_submit.text
    assert "&lt;script&gt;" in main_submit.text

    after_main = _get_snapshot(client, session_id)
    legacy_submit = client.post(
        f"/playtest/sessions/{session_id}/keeper/scene-transition",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(after_main["state_version"]),
            "target_scene_id": PUBLIC_START_ID,
            "reason": "返回前厅复盘",
            "transition_confirmed": "true",
        },
    )
    assert legacy_submit.status_code == 200
    assert "返回前厅复盘" in legacy_submit.text
    assert _get_snapshot(client, session_id)["current_scene"]["scene_id"] == PUBLIC_START_ID
