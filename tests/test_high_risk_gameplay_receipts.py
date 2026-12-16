from __future__ import annotations

from html import unescape
from pathlib import Path
import re
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.config import Settings
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import ManualActionRequest, VisibilityScope
from coc_runner.main import create_app
from tests.test_gameplay_submission_navigation import _activate, _declare, _snapshot
from tests.test_original_scenario_authoring import form_payload
from tests.test_positioned_chase_workflow import _start_active_session, _start_positioned_chase
from tests.test_keeper_supervised_player_turn import _start_session
from tests.test_supervised_san_check_workflow import (
    _create_active_session, _perform_prompt, _request_san_check, _use_fixed_san_roll,
)


def _result(page: Response) -> str:
    return _result_html(page.text)


def _result_html(html: str) -> str:
    panels = re.findall(r'<section class="feedback-panel success">(.*?)</section>', html, re.S)
    return unescape(" ".join(panels))


def _post_keeper(client: TestClient, sid: str, path: str, **values: str) -> Response:
    snapshot = _snapshot(client, sid)
    return client.post(f"/app/sessions/{sid}/keeper/{path}", data={
        "operator_id": snapshot["keeper_id"], "expected_state_version": str(snapshot["state_version"]),
        **values,
    }, headers={"origin": str(client.base_url).rstrip("/")} if client.base_url.host == "127.0.0.1" else {},
       follow_redirects=False)


def _assert_reads_only(client: TestClient, sid: str, location: str, text: str) -> None:
    saved = _snapshot(client, sid)
    for _ in range(3):
        page = client.get(location)
        assert page.status_code == 200 and text in _result(page)
        if "/investigator/" in location:
            selected = urlsplit(location)
            live = client.get(selected.path + "/live", params=parse_qs(selected.query))
            assert live.status_code == 200 and live.json()["read_only"] is True
            assert _result_html(live.json()["html"]) == _result(page)
        assert _snapshot(client, sid) == saved
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        page = resumed.get(location)
        assert page.status_code == 200 and text in _result(page)
        assert _snapshot(resumed, sid) == saved
        if "/investigator/" in location:
            actor = selected.path.rsplit("/", 1)[-1]
            access = resumed.app.state.session_role_access
            assert resumed.get(f"/app/sessions/{sid}/join").status_code == 200
            assert resumed.post(f"/app/sessions/{sid}/join", data={"code": access.code_for(sid, actor)}).status_code == 200
            live = resumed.get(selected.path + "/live", params=parse_qs(selected.query))
            assert live.status_code == 200
            assert text in _result_html(live.json()["html"])
            assert _snapshot(resumed, sid) == saved


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_san_receipt_keeps_exact_roll_loss_and_private_scope_after_restart(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, count: int,
) -> None:
    sid, keeper, actors = _create_active_session(client, count)
    calls = _use_fixed_san_roll(client, monkeypatch, total=98, loss=1)
    source = '<img src="https://invalid.test/san"> 合成私密恐怖来源'
    prompt = _request_san_check(client, sid, keeper, actors[0], source_label=source, failure_loss="1")
    before = _snapshot(client, sid)
    response = _perform_prompt(client, sid, actors[0], prompt)
    assert response.status_code == 303
    location = response.headers["location"]
    assert "invalid.test" not in location
    saved = _snapshot(client, sid)
    assert saved["state_version"] == before["state_version"] + 1
    assert len(calls) == 1
    _assert_reads_only(client, sid, location, "掷骰：98")
    page = client.get(location)
    assert "实际损失：1" in _result(page) and "历史检定回执" in _result(page)
    assert '<img src="https://invalid.test/san">' not in page.text
    for actor in actors[1:]:
        forged = location.replace(f"/investigator/{actors[0]}?", f"/investigator/{actor}?")
        page = client.get(forged)
        assert source not in unescape(page.text) and "最近一次理智检定" not in _result(page)
        selected = urlsplit(forged)
        live = client.get(selected.path + "/live", params=parse_qs(selected.query))
        assert "最近一次理智检定" not in _result_html(live.json()["html"])
    duplicate = _perform_prompt(client, sid, actors[0], prompt, expected_state_version=before["state_version"])
    assert "demo_error=" in duplicate.headers["location"]
    assert len(calls) == 1 and _snapshot(client, sid) == saved
    later = _request_san_check(client, sid, keeper, actors[0], source_label="后来另一场恐怖", failure_loss="1")
    assert _perform_prompt(client, sid, actors[0], later).status_code == 303
    assert "合成私密恐怖来源" in _result(client.get(location))
    assert "后来另一场恐怖" not in _result(client.get(location))
    assert len(calls) == 2


def test_combat_and_chase_controls_redirect_to_exact_persisted_result(client: TestClient) -> None:
    sid, _, _ = _create_active_session(client, 4)
    urls: list[tuple[str, str]] = []
    cases = [
        ("combat/start", {"starting_actor_id": "investigator-4"}, "当前行动者：investigator-4"),
        ("combat/advance", {}, "战斗流程已更新"),
        ("combat/end", {"end_reason": "threat_neutralized"}, "结束原因："),
        ("chase/start", {"quarry_id": "npc.lighthouse_keeper", "quarry_movement_rate": "7",
                         "starting_lead": "5", "escape_threshold": "8",
                         "max_rounds": "4", "obstacle_label": "积水窄巷", "public_stage_goal": "追上目击者"}, "阶段目标：追上目击者"),
        ("chase/stage", {"public_stage_goal": "绕开落下的木架", "risk_node_label": "木架挡路",
                         "difficulty": "hard"}, "风险节点：木架挡路"),
        ("chase/decision", {"decision": "abort"}, "追逐流程已更新"),
    ]
    for path, values, expected in cases:
        before = _snapshot(client, sid)
        if path == "chase/start":
            values["quarry_id"] = before["scenario"]["npcs"][0]["npc_id"]
        response = _post_keeper(client, sid, path, **values)
        assert response.status_code == 303
        location = response.headers["location"]
        assert urlsplit(location).path == f"/app/sessions/{sid}/keeper"
        event_id = parse_qs(urlsplit(location).query)["receipt_event_id"][0]
        saved = _snapshot(client, sid)
        assert saved["state_version"] == before["state_version"] + 1
        event = next(event for event in saved["timeline"] if event["event_id"] == event_id)
        assert event["visibility_scope"] == "kp_only"
        assert event["structured_payload"]["kind"] == path.replace("/", "_")
        assert "action_history" not in str(event["structured_payload"])
        _assert_reads_only(client, sid, location, expected)
        stale = client.post(f"/app/sessions/{sid}/keeper/{path}", data={
            "operator_id": before["keeper_id"], "expected_state_version": before["state_version"], **values,
        }, follow_redirects=False)
        assert stale.status_code in {400, 409}
        assert _snapshot(client, sid) == saved
        urls.append((location, expected))
    for location, expected in urls:
        _assert_reads_only(client, sid, location, expected)
    assert "当前行动者：investigator-4" in _result(client.get(urls[0][0]))
    assert "风险节点：木架挡路" not in _result(client.get(urls[3][0]))


@pytest.mark.parametrize("kind", ["action", "skill", "attribute"])
def test_live_sync_keeps_own_saved_result_after_other_turn_without_reading_keeper_state(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, kind: str,
) -> None:
    sid = _start_session(client, participant_count=2)
    keeper = _snapshot(client, sid)["keeper_id"]
    actors = ["investigator-1", "investigator-2"]
    calls = _use_fixed_san_roll(client, monkeypatch, total=17, loss=0)
    if kind == "action":
        response = _declare(client, sid, actors[0])
    else:
        response = client.post(f"/app/sessions/{sid}/investigator/{actors[0]}/{kind}-check", data={
            "expected_state_version": str(_snapshot(client, sid)["state_version"]),
            f"{kind}_name": "侦查" if kind == "skill" else "strength", "dice_modifier": "normal",
        }, follow_redirects=False)
    assert response.status_code == 303
    location = response.headers["location"]
    selected = urlsplit(location)
    original = _result(client.get(location))
    assert original
    previous = _snapshot(client, sid)["state_version"]
    service = client.app.state.session_service
    service.submit_manual_action(sid, ManualActionRequest(
        operator_id=keeper, action_text="合成 Keeper-only 标记不可外漏", visibility_scope=VisibilityScope.KP_ONLY,
        expected_state_version=previous,
    ))
    saved = _snapshot(client, sid)
    execute_count = len(calls)
    loads: list[str] = []
    get = service.repository.get

    def counted_get(session_id: str) -> Any:
        loads.append(session_id)
        return get(session_id)

    monkeypatch.setattr(service.repository, "get", counted_get)
    params = parse_qs(selected.query) | {"since": previous}
    live = client.get(selected.path + "/live", params=params)
    assert loads == [sid]
    assert live.status_code == 200 and live.json()["changed"] is True
    assert _result_html(live.json()["html"]) == original
    assert "合成 Keeper-only 标记不可外漏" not in live.json()["html"]
    repeat = client.get(selected.path + "/live", params=params | {"since": saved["state_version"]})
    assert repeat.json()["changed"] is False and "html" not in repeat.json()
    wrong_kind = client.get(selected.path + "/live", params=params | {"demo_result": "keeper-narration-recorded"})
    assert not _result_html(wrong_kind.json()["html"])
    wrong_actor = client.get(selected.path.replace(actors[0], actors[1]) + "/live", params=params)
    assert not _result_html(wrong_actor.json()["html"])
    assert _snapshot(client, sid) == saved and len(calls) == execute_count


@pytest.mark.parametrize("positioned", [False, True])
def test_chase_roll_movement_and_end_turn_receipts_survive_later_turns(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, positioned: bool,
) -> None:
    sid, version = _start_active_session(client, player_count=2)
    calls = _use_fixed_san_roll(client, monkeypatch, total=10, loss=0)
    if positioned:
        _start_positioned_chase(client, sid, version)
        forms = [("investigator-1", {"action_type": "speed_check"}, "基础 MOV → 调整后 MOV：9 → 10"),
                 ("investigator-2", {"action_type": "speed_check"}, "CON 速度检定：10"),
                 ("investigator-1", {"action_type": "move", "positions_to_move": "1", "skill_name": "跳跃"}, "行动点消耗："),
                 ("investigator-1", {"action_type": "end_turn", "positions_to_move": "0"}, "主动放弃行动点：")]
    else:
        response = _post_keeper(client, sid, "chase/start", quarry_id="npc.runner", quarry_movement_rate="7",
                                starting_lead="5", escape_threshold="8", max_rounds="4", obstacle_label="积水窄巷")
        assert response.status_code == 303
        forms = [("investigator-1", {"skill_name": "跳跃"}, "距离：5 → 1"),
                 ("investigator-2", {"skill_name": "跳跃"}, "掷骰：10")]
    urls = []
    for actor, form, text in forms:
        path = f"/app/sessions/{sid}/investigator/{actor}/chase/action"
        data = {"expected_state_version": str(_snapshot(client, sid)["state_version"]), **form}
        response = client.post(path, data=data, follow_redirects=False)
        assert response.status_code == 303
        location = response.headers["location"]
        _assert_reads_only(client, sid, location, text)
        saved, count = _snapshot(client, sid), len(calls)
        assert client.post(path, data=data).status_code in {400, 409}
        assert _snapshot(client, sid) == saved and len(calls) == count
        other = "investigator-2" if actor == "investigator-1" else "investigator-1"
        forged = location.replace(f"/investigator/{actor}?", f"/investigator/{other}?")
        assert "这次追逐行动已保存" not in _result(client.get(forged))
        urls.append((location, text))
    for location, text in urls:
        _assert_reads_only(client, sid, location, text)


@pytest.mark.parametrize("kind", ["san", "control"])
def test_rollback_and_missing_ids_cannot_present_invalidated_result(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, kind: str,
) -> None:
    sid, keeper, actors = _create_active_session(client)
    _use_fixed_san_roll(client, monkeypatch, total=98, loss=1)
    if kind == "san":
        prompt = _request_san_check(client, sid, keeper, actors[0], failure_loss="1")
        version = _snapshot(client, sid)["state_version"]
        response = _perform_prompt(client, sid, actors[0], prompt)
    else:
        version = _snapshot(client, sid)["state_version"]
        response = _post_keeper(client, sid, "combat/start")
    location = response.headers["location"]
    assert _result(client.get(location))
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": version}).status_code == 200
    saved = _snapshot(client, sid)
    assert not _result(client.get(location))
    assert _snapshot(client, sid) == saved
    if kind == "san":
        selected = urlsplit(location)
        live = client.get(selected.path + "/live", params=parse_qs(selected.query) | {"since": version})
        assert not _result_html(live.json()["html"])
        assert "这条回执已不在当前可见的正式记录中" in live.json()["html"]
        assert _snapshot(client, sid) == saved


def test_failed_control_save_does_not_leave_receipt_or_change_state(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, _, _ = _create_active_session(client)
    saved = _snapshot(client, sid)

    def fail_save(*args: Any, **kwargs: Any) -> None:
        raise ConflictError("synthetic concurrent save conflict")

    monkeypatch.setattr(client.app.state.session_service.repository, "save", fail_save)
    response = _post_keeper(client, sid, "combat/start")
    assert response.status_code == 409 and "location" not in response.headers
    assert _snapshot(client, sid) == saved


def test_receipt_gets_preserve_real_role_authentication(tmp_path: Path) -> None:
    origin = "http://127.0.0.1:8891"
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'campaign.sqlite').as_posix()}", local_llm_enabled=False))
    with TestClient(app, base_url=origin, client=("127.0.0.1", 43000)) as keeper, \
            TestClient(app, base_url=origin, client=("127.0.0.1", 43001)) as player:
        assert keeper.get("/app/scenarios/new").status_code == 200
        created = keeper.post("/app/scenarios/create", data=form_payload(), headers={"origin": origin}, follow_redirects=False)
        sid = created.headers["location"].split("/")[3]
        _activate(keeper, sid, _snapshot(keeper, sid)["keeper_id"])
        assert keeper.get(f"/app/sessions/{sid}/keeper").status_code == 200
        assert player.get(f"/app/sessions/{sid}/join").status_code == 200
        code = app.state.session_role_access.code_for(sid, "investigator-1")
        assert player.post(f"/app/sessions/{sid}/join", data={"code": code}, headers={"origin": origin}).status_code == 200
        response = _post_keeper(keeper, sid, "combat/start")
        assert response.status_code == 303, response.text[:1000]
        assert player.get(response.headers["location"]).status_code == 403
        saved = _snapshot(keeper, sid)
        assert player.post(f"/app/sessions/{sid}/keeper/combat/advance", data={
            "operator_id": saved["keeper_id"], "expected_state_version": str(saved["state_version"]),
        }, headers={"origin": origin}).status_code == 403
        assert _snapshot(keeper, sid) == saved
