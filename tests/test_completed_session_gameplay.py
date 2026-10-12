from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.models import SessionStatus, UpdateSessionLifecycleRequest
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario


def _snapshot(client: TestClient, sid: str) -> dict[str, Any]:
    return client.app.state.session_service.snapshot_session(sid)


def _complete(client: TestClient) -> tuple[str, str]:
    created = client.post("/sessions/start", json={
        "keeper_name": "结团验收 Keeper", "scenario": make_scenario(),
        "participants": [
            make_participant("investigator-1", "林舟"),
            make_participant("ai-1", "草稿调查员", kind="ai"),
        ],
    })
    assert created.status_code == 201
    sid = created.json()["session_id"]
    service = client.app.state.session_service
    service.update_keeper_session_lifecycle(sid, UpdateSessionLifecycleRequest(
        operator_id="keeper-1", target_status=SessionStatus.ACTIVE,
        expected_state_version=_snapshot(client, sid)["state_version"],
    ))
    draft = client.post(f"/sessions/{sid}/kp-draft", json={"draft_text": "结团前未处理的旧草稿。"})
    assert draft.status_code == 202
    # Legacy/manual lifecycle completion may leave a pending draft behind.
    service.update_keeper_session_lifecycle(sid, UpdateSessionLifecycleRequest(
        operator_id="keeper-1", target_status=SessionStatus.COMPLETED,
        expected_state_version=_snapshot(client, sid)["state_version"],
    ))
    return sid, draft.json()["draft_action"]["draft_id"]


def _forbid_work(monkeypatch: pytest.MonkeyPatch, client: TestClient) -> None:
    def unexpected(*args: Any, **kwargs: Any) -> None:
        pytest.fail("Completed gameplay must stop before grounding, effects, or persistence")

    service = client.app.state.session_service
    for method in ("_ground_rules_for_action", "_resolve_action_effect_contract", "_save_session"):
        monkeypatch.setattr(service, method, unexpected)


@pytest.mark.parametrize("version_kind", ["current", "stale", "omitted"])
@pytest.mark.parametrize("path,payload", [
    ("player-action", {"actor_id": "investigator-1", "action_text": "旧页仍想继续调查。"}),
    ("player-action", {"actor_id": "ai-1", "action_text": "不得在结团后新增 AI 草稿。"}),
    ("kp-draft", {"draft_text": "不得在结团后创建 Keeper 草稿。"}),
    ("manual-action", {"operator_id": "keeper-1", "action_text": "不得追加正式叙事。"}),
])
def test_completed_session_rejects_generic_gameplay_before_any_work(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
    path: str, payload: dict[str, str], version_kind: str,
) -> None:
    sid, _ = _complete(client)
    before = _snapshot(client, sid)
    request: dict[str, Any] = dict(payload)
    if version_kind != "omitted":
        request["expected_state_version"] = before["state_version"] - (version_kind == "stale")
    _forbid_work(monkeypatch, client)
    response = client.post(f"/sessions/{sid}/{path}", json=request)
    assert response.status_code == 409, response.text
    assert "本局已结束" in response.json()["detail"]["message"]
    assert _snapshot(client, sid) == before


@pytest.mark.parametrize("decision", ["approve", "edit", "manual_override", "reject", "regenerate"])
@pytest.mark.parametrize("web", [False, True])
def test_old_pending_review_cannot_rewrite_completed_session(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, decision: str, web: bool,
) -> None:
    sid, draft_id = _complete(client)
    before = _snapshot(client, sid)
    request = {
        "reviewer_id": "keeper-1", "decision": decision,
        "final_text": "不得在已结束的本局追认新的叙事。",
        "expected_state_version": before["state_version"],
    }
    _forbid_work(monkeypatch, client)
    prefix = "/app" if web else ""
    response = client.post(f"{prefix}/sessions/{sid}/draft-actions/{draft_id}/review",
        **({"data": request} if web else {"json": request}), follow_redirects=False)
    assert response.status_code == 409, response.text
    assert "本局已结束" in response.text
    assert _snapshot(client, sid) == before


def test_closed_gameplay_survives_restart(client: TestClient) -> None:
    sid, _ = _complete(client)
    before = _snapshot(client, sid)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert _snapshot(resumed, sid) == before
        response = resumed.post(f"/sessions/{sid}/player-action", json={
            "actor_id": "investigator-1", "action_text": "重启后仍不能接着旧局声明。",
            "language_preference": "en-US", "expected_state_version": before["state_version"],
        })
        assert response.status_code == 409
        assert "This session is completed" in response.text
        assert _snapshot(resumed, sid) == before

    # Rejecting the legacy draft is blocked too; it stays an unchanged record.
    assert _snapshot(client, sid)["draft_actions"][0]["review_status"] == "pending"


def test_old_investigator_tab_cannot_submit_after_completion(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid, _ = _complete(client)
    before = _snapshot(client, sid)
    _forbid_work(monkeypatch, client)
    response = client.post(f"/app/sessions/{sid}/investigator/investigator-1/action", data={
        "action_text": "旧标签页不应在结团后继续提交。",
        "expected_state_version": before["state_version"],
    }, follow_redirects=False)
    assert response.status_code == 400
    assert "本局已结束" in response.text
    assert _snapshot(client, sid) == before
