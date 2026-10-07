from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from coc_runner.config import Settings
from coc_runner.domain.scenario_examples import (
    fog_harbor_bells_payload,
    whispering_guesthouse_payload,
)
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot


LOBBY_CLUE_ID = "clue.old_floorplan"
LOBBY_CLUE_TITLE = "旅店旧图纸"
LOBBY_CLUE_TEXT = "旧图纸显示账房后方原本有通往地下储物间的狭窄通道。"


def _start_session(
    client: TestClient,
    *,
    participant_count: int = 4,
    scenario: dict | None = None,
) -> str:
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "线索裁定 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": scenario or whispering_guesthouse_payload(),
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


def _reveal(
    client: TestClient,
    session_id: str,
    clue_id: str,
    *,
    expected_state_version: int,
    operator_id: str = KEEPER_ID,
    confirmed: bool = True,
):
    return client.post(
        f"/app/sessions/{session_id}/keeper/reveal/clues/{clue_id}",
        data={
            "operator_id": operator_id,
            "expected_state_version": str(expected_state_version),
            "reveal_confirmed": "true" if confirmed else "false",
        },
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


def _keeper_state(client: TestClient, session_id: str) -> dict:
    response = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _clue(snapshot: dict, clue_id: str) -> dict:
    return next(
        clue
        for clue in snapshot["scenario"]["clues"]
        if clue["clue_id"] == clue_id
    )


def test_default_keeper_workspace_prioritizes_current_scene_clues_without_player_leak(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    before = _get_snapshot(client, session_id)

    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")

    assert keeper_page.status_code == 200
    html = keeper_page.text
    for expected in (
        "线索裁定与公开",
        "Keeper 明确确认",
        LOBBY_CLUE_TITLE,
        LOBBY_CLUE_TEXT,
        "当前场景",
        "核心线索 · fail-forward",
        "我确认立即把这条线索的标题和正文公开给全桌",
        "确认公开线索",
    ):
        assert expected in html
    assert (
        f'name="expected_state_version" value="{before["state_version"]}"'
        in html
    )
    assert html.index(f'data-clue-id="{LOBBY_CLUE_ID}"') < html.index('data-clue-id="clue.cellar_sigil"')
    assert (
        f'action="/app/sessions/{session_id}/keeper/reveal/clues/{LOBBY_CLUE_ID}"'
        in html
    )

    for index in (1, 2):
        investigator_page = client.get(
            f"/app/sessions/{session_id}/investigator/investigator-{index}"
        )
        assert investigator_page.status_code == 200
        assert LOBBY_CLUE_TITLE not in investigator_page.text
        assert LOBBY_CLUE_TEXT not in investigator_page.text
        assert "线索裁定与公开" not in investigator_page.text
        assert "/keeper/reveal/clues/" not in investigator_page.text


def test_revealed_clue_does_not_expose_keeper_discovery_guidance(
    client: TestClient,
) -> None:
    session_id = _start_session(
        client, participant_count=2, scenario=fog_harbor_bells_payload()
    )
    clue_id = "clue.fog_harbor_footprints"
    before = _get_snapshot(client, session_id)
    keeper_clue = _clue(before, clue_id)
    assert keeper_clue["core_clue_flag"] is True
    assert keeper_clue["alternate_paths"]
    assert keeper_clue["fail_forward_text"]

    revealed = _reveal(
        client,
        session_id,
        clue_id,
        expected_state_version=before["state_version"],
    )
    assert revealed.status_code == 200, revealed.text
    player_clue = _clue(_investigator_state(client, session_id, "investigator-1"), clue_id)
    assert player_clue["title"] == keeper_clue["title"]
    assert player_clue["text"] == keeper_clue["text"]
    assert player_clue["alternate_paths"] == []
    assert player_clue["fail_forward_text"] is None
    assert player_clue["core_clue_flag"] is False
    assert player_clue["discovery_triggers"] == []
    assert player_clue["fail_forward_triggers"] == []
    assert _clue(_keeper_state(client, session_id), clue_id)["alternate_paths"] == keeper_clue["alternate_paths"]


def test_undiscovered_clue_with_default_public_scope_stays_hidden(
    client: TestClient,
) -> None:
    scenario = make_scenario(
        scenes=[
            {
                "scene_id": "scene-opening",
                "title": "码头值班室",
                "summary": "值班室的灯还亮着。",
                "phase": "investigation",
                "revealed": True,
                "linked_clue_ids": ["clue-unseen"],
            }
        ],
        clues=[
            {
                "clue_id": "clue-unseen",
                "title": "未发现的值班记录",
                "text": "记录里藏着夜间来访者的姓名。",
            }
        ],
    )
    session_id = _start_session(client, participant_count=2, scenario=scenario)
    before = _get_snapshot(client, session_id)
    assert _clue(before, "clue-unseen")["visibility_scope"] == "public"
    assert _clue(before, "clue-unseen")["status"] == "undiscovered"
    for actor_id in ("investigator-1", "investigator-2"):
        state = _investigator_state(client, session_id, actor_id)
        assert "clue-unseen" not in {
            clue["clue_id"] for clue in state["scenario"]["clues"]
        }
        assert "clue-unseen" not in state["scenario"]["scenes"][0]["linked_clue_ids"]

    revealed = _reveal(
        client,
        session_id,
        "clue-unseen",
        expected_state_version=before["state_version"],
    )
    assert revealed.status_code == 200, revealed.text
    for actor_id in ("investigator-1", "investigator-2"):
        state = _investigator_state(client, session_id, actor_id)
        assert _clue(state, "clue-unseen")["text"] == "记录里藏着夜间来访者的姓名。"


@pytest.mark.parametrize("participant_count", [1, 2, 3, 4])
def test_keeper_reveal_updates_party_beat_objective_prompt_and_public_timeline(
    client: TestClient,
    participant_count: int,
) -> None:
    session_id = _start_session(client, participant_count=participant_count)
    before = _get_snapshot(client, session_id)

    response = _reveal(
        client,
        session_id,
        LOBBY_CLUE_ID,
        expected_state_version=before["state_version"],
    )

    assert response.status_code == 200, response.text
    assert "线索已由 Keeper 公开" in response.text
    assert "相关 beat、场景门槛与 Keeper prompt 已按模组确定性规则重新计算" in response.text
    after = _get_snapshot(client, session_id)
    revealed = _clue(after, LOBBY_CLUE_ID)
    assert revealed["status"] == "shared_with_party"
    assert revealed["visibility_scope"] == "public"
    assert revealed["discovered_via"] == f"keeper_live_control:{LOBBY_CLUE_ID}"
    assert (
        after["canonical_state"]["beat_runtime"]["beat.lobby_pressure"]["status"]
        == "completed"
    )
    assert (
        after["canonical_state"]["objective_runtime"][
            "objective.lobby.observe_keeper"
        ]["status"]
        == "completed"
    )
    keeper_state = _keeper_state(client, session_id)
    assert any(
        "秦老板看到调查员翻出旧图纸" in prompt["prompt_text"]
        for prompt in keeper_state["keeper_workflow"]["active_prompts"]
    )
    keeper_action = next(
        action
        for action in keeper_state["visible_authoritative_actions"]
        if action["structured_action"].get("type")
        == "keeper_supervised_clue_reveal"
    )
    assert keeper_action["source_type"] == "manual_operator"
    assert keeper_action["effect_contract_origin"] == "explicit"
    assert any(
        transition["beat_id"] == "beat.lobby_pressure"
        and transition["transition"] == "completed"
        for transition in keeper_action["applied_beat_transitions"]
    )

    for index in range(1, participant_count + 1):
        actor_id = f"investigator-{index}"
        state = _investigator_state(client, session_id, actor_id)
        serialized = json.dumps(state, ensure_ascii=False)
        assert LOBBY_CLUE_TITLE in serialized
        assert LOBBY_CLUE_TEXT in serialized
        public_event = next(
            event
            for event in state["visible_events"]
            if event["text"] == f"已公开线索：{LOBBY_CLUE_TITLE}"
        )
        assert public_event["structured_payload"] == {
            "control_type": "reveal_clue",
            "clue_id": LOBBY_CLUE_ID,
            "clue_title": LOBBY_CLUE_TITLE,
            "result": "revealed",
        }
        assert all(
            action["structured_action"].get("type")
            != "keeper_supervised_clue_reveal"
            for action in state["visible_authoritative_actions"]
        )
        page = client.get(f"/app/sessions/{session_id}/investigator/{actor_id}")
        assert "你已知的信息" in page.text
        assert LOBBY_CLUE_TITLE in page.text
        assert LOBBY_CLUE_TEXT in page.text


def test_unconfirmed_wrong_operator_unknown_duplicate_and_stale_reveal_are_atomic(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    before = _get_snapshot(client, session_id)

    attempts = [
        _reveal(
            client,
            session_id,
            LOBBY_CLUE_ID,
            expected_state_version=before["state_version"],
            confirmed=False,
        ),
        _reveal(
            client,
            session_id,
            LOBBY_CLUE_ID,
            expected_state_version=before["state_version"],
            operator_id="investigator-1",
        ),
        _reveal(
            client,
            session_id,
            "clue.missing",
            expected_state_version=before["state_version"],
        ),
    ]
    assert [response.status_code for response in attempts] == [400, 403, 404]
    assert "请先明确确认" in attempts[0].text
    assert _get_snapshot(client, session_id) == before

    first = _reveal(
        client,
        session_id,
        LOBBY_CLUE_ID,
        expected_state_version=before["state_version"],
    )
    assert first.status_code == 200
    after_first = _get_snapshot(client, session_id)

    stale_peer = _reveal(
        client,
        session_id,
        "clue.office_ledger",
        expected_state_version=before["state_version"],
    )
    assert stale_peer.status_code == 409
    assert _get_snapshot(client, session_id) == after_first
    assert _clue(after_first, "clue.office_ledger")["status"] == "undiscovered"

    duplicate = _reveal(
        client,
        session_id,
        LOBBY_CLUE_ID,
        expected_state_version=after_first["state_version"],
    )
    assert duplicate.status_code == 400
    assert "已公开" in duplicate.text
    assert _get_snapshot(client, session_id) == after_first


def test_reveal_rollback_and_sqlite_restart_preserve_authoritative_clue_state(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=1)
    before = _get_snapshot(client, session_id)
    rollback_version = before["state_version"]

    revealed = _reveal(
        client,
        session_id,
        LOBBY_CLUE_ID,
        expected_state_version=rollback_version,
    )
    assert revealed.status_code == 200
    assert LOBBY_CLUE_TITLE in json.dumps(
        _investigator_state(client, session_id, "investigator-1"),
        ensure_ascii=False,
    )

    rolled_back = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": rollback_version},
    )
    assert rolled_back.status_code == 200, rolled_back.text
    restored = _get_snapshot(client, session_id)
    assert _clue(restored, LOBBY_CLUE_ID)["status"] == "undiscovered"
    assert LOBBY_CLUE_TITLE not in json.dumps(
        _investigator_state(client, session_id, "investigator-1"),
        ensure_ascii=False,
    )

    revealed_again = _reveal(
        client,
        session_id,
        LOBBY_CLUE_ID,
        expected_state_version=restored["state_version"],
    )
    assert revealed_again.status_code == 200
    db_url = str(client.app.state.settings.db_url)
    restarted_app = create_app(Settings(db_url=db_url))
    with TestClient(restarted_app) as restarted:
        restarted_snapshot = _get_snapshot(restarted, session_id)
        assert _clue(restarted_snapshot, LOBBY_CLUE_ID)["status"] == "shared_with_party"
        restarted_player = restarted.get(
            f"/app/sessions/{session_id}/investigator/investigator-1"
        )
        assert restarted_player.status_code == 200
        assert LOBBY_CLUE_TITLE in restarted_player.text
        assert LOBBY_CLUE_TEXT in restarted_player.text


def test_hostile_hidden_clue_is_escaped_before_and_after_reveal(
    client: TestClient,
) -> None:
    hostile_title = '<script>alert("clue-title")</script>'
    hostile_text = '<img src=x onerror="alert(\'clue-body\')">'
    scenario = make_scenario(
        scenes=[
            {
                "scene_id": "scene-opening",
                "title": "安全开场",
                "summary": "公开场景。",
                "phase": "investigation",
                "revealed": True,
                "linked_clue_ids": ["clue-hostile"],
            }
        ],
        clues=[
            {
                "clue_id": "clue-hostile",
                "title": hostile_title,
                "text": hostile_text,
                "visibility_scope": "kp_only",
                "core_clue_flag": True,
                "alternate_paths": ["观察公开痕迹"],
                "fail_forward_text": "失败后仍给出安全方向。",
            }
        ],
    )
    session_id = _start_session(
        client,
        participant_count=1,
        scenario=scenario,
    )
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert hostile_title not in keeper_page.text
    assert hostile_text not in keeper_page.text
    assert "&lt;script&gt;" in keeper_page.text
    assert "&lt;img" in keeper_page.text

    before_player = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "clue-title" not in before_player.text
    assert "clue-body" not in before_player.text

    before = _get_snapshot(client, session_id)
    revealed = _reveal(
        client,
        session_id,
        "clue-hostile",
        expected_state_version=before["state_version"],
    )
    assert revealed.status_code == 200, revealed.text
    assert hostile_title not in revealed.text
    assert hostile_text not in revealed.text
    assert "&lt;script&gt;" in revealed.text
    after_player = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert hostile_title not in after_player.text
    assert hostile_text not in after_player.text
    assert "&lt;script&gt;" in after_player.text
    assert "&lt;img" in after_player.text
