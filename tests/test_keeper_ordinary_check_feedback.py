from __future__ import annotations

from html import unescape
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.check_prompt_workflow import pending_check_prompts
from tests.test_keeper_ordinary_check_difficulty import _setup
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend, _snapshot, _start_session
from tests.test_supervised_combined_skill_check_prompt_workflow import _declare_action
from tests.test_session_import import KEEPER_ID


def _form(client: TestClient, sid: str, source: str, **changes: Any) -> dict[str, Any]:
    return {"operator_id": KEEPER_ID, "expected_state_version": _snapshot(client, sid)["state_version"],
            "target_actor_id": "investigator-1", "source_player_action_id": source,
            "check_selection": "skill:侦查", "difficulty": "regular", "dice_modifier": "normal", **changes}


def _error(response: Any) -> str:
    return unescape(response.text.split('<section class="detail-error">', 1)[1].split('</section>', 1)[0])


@pytest.mark.parametrize("case,status,expected", [
    ("duplicate", 409, "已有待执行的检定"),
    ("wrong_actor", 400, "不属于所选调查员"),
    ("stale", 409, "桌面或检定记录已变化"),
    ("invalid_selection", 400, "重新选择调查员、行动和技能或属性"),
])
def test_failed_request_explains_the_next_step_without_rolling_or_writing(
    client: TestClient, case: str, status: int, expected: str,
) -> None:
    sid, source, _, backend, prompt = _setup(client)
    before = _snapshot(client, sid)
    changes: dict[str, Any] = {}
    if case == "wrong_actor":
        changes["target_actor_id"] = "investigator-2"
    elif case == "stale":
        changes["expected_state_version"] = before["state_version"] - 1
    elif case == "invalid_selection":
        changes["check_selection"] = "PRIVATE_BAD_SELECTION"
    response = client.post(f"/app/sessions/{sid}/keeper/check-prompts", data=_form(client, sid, source, **changes))
    assert response.status_code == status
    assert expected in _error(response)
    assert "未掷骰" in _error(response)
    assert "PRIVATE_BAD_SELECTION" not in response.text
    assert "check_prompt_" not in response.text
    assert _snapshot(client, sid) == before
    assert not backend.requests
    assert pending_check_prompts(client.app.state.session_service.repository.get(sid)) == (prompt,)


def test_unavailable_skill_explains_current_character_sheet_instead_of_telling_keeper_to_retry(client: TestClient) -> None:
    sid = _start_session(client)
    source = _declare_action(client, sid)
    service = client.app.state.session_service
    service.dice_execution_backend = backend = RecordingDiceBackend(20)
    before = _snapshot(client, sid)
    response = client.post(f"/app/sessions/{sid}/keeper/check-prompts", data=_form(
        client, sid, source, check_selection="skill:不存在的技能",
    ))
    assert response.status_code == 400
    assert "人物卡未登记该能力，或当前能力值为零" in _error(response)
    assert _snapshot(client, sid) == before and not backend.requests


def test_out_of_turn_request_explains_combat_order_without_spending_an_action(client: TestClient) -> None:
    from tests.test_combat_individual_withdrawal import _start

    sid = _start(client)
    source = _declare_action(client, sid, actor_id="investigator-2", text="我准备检查门边的锁扣。")
    service = client.app.state.session_service
    service.dice_execution_backend = backend = RecordingDiceBackend(20)
    before = _snapshot(client, sid)
    response = client.post(f"/app/sessions/{sid}/keeper/check-prompts", data=_form(
        client, sid, source, target_actor_id="investigator-2",
    ))
    assert response.status_code == 400
    assert "现在不是该调查员的战斗行动位" in _error(response)
    assert "等待轮到本人" in _error(response)
    assert _snapshot(client, sid) == before and not backend.requests


def test_cancelled_request_explains_why_a_fresh_duplicate_cannot_cancel_again(client: TestClient) -> None:
    sid, _, service, backend, prompt = _setup(client)
    path = f"/app/sessions/{sid}/keeper/check-prompts/{prompt.action_id}/cancel"
    response = client.post(path, data={"operator_id": KEEPER_ID,
        "expected_state_version": _snapshot(client, sid)["state_version"]}, follow_redirects=False)
    assert response.status_code == 303
    before = _snapshot(client, sid)
    duplicate = client.post(path, data={"operator_id": KEEPER_ID, "expected_state_version": before["state_version"]})
    assert duplicate.status_code == 409
    assert "这条检定已执行或取消" in _error(duplicate)
    assert "查看已保存的请求与回执" in _error(duplicate)
    assert not pending_check_prompts(service.repository.get(sid))
    assert _snapshot(client, sid) == before and not backend.requests


@pytest.mark.parametrize("cancel", [False, True])
def test_unrecognized_errors_do_not_echo_exception_text_or_private_input(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, cancel: bool,
) -> None:
    sid, source, service, backend, prompt = _setup(client)
    before = _snapshot(client, sid)

    def fail(*args: Any, **kwargs: Any) -> Any:
        raise ValueError("PRIVATE_UNRECOGNIZED_EXCEPTION <script>unsafe()</script>")

    method = "cancel_investigator_check" if cancel else "request_investigator_check"
    monkeypatch.setattr(service, method, fail)
    path = f"/app/sessions/{sid}/keeper/check-prompts" + (f"/{prompt.action_id}/cancel" if cancel else "")
    response = client.post(path, data=_form(client, sid, source))
    assert response.status_code == 400
    assert "PRIVATE_UNRECOGNIZED_EXCEPTION" not in response.text
    assert "unsafe()" not in response.text
    assert "未掷骰" in _error(response)
    assert _snapshot(client, sid) == before and not backend.requests
