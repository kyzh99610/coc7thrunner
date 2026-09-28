from __future__ import annotations

import json

from fastapi.testclient import TestClient

from coc_runner.config import Settings
from coc_runner.domain.scenario_examples import fog_harbor_bells_payload
from coc_runner.main import create_app
from tests.test_keeper_supervised_clue_reveal import (
    _investigator_state,
    _reveal,
    _start_session,
)
from tests.test_keeper_supervised_scene_transition import _transition
from tests.test_session_import import KEEPER_ID, _get_snapshot


def _register(
    client: TestClient,
    session_id: str,
    *,
    expected_state_version: int,
    title: str = "电台抄录纸",
    text: str = "纸上写着第三声钟响前必须停机。",
    operator_id: str = KEEPER_ID,
    confirmed: bool = True,
    core: bool = False,
    alternate_paths: str = "",
    fail_forward_text: str = "",
):
    return client.post(
        f"/app/sessions/{session_id}/keeper/clues",
        data={
            "operator_id": operator_id,
            "expected_state_version": str(expected_state_version),
            "title": title,
            "text": text,
            "registration_confirmed": "true" if confirmed else "false",
            "core_clue_flag": "true" if core else "false",
            "alternate_paths": alternate_paths,
            "fail_forward_text": fail_forward_text,
        },
    )


def test_keeper_registers_off_script_clue_without_revealing_it(
    client: TestClient,
) -> None:
    session_id = _start_session(
        client, participant_count=2, scenario=fog_harbor_bells_payload()
    )
    initial = _get_snapshot(client, session_id)
    created_scene = client.post(
        f"/app/sessions/{session_id}/keeper/scenes",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(initial["state_version"]),
            "title": "北岸旧电台",
            "summary": "电台里传来间歇的钟声。",
            "phase": "investigation",
            "creation_confirmed": "true",
        },
    )
    assert created_scene.status_code == 200, created_scene.text
    with_scene = _get_snapshot(client, session_id)
    scene_id = next(
        scene["scene_id"]
        for scene in with_scene["scenario"]["scenes"]
        if scene["title"] == "北岸旧电台"
    )
    moved = _transition(
        client,
        session_id,
        expected_state_version=with_scene["state_version"],
        target_scene_id=scene_id,
        override=True,
    )
    assert moved.status_code == 201, moved.text
    before = _get_snapshot(client, session_id)
    authored_beat = before["progress_state"]["current_beat"]

    registered = _register(
        client,
        session_id,
        expected_state_version=before["state_version"],
        core=True,
        alternate_paths="询问值班员\n检查备用录音带",
        fail_forward_text="失败后仍可通过备用录音带找到时间提示。",
    )
    assert registered.status_code == 200, registered.text
    assert "线索已登记，尚未向调查员公开" in registered.text
    after = _get_snapshot(client, session_id)
    clue = next(
        clue for clue in after["scenario"]["clues"]
        if clue["title"] == "电台抄录纸"
    )
    assert clue["clue_id"].startswith("clue.keeper-")
    assert clue["status"] == "undiscovered"
    assert clue["visibility_scope"] == "kp_only"
    assert clue["core_clue_flag"] is True
    assert clue["alternate_paths"] == ["询问值班员", "检查备用录音带"]
    scene = next(
        scene for scene in after["scenario"]["scenes"]
        if scene["scene_id"] == scene_id
    )
    assert clue["clue_id"] in scene["linked_clue_ids"]
    assert after["progress_state"]["current_beat"] == authored_beat
    for actor_id in ("investigator-1", "investigator-2"):
        assert "电台抄录纸" not in json.dumps(
            _investigator_state(client, session_id, actor_id), ensure_ascii=False
        )

    revealed = _reveal(
        client,
        session_id,
        clue["clue_id"],
        expected_state_version=after["state_version"],
    )
    assert revealed.status_code == 200, revealed.text
    for actor_id in ("investigator-1", "investigator-2"):
        state = _investigator_state(client, session_id, actor_id)
        serialized = json.dumps(state, ensure_ascii=False)
        assert "询问值班员" not in serialized
        assert "检查备用录音带" not in serialized
        assert "失败后仍可通过备用录音带找到时间提示" not in serialized
        public_clue = next(
            item for item in state["scenario"]["clues"]
            if item["clue_id"] == clue["clue_id"]
        )
        assert public_clue["text"] == "纸上写着第三声钟响前必须停机。"
        assert public_clue["alternate_paths"] == []
        assert public_clue["fail_forward_text"] is None
        assert public_clue["core_clue_flag"] is False
        page = client.get(f"/app/sessions/{session_id}/investigator/{actor_id}")
        assert "电台抄录纸" in page.text
        assert "检查备用录音带" not in page.text


def test_clue_registration_rejects_unsafe_or_stale_changes_atomically(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=1)
    before = _get_snapshot(client, session_id)
    attempts = [
        _register(
            client, session_id,
            expected_state_version=before["state_version"],
            confirmed=False,
        ),
        _register(
            client, session_id,
            expected_state_version=before["state_version"],
            operator_id="investigator-1",
        ),
        _register(
            client, session_id,
            expected_state_version=before["state_version"],
            core=True,
        ),
    ]
    assert [response.status_code for response in attempts] == [400, 403, 400]
    assert _get_snapshot(client, session_id) == before

    registered = _register(
        client, session_id, expected_state_version=before["state_version"]
    )
    assert registered.status_code == 200
    after = _get_snapshot(client, session_id)
    stale = _register(
        client,
        session_id,
        expected_state_version=before["state_version"],
        title="另一张纸",
    )
    duplicate = _register(
        client,
        session_id,
        expected_state_version=after["state_version"],
        title=" 电台抄录纸 ",
    )
    assert stale.status_code == 409
    assert duplicate.status_code == 400
    assert _get_snapshot(client, session_id) == after


def test_registered_clue_survives_restart_and_rollback(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=1)
    before = _get_snapshot(client, session_id)
    registered = _register(
        client,
        session_id,
        expected_state_version=before["state_version"],
    )
    assert registered.status_code == 200, registered.text
    after = _get_snapshot(client, session_id)
    clue = next(
        item for item in after["scenario"]["clues"]
        if item["title"] == "电台抄录纸"
    )
    restarted_app = create_app(Settings(db_url=str(client.app.state.settings.db_url)))
    with TestClient(restarted_app) as restarted:
        restored = _get_snapshot(restarted, session_id)
        assert restored["scenario"]["clues"] == after["scenario"]["clues"]
        assert "电台抄录纸" not in json.dumps(
            _investigator_state(restarted, session_id, "investigator-1"),
            ensure_ascii=False,
        )
        revealed = _reveal(
            restarted,
            session_id,
            clue["clue_id"],
            expected_state_version=restored["state_version"],
        )
        assert revealed.status_code == 200, revealed.text
        assert "电台抄录纸" in json.dumps(
            _investigator_state(restarted, session_id, "investigator-1"),
            ensure_ascii=False,
        )
        rolled_back = restarted.post(
            f"/sessions/{session_id}/rollback",
            json={"target_version": before["state_version"]},
        )
        assert rolled_back.status_code == 200, rolled_back.text
        final = _get_snapshot(restarted, session_id)
        assert all(
            item["clue_id"] != clue["clue_id"]
            for item in final["scenario"]["clues"]
        )
        assert "电台抄录纸" not in json.dumps(
            _investigator_state(restarted, session_id, "investigator-1"),
            ensure_ascii=False,
        )


def test_registered_clue_is_escaped_in_keeper_and_player_pages(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=1)
    before = _get_snapshot(client, session_id)
    registered = _register(
        client,
        session_id,
        expected_state_version=before["state_version"],
        title='<script>alert("clue")</script>',
        text='<img src=x onerror="alert(1)">',
    )
    assert registered.status_code == 200, registered.text
    assert '<script>alert("clue")</script>' not in registered.text
    assert '&lt;script&gt;alert' in registered.text
    after = _get_snapshot(client, session_id)
    clue = next(
        item for item in after["scenario"]["clues"]
        if item["title"].startswith("<script>")
    )
    player_before = client.get(f"/app/sessions/{session_id}/investigator/investigator-1")
    assert "alert(\"clue\")" not in player_before.text
    revealed = _reveal(
        client,
        session_id,
        clue["clue_id"],
        expected_state_version=after["state_version"],
    )
    assert revealed.status_code == 200, revealed.text
    player_after = client.get(f"/app/sessions/{session_id}/investigator/investigator-1")
    assert '<script>alert("clue")</script>' not in player_after.text
    assert '&lt;script&gt;alert' in player_after.text
    assert '<img src=x onerror=' not in player_after.text
