from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.application.player_turn_resolution import (
    KEEPER_SCENE_TRANSITION_ACTION_TYPE,
    inspect_player_turn,
)
from coc_runner.config import Settings
from coc_runner.domain.dice import D100Roll, evaluate_d100_roll
from coc_runner.domain.scenario_examples import fog_harbor_bells_payload
from coc_runner.domain.models import (
    InvestigatorPushCheckRequest,
    InvestigatorSkillCheckRequest,
    KPDraftRequest,
    PlayerActionRequest,
    StartCombatContextRequest,
)
from coc_runner.main import create_app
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
    source_player_action_ids: list[str] | None = None,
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
            "source_player_action_ids": source_player_action_ids or [],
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


def _declare_travel(
    client: TestClient,
    session_id: str,
    *,
    actor_index: int,
    text: str | None = None,
    visibility_scope: str = "public",
) -> dict:
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    assert session is not None
    response = service.submit_player_action(
        session_id,
        PlayerActionRequest(
            actor_id=f"investigator-{actor_index}",
            action_text=text or f"调查员{actor_index}提议全员前往港务档案室。",
            expected_state_version=session.state_version,
            visibility_scope=visibility_scope,
            visible_to=(
                [f"investigator-{actor_index}"]
                if visibility_scope == "investigator_private"
                else []
            ),
        ),
    )
    assert response.authoritative_action is not None
    return response.authoritative_action.model_dump(mode="json")


def _pending_action_ids(client: TestClient, session_id: str) -> set[str]:
    session = client.app.state.session_service.repository.get(session_id)
    assert session is not None
    return set(inspect_player_turn(session).source_action_ids)


def _use_next_d100_roll(client: TestClient, total: int) -> None:
    def roller(
        target: int,
        *,
        seed: int | None = None,
        bonus_dice: int = 0,
        penalty_dice: int = 0,
    ) -> D100Roll:
        selected_tens, unit_die = divmod(total if total < 100 else 0, 10)
        return D100Roll(
            seed=seed,
            unit_die=unit_die,
            tens_dice=[selected_tens],
            selected_tens=selected_tens,
            total=total,
            target=target,
            bonus_dice=bonus_dice,
            penalty_dice=penalty_dice,
            outcome=evaluate_d100_roll(total, target),
        )

    client.app.state.session_service.dice_execution_backend = (
        LocalDiceExecutionBackend(roller=roller)
    )


def test_keeper_registers_unplanned_scene_then_explicitly_moves_party(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    before = _get_snapshot(client, session_id)
    title = "北岸旧电台"
    summary = "山坡上的电台还亮着一盏灯。"
    scene_form = {
        "operator_id": KEEPER_ID,
        "expected_state_version": str(before["state_version"]),
        "title": title,
        "summary": summary,
        "phase": "investigation",
        "creation_confirmed": "true",
    }
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert 'name="creation_confirmed"' in keeper_page.text
    assert "登记临时调查地点" in keeper_page.text

    unconfirmed = client.post(
        f"/app/sessions/{session_id}/keeper/scenes",
        data={**scene_form, "creation_confirmed": "false"},
    )
    assert unconfirmed.status_code == 400
    assert _get_snapshot(client, session_id) == before

    created = client.post(
        f"/app/sessions/{session_id}/keeper/scenes", data=scene_form
    )
    assert created.status_code == 200, created.text
    after_create = _get_snapshot(client, session_id)
    new_scenes = [
        scene for scene in after_create["scenario"]["scenes"]
        if scene["title"] == title
    ]
    assert len(new_scenes) == 1
    scene_id = new_scenes[0]["scene_id"]
    assert not new_scenes[0]["revealed"]
    assert after_create["current_scene"] == before["current_scene"]
    assert after_create["scenario"]["clues"] == before["scenario"]["clues"]
    assert after_create["character_states"] == before["character_states"]
    assert (
        after_create["canonical_state"]["world_time_state"]
        == before["canonical_state"]["world_time_state"]
    )
    assert title in created.text
    assert "临时地点 · 需 Keeper 确认进入" in created.text
    assert "我明确确认进入尚未开放的模组场景或新登记地点" in created.text
    for actor_id in ("investigator-1", "investigator-2"):
        player_page = client.get(
            f"/app/sessions/{session_id}/investigator/{actor_id}"
        )
        assert title not in player_page.text
        assert summary not in player_page.text
        player_state = _view(
            client, session_id, viewer_role="investigator", viewer_id=actor_id
        )
        player_state_text = json.dumps(player_state, ensure_ascii=False)
        assert title not in player_state_text
        assert summary not in player_state_text
    public_recap = client.get(f"/app/sessions/{session_id}/recap")
    assert public_recap.status_code == 200
    assert title not in public_recap.text
    assert summary not in public_recap.text

    stale = client.post(
        f"/app/sessions/{session_id}/keeper/scenes", data=scene_form
    )
    assert stale.status_code == 409
    duplicate = client.post(
        f"/app/sessions/{session_id}/keeper/scenes",
        data={**scene_form, "expected_state_version": str(after_create["state_version"])},
    )
    assert duplicate.status_code == 400
    assert _get_snapshot(client, session_id) == after_create

    settings = client.app.state.settings
    with TestClient(create_app(settings)) as resumed:
        assert _get_snapshot(resumed, session_id) == after_create
        action = _declare_travel(
            resumed, session_id, actor_index=1,
            text="我提议去北岸旧电台追查可疑灯光。",
        )
        current = _get_snapshot(resumed, session_id)
        blocked = _transition(
            resumed, session_id,
            expected_state_version=current["state_version"],
            target_scene_id=scene_id,
            source_player_action_ids=[action["action_id"]],
        )
        assert blocked.status_code == 400
        assert _get_snapshot(resumed, session_id) == current
        unresolved = _transition(
            resumed, session_id,
            expected_state_version=current["state_version"],
            target_scene_id=scene_id,
            override=True,
        )
        assert unresolved.status_code == 409
        assert _get_snapshot(resumed, session_id) == current
        moved = _transition(
            resumed, session_id,
            expected_state_version=current["state_version"],
            target_scene_id=scene_id,
            source_player_action_ids=[action["action_id"]],
            override=True,
        )
        assert moved.status_code == 201, moved.text
        after_move = _get_snapshot(resumed, session_id)
        assert after_move["current_scene"]["scene_id"] == scene_id
        assert not _pending_action_ids(resumed, session_id)
        assert after_move["scenario"]["clues"] == before["scenario"]["clues"]
        assert after_move["character_states"] == before["character_states"]
        assert title in resumed.get(
            f"/app/sessions/{session_id}/investigator/investigator-2"
        ).text
        keeper_after_move = resumed.get(f"/app/sessions/{session_id}/keeper")
        assert "临时地点：北岸旧电台（模组节点未变）" in keeper_after_move.text


def test_keeper_scene_registration_rejects_non_keeper_and_escapes_title(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=1)
    before = _get_snapshot(client, session_id)
    data = {
        "operator_id": "investigator-1",
        "expected_state_version": str(before["state_version"]),
        "title": "<script>alert(1)</script>",
        "summary": "公开描述",
        "creation_confirmed": "true",
    }
    denied = client.post(f"/app/sessions/{session_id}/keeper/scenes", data=data)
    assert denied.status_code == 403
    assert _get_snapshot(client, session_id) == before
    created = client.post(
        f"/app/sessions/{session_id}/keeper/scenes",
        data={**data, "operator_id": KEEPER_ID},
    )
    assert created.status_code == 200
    assert "<script>alert(1)</script>" not in created.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in created.text
    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "alert(1)" not in player_page.text


def test_off_script_scene_holds_authored_focus_until_keeper_returns(
    client: TestClient,
) -> None:
    started = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "keeper_id": KEEPER_ID,
            "scenario": fog_harbor_bells_payload(),
            "participants": [make_participant("investigator-1", "调查员1")],
        },
    )
    assert started.status_code == 201, started.text
    session_id = started.json()["session_id"]
    activated = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activated.status_code == 200
    service = client.app.state.session_service
    before = _get_snapshot(client, session_id)
    authored_scene_id = before["current_scene"]["scene_id"]
    authored_beat = before["progress_state"]["current_beat"]
    authored_objective = "选择追查潮湿脚印，或寻找最后见过林守潮的人"
    original_context = service.build_keeper_context_pack(session_id)
    assert authored_objective in " ".join(original_context.objective_lines)

    created = client.post(
        f"/app/sessions/{session_id}/keeper/scenes",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(before["state_version"]),
            "title": "北岸旧电台",
            "summary": "山坡上的电台还亮着一盏灯。",
            "phase": "investigation",
            "creation_confirmed": "true",
        },
    )
    assert created.status_code == 200, created.text
    created_state = _get_snapshot(client, session_id)
    off_script_scene_id = next(
        scene["scene_id"] for scene in created_state["scenario"]["scenes"]
        if scene["title"] == "北岸旧电台"
    )
    moved = _transition(
        client, session_id,
        expected_state_version=created_state["state_version"],
        target_scene_id=off_script_scene_id,
        override=True,
    )
    assert moved.status_code == 201, moved.text
    away = _get_snapshot(client, session_id)
    assert away["progress_state"]["current_beat"] == authored_beat
    assert away["progress_state"]["active_scene_objectives"] == before["progress_state"]["active_scene_objectives"]
    off_script_context = service.build_keeper_context_pack(session_id)
    assert off_script_context.identity.current_scene == "北岸旧电台"
    assert off_script_context.identity.current_beat is None
    assert off_script_context.identity.current_beat_title is None
    assert "山坡上的电台还亮着一盏灯" in " ".join(off_script_context.summary_lines)
    assert authored_objective not in " ".join(
        [*off_script_context.summary_lines, *off_script_context.objective_lines,
         *off_script_context.prompt_lines, *off_script_context.open_threads]
    )
    compressed = service.build_keeper_compressed_context_from_context_pack(
        off_script_context
    )
    assert compressed.current_beat_title is None
    assert "北岸旧电台" in compressed.situation_summary
    assert authored_objective not in json.dumps(
        compressed.model_dump(mode="json"), ensure_ascii=False
    )
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "临时地点：北岸旧电台（模组节点未变）" in keeper_page.text
    assert "根据调查员在北岸旧电台的行动裁定下一步" in keeper_page.text
    assert "北岸旧电台 / 临时调查地点（模组节点保留）" in keeper_page.text
    assert "暂无当前模组节点" in keeper_page.text

    returned = _transition(
        client, session_id,
        expected_state_version=away["state_version"],
        target_scene_id=authored_scene_id,
    )
    assert returned.status_code == 201, returned.text
    restored_context = service.build_keeper_context_pack(session_id)
    assert restored_context.identity.current_beat == authored_beat
    assert authored_objective in " ".join(restored_context.objective_lines)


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


def test_keeper_scene_transition_resolves_selected_group_travel_declarations(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=4)
    sources = [
        _declare_travel(client, session_id, actor_index=index)
        for index in range(1, 5)
    ]
    source_ids = [str(source["action_id"]) for source in sources]
    before = _get_snapshot(client, session_id)
    before_stats = _runtime_stats(before)
    before_clues = before["scenario"]["clues"]
    before_time = before["canonical_state"]["world_time_state"]
    assert _pending_action_ids(client, session_id) == set(source_ids)

    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "绑定待裁定移动声明" in keeper_page.text
    for index, source_id in enumerate(source_ids, start=1):
        assert f"调查员{index}提议全员前往港务档案室" in keeper_page.text
        assert f'resolve_player_action__{source_id}' in keeper_page.text

    response = _transition(
        client,
        session_id,
        expected_state_version=before["state_version"],
        target_scene_id=PUBLIC_ARCHIVE_ID,
        reason="四名调查员一致决定前往港务档案室",
        source_player_action_ids=source_ids,
    )

    assert response.status_code == 201, response.text
    event = response.json()["authoritative_event"]
    assert event["structured_payload"] == {
        "type": KEEPER_SCENE_TRANSITION_ACTION_TYPE,
        "control_type": "keeper_scene_transition",
        "resolves_player_actions": True,
        "source_player_action_ids": source_ids,
        "source_actor_ids": [f"investigator-{index}" for index in range(1, 5)],
        "previous_scene_title": "雾港旅店前厅",
        "current_scene_title": "港务档案室",
        "reason": "四名调查员一致决定前往港务档案室",
        "keeper_override_used": False,
    }
    after = _get_snapshot(client, session_id)
    assert _pending_action_ids(client, session_id) == set()
    assert _runtime_stats(after) == before_stats
    assert after["scenario"]["clues"] == before_clues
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
        assert after["canonical_state"]["world_time_state"][field] == before_time[field]

    for index in range(1, 5):
        view = _view(
            client,
            session_id,
            viewer_role="investigator",
            viewer_id=f"investigator-{index}",
        )
        public_event = next(
            item
            for item in view["visible_events"]
            if (item.get("structured_payload") or {}).get("type")
            == KEEPER_SCENE_TRANSITION_ACTION_TYPE
        )
        assert public_event["structured_payload"]["source_player_action_ids"] == source_ids
        page = client.get(
            f"/app/sessions/{session_id}/investigator/investigator-{index}"
        )
        assert "Keeper 已确认你的行动结果" in page.text

    restarted_app = create_app(Settings(db_url=str(client.app.state.settings.db_url)))
    with TestClient(restarted_app) as restarted:
        assert _pending_action_ids(restarted, session_id) == set()
        assert _get_snapshot(restarted, session_id)["current_scene"]["scene_id"] == (
            PUBLIC_ARCHIVE_ID
        )


@pytest.mark.parametrize("bind_first", [False, True])
@pytest.mark.parametrize("peer_visibility", ["public", "investigator_private"])
def test_scene_transition_cannot_move_unselected_pending_investigators(
    client: TestClient, bind_first: bool, peer_visibility: str,
) -> None:
    session_id = _start_session(client, participant_count=2)
    selected = _declare_travel(client, session_id, actor_index=1)
    unselected = _declare_travel(
        client,
        session_id,
        actor_index=2,
        text="我暂时留在旅店，继续核对前厅证词。",
        visibility_scope=peer_visibility,
    )
    before = _get_snapshot(client, session_id)

    response = _transition(
        client,
        session_id,
        expected_state_version=before["state_version"],
        target_scene_id=PUBLIC_ARCHIVE_ID,
        source_player_action_ids=[selected["action_id"]] if bind_first else [],
    )

    assert response.status_code == 409, response.text
    assert "分队移动" in response.text
    assert unselected["text"] not in response.text
    assert _get_snapshot(client, session_id) == before
    assert _pending_action_ids(client, session_id) == {
        selected["action_id"], unselected["action_id"],
    }
    selected_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    unselected_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    )
    assert "行动已提交，等待 Keeper 裁定" in selected_page.text
    assert "行动已提交，等待 Keeper 裁定" in unselected_page.text


def test_scene_transition_rejects_unavailable_private_and_draft_bound_sources(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    other_session_id = _start_session(client, participant_count=1)
    foreign_source = _declare_travel(client, other_session_id, actor_index=1)
    before_foreign_attempt = _get_snapshot(client, session_id)
    foreign = _transition(
        client,
        session_id,
        expected_state_version=before_foreign_attempt["state_version"],
        target_scene_id=PUBLIC_ARCHIVE_ID,
        source_player_action_ids=[foreign_source["action_id"]],
    )
    assert foreign.status_code == 400
    assert "不存在、已被裁定" in foreign.text
    assert _get_snapshot(client, session_id) == before_foreign_attempt

    private_source = _declare_travel(
        client,
        session_id,
        actor_index=1,
        text="我私下告诉 Keeper，我想先潜入档案室。",
        visibility_scope="investigator_private",
    )
    before_private_attempt = _get_snapshot(client, session_id)
    private = _transition(
        client,
        session_id,
        expected_state_version=before_private_attempt["state_version"],
        target_scene_id=PUBLIC_ARCHIVE_ID,
        source_player_action_ids=[private_source["action_id"]],
    )
    assert private.status_code == 400
    assert "只能绑定公开" in private.text
    assert _get_snapshot(client, session_id) == before_private_attempt

    public_source = _declare_travel(client, session_id, actor_index=2)
    service = client.app.state.session_service
    current = service.repository.get(session_id)
    assert current is not None
    service.submit_kp_draft(
        session_id,
        KPDraftRequest(
            draft_text="待审的移动场景草稿。",
            expected_state_version=current.state_version,
            structured_action={
                "type": "generic_supervised_outcome",
                "source_player_action_ids": [public_source["action_id"]],
            },
        ),
    )
    before_draft_attempt = _get_snapshot(client, session_id)
    draft_blocked = _transition(
        client,
        session_id,
        expected_state_version=before_draft_attempt["state_version"],
        target_scene_id=PUBLIC_ARCHIVE_ID,
        source_player_action_ids=[public_source["action_id"]],
    )
    assert draft_blocked.status_code == 409
    assert "待审 AI 草稿" in draft_blocked.text
    assert _get_snapshot(client, session_id) == before_draft_attempt


def test_manual_scene_effect_cannot_relocate_pending_declaration(client: TestClient) -> None:
    session_id = _start_session(client, participant_count=2)
    source = _declare_travel(client, session_id, actor_index=2)
    before = _get_snapshot(client, session_id)
    response = client.post(
        f"/sessions/{session_id}/manual-action",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": before["state_version"],
            "action_text": "全队移往档案室。",
            "structured_action": {"type": "manual_action", "source_player_action_ids": [source["action_id"]]},
            "effects": {"scene_transitions": [{"scene_id": PUBLIC_ARCHIVE_ID}]},
        },
    )
    assert response.status_code == 409, response.text
    assert _get_snapshot(client, session_id) == before
    assert _pending_action_ids(client, session_id) == {source["action_id"]}


def test_reviewed_scene_effect_requires_all_moving_sources_and_allows_explicit_edit(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    sources = [_declare_travel(client, session_id, actor_index=i) for i in (1, 2)]
    service = client.app.state.session_service
    service.submit_kp_draft(
        session_id,
        KPDraftRequest(
            draft_text="全队移往档案室。",
            structured_action={
                "type": "generic_supervised_outcome",
                "source_player_action_ids": [sources[0]["action_id"]],
                "scene_transition": {"scene_id": PUBLIC_ARCHIVE_ID},
            },
        ),
    )
    before = _get_snapshot(client, session_id)
    draft = before["draft_actions"][-1]
    assert draft["effects"]["scene_transitions"]
    endpoint = f"/sessions/{session_id}/draft-actions/{draft['draft_id']}/review"
    response = client.post(endpoint, json={
        "reviewer_id": KEEPER_ID, "decision": "approve",
        "expected_state_version": before["state_version"],
        "audience_expansion_confirmed": True,
    })
    assert response.status_code == 409, response.text
    assert _get_snapshot(client, session_id) == before
    edited = client.post(endpoint, json={
        "reviewer_id": KEEPER_ID, "decision": "edit",
        "expected_state_version": before["state_version"],
        "audience_expansion_confirmed": True,
        "final_text": "Keeper 确认两人的移动声明，全员前往档案室。",
        "final_structured_action": {
            **draft["structured_action"],
            "source_player_action_ids": [source["action_id"] for source in sources],
        },
    })
    assert edited.status_code == 200, edited.text
    assert _pending_action_ids(client, session_id) == set()
    assert _get_snapshot(client, session_id)["current_scene"]["scene_id"] == PUBLIC_ARCHIVE_ID


def test_scene_transition_does_not_bypass_open_pushed_check(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=1)
    source = _declare_travel(
        client,
        session_id,
        actor_index=1,
        text="我试着撬开通往档案室的侧门。",
    )
    service = client.app.state.session_service
    _use_next_d100_roll(client, 90)
    current = service.repository.get(session_id)
    assert current is not None
    check = service.perform_investigator_skill_check(
        session_id,
        InvestigatorSkillCheckRequest(
            actor_id="investigator-1",
            skill_name="侦查",
            expected_state_version=current.state_version,
            source_player_action_id=source["action_id"],
        ),
    )
    assert check.authoritative_action is not None
    current = service.repository.get(session_id)
    assert current is not None
    service.request_investigator_pushed_check(
        session_id,
        InvestigatorPushCheckRequest(
            actor_id="investigator-1",
            rule_check_receipt_action_id=check.authoritative_action.action_id,
            justification="我改从窗缝观察锁舌，再尝试一次。",
            expected_state_version=current.state_version,
        ),
    )
    before = _get_snapshot(client, session_id)

    blocked = _transition(
        client,
        session_id,
        expected_state_version=before["state_version"],
        target_scene_id=PUBLIC_ARCHIVE_ID,
        source_player_action_ids=[source["action_id"]],
    )

    assert blocked.status_code == 409
    assert "待处理的推动检定" in blocked.text
    assert _get_snapshot(client, session_id) == before
    assert source["action_id"] in _pending_action_ids(client, session_id)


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
    source = _declare_travel(
        client,
        session_id,
        actor_index=1,
        text="我沿潮湿脚印前往那间尚未公开的石室。",
    )
    before = _get_snapshot(client, session_id)
    target_version = before["state_version"]
    assert source["action_id"] in _pending_action_ids(client, session_id)

    transitioned = _transition(
        client,
        session_id,
        expected_state_version=target_version,
        target_scene_id=PRIVATE_VAULT_ID,
        override=True,
        public_title="潮湿石室",
        public_summary="石墙渗水，远处传来低沉钟声。",
        source_player_action_ids=[source["action_id"]],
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
    assert source["action_id"] not in _pending_action_ids(client, session_id)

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
    assert source["action_id"] in _pending_action_ids(client, session_id)


def test_main_and_legacy_keeper_ui_submit_escaped_scene_transitions(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    source = _declare_travel(
        client,
        session_id,
        actor_index=1,
        text="我提议大家转移到港务档案室继续调查。",
    )
    main_page = client.get(f"/app/sessions/{session_id}/keeper")
    legacy_page = client.get(f"/playtest/sessions/{session_id}/keeper")
    for page in (main_page, legacy_page):
        assert page.status_code == 200
        assert "场景切换" in page.text
        assert "Keeper-only 真相" in page.text
        assert "不会自动推进" in page.text or "不会自动推进时钟" in page.text
        assert "keeper_override_confirmed" in page.text
        assert PUBLIC_ARCHIVE_ID in page.text
    assert "绑定待裁定移动声明" in main_page.text
    assert source["action_id"] in main_page.text
    assert "我提议大家转移到港务档案室继续调查" in main_page.text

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
            f'resolve_player_action__{source["action_id"]}': "true",
        },
    )
    assert main_submit.status_code == 200
    assert "当前场景已由 Keeper 明确切换" in main_submit.text
    assert hostile_reason not in main_submit.text
    assert "&lt;script&gt;" in main_submit.text
    assert source["action_id"] not in _pending_action_ids(client, session_id)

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
