from __future__ import annotations

import json

from fastapi.testclient import TestClient

from coc_runner.config import Settings
from coc_runner.domain.models import SessionState
from coc_runner.domain.rollback import build_rollback_invalidation_record
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario


KEEPER_ID = "keeper-rollback-audit"
APPROVED_SECRET = "仅 Keeper 可见：AI 建议检查封死的北侧客房。"
MANUAL_SECRET = "仅 Keeper 可见：暂时锁住地下档案室。"
PENDING_SECRET = "仅 Keeper 可见：<script>alert('rollback')</script>"


def _start_session(client: TestClient) -> str:
    response = client.post(
        "/sessions/start",
        json={
            "keeper_id": KEEPER_ID,
            "keeper_name": "回滚审计 KP",
            "language_preference": "zh-CN",
            "scenario": make_scenario(),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("investigator-2", "周岚"),
                make_participant("ai-1", "测试调查员", kind="ai"),
            ],
        },
    )
    assert response.status_code == 201
    return response.json()["session_id"]


def _create_ai_draft(
    client: TestClient,
    session_id: str,
    *,
    text: str,
    expected_state_version: int,
) -> dict:
    response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "ai-1",
            "action_text": text,
            "expected_state_version": expected_state_version,
            "structured_action": {"type": "investigate", "target": "keeper_secret"},
            "visibility_scope": "kp_only",
        },
    )
    assert response.status_code == 202
    assert response.json()["draft_action"] is not None
    return response.json()


def _build_reviewed_chain(client: TestClient, session_id: str) -> dict[str, str]:
    draft_payload = _create_ai_draft(
        client,
        session_id,
        text=APPROVED_SECRET,
        expected_state_version=1,
    )
    draft_id = draft_payload["draft_action"]["draft_id"]
    review_response = client.post(
        f"/sessions/{session_id}/draft-actions/{draft_id}/review",
        json={
            "reviewer_id": KEEPER_ID,
            "decision": "approve",
            "expected_state_version": 2,
        },
    )
    assert review_response.status_code == 200
    review_payload = review_response.json()
    return {
        "draft_id": draft_id,
        "review_id": review_payload["reviewed_action"]["review_id"],
        "authoritative_action_id": review_payload["authoritative_action"]["action_id"],
    }


def _add_manual_action(client: TestClient, session_id: str) -> str:
    response = client.post(
        f"/sessions/{session_id}/manual-action",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": 3,
            "action_text": MANUAL_SECRET,
            "structured_action": {"type": "keeper_note"},
            "visibility_scope": "kp_only",
        },
    )
    assert response.status_code == 202
    return response.json()["authoritative_action"]["action_id"]


def test_rollback_record_invalidates_review_but_keeps_target_draft_active(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    draft_payload = _create_ai_draft(
        client,
        session_id,
        text=APPROVED_SECRET,
        expected_state_version=1,
    )
    target = SessionState.model_validate(
        client.app.state.session_service.snapshot_session(session_id)
    )
    draft_id = draft_payload["draft_action"]["draft_id"]
    review_response = client.post(
        f"/sessions/{session_id}/draft-actions/{draft_id}/review",
        json={
            "reviewer_id": KEEPER_ID,
            "decision": "approve",
            "expected_state_version": 2,
        },
    )
    assert review_response.status_code == 200
    current = SessionState.model_validate(
        client.app.state.session_service.snapshot_session(session_id)
    )

    record = build_rollback_invalidation_record(
        current_session=current,
        restored_session=target,
        rollback_version=4,
        rolled_back_from_version=3,
        rolled_back_to_version=2,
        created_at=current.updated_at,
    )

    assert record is not None
    assert record.invalidated_draft_actions == []
    assert [item.review_id for item in record.invalidated_reviewed_actions] == [
        review_response.json()["reviewed_action"]["review_id"]
    ]
    assert [item.action_id for item in record.invalidated_authoritative_actions] == [
        review_response.json()["authoritative_action"]["action_id"]
    ]


def test_rollback_preserves_audit_only_action_chain_and_hides_it_from_investigators(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    reviewed_ids = _build_reviewed_chain(client, session_id)
    manual_action_id = _add_manual_action(client, session_id)
    pending_payload = _create_ai_draft(
        client,
        session_id,
        text=PENDING_SECRET,
        expected_state_version=4,
    )
    pending_draft_id = pending_payload["draft_action"]["draft_id"]
    before_rollback = client.app.state.session_service.snapshot_session(session_id)
    assert before_rollback["behavior_memory"]["ai-1"]

    rollback_response = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": 1},
    )

    assert rollback_response.status_code == 200
    assert rollback_response.json()["state_version"] == 6
    snapshot = client.app.state.session_service.snapshot_session(session_id)
    assert snapshot["draft_actions"] == []
    assert snapshot["reviewed_actions"] == []
    assert snapshot["authoritative_actions"] == []
    assert snapshot["behavior_memory"] == {}
    history = snapshot["rollback_invalidation_history"]
    assert len(history) == 1
    record = history[0]
    assert record["rollback_version"] == 6
    assert record["rolled_back_from_version"] == 5
    assert record["rolled_back_to_version"] == 1
    assert {
        item["draft_id"] for item in record["invalidated_draft_actions"]
    } == {reviewed_ids["draft_id"], pending_draft_id}
    assert all(
        item["review_status"] == "invalidated"
        and item["invalidated_by_rollback_version"] == 6
        for item in record["invalidated_draft_actions"]
    )
    assert [
        item["review_id"] for item in record["invalidated_reviewed_actions"]
    ] == [reviewed_ids["review_id"]]
    assert record["invalidated_reviewed_actions"][0]["review_status"] == "invalidated"
    assert {
        item["action_id"]
        for item in record["invalidated_authoritative_actions"]
    } == {reviewed_ids["authoritative_action_id"], manual_action_id}
    assert all(
        item["invalidated_by_rollback_version"] == 6
        for item in record["invalidated_authoritative_actions"]
    )

    rollback_audit = next(
        item for item in reversed(snapshot["audit_log"]) if item["action"] == "rollback"
    )
    assert rollback_audit["details"] == {
        "rolled_back_from_version": 5,
        "rolled_back_to_version": 1,
        "invalidated_draft_count": 2,
        "invalidated_review_count": 1,
        "invalidated_authoritative_action_count": 2,
        "invalidated_draft_ids": [reviewed_ids["draft_id"], pending_draft_id],
        "invalidated_review_ids": [reviewed_ids["review_id"]],
        "invalidated_authoritative_action_ids": [
            reviewed_ids["authoritative_action_id"],
            manual_action_id,
        ],
    }

    keeper = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    assert keeper["keeper_rollback_invalidation_history"] == history
    keeper_html = client.get(f"/app/sessions/{session_id}/keeper").text
    assert "回滚失效记录" in keeper_html
    assert "已失效 · 仅审计" in keeper_html
    assert "不会再次执行，也不会进入行为记忆" in keeper_html
    assert APPROVED_SECRET in keeper_html
    assert MANUAL_SECRET in keeper_html
    assert PENDING_SECRET not in keeper_html
    assert "&lt;script&gt;alert(&#x27;rollback&#x27;)&lt;/script&gt;" in keeper_html

    for actor_id in ("investigator-1", "investigator-2"):
        response = client.get(
            f"/sessions/{session_id}/state",
            params={"viewer_id": actor_id, "viewer_role": "investigator"},
        )
        payload = response.json()
        assert "keeper_rollback_invalidation_history" not in payload
        serialized = json.dumps(payload, ensure_ascii=False)
        assert APPROVED_SECRET not in serialized
        assert MANUAL_SECRET not in serialized
        assert PENDING_SECRET not in serialized
        assert reviewed_ids["draft_id"] not in serialized
        assert reviewed_ids["review_id"] not in serialized
        assert reviewed_ids["authoritative_action_id"] not in serialized
        assert manual_action_id not in serialized
        assert pending_draft_id not in serialized
        investigator_html = client.get(
            f"/app/sessions/{session_id}/investigator/{actor_id}"
        ).text
        assert "回滚失效记录" not in investigator_html
        assert APPROVED_SECRET not in investigator_html
        assert MANUAL_SECRET not in investigator_html
        assert PENDING_SECRET not in investigator_html


def test_rollback_invalidation_failure_is_atomic(
    client: TestClient,
    monkeypatch,
) -> None:
    session_id = _start_session(client)
    _create_ai_draft(
        client,
        session_id,
        text=PENDING_SECRET,
        expected_state_version=1,
    )
    before = client.app.state.session_service.snapshot_session(session_id)

    def _fail_append(*_args: object, **_kwargs: object) -> None:
        raise ValueError("rollback invalidation audit failed")

    monkeypatch.setattr(
        "coc_runner.infrastructure.repositories.append_rollback_invalidation_record",
        _fail_append,
    )
    response = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": 1},
    )

    assert response.status_code == 400
    after = client.app.state.session_service.snapshot_session(session_id)
    assert after == before


def test_rollback_invalidation_history_survives_restart_and_repeated_rollbacks(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    reviewed_ids = _build_reviewed_chain(client, session_id)
    manual_action_id = _add_manual_action(client, session_id)
    _create_ai_draft(
        client,
        session_id,
        text=PENDING_SECRET,
        expected_state_version=4,
    )
    first_rollback = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": 1},
    )
    assert first_rollback.status_code == 200

    restored_forward = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": 3},
    )
    assert restored_forward.status_code == 200
    snapshot_at_forward_restore = client.app.state.session_service.snapshot_session(
        session_id
    )
    assert len(snapshot_at_forward_restore["rollback_invalidation_history"]) == 1
    assert snapshot_at_forward_restore["authoritative_actions"][0]["action_id"] == (
        reviewed_ids["authoritative_action_id"]
    )
    assert snapshot_at_forward_restore["behavior_memory"]["ai-1"]

    second_rollback = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": 1},
    )
    assert second_rollback.status_code == 200
    snapshot = client.app.state.session_service.snapshot_session(session_id)
    history = snapshot["rollback_invalidation_history"]
    assert [record["rollback_version"] for record in history] == [6, 8]
    assert len({record["rollback_version"] for record in history}) == 2
    second_record = history[1]
    assert [
        item["action_id"]
        for item in second_record["invalidated_authoritative_actions"]
    ] == [reviewed_ids["authoritative_action_id"]]
    assert manual_action_id not in {
        item["action_id"]
        for item in second_record["invalidated_authoritative_actions"]
    }

    restarted_app = create_app(Settings(db_url=client.app.state.settings.db_url))
    with TestClient(restarted_app) as restarted:
        restarted_snapshot = restarted.app.state.session_service.snapshot_session(
            session_id
        )
        assert restarted_snapshot["rollback_invalidation_history"] == history
        assert restarted_snapshot["draft_actions"] == []
        assert restarted_snapshot["reviewed_actions"] == []
        assert restarted_snapshot["authoritative_actions"] == []
        assert restarted_snapshot["behavior_memory"] == {}
