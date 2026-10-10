from __future__ import annotations

import sqlite3
from html import escape
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from coc_runner.main import create_app
from coc_runner.api.routes.web_app import _saved_keeper_control_receipt
from tests.test_keeper_npc_relocation import _move_actor
from tests.test_keeper_npc_scene_travel import (
    KEEPER_ID, NPC, PUBLIC_ARCHIVE_ID, PUBLIC_START_ID, SECRET, _setup, _state, _view,
)
from tests.test_keeper_supervised_clue_discovery_resolution import (
    CORE_CLUE_ID, KEEPER_ID as CLUE_KEEPER, _declare_and_check, _start_session,
)


CONTROLS = ("npc-state", "npc-attitude", "npc-location", "movement", "focus",
            "location-state", "clue-reveal", "clue-discovery")


def _form(client: TestClient, control: str) -> tuple[str, str, dict[str, str | int]]:
    if control.startswith("clue-"):
        sid = _start_session(client)
        if control == "clue-discovery":
            source, receipt = _declare_and_check(client, sid)
            fields = {
                "source_player_action_id": source["action_id"],
                "rule_check_receipt_action_id": receipt["action_id"],
                "outcome": "private_to_investigator", "result_narration": "你核对出了午夜记录的缺页。",
                "resolution_confirmed": "true",
            }
            path = f"clues/{CORE_CLUE_ID}/discovery-resolution"
        else:
            fields = {"reveal_confirmed": "true"}
            path = f"reveal/clues/{CORE_CLUE_ID}"
        keeper = CLUE_KEEPER
    else:
        sid = _setup(client)
        keeper = KEEPER_ID
        if control == "focus":
            _move_actor(client, sid, "investigator-1")
        path, fields = {
            "npc-state": (f"npcs/{NPC}/state", {
                "stance": "愿意核对旧账", "known_to_investigators": "true",
                "present_in_current_scene": "true", "update_confirmed": "true", "public_note": "他同意逐页核对。",
            }),
            "npc-attitude": (f"npcs/{NPC}/attitude", {
                "stance": "愿意核对旧账", "reason": "幕后安排不应进入跳转地址。", "adjustment_confirmed": "true",
                "public_note": "他同意逐页核对。", "witness_note_confirmed": "true",
            }),
            "npc-location": (f"npcs/{NPC}/location", {
                "target_scene_id": PUBLIC_ARCHIVE_ID, "reason": "幕后安排不应进入跳转地址。",
                "relocation_confirmed": "true",
            }),
            "movement": ("investigator-movement", {
                "move_actor__investigator-1": "true", "target_scene_id": PUBLIC_ARCHIVE_ID,
                "reason": "分头核对记录。", "transition_confirmed": "true",
            }),
            "focus": ("scene-focus", {"actor_id": "investigator-1", "focus_confirmed": "true"}),
            "location-state": (f"locations/{PUBLIC_START_ID}/state", {
                "access_state": "restricted", "keeper_condition": "幕后门锁已经换过。",
                "public_summary": "东门暂时锁上了。",
                "known_to_investigators": "true", "update_confirmed": "true",
            }),
        }[control]
    return sid, f"/app/sessions/{sid}/keeper/{path}", {
        "operator_id": keeper, "expected_state_version": _state(client, sid).state_version, **fields,
    }


def _database_rows(client: TestClient) -> dict[str, list[tuple]]:
    path = Path(client.app.state.settings.db_url.removeprefix("sqlite:///"))
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        tables = [row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {table: sorted(db.execute(f'SELECT * FROM "{table}"').fetchall(), key=repr) for table in tables}


@pytest.mark.parametrize("control", CONTROLS)
def test_world_control_redirect_refresh_restart_and_duplicate_are_read_only(
    client: TestClient, control: str,
) -> None:
    sid, path, fields = _form(client, control)
    before = _state(client, sid)
    result = client.post(path, data=fields, follow_redirects=False)
    assert result.status_code == 303, result.text
    location = result.headers["location"]
    parsed = urlsplit(location)
    assert parsed.path == f"/app/sessions/{sid}/keeper" and parsed.fragment.startswith("keeper-")
    assert set(parse_qs(parsed.query)) <= {"demo_result", "receipt_event_id"}
    assert all(str(fields.get(key, "")) not in location for key in ("reason", "result_narration", "keeper_condition") if fields.get(key))
    saved = _state(client, sid)
    assert saved.state_version == before.state_version + 1
    rows = _database_rows(client)
    for _ in range(3):
        page = client.get(location)
        assert page.status_code == 200
        assert "版本冲突" not in page.text
        assert _state(client, sid) == saved
        assert _database_rows(client) == rows
    duplicate = client.post(path, data=fields, follow_redirects=False)
    assert duplicate.status_code == 409 and "location" not in duplicate.headers
    assert _state(client, sid) == saved and _database_rows(client) == rows
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert restarted.get(location).status_code == 200
        assert _state(restarted, sid) == saved
        assert _database_rows(restarted) == rows


@pytest.mark.parametrize("control", CONTROLS)
@pytest.mark.parametrize("invalid,status", [
    ({"operator_id": "investigator-1"}, 403),
    ({"expected_state_version": "not-a-version"}, 400),
])
def test_failed_world_control_does_not_redirect_retry_or_write(
    client: TestClient, control: str, invalid: dict[str, str], status: int,
) -> None:
    sid, path, fields = _form(client, control)
    before = _state(client, sid)
    rows = _database_rows(client)
    response = client.post(path, data={**fields, **invalid}, follow_redirects=False)
    assert response.status_code == status and "location" not in response.headers
    assert _state(client, sid) == before and _database_rows(client) == rows


def test_private_saved_discovery_receipt_cannot_expand_audience_or_cross_sessions(client: TestClient) -> None:
    sid, path, fields = _form(client, "clue-discovery")
    response = client.post(path, data=fields, follow_redirects=False)
    location = response.headers["location"]
    page = client.get(location)
    assert "已保存的裁定回执" in page.text
    assert "Keeper 裁定：" in page.text and "private_to_investigator" in page.text
    assert str(fields["result_narration"]) in page.text
    assert str(fields["result_narration"]) in str(_view(client, sid, "investigator-1"))
    assert str(fields["result_narration"]) not in str(_view(client, sid, "investigator-2"))
    other = _start_session(client)
    before = _database_rows(client)
    wrong_session = client.get(location.replace(sid, other))
    assert "这条回执已不在当前可见的正式记录中" in wrong_session.text
    assert str(fields["result_narration"]) not in wrong_session.text
    wrong_kind = client.get(location.replace("keeper-clue-discovery-recorded", "keeper-npc-state-recorded"))
    assert "这条回执已不在当前可见的正式记录中" in wrong_kind.text
    missing = client.get(f"/app/sessions/{sid}/keeper?demo_result=keeper-clue-discovery-recorded&receipt_event_id=missing")
    assert "这条回执已不在当前可见的正式记录中" in missing.text
    assert _database_rows(client) == before


def test_saved_npc_receipt_is_historical_and_html_escaped(client: TestClient) -> None:
    sid, path, fields = _form(client, "npc-state")
    hostile = '<img src=x onerror="alert(1)">'
    fields["public_note"] = hostile
    response = client.post(path, data=fields, follow_redirects=False)
    location = response.headers["location"]
    assert client.post(f"/app/sessions/{sid}/keeper/npcs/{NPC}/attitude", data={
        "operator_id": KEEPER_ID, "expected_state_version": _state(client, sid).state_version,
        "stance": "拒绝继续核对", "reason": SECRET, "adjustment_confirmed": "true",
        "public_note": "他收起了账页。", "witness_note_confirmed": "true",
    }).status_code == 200
    before = _database_rows(client)
    page = client.get(location).text
    assert "以下是当时记录" in page and "拒绝继续核对" in page
    assert escape(hostile, quote=True) in page and hostile not in page
    assert _database_rows(client) == before
    assert SECRET not in str(_view(client, sid, "investigator-1"))


@pytest.mark.parametrize("result,control,notice", [
    ("keeper-npc-state-recorded", "adopt_campaign_npc_memory", "NPC 不会自动出现在当前场景"),
    ("keeper-location-state-recorded", "adopt_campaign_location_memory", "没有复制旧备注、进入次数或场景状态"),
])
def test_saved_adoption_receipt_preserves_adoption_context_without_copying_private_payload(
    result: str, control: str, notice: str,
) -> None:
    receipt = _saved_keeper_control_receipt([{
        "event_id": "event-adopted", "event_type": "manual_action", "actor_type": "keeper",
        "is_authoritative": True, "text": "当时已确认的公开备注。",
        "structured_payload": {"control_type": control, "private_notes": "不能进入回执的旧备注。"},
    }], event_id="event-adopted", result=result)
    assert receipt is not None
    lines = receipt["payload"]["lines"]
    assert lines[0] == "当时已确认的公开备注。"
    assert "已采用" in lines[1] and notice in lines[1]
    assert "不能进入回执的旧备注" not in str(receipt)
