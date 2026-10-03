from __future__ import annotations

from html import unescape
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import ManualActionRequest, VisibilityScope
from tests.test_high_risk_gameplay_receipts import _assert_reads_only, _result, _result_html
from tests.test_gameplay_submission_navigation import _snapshot
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend, _start_session
from tests.test_keeper_supervised_opposed_check import RecordingOpposedDiceBackend, _request_prompt as _opposed_prompt
from tests.test_supervised_combined_skill_check_prompt_workflow import _declare_action, _request_prompt as _combined_prompt
from tests.test_investigator_luck_spend_workflow import _create_active_session, _record_failed_check
from tests.test_supervised_pushed_check_workflow import (
    _authorization, _decide_push, _execute_push, _use_rolls,
)


def _assert_scoped_and_stable(
    client: TestClient, sid: str, location: str, *, actor: str = "investigator-1",
) -> None:
    original = _result(client.get(location))
    assert original
    before = _snapshot(client, sid)
    service = client.app.state.session_service
    service.submit_manual_action(sid, ManualActionRequest(
        operator_id=before["keeper_id"], action_text="合成 Keeper-only 标记",
        visibility_scope=VisibilityScope.KP_ONLY, expected_state_version=before["state_version"],
    ))
    saved = _snapshot(client, sid)
    selected = urlsplit(location)
    query = parse_qs(selected.query)
    loads: list[str] = []
    get = service.repository.get

    def counted_get(session_id: str) -> Any:
        loads.append(session_id)
        return get(session_id)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(service.repository, "get", counted_get)
        live = client.get(selected.path + "/live", params=query | {"since": before["state_version"]})
        assert loads == [sid]
    assert live.status_code == 200 and live.json()["changed"] is True
    assert original == _result_html(live.json()["html"])
    assert "合成 Keeper-only 标记" not in live.json()["html"]
    assert _result(client.get(location)) == original
    for participant in saved["participants"]:
        peer = participant["actor_id"]
        if peer == actor:
            continue
        forged = selected.path.replace(f"/investigator/{actor}", f"/investigator/{peer}")
        assert not _result(client.get(forged, params=query))
        assert not _result_html(client.get(forged + "/live", params=query).json()["html"])
    for forged in (query | {"receipt_action_id": "missing"}, query | {"demo_result": "san-check-resolved"}):
        assert not _result(client.get(selected.path, params=forged))
        assert not _result_html(client.get(selected.path + "/live", params=forged).json()["html"])
    assert _snapshot(client, sid) == saved


@pytest.mark.parametrize("count", [1, 2, 3, 4])
@pytest.mark.parametrize("kind", ["combined", "opposed"])
def test_prompted_check_receipt_refresh_restart_and_sync_do_not_reroll(
    client: TestClient, count: int, kind: str,
) -> None:
    sid = _start_session(client, participants=count)
    source = _declare_action(client, sid)
    service = client.app.state.session_service
    if kind == "combined":
        prompt = _combined_prompt(client, sid, source)
        backend = RecordingDiceBackend(45)
        path, field, prompt_id = "combined-skill-check", "combined_skill_prompt_action_id", prompt.authoritative_action.action_id
        expected = "一次掷骰：45"
    else:
        prompt = _opposed_prompt(client, sid, source, opponent_label='<img src="https://invalid.test/opposed"> 合成守卫')
        backend = RecordingOpposedDiceBackend((20, 30))
        path, field, prompt_id = "opposed-check", "opposed_check_prompt_action_id", prompt.opposed_check_prompt_action_id
        expected = "调查员：心理学 50 · 20"
    service.dice_execution_backend = backend
    before = _snapshot(client, sid)
    data = {field: prompt_id, "expected_state_version": before["state_version"]}
    url = f"/app/sessions/{sid}/investigator/investigator-1/{path}"
    response = client.post(url, data=data, follow_redirects=False)
    assert response.status_code == 303
    location = response.headers["location"]
    assert "invalid.test" not in location and prompt_id not in location
    saved = _snapshot(client, sid)
    assert saved["state_version"] == before["state_version"] + 1
    assert len(backend.requests) == 1
    _assert_reads_only(client, sid, location, expected)
    html = client.get(location).text
    assert "历史检定回执" in _result(client.get(location))
    assert '<img src="https://invalid.test/opposed">' not in html
    assert client.post(url, data=data).status_code in {400, 409}
    assert _snapshot(client, sid) == saved
    _assert_scoped_and_stable(client, sid, location)
    assert len(backend.requests) == 1
    version = _snapshot(client, sid)["state_version"]
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": before["state_version"]}).status_code == 200
    assert not _result(client.get(location))
    selected = urlsplit(location)
    live = client.get(selected.path + "/live", params=parse_qs(selected.query) | {"since": version})
    assert not _result_html(live.json()["html"])
    assert len(backend.requests) == 1


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_luck_receipt_preserves_original_and_adjusted_roll_and_balance(client: TestClient, count: int) -> None:
    sid, _, actors = _create_active_session(client, luck_values=(50,) * count)
    calls = _use_rolls(client, [75])
    receipt = _record_failed_check(client, sid, actors[0])
    before = _snapshot(client, sid)
    data = {"rule_check_receipt_action_id": receipt["action_id"], "expected_state_version": before["state_version"]}
    url = f"/app/sessions/{sid}/investigator/{actors[0]}/luck-spends"
    response = client.post(url, data=data, follow_redirects=False)
    assert response.status_code == 303
    location = response.headers["location"]
    saved = _snapshot(client, sid)
    result = saved["authoritative_actions"][-1]["structured_action"]
    assert saved["state_version"] == before["state_version"] + 1
    assert result["original_roll_total"] == 75 and result["current_luck"] == 50 - result["luck_spent"]
    _assert_reads_only(client, sid, location, f"当时幸运：50 → {result['current_luck']}")
    assert f"原始骰点 → 消费后结果：75 → {result['effective_roll_total']}" in _result(client.get(location))
    assert client.post(url, data=data, follow_redirects=False).headers.get("location", "").find("demo_error=") >= 0
    assert _snapshot(client, sid) == saved and len(calls) == 1
    _assert_scoped_and_stable(client, sid, location)
    assert len(calls) == 1
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": before["state_version"]}).status_code == 200
    assert not _result(client.get(location))
    assert _snapshot(client, sid)["character_states"] == before["character_states"]


@pytest.mark.parametrize("total", [10, 95])
def test_pushed_request_and_result_receipts_do_not_reconsume_authorization_or_apply_consequence(
    client: TestClient, total: int,
) -> None:
    sid, keeper, actors = _create_active_session(client, luck_values=(50, 50, 50, 50))
    calls = _use_rolls(client, [80, total])
    receipt = _record_failed_check(client, sid, actors[0])
    requested = client.post(f"/app/sessions/{sid}/investigator/{actors[0]}/push-check-requests", data={
        "rule_check_receipt_action_id": receipt["action_id"],
        "justification": "我改从外墙翻越，贴近检查被雨水遮住的刻痕。",
        "expected_state_version": _snapshot(client, sid)["state_version"],
    }, follow_redirects=False)
    assert requested.status_code == 303
    request_url = requested.headers["location"]
    request_id = parse_qs(urlsplit(request_url).query)["receipt_action_id"][0]
    request = next(action for action in _snapshot(client, sid)["authoritative_actions"] if action["action_id"] == request_id)
    _assert_reads_only(client, sid, request_url, "重试方法：我改从外墙翻越")
    consequence = '<img src="https://invalid.test/push"> 合成锁定后果'
    assert _decide_push(client, sid, keeper, request, consequence=consequence).status_code == 303
    authorization = _authorization(client, sid, request)
    before = _snapshot(client, sid)
    response = _execute_push(client, sid, actors[0], authorization)
    assert response.status_code == 303
    location = response.headers["location"]
    saved = _snapshot(client, sid)
    assert saved["state_version"] == before["state_version"] + 1
    for actor in actors:
        previous = before["character_states"][actor]
        current = saved["character_states"][actor]
        assert {key: value for key, value in current.items() if key not in {"skill_development_marks", "last_updated_at"}} == {
            key: value for key, value in previous.items() if key not in {"skill_development_marks", "last_updated_at"}
        }
        marks = current["skill_development_marks"]
        assert len(marks) - len(previous["skill_development_marks"]) == int(actor == actors[0] and total == 10)
        if actor != actors[0] or total != 10:
            assert current["last_updated_at"] == previous["last_updated_at"]
        else:
            assert current["last_updated_at"] == saved["authoritative_actions"][-1]["created_at"]
    assert saved["scenario"] == before["scenario"]
    _assert_reads_only(client, sid, location, f"重掷：{total}")
    html = client.get(location).text
    assert consequence in unescape(html) and consequence not in html
    assert _execute_push(client, sid, actors[0], authorization).headers["location"].find("demo_error=") >= 0
    assert _snapshot(client, sid) == saved
    for selected in (request_url, location):
        _assert_scoped_and_stable(client, sid, selected)
    assert len(calls) == 2
    assert "尚未重掷，等待 Keeper" not in client.get(request_url).text
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": before["state_version"]}).status_code == 200
    assert not _result(client.get(location))
    assert "重试方法：我改从外墙翻越" in _result(client.get(request_url))


def test_failed_luck_save_has_no_receipt_or_balance_change(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, _, actors = _create_active_session(client, luck_values=(50, 50))
    calls = _use_rolls(client, [75])
    receipt = _record_failed_check(client, sid, actors[0])
    before = _snapshot(client, sid)

    def fail_save(*args: Any, **kwargs: Any) -> None:
        raise ConflictError("synthetic concurrent save conflict")

    monkeypatch.setattr(client.app.state.session_service.repository, "save", fail_save)
    response = client.post(f"/app/sessions/{sid}/investigator/{actors[0]}/luck-spends", data={
        "rule_check_receipt_action_id": receipt["action_id"], "expected_state_version": before["state_version"],
    }, follow_redirects=False)
    location = response.headers["location"]
    assert "demo_error=" in location and "receipt_action_id" not in location
    assert not _result(client.get(location))
    assert _snapshot(client, sid) == before and len(calls) == 1
