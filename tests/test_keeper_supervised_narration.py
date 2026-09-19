from __future__ import annotations

import json

import pytest

from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import PlayerActionRequest
from coc_runner.main import create_app

from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot


def _start_session(client: TestClient, *, participant_count: int = 4) -> str:
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "叙事 QA Keeper",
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
    return session_id


def _narrate(
    client: TestClient,
    session_id: str,
    *,
    expected_state_version: int,
    narration_text: str,
    visibility_scope: str = "public",
    recipient_actor_id: str | None = None,
    operator_id: str = KEEPER_ID,
    confirmed: bool = True,
) -> object:
    return client.post(
        f"/sessions/{session_id}/keeper/narration",
        json={
            "operator_id": operator_id,
            "expected_state_version": expected_state_version,
            "narration_text": narration_text,
            "visibility_scope": visibility_scope,
            "recipient_actor_id": recipient_actor_id,
            "narration_confirmed": confirmed,
        },
    )


def _view(client: TestClient, session_id: str, viewer_id: str, viewer_role: str) -> dict:
    response = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": viewer_id, "viewer_role": viewer_role},
    )
    assert response.status_code == 200, response.text
    return response.json()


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


def test_group_narration_resolves_only_recipient_actions_and_survives_restart(
    client: TestClient,
) -> None:
    sid = _start_session(client)
    service = client.app.state.session_service
    sources = []
    for index in range(1, 5):
        state = service.repository.get(sid)
        result = service.submit_player_action(sid, PlayerActionRequest(
            actor_id=f"investigator-{index}", action_text="我调查眼前的环境。",
            expected_state_version=state.state_version,
        ))
        sources.append(result.authoritative_action.action_id)
    before = _get_snapshot(client, sid)
    text = "只有档案室小组听见铜柜后面的脚步声。"
    form = {
        "operator_id": KEEPER_ID,
        "expected_state_version": str(before["state_version"]),
        "narration_text": text, "visibility_scope": "shared_subset",
        "narration_confirmed": "true",
        "narration_recipient__investigator-1": "true",
        "narration_recipient__investigator-2": "true",
    }
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert "指定调查员小组" in page.text
    # Use the real form field prefix for selected pending declarations.
    import re
    for source in sources[:2]:
        field = re.search(r'name="([^"]*' + re.escape(source) + r')"', page.text)
        assert field is not None
        form[field.group(1)] = "true"
    response = client.post(f"/app/sessions/{sid}/keeper/narration", data=form)
    assert response.status_code == 200, response.text
    assert set(inspect_player_turn(service.repository.get(sid)).source_action_ids) == set(sources[2:])
    assert _gameplay_state(_get_snapshot(client, sid)) == _gameplay_state(before)
    duplicate = client.post(f"/app/sessions/{sid}/keeper/narration", data=form)
    assert duplicate.status_code == 409
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        for index in range(1, 5):
            view = _view(resumed, sid, f"investigator-{index}", "investigator")
            assert (text in json.dumps(view, ensure_ascii=False)) is (index <= 2)
        assert text in json.dumps(_view(resumed, sid, KEEPER_ID, "keeper"), ensure_ascii=False)
        recap = resumed.get(f"/app/sessions/{sid}/recap").text
        public_recap = recap.split('id="session-public-recap"', 1)[1].split("</section>", 1)[0]
        assert text not in public_recap


@pytest.mark.parametrize("recipients,scope", [
    ([], "shared_subset"),
    (["investigator-1"], "shared_subset"),
    (["investigator-1", "investigator-1"], "shared_subset"),
    (["investigator-1", "missing"], "shared_subset"),
    (["investigator-1", KEEPER_ID], "shared_subset"),
    (["investigator-1", "investigator-2"], "public"),
    (["investigator-1", "investigator-2"], "kp_only"),
])
def test_invalid_group_audience_cannot_write(
    client: TestClient, recipients: list[str], scope: str,
) -> None:
    sid = _start_session(client)
    before = _get_snapshot(client, sid)
    response = client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": KEEPER_ID, "expected_state_version": before["state_version"],
        "narration_text": "不应写入的叙事", "visibility_scope": scope,
        "recipient_actor_ids": recipients, "narration_confirmed": True,
    })
    assert response.status_code in (400, 422), response.text
    assert _get_snapshot(client, sid) == before


def test_group_narration_cannot_close_nonrecipient_declaration(client: TestClient) -> None:
    sid = _start_session(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    source = service.submit_player_action(sid, PlayerActionRequest(
        actor_id="investigator-3", action_text="我留在大厅检查门锁。",
        expected_state_version=state.state_version,
    )).authoritative_action
    before = _get_snapshot(client, sid)
    response = client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": KEEPER_ID, "expected_state_version": before["state_version"],
        "narration_text": "给另一组的结果", "visibility_scope": "shared_subset",
        "recipient_actor_ids": ["investigator-1", "investigator-2"],
        "source_player_action_ids": [source.action_id], "narration_confirmed": True,
    })
    assert response.status_code == 400, response.text
    assert _get_snapshot(client, sid) == before


def test_keeper_public_narration_reaches_four_investigators_without_gameplay_effects(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    before = _get_snapshot(client, session_id)
    before_gameplay = _gameplay_state(before)
    text = "雾中传来三声短促钟响，码头上的人群同时安静下来。"

    response = _narrate(
        client,
        session_id,
        expected_state_version=before["state_version"],
        narration_text=text,
    )

    assert response.status_code == 201, response.text
    payload = response.json()
    action = payload["authoritative_action"]
    event = payload["authoritative_event"]
    assert payload["message"] == "Keeper 已将确认后的叙事写入本局正式历史。"
    assert action["source_type"] == "manual_operator"
    assert action["actor_id"] == KEEPER_ID
    assert action["actor_type"] == "keeper"
    assert action["visibility_scope"] == "public"
    assert action["visible_to"] == []
    assert action["structured_action"] == {"type": "keeper_narration"}
    assert action["effects"] == {
        "scene_transitions": [],
        "clue_state_effects": [],
        "character_stat_effects": [],
        "inventory_effects": [],
        "visibility_effects": [],
        "status_effects": [],
    }
    assert action["applied_effects"] == []
    assert event["event_type"] == "manual_action"
    assert event["visibility_scope"] == "public"
    assert event["is_authoritative"] is True

    after = _get_snapshot(client, session_id)
    assert after["state_version"] == before["state_version"] + 1
    assert len(after["timeline"]) == len(before["timeline"]) + 1
    assert len(after["authoritative_actions"]) == len(before["authoritative_actions"]) + 1
    assert after["draft_actions"] == before["draft_actions"]
    assert after["reviewed_actions"] == before["reviewed_actions"]
    assert _gameplay_state(after) == before_gameplay

    for index in range(1, 5):
        view = _view(client, session_id, f"investigator-{index}", "investigator")
        assert any(text == event["text"] for event in view["visible_events"])
        assert any(text == action["text"] for action in view["visible_authoritative_actions"])


def test_keeper_private_and_keeper_only_narration_respect_viewer_boundaries(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    before = _get_snapshot(client, session_id)
    private_text = "只有调查员2注意到窗框内侧沾着新鲜盐粒。"
    keeper_text = "Keeper 备注：钟楼守卫尚未决定是否说出真相。"

    private_response = _narrate(
        client,
        session_id,
        expected_state_version=before["state_version"],
        narration_text=private_text,
        visibility_scope="investigator_private",
        recipient_actor_id="investigator-2",
    )
    assert private_response.status_code == 201, private_response.text
    private_action = private_response.json()["authoritative_action"]
    assert private_action["visible_to"] == ["investigator-2"]
    assert private_action["visibility_scope"] == "investigator_private"

    after_private = _get_snapshot(client, session_id)
    keeper_response = _narrate(
        client,
        session_id,
        expected_state_version=after_private["state_version"],
        narration_text=keeper_text,
        visibility_scope="kp_only",
    )
    assert keeper_response.status_code == 201, keeper_response.text
    keeper_action = keeper_response.json()["authoritative_action"]
    assert keeper_action["visible_to"] == [KEEPER_ID]
    assert keeper_action["visibility_scope"] == "kp_only"

    keeper_view = _view(client, session_id, KEEPER_ID, "keeper")
    keeper_json = json.dumps(keeper_view, ensure_ascii=False)
    assert private_text in keeper_json
    assert keeper_text in keeper_json

    for index in range(1, 5):
        investigator_view = _view(
            client,
            session_id,
            f"investigator-{index}",
            "investigator",
        )
        serialized = json.dumps(investigator_view, ensure_ascii=False)
        assert (private_text in serialized) is (index == 2)
        assert keeper_text not in serialized


def test_keeper_narration_validation_and_stale_replay_are_atomic(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    before = _get_snapshot(client, session_id)
    version = before["state_version"]

    invalid_attempts = [
        _narrate(
            client,
            session_id,
            expected_state_version=version,
            narration_text="未确认叙事",
            confirmed=False,
        ),
        _narrate(
            client,
            session_id,
            expected_state_version=version,
            narration_text="非 Keeper 尝试",
            operator_id="investigator-1",
        ),
        _narrate(
            client,
            session_id,
            expected_state_version=version,
            narration_text="私语给不存在的角色",
            visibility_scope="investigator_private",
            recipient_actor_id="investigator-999",
        ),
        _narrate(
            client,
            session_id,
            expected_state_version=version,
            narration_text="公开叙事不应带私语目标",
            recipient_actor_id="investigator-1",
        ),
        _narrate(
            client,
            session_id,
            expected_state_version=version,
            narration_text="不支持的多目标范围",
            visibility_scope="shared_subset",
        ),
    ]
    assert [response.status_code for response in invalid_attempts] == [400, 403, 400, 422, 422]
    assert _get_snapshot(client, session_id) == before

    accepted = _narrate(
        client,
        session_id,
        expected_state_version=version,
        narration_text="第一条正式叙事",
    )
    assert accepted.status_code == 201
    after_accepted = _get_snapshot(client, session_id)

    stale = _narrate(
        client,
        session_id,
        expected_state_version=version,
        narration_text="陈旧页面不应重复写入",
    )
    assert stale.status_code == 409
    assert "版本冲突" in json.dumps(stale.json(), ensure_ascii=False)
    assert _get_snapshot(client, session_id) == after_accepted

    stale_manual = client.post(
        f"/sessions/{session_id}/manual-action",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": version,
            "action_text": "旧版 manual-action 同样必须拒绝陈旧版本",
        },
    )
    assert stale_manual.status_code == 409
    assert _get_snapshot(client, session_id) == after_accepted


def test_keeper_narration_rollback_removes_active_text_and_preserves_keeper_audit(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=1)
    before = _get_snapshot(client, session_id)
    target_version = before["state_version"]
    text = "石阶下方传来缓慢拖动铁链的声音。"

    narrated = _narrate(
        client,
        session_id,
        expected_state_version=target_version,
        narration_text=text,
    )
    assert narrated.status_code == 201
    narrated_action_id = narrated.json()["authoritative_action"]["action_id"]
    assert text in json.dumps(_get_snapshot(client, session_id), ensure_ascii=False)

    rollback = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": target_version},
    )
    assert rollback.status_code == 200, rollback.text
    restored = _get_snapshot(client, session_id)
    active_state = {
        "timeline": restored["timeline"],
        "authoritative_actions": restored["authoritative_actions"],
    }
    assert text not in json.dumps(active_state, ensure_ascii=False)
    invalidation_record = restored["rollback_invalidation_history"][-1]
    assert [
        action["action_id"]
        for action in invalidation_record["invalidated_authoritative_actions"]
    ] == [narrated_action_id]
    assert invalidation_record["invalidated_authoritative_actions"][0]["text"] == text
    assert invalidation_record["invalidated_authoritative_actions"][0][
        "invalidated_by_rollback_version"
    ] == restored["state_version"]
    assert restored["current_scene"] == before["current_scene"]
    assert restored["character_states"] == before["character_states"]

    investigator_view = client.get(
        f"/sessions/{session_id}/state",
        params={
            "viewer_id": "investigator-1",
            "viewer_role": "investigator",
        },
    ).json()
    assert "keeper_rollback_invalidation_history" not in investigator_view
    assert text not in json.dumps(investigator_view, ensure_ascii=False)


def test_keeper_workspace_records_escaped_public_and_private_narration(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    page = client.get(f"/app/sessions/{session_id}/keeper")
    assert page.status_code == 200
    for required in (
        "keeper-manual-narration",
        "Keeper 正式叙事",
        "无 AI 也可继续",
        "全桌公开",
        "单名调查员私语",
        "仅 Keeper 可见",
        "我确认这段文字现在就作为正式叙事写入本局历史",
        "不会自动推进场景或时钟",
        "调查员1",
        "调查员4",
    ):
        assert required in page.text

    before = _get_snapshot(client, session_id)
    hostile_text = '<img src=x onerror="window.keeperNarrationLeak=1">雾门打开'
    public_submit = client.post(
        f"/app/sessions/{session_id}/keeper/narration",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(before["state_version"]),
            "narration_text": hostile_text,
            "visibility_scope": "public",
            "narration_confirmed": "true",
        },
    )
    assert public_submit.status_code == 200
    assert "Keeper 正式叙事已记录" in public_submit.text
    assert hostile_text not in public_submit.text
    assert "&lt;img src=x" in public_submit.text
    assert '<img src="x"' not in public_submit.text

    after_public = _get_snapshot(client, session_id)
    private_text = "调查员3独自听见门后有人低声数到七。"
    private_submit = client.post(
        f"/app/sessions/{session_id}/keeper/narration",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(after_public["state_version"]),
            "narration_text": private_text,
            "visibility_scope": "investigator_private",
            "recipient_actor_id": "investigator-3",
            "narration_confirmed": "true",
        },
    )
    assert private_submit.status_code == 200
    assert private_text in private_submit.text

    target_view = _view(client, session_id, "investigator-3", "investigator")
    other_view = _view(client, session_id, "investigator-1", "investigator")
    assert private_text in json.dumps(target_view, ensure_ascii=False)
    assert private_text not in json.dumps(other_view, ensure_ascii=False)

    stale_submit = client.post(
        f"/app/sessions/{session_id}/keeper/narration",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(after_public["state_version"]),
            "narration_text": "陈旧页面不得再次写入",
            "visibility_scope": "public",
            "narration_confirmed": "true",
        },
    )
    assert stale_submit.status_code == 409
    assert "会话状态版本冲突" in stale_submit.text
    assert "陈旧页面不得再次写入" not in json.dumps(
        _get_snapshot(client, session_id),
        ensure_ascii=False,
    )
