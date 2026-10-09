from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from coc_runner.config import Settings
from coc_runner.domain.models import (
    ActionEffects,
    NpcStateEffect,
    PlayerActionRequest,
    ViewerRole,
)
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot


NPC_ID = "npc.night-inspector"
NPC_NAME = "林巡官"
NPC_ROLE = "夜班港务巡官"
NPC_KEEPER_NOTE = "他隐瞒了自己在禁航时段登船的真正动机。"
OPENING_SCENE_ID = "scene.fog-pier"
ARCHIVE_SCENE_ID = "scene.harbor-archive"


def _scenario(
    *,
    npc_name: str = NPC_NAME,
    npc_role: str = NPC_ROLE,
    keeper_note: str = NPC_KEEPER_NOTE,
) -> dict:
    return make_scenario(
        start_scene_id=OPENING_SCENE_ID,
        scenes=[
            {
                "scene_id": OPENING_SCENE_ID,
                "title": "雾港码头",
                "summary": "湿冷海雾压在值夜岗亭外。",
                "phase": "investigation",
                "revealed": True,
            },
            {
                "scene_id": ARCHIVE_SCENE_ID,
                "title": "港务档案室",
                "summary": "航运记录按日期锁在铁柜中。",
                "phase": "investigation",
                "revealed": True,
            },
        ],
        npcs=[
            {
                "npc_id": NPC_ID,
                "name": npc_name,
                "role": npc_role,
                "initial_attitude": "戒备",
                "keeper_notes": [keeper_note],
            }
        ],
    )


def _start_session(
    client: TestClient,
    *,
    participant_count: int = 2,
    scenario: dict | None = None,
) -> str:
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "NPC 裁定 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": scenario or _scenario(),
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


def _update(
    client: TestClient,
    session_id: str,
    *,
    expected_state_version: int,
    stance: str = "谨慎合作",
    known: bool = True,
    present: bool = True,
    public_note: str | None = "林巡官收起登记簿，示意愿意回答简短问题。",
    confirmed: bool = True,
    operator_id: str = KEEPER_ID,
    npc_id: str = NPC_ID,
):
    payload = {
        "operator_id": operator_id,
        "expected_state_version": expected_state_version,
        "stance": stance,
        "known_to_investigators": known,
        "present_in_current_scene": present,
        "update_confirmed": confirmed,
    }
    if public_note is not None:
        payload["public_note"] = public_note
    return client.post(
        f"/sessions/{session_id}/keeper/npcs/{npc_id}/state",
        json=payload,
    )


def _investigator_state(
    client: TestClient,
    session_id: str,
    actor_id: str,
) -> dict:
    response = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": actor_id},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _npc_runtime(snapshot: dict) -> dict:
    return snapshot["canonical_state"]["npc_runtime"][NPC_ID]


def test_keeper_workspace_exposes_supervised_npc_control_and_local_rule_anchors(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    snapshot = _get_snapshot(client, session_id)

    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")

    assert keeper_page.status_code == 200
    for expected in (
        "NPC 状态与在场",
        NPC_NAME,
        NPC_ROLE,
        "已登记私密备注：1 条",
        "默认工作区不嵌入原始 Keeper-only 正文",
        "COC7th核心规则书v1.2.1.pdf",
        "COC七版规则空白卡.xlsx",
        "house_rules.md 10.1-10.3",
        "魅惑、话术、恐吓、说服、心理学检定",
        "确认 NPC 状态",
    ):
        assert expected in keeper_page.text
    assert NPC_KEEPER_NOTE not in keeper_page.text
    assert (
        f'name="expected_state_version" value="{snapshot["state_version"]}"'
        in keeper_page.text
    )

    for index in (1, 2):
        actor_id = f"investigator-{index}"
        state = _investigator_state(client, session_id, actor_id)
        assert state["scenario"]["npcs"] == []
        assert state["canonical_projection"]["npcs"] == []
        player_page = client.get(f"/app/sessions/{session_id}/investigator/{actor_id}")
        assert player_page.status_code == 200
        assert "你已知的 NPC" in player_page.text
        assert NPC_NAME not in player_page.text
        assert NPC_ROLE not in player_page.text
        assert NPC_KEEPER_NOTE not in player_page.text
        assert "NPC 状态与在场" not in player_page.text
        assert "/keeper/npcs/" not in player_page.text


@pytest.mark.parametrize("participant_count", [1, 2, 3, 4])
def test_public_npc_update_reaches_every_investigator_without_keeper_only_state(
    client: TestClient,
    participant_count: int,
) -> None:
    session_id = _start_session(client, participant_count=participant_count)
    before = _get_snapshot(client, session_id)
    public_note = "林巡官站在岗亭门边，语气仍谨慎，但愿意说明夜间巡查路线。"

    response = _update(
        client,
        session_id,
        expected_state_version=before["state_version"],
        public_note=public_note,
    )

    assert response.status_code == 201, response.text
    result = response.json()
    assert result["npc_id"] == NPC_ID
    assert result["npc_name"] == NPC_NAME
    assert result["npc_state"] == {
        "npc_id": NPC_ID,
        "known_to_investigators": True,
        "present_in_scene": True,
        "active_scene_id": OPENING_SCENE_ID,
        "stance": "谨慎合作",
        "state_tags": [],
        "visibility_scope": "public",
        "visible_to": [],
    }
    assert result["authoritative_event"]["visibility_scope"] == "public"
    assert result["authoritative_event"]["structured_payload"] == {
        "control_type": "update_npc_state",
        "npc_id": NPC_ID,
        "npc_name": NPC_NAME,
        "npc_role": NPC_ROLE,
        "stance": "谨慎合作",
        "known_to_investigators": True,
        "present_in_current_scene": True,
        "active_scene_id": OPENING_SCENE_ID,
        "public_note": public_note,
    }
    after = _get_snapshot(client, session_id)
    assert after["progress_state"]["npc_attitudes"][NPC_ID] == "谨慎合作"
    assert _npc_runtime(after)["known_to_investigators"] is True
    keeper_action = next(
        action
        for action in after["authoritative_actions"]
        if action["structured_action"].get("type")
        == "keeper_supervised_npc_state_update"
    )
    assert keeper_action["source_type"] == "manual_operator"
    assert keeper_action["visibility_scope"] == "kp_only"
    assert keeper_action["effect_contract_origin"] == "explicit"
    assert keeper_action["effects"]["npc_state_effects"] == [
        {
            "npc_id": NPC_ID,
            "stance": "谨慎合作",
            "known_to_investigators": True,
            "present_in_current_scene": True,
        }
    ]

    for index in range(1, participant_count + 1):
        actor_id = f"investigator-{index}"
        state = _investigator_state(client, session_id, actor_id)
        assert state["scenario"]["npcs"] == []
        assert state["canonical_projection"]["npcs"] == [
            {
                "npc_id": NPC_ID,
                "name": NPC_NAME,
                "role": NPC_ROLE,
                "known_to_investigators": True,
                "present_in_scene": True,
                "active_scene_id": OPENING_SCENE_ID,
                "last_seen_scene_title": "雾港码头",
                "last_seen_at": after["updated_at"],
                "stance": "谨慎合作",
                "state_tags": [],
            }
        ]
        assert all(
            action["structured_action"].get("type")
            != "keeper_supervised_npc_state_update"
            for action in state["visible_authoritative_actions"]
        )
        serialized = json.dumps(state, ensure_ascii=False)
        assert public_note in serialized
        assert NPC_KEEPER_NOTE not in serialized
        page = client.get(f"/app/sessions/{session_id}/investigator/{actor_id}")
        assert page.status_code == 200
        assert NPC_NAME in page.text
        assert NPC_ROLE in page.text
        assert "谨慎合作" in page.text
        assert "当前场景在场" in page.text
        assert NPC_KEEPER_NOTE not in page.text


def test_hidden_npc_update_remains_keeper_only_even_when_present(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=3)
    before = _get_snapshot(client, session_id)

    response = _update(
        client,
        session_id,
        expected_state_version=before["state_version"],
        stance="暗中观察",
        known=False,
        present=True,
        public_note=None,
    )

    assert response.status_code == 201, response.text
    assert response.json()["authoritative_event"]["visibility_scope"] == "kp_only"
    after = _get_snapshot(client, session_id)
    assert _npc_runtime(after)["present_in_scene"] is True
    assert _npc_runtime(after)["known_to_investigators"] is False
    for index in range(1, 4):
        actor_id = f"investigator-{index}"
        state = _investigator_state(client, session_id, actor_id)
        assert state["canonical_projection"]["npcs"] == []
        serialized = json.dumps(state, ensure_ascii=False)
        assert NPC_NAME not in serialized
        assert NPC_ROLE not in serialized
        assert NPC_KEEPER_NOTE not in serialized


def test_investigator_projection_omits_internal_npc_state_tags(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=1)
    before = _get_snapshot(client, session_id)
    updated = _update(
        client,
        session_id,
        expected_state_version=before["state_version"],
    )
    assert updated.status_code == 201
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    assert session is not None
    session.canonical_state.npc_runtime[NPC_ID].state_tags = [
        "keeper_motive_hidden",
        "contradiction_candidate",
    ]

    keeper_projection = service.session_projection_service.build_canonical_projection(
        session=session,
        viewer_id=None,
        viewer_role=ViewerRole.KEEPER,
    )
    investigator_projection = service.session_projection_service.build_canonical_projection(
        session=session,
        viewer_id="investigator-1",
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    assert keeper_projection is not None
    assert investigator_projection is not None
    assert keeper_projection.npcs[0].state_tags == [
        "keeper_motive_hidden",
        "contradiction_candidate",
    ]
    assert investigator_projection.npcs[0].state_tags == []


def test_invalid_stale_duplicate_and_visibility_revoke_updates_are_atomic(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    before = _get_snapshot(client, session_id)
    version = before["state_version"]

    attempts = [
        _update(client, session_id, expected_state_version=version, confirmed=False),
        _update(
            client,
            session_id,
            expected_state_version=version,
            operator_id="investigator-1",
        ),
        _update(
            client,
            session_id,
            expected_state_version=version,
            npc_id="npc.missing",
        ),
    ]
    assert [attempt.status_code for attempt in attempts] == [400, 403, 404]
    assert _get_snapshot(client, session_id) == before

    public_without_note = _update(
        client,
        session_id,
        expected_state_version=version,
        public_note=None,
    )
    hidden_with_note = _update(
        client,
        session_id,
        expected_state_version=version,
        known=False,
        public_note="不应进入隐藏状态。",
    )
    assert public_without_note.status_code == 422
    assert hidden_with_note.status_code == 422
    assert _get_snapshot(client, session_id) == before

    first = _update(client, session_id, expected_state_version=version)
    assert first.status_code == 201
    after_first = _get_snapshot(client, session_id)
    stale = _update(
        client,
        session_id,
        expected_state_version=version,
        stance="友善",
        public_note="林巡官放松了语气。",
    )
    duplicate = _update(
        client,
        session_id,
        expected_state_version=after_first["state_version"],
    )
    revoke = _update(
        client,
        session_id,
        expected_state_version=after_first["state_version"],
        known=False,
        public_note=None,
    )
    assert stale.status_code == 409
    assert duplicate.status_code == 400
    assert revoke.status_code == 400
    assert "不能直接重新隐藏" in revoke.text
    assert _get_snapshot(client, session_id) == after_first


def test_web_form_feedback_rollback_and_sqlite_restart_preserve_npc_state(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=1)
    before = _get_snapshot(client, session_id)
    rollback_version = before["state_version"]
    public_note = "林巡官走到灯下，公开表示会配合核对值班表。"

    web_response = client.post(
        f"/app/sessions/{session_id}/keeper/npcs/{NPC_ID}/state",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(rollback_version),
            "stance": "公开配合",
            "known_to_investigators": "true",
            "present_in_current_scene": "true",
            "public_note": public_note,
            "update_confirmed": "true",
        },
    )
    assert web_response.status_code == 200, web_response.text
    assert "NPC 状态已由 Keeper 更新" in web_response.text
    assert "公开配合" in web_response.text

    rollback = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": rollback_version},
    )
    assert rollback.status_code == 200, rollback.text
    restored = _get_snapshot(client, session_id)
    assert _npc_runtime(restored)["known_to_investigators"] is False
    assert _npc_runtime(restored)["stance"] == "戒备"
    assert _investigator_state(client, session_id, "investigator-1")[
        "canonical_projection"
    ]["npcs"] == []

    updated_again = _update(
        client,
        session_id,
        expected_state_version=restored["state_version"],
        stance="公开配合",
        public_note=public_note,
    )
    assert updated_again.status_code == 201
    db_url = str(client.app.state.settings.db_url)
    restarted_app = create_app(Settings(db_url=db_url))
    with TestClient(restarted_app) as restarted:
        restarted_snapshot = _get_snapshot(restarted, session_id)
        assert _npc_runtime(restarted_snapshot)["stance"] == "公开配合"
        assert _npc_runtime(restarted_snapshot)["known_to_investigators"] is True
        restarted_page = restarted.get(
            f"/app/sessions/{session_id}/investigator/investigator-1"
        )
        assert restarted_page.status_code == 200
        assert NPC_NAME in restarted_page.text
        assert "公开配合" in restarted_page.text
        assert NPC_KEEPER_NOTE not in restarted_page.text


def test_scene_transition_preserves_npc_location_but_hides_remote_presence(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=1)
    before = _get_snapshot(client, session_id)
    updated = _update(
        client,
        session_id,
        expected_state_version=before["state_version"],
    )
    assert updated.status_code == 201
    after_update = _get_snapshot(client, session_id)

    transitioned = client.post(
        f"/sessions/{session_id}/keeper/scene-transition",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": after_update["state_version"],
            "target_scene_id": ARCHIVE_SCENE_ID,
            "reason": "调查员前往港务档案室。",
            "transition_confirmed": True,
            "keeper_override_confirmed": False,
        },
    )

    assert transitioned.status_code == 201, transitioned.text
    after_transition = _get_snapshot(client, session_id)
    runtime = _npc_runtime(after_transition)
    assert runtime["known_to_investigators"] is True
    assert runtime["present_in_scene"] is True
    assert runtime["active_scene_id"] == after_update["current_scene"]["scene_id"]
    npc_projection = _investigator_state(
        client,
        session_id,
        "investigator-1",
    )["canonical_projection"]["npcs"][0]
    assert npc_projection["name"] == NPC_NAME
    assert npc_projection["present_in_scene"] is False


def test_hostile_npc_content_is_escaped_and_keeper_note_never_reaches_player(
    client: TestClient,
) -> None:
    hostile_name = '<script>alert("npc-name")</script>'
    hostile_role = '<img src=x onerror="alert(\'npc-role\')">'
    hostile_note = '<svg onload="alert(\'keeper-secret\')">禁区真相</svg>'
    hostile_stance = '<b onclick="alert(\'stance\')">警觉</b>'
    public_note = '<i onmouseover="alert(\'public\')">他退到门边。</i>'
    session_id = _start_session(
        client,
        participant_count=1,
        scenario=_scenario(
            npc_name=hostile_name,
            npc_role=hostile_role,
            keeper_note=hostile_note,
        ),
    )
    before_keeper = client.get(f"/app/sessions/{session_id}/keeper")
    assert hostile_name not in before_keeper.text
    assert hostile_role not in before_keeper.text
    assert hostile_note not in before_keeper.text
    assert "&lt;script&gt;" in before_keeper.text
    assert "&lt;img" in before_keeper.text
    assert "keeper-secret" not in before_keeper.text
    before_player = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "npc-name" not in before_player.text
    assert "npc-role" not in before_player.text
    assert "keeper-secret" not in before_player.text

    snapshot = _get_snapshot(client, session_id)
    updated = _update(
        client,
        session_id,
        expected_state_version=snapshot["state_version"],
        stance=hostile_stance,
        public_note=public_note,
    )
    assert updated.status_code == 201, updated.text
    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert hostile_name not in player_page.text
    assert hostile_role not in player_page.text
    assert hostile_stance not in player_page.text
    assert "&lt;script&gt;" in player_page.text
    assert "&lt;img" in player_page.text
    assert "&lt;b" in player_page.text
    assert "keeper-secret" not in player_page.text
    player_json = json.dumps(
        _investigator_state(client, session_id, "investigator-1"),
        ensure_ascii=False,
    )
    assert hostile_note not in player_json
    assert "keeper-secret" not in player_json


def test_player_cannot_smuggle_npc_state_effect_into_authoritative_action(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=1)
    before = _get_snapshot(client, session_id)

    with pytest.raises(
        ValueError,
        match="npc_state_mutation_requires_keeper_supervised_control",
    ):
        client.app.state.session_service.submit_player_action(
            session_id,
            PlayerActionRequest(
                actor_id="investigator-1",
                action_text="玩家试图直接改写 NPC 态度。",
                expected_state_version=before["state_version"],
                effects=ActionEffects(
                    npc_state_effects=[
                        NpcStateEffect(
                            npc_id=NPC_ID,
                            stance="无条件服从",
                            known_to_investigators=True,
                            present_in_current_scene=True,
                        )
                    ]
                ),
            ),
        )
    assert _get_snapshot(client, session_id) == before


def test_empty_action_effects_keep_legacy_serialization_shape() -> None:
    assert "npc_state_effects" not in ActionEffects().model_dump(mode="json")
