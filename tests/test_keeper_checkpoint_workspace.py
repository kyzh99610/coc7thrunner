from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from coc_runner.config import Settings
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario


KEEPER_ID = "keeper-checkpoint-workspace"
CHECKPOINT_LABEL = "进入档案室前 <script>alert('save')</script>"
CHECKPOINT_NOTE = "仅 Keeper：<img src=x onerror=alert('note')>"
LATER_ACTION = "我在存档之后敲响走廊尽头的铜铃。"


def _start_session(client: TestClient) -> str:
    response = client.post(
        "/sessions/start",
        json={
            "keeper_id": KEEPER_ID,
            "keeper_name": "存档测试 KP",
            "language_preference": "zh-CN",
            "scenario": make_scenario(),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("investigator-2", "周岚"),
            ],
        },
    )
    assert response.status_code == 201
    return response.json()["session_id"]


def _snapshot(client: TestClient, session_id: str) -> dict:
    response = client.get(f"/sessions/{session_id}/snapshot")
    assert response.status_code == 200
    return response.json()


def _checkpoints(client: TestClient, session_id: str) -> list[dict]:
    response = client.get(f"/sessions/{session_id}/checkpoints")
    assert response.status_code == 200
    return response.json()["checkpoints"]


def _create_checkpoint(client: TestClient, session_id: str) -> tuple[dict, str]:
    response = client.post(
        f"/app/sessions/{session_id}/keeper/checkpoints/create",
        data={"label": f"  {CHECKPOINT_LABEL}  ", "note": f"  {CHECKPOINT_NOTE}  "},
        follow_redirects=False,
    )
    assert response.status_code == 303
    checkpoint = _checkpoints(client, session_id)[0]
    return checkpoint, response.headers["location"]


def _submit_later_action(client: TestClient, session_id: str) -> None:
    response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": LATER_ACTION,
            "structured_action": {"type": "inspect_bell"},
        },
    )
    assert response.status_code == 202


def test_keeper_workspace_creates_named_checkpoint_with_prg_and_safe_copy(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    before = _snapshot(client, session_id)

    initial_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert initial_page.status_code == 200
    assert "命名存档与安全恢复" in initial_page.text
    assert "恢复永远创建独立副本，不会覆盖当前会话" in initial_page.text
    assert (
        f'action="/app/sessions/{session_id}/keeper/checkpoints/create"'
        in initial_page.text
    )
    assert 'name="label"' in initial_page.text
    assert 'name="note"' in initial_page.text

    checkpoint, redirect_location = _create_checkpoint(client, session_id)

    assert redirect_location.endswith("?save_result=checkpoint-created#keeper-checkpoints")
    assert checkpoint["label"] == CHECKPOINT_LABEL
    assert checkpoint["note"] == CHECKPOINT_NOTE
    assert checkpoint["created_by"] == KEEPER_ID
    assert checkpoint["source_session_version"] == before["state_version"]
    assert _snapshot(client, session_id) == before

    page = client.get(redirect_location)
    assert page.status_code == 200
    html = page.text
    assert "命名存档已创建；当前会话状态没有被推进。" in html
    assert "进入档案室前 &lt;script&gt;alert(&#x27;save&#x27;)&lt;/script&gt;" in html
    assert "仅 Keeper：&lt;img src=x onerror=alert(&#x27;note&#x27;)&gt;" in html
    assert "<script>alert('save')</script>" not in html
    assert "<img src=x onerror=alert('note')>" not in html
    assert (
        f'/sessions/{session_id}/checkpoints/{checkpoint["checkpoint_id"]}/export'
        in html
    )
    assert 'name="restore_as_new_session_confirmed"' in html
    assert "不会删除当前存档" in html

    for actor_id in ("investigator-1", "investigator-2"):
        investigator_page = client.get(
            f"/app/sessions/{session_id}/investigator/{actor_id}"
        )
        assert investigator_page.status_code == 200
        serialized = investigator_page.text
        assert CHECKPOINT_LABEL not in serialized
        assert CHECKPOINT_NOTE not in serialized
        assert checkpoint["checkpoint_id"] not in serialized
        assert "命名存档与安全恢复" not in serialized


def test_keeper_workspace_rejects_blank_checkpoint_label_without_writing(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    before = _snapshot(client, session_id)

    response = client.post(
        f"/app/sessions/{session_id}/keeper/checkpoints/create",
        data={"label": "   ", "note": "不应写入"},
    )

    assert response.status_code == 400
    assert "label must not be empty" in response.text
    assert _checkpoints(client, session_id) == []
    assert _snapshot(client, session_id) == before


def test_keeper_workspace_restore_requires_confirmation_and_preserves_source(
    client: TestClient,
) -> None:
    source_session_id = _start_session(client)
    checkpoint, _ = _create_checkpoint(client, source_session_id)
    checkpoint_snapshot = _snapshot(client, source_session_id)
    _submit_later_action(client, source_session_id)
    source_after_action = _snapshot(client, source_session_id)
    assert LATER_ACTION in json.dumps(source_after_action, ensure_ascii=False)
    session_ids_before = {
        session.session_id for session in client.app.state.session_service.list_sessions()
    }

    missing_confirmation = client.post(
        f"/app/sessions/{source_session_id}/keeper/checkpoints/{checkpoint['checkpoint_id']}/restore",
        data={},
    )

    assert missing_confirmation.status_code == 400
    assert "请先确认恢复会创建独立新会话" in missing_confirmation.text
    assert {
        session.session_id for session in client.app.state.session_service.list_sessions()
    } == session_ids_before
    assert _snapshot(client, source_session_id) == source_after_action

    restored = client.post(
        f"/app/sessions/{source_session_id}/keeper/checkpoints/{checkpoint['checkpoint_id']}/restore",
        data={"restore_as_new_session_confirmed": "true"},
        follow_redirects=False,
    )

    assert restored.status_code == 303
    redirect_location = restored.headers["location"]
    assert "save_result=checkpoint-restored" in redirect_location
    restored_session_id = redirect_location.split("/sessions/", 1)[1].split("/", 1)[0]
    assert restored_session_id != source_session_id
    restored_snapshot = _snapshot(client, restored_session_id)
    assert restored_snapshot["state_version"] == 1
    assert restored_snapshot["current_scene"] == checkpoint_snapshot["current_scene"]
    assert restored_snapshot["character_states"] == checkpoint_snapshot["character_states"]
    assert LATER_ACTION not in json.dumps(restored_snapshot, ensure_ascii=False)
    assert restored_snapshot["timeline"][-1]["event_type"] == "import"
    assert _snapshot(client, source_session_id) == source_after_action
    assert checkpoint in _checkpoints(client, source_session_id)

    restored_page = client.get(redirect_location)
    assert restored_page.status_code == 200
    assert "已从命名存档恢复为独立的新会话" in restored_page.text
    assert "原会话和原存档保持不变" in restored_page.text
    assert CHECKPOINT_LABEL not in client.get(
        f"/app/sessions/{restored_session_id}/investigator/investigator-1"
    ).text


def test_restored_checkpoint_session_survives_restart_and_can_continue(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "checkpoint-workspace-restart.sqlite"
    settings = Settings(db_url=f"sqlite:///{db_path.as_posix()}")

    with TestClient(create_app(settings)) as client:
        source_session_id = _start_session(client)
        checkpoint, _ = _create_checkpoint(client, source_session_id)
        restored = client.post(
            f"/app/sessions/{source_session_id}/keeper/checkpoints/{checkpoint['checkpoint_id']}/restore",
            data={"restore_as_new_session_confirmed": "true"},
            follow_redirects=False,
        )
        assert restored.status_code == 303
        restored_session_id = restored.headers["location"].split("/sessions/", 1)[1].split(
            "/", 1
        )[0]

    with TestClient(create_app(settings)) as restarted:
        snapshot = _snapshot(restarted, restored_session_id)
        assert snapshot["timeline"][-1]["event_type"] == "import"
        _submit_later_action(restarted, restored_session_id)
        continued = _snapshot(restarted, restored_session_id)
        assert LATER_ACTION in json.dumps(continued, ensure_ascii=False)
        assert _checkpoints(restarted, source_session_id)[0]["checkpoint_id"] == (
            checkpoint["checkpoint_id"]
        )
