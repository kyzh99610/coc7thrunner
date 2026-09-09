from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    InvestigatorLuckSpendRequest, InvestigatorPushCheckRequest, KPDraftRequest,
    ReviewDraftRequest,
)
from tests.test_keeper_ordinary_check_difficulty import _setup, _roll, _snapshot
from tests.test_session_import import KEEPER_ID


@pytest.mark.parametrize("adjustment", ["luck", "push"])
@pytest.mark.parametrize("visibility", ["public", "investigator_private"])
def test_keeper_resolution_closes_rule_adjustment(
    client: TestClient, adjustment: str, visibility: str,
) -> None:
    sid, source, service, backend, prompt = _setup(client)
    receipt = _roll(client, sid, source, service, prompt).authoritative_action
    result = client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": KEEPER_ID,
        "expected_state_version": _snapshot(client, sid)["state_version"],
        "narration_text": "痕迹未能确认，但调查仍可沿登记簿继续。",
        "visibility_scope": visibility,
        "recipient_actor_id": "investigator-1" if visibility == "investigator_private" else None,
        "source_player_action_ids": [source],
        "narration_confirmed": True,
    })
    assert result.status_code == 201, result.text
    before = _snapshot(client, sid)
    with pytest.raises((ConflictError, ValueError)):
        if adjustment == "luck":
            service.spend_investigator_luck(sid, InvestigatorLuckSpendRequest(
                actor_id="investigator-1", rule_check_receipt_action_id=receipt.action_id,
                expected_state_version=before["state_version"],
            ))
        else:
            service.request_investigator_pushed_check(sid, InvestigatorPushCheckRequest(
                actor_id="investigator-1", rule_check_receipt_action_id=receipt.action_id,
                justification="再次检查已经裁定的旧痕迹。", expected_state_version=before["state_version"],
            ))
    assert _snapshot(client, sid) == before
    assert len(backend.requests) == 1
    page = client.get(f"/app/sessions/{sid}/investigator/investigator-1").text
    assert "确认消耗 15 点幸运" not in page
    assert 'name="rule_check_receipt_action_id" value="' + receipt.action_id + '"' not in page
    endpoint = "luck-spends" if adjustment == "luck" else "push-check-requests"
    rejected = client.post(f"/app/sessions/{sid}/investigator/investigator-1/{endpoint}", data={
        "rule_check_receipt_action_id": receipt.action_id,
        "expected_state_version": before["state_version"],
        "justification": "再次检查已经裁定的旧痕迹。",
    }, follow_redirects=False)
    assert "demo_error=rule-check-finalized" in rejected.headers["location"]
    assert _snapshot(client, sid) == before


def test_unlinked_keeper_narration_does_not_close_check(client: TestClient) -> None:
    sid, source, service, backend, prompt = _setup(client)
    receipt = _roll(client, sid, source, service, prompt).authoritative_action
    response = client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": KEEPER_ID,
        "expected_state_version": _snapshot(client, sid)["state_version"],
        "narration_text": "雨仍在下，Keeper 尚未裁定调查结果。",
        "visibility_scope": "public", "narration_confirmed": True,
    })
    assert response.status_code == 201
    assert "确认消耗 15 点幸运" in client.get(f"/app/sessions/{sid}/investigator/investigator-1").text
    spent = service.spend_investigator_luck(sid, InvestigatorLuckSpendRequest(
        actor_id="investigator-1", rule_check_receipt_action_id=receipt.action_id,
        expected_state_version=_snapshot(client, sid)["state_version"],
    ))
    assert spent.luck_spent == 15
    assert len(backend.requests) == 1


@pytest.mark.parametrize("adjustment", ["luck", "push"])
def test_pending_draft_locks_its_rule_evidence(client: TestClient, adjustment: str) -> None:
    sid, source, service, backend, prompt = _setup(client)
    receipt = _roll(client, sid, source, service, prompt).authoritative_action
    draft = service.submit_kp_draft(sid, KPDraftRequest(
        draft_text="痕迹仍未确认，等待 Keeper 审查。",
        expected_state_version=_snapshot(client, sid)["state_version"],
        structured_action={"type": "generic_supervised_outcome", "source_player_action_ids": [source]},
    ))
    before = _snapshot(client, sid)
    with pytest.raises(ConflictError):
        if adjustment == "luck":
            service.spend_investigator_luck(sid, InvestigatorLuckSpendRequest(
                actor_id="investigator-1", rule_check_receipt_action_id=receipt.action_id,
                expected_state_version=before["state_version"],
            ))
        else:
            service.request_investigator_pushed_check(sid, InvestigatorPushCheckRequest(
                actor_id="investigator-1", rule_check_receipt_action_id=receipt.action_id,
                justification="重新检查痕迹。", expected_state_version=before["state_version"],
            ))
    assert _snapshot(client, sid) == before
    assert len(backend.requests) == 1
    page = client.get(f"/app/sessions/{sid}/investigator/investigator-1").text
    assert "确认消耗 15 点幸运" not in page
    assert 'name="rule_check_receipt_action_id" value="' + receipt.action_id + '"' not in page
    service.review_draft_action(sid, draft.draft_action.draft_id, ReviewDraftRequest(
        reviewer_id=KEEPER_ID, decision="reject", expected_state_version=before["state_version"],
    ))
    assert "确认消耗 15 点幸运" in client.get(f"/app/sessions/{sid}/investigator/investigator-1").text
    version = _snapshot(client, sid)["state_version"]
    if adjustment == "luck":
        spent = service.spend_investigator_luck(sid, InvestigatorLuckSpendRequest(
            actor_id="investigator-1", rule_check_receipt_action_id=receipt.action_id,
            expected_state_version=version,
        ))
        assert spent.luck_spent == 15
    else:
        service.request_investigator_pushed_check(sid, InvestigatorPushCheckRequest(
            actor_id="investigator-1", rule_check_receipt_action_id=receipt.action_id,
            justification="检查痕迹的新角度。", expected_state_version=version,
        ))
    assert len(backend.requests) == 1
