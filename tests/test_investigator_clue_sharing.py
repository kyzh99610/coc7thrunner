from __future__ import annotations

import json

from fastapi.testclient import TestClient

from coc_runner.application.clue_share_workflow import (
    pending_clue_share_requests,
    require_pending_clue_share_request,
)
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    INVESTIGATOR_CLUE_SHARE_REQUEST_ACTION_TYPE,
    KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE,
)
from tests.helpers import make_participant, make_scenario


PRIVATE_CLUE_ID = "clue-private-ledger"
PRIVATE_CLUE_TITLE = "潮湿账页 <img src=x onerror=alert(1)>"


def _private_clue(*, visible_to: list[str] | None = None) -> dict:
    actor_ids = visible_to or ["investigator-1"]
    return {
        "clue_id": PRIVATE_CLUE_ID,
        "title": PRIVATE_CLUE_TITLE,
        "text": "账页上的夜班签名与潮痕只对持有人公开。",
        "status": "private_to_actor",
        "visibility_scope": (
            "investigator_private" if len(actor_ids) == 1 else "shared_subset"
        ),
        "visible_to": actor_ids,
        "discovered_by": ["investigator-1"],
        "owner_actor_ids": ["investigator-1"],
        "discovered_via": "keeper-reviewed-private-discovery",
    }


def _start_session(
    client: TestClient,
    *,
    party_kinds: tuple[str, ...] = ("human", "human", "human"),
    visible_to: list[str] | None = None,
    activate: bool = True,
) -> str:
    participants = [
        make_participant(
            f"investigator-{index}",
            f"调查员{index}",
            kind,
        )
        for index, kind in enumerate(party_kinds, start=1)
    ]
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "线索协作 Keeper",
            "scenario": make_scenario(
                clues=[_private_clue(visible_to=visible_to)]
            ),
            "participants": participants,
        },
    )
    assert response.status_code == 201
    session_id = response.json()["session_id"]
    if activate:
        activated = client.post(
            f"/app/sessions/{session_id}/keeper/lifecycle",
            data={
                "operator_id": "keeper-1",
                "target_status": "active",
                "expected_state_version": "1",
            },
            follow_redirects=False,
        )
        assert activated.status_code == 303
        assert "receipt_event_id=" in activated.headers["location"]
        saved = client.app.state.session_service.snapshot_session(session_id)
        receipt = client.get(activated.headers["location"])
        assert receipt.status_code == 200 and "会话生命周期已更新" in receipt.text
        assert client.app.state.session_service.snapshot_session(session_id) == saved
    return session_id


def _view(client: TestClient, session_id: str, actor_id: str) -> dict:
    response = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": actor_id, "viewer_role": "investigator"},
    )
    assert response.status_code == 200
    return response.json()


def _snapshot(client: TestClient, session_id: str) -> dict:
    response = client.get(f"/sessions/{session_id}/snapshot")
    assert response.status_code == 200
    return response.json()


def _request_share(
    client: TestClient,
    session_id: str,
    *,
    actor_id: str = "investigator-1",
    target_actor_ids: list[str] | None = None,
    expected_state_version: int = 2,
    share_note: str | None = None,
):
    return client.post(
        f"/sessions/{session_id}/investigator/clue-share-requests",
        json={
            "actor_id": actor_id,
            "clue_id": PRIVATE_CLUE_ID,
            "target_actor_ids": target_actor_ids or ["investigator-2"],
            "share_note": share_note,
            "expected_state_version": expected_state_version,
        },
    )


def _decide_share(
    client: TestClient,
    session_id: str,
    request_action_id: str,
    *,
    decision: str,
    expected_state_version: int,
    operator_id: str = "keeper-1",
):
    return client.post(
        f"/sessions/{session_id}/keeper/clue-share-requests/"
        f"{request_action_id}/decision",
        json={
            "operator_id": operator_id,
            "decision": decision,
            "keeper_note": "仅批准本次桌面信息交换。",
            "expected_state_version": expected_state_version,
        },
    )


def test_request_is_private_until_keeper_approves_targeted_visibility(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    before_target = json.dumps(
        _view(client, session_id, "investigator-2"),
        ensure_ascii=False,
    )
    before_other = json.dumps(
        _view(client, session_id, "investigator-3"),
        ensure_ascii=False,
    )
    assert PRIVATE_CLUE_TITLE not in before_target
    assert PRIVATE_CLUE_TITLE not in before_other

    requested = _request_share(
        client,
        session_id,
        share_note="我把账页摊开。<script>alert('share')</script>",
    )
    assert requested.status_code == 201
    request_payload = requested.json()
    request_action_id = request_payload["clue_share_request_action_id"]
    request_action = request_payload["authoritative_action"]
    assert request_action["structured_action"]["visibility_changed"] is False
    assert request_action["effects"]["clue_state_effects"] == []
    assert request_action["visibility_scope"] == "investigator_private"
    assert request_action["visible_to"] == ["investigator-1"]

    snapshot_after_request = _snapshot(client, session_id)
    clue_after_request = snapshot_after_request["scenario"]["clues"][0]
    assert clue_after_request["visibility_scope"] == "investigator_private"
    assert clue_after_request["visible_to"] == ["investigator-1"]
    assert clue_after_request["owner_actor_ids"] == ["investigator-1"]
    target_before_approval = json.dumps(
        _view(client, session_id, "investigator-2"), ensure_ascii=False
    )
    assert PRIVATE_CLUE_TITLE not in target_before_approval
    assert INVESTIGATOR_CLUE_SHARE_REQUEST_ACTION_TYPE not in target_before_approval
    assert "alert('share')" not in target_before_approval

    session, _, _, _ = client.app.state.session_service.get_keeper_workspace(
        session_id
    )
    pending = pending_clue_share_requests(session.authoritative_actions)
    assert [action.action_id for action in pending] == [request_action_id]
    assert require_pending_clue_share_request(
        session.authoritative_actions,
        clue_share_request_action_id=request_action_id,
    ).action_id == request_action_id

    approved = _decide_share(
        client,
        session_id,
        request_action_id,
        decision="approve",
        expected_state_version=3,
    )
    assert approved.status_code == 201
    approval_payload = approved.json()
    assert approval_payload["authoritative_action"]["structured_action"]["type"] == (
        KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE
    )
    assert approval_payload["authoritative_action"]["visibility_scope"] == (
        "shared_subset"
    )
    assert approval_payload["clue"]["visibility_scope"] == "shared_subset"
    assert approval_payload["clue"]["visible_to"] == [
        "investigator-1",
        "investigator-2",
    ]
    assert approval_payload["clue"]["owner_actor_ids"] == ["investigator-1"]

    source_after = json.dumps(
        _view(client, session_id, "investigator-1"), ensure_ascii=False
    )
    target_after = json.dumps(
        _view(client, session_id, "investigator-2"), ensure_ascii=False
    )
    other_after = json.dumps(
        _view(client, session_id, "investigator-3"), ensure_ascii=False
    )
    assert PRIVATE_CLUE_TITLE in source_after
    assert PRIVATE_CLUE_TITLE in target_after
    assert KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE in target_after
    assert PRIVATE_CLUE_TITLE not in other_after
    assert KEEPER_CLUE_SHARE_APPROVAL_ACTION_TYPE not in other_after


def test_rejection_is_non_mutating_and_decision_is_single_use(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    requested = _request_share(client, session_id)
    request_action_id = requested.json()["clue_share_request_action_id"]

    rejected = _decide_share(
        client,
        session_id,
        request_action_id,
        decision="reject",
        expected_state_version=3,
    )
    repeated = _decide_share(
        client,
        session_id,
        request_action_id,
        decision="approve",
        expected_state_version=4,
    )

    assert rejected.status_code == 201
    assert rejected.json()["authoritative_action"]["effects"][
        "clue_state_effects"
    ] == []
    assert rejected.json()["clue"]["visible_to"] == ["investigator-1"]
    assert repeated.status_code == 409
    assert repeated.json()["detail"]["code"] == (
        "clue_share_request_already_decided"
    )
    assert PRIVATE_CLUE_TITLE not in json.dumps(
        _view(client, session_id, "investigator-2"), ensure_ascii=False
    )


def test_duplicate_stale_and_already_visible_requests_fail_closed(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    first = _request_share(
        client,
        session_id,
        target_actor_ids=["investigator-2", "investigator-3"],
    )
    duplicate = _request_share(
        client,
        session_id,
        target_actor_ids=["investigator-3", "investigator-2"],
        expected_state_version=3,
    )
    stale = _request_share(
        client,
        session_id,
        target_actor_ids=["investigator-2"],
        expected_state_version=2,
    )

    assert first.status_code == 201
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "clue_share_duplicate_pending"
    assert stale.status_code == 409
    assert stale.json()["detail"]["code"] == "clue_share_state_conflict"
    assert _snapshot(client, session_id)["state_version"] == 3

    decided = _decide_share(
        client,
        session_id,
        first.json()["clue_share_request_action_id"],
        decision="approve",
        expected_state_version=3,
    )
    assert decided.status_code == 201
    already_visible = _request_share(
        client,
        session_id,
        target_actor_ids=["investigator-2"],
        expected_state_version=4,
    )
    assert already_visible.status_code == 400
    assert already_visible.json()["detail"]["code"] == (
        "clue_share_target_already_visible"
    )


def test_only_human_owner_can_request_and_only_keeper_can_decide(
    client: TestClient,
) -> None:
    session_id = _start_session(
        client,
        party_kinds=("human", "human", "ai"),
    )
    non_owner = _request_share(
        client,
        session_id,
        actor_id="investigator-2",
        target_actor_ids=["investigator-1"],
    )
    ai_request = _request_share(
        client,
        session_id,
        actor_id="investigator-3",
        target_actor_ids=["investigator-2"],
    )
    valid = _request_share(client, session_id)
    unauthorized = _decide_share(
        client,
        session_id,
        valid.json()["clue_share_request_action_id"],
        decision="approve",
        expected_state_version=3,
        operator_id="not-the-keeper",
    )

    assert non_owner.status_code == 403
    assert non_owner.json()["detail"]["code"] == "clue_share_clue_not_visible"
    assert ai_request.status_code == 403
    assert ai_request.json()["detail"]["code"] == (
        "clue_share_human_investigator_required"
    )
    assert valid.status_code == 201
    assert unauthorized.status_code == 403
    assert unauthorized.json()["detail"]["code"] == (
        "clue_share_operator_not_authorized"
    )
    assert _snapshot(client, session_id)["state_version"] == 3


def test_invalid_targets_and_inactive_session_do_not_mutate(
    client: TestClient,
) -> None:
    planned_session_id = _start_session(client, activate=False)
    inactive = _request_share(
        client,
        planned_session_id,
        expected_state_version=1,
    )
    assert inactive.status_code == 400
    assert inactive.json()["detail"]["code"] == "clue_share_session_not_active"

    session_id = _start_session(client)
    self_target = _request_share(
        client,
        session_id,
        target_actor_ids=["investigator-1"],
    )
    missing_target = _request_share(
        client,
        session_id,
        target_actor_ids=["investigator-missing"],
    )
    assert self_target.status_code == 422
    assert missing_target.status_code == 400
    assert _snapshot(client, session_id)["state_version"] == 2


def test_generic_player_action_cannot_spoof_server_managed_clue_share(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我绕过 Keeper 直接分享线索。",
            "structured_action": {
                "type": INVESTIGATOR_CLUE_SHARE_REQUEST_ACTION_TYPE,
                "clue_id": PRIVATE_CLUE_ID,
                "target_actor_ids": ["investigator-2"],
            },
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "player_action_invalid"
    assert _snapshot(client, session_id)["state_version"] == 2


def test_rollback_restores_private_visibility_and_pending_request(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    requested = _request_share(client, session_id)
    request_action_id = requested.json()["clue_share_request_action_id"]
    approved = _decide_share(
        client,
        session_id,
        request_action_id,
        decision="approve",
        expected_state_version=3,
    )
    assert approved.status_code == 201
    assert PRIVATE_CLUE_TITLE in json.dumps(
        _view(client, session_id, "investigator-2"), ensure_ascii=False
    )

    rollback = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": 3},
    )
    assert rollback.status_code == 200
    snapshot = _snapshot(client, session_id)
    clue = snapshot["scenario"]["clues"][0]
    assert clue["visibility_scope"] == "investigator_private"
    assert clue["visible_to"] == ["investigator-1"]
    assert PRIVATE_CLUE_TITLE not in json.dumps(
        _view(client, session_id, "investigator-2"), ensure_ascii=False
    )
    session, _, _, _ = client.app.state.session_service.get_keeper_workspace(
        session_id
    )
    assert [
        action.action_id
        for action in pending_clue_share_requests(session.authoritative_actions)
    ] == [request_action_id]


def test_web_workspaces_render_escaped_human_review_flow(
    client: TestClient,
) -> None:
    session_id = _start_session(client, party_kinds=("human", "human"))
    source_before = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    target_before = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    )

    assert source_before.status_code == 200
    assert "与队友分享线索" in source_before.text
    assert "请求 Keeper 批准分享" in source_before.text
    assert "调查员2" in source_before.text
    assert "潮湿账页 &lt;img src=x onerror=alert(1)&gt;" in source_before.text
    assert "<img src=x onerror=alert(1)>" not in source_before.text
    assert PRIVATE_CLUE_TITLE not in target_before.text

    submitted = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/"
        "clue-share-requests",
        data={
            "clue_id": PRIVATE_CLUE_ID,
            "share_target__investigator-2": "true",
            "share_note": "桌面说明 <script>alert(2)</script>",
            "expected_state_version": "2",
        },
        follow_redirects=False,
    )
    assert submitted.status_code == 303
    assert "demo_result=clue-share-requested" in submitted.headers["location"]
    request_action_id = _snapshot(client, session_id)["authoritative_actions"][-1][
        "action_id"
    ]

    keeper = client.get(f"/app/sessions/{session_id}/keeper")
    target_pending = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    )
    assert "线索定向分享审批" in keeper.text
    assert "等待人工决定" in keeper.text
    assert "桌面说明 &lt;script&gt;alert(2)&lt;/script&gt;" in keeper.text
    assert "桌面说明 <script>" not in keeper.text
    assert "桌面说明" not in target_pending.text

    approved = client.post(
        f"/app/sessions/{session_id}/keeper/clue-share-requests/"
        f"{request_action_id}/decision",
        data={
            "operator_id": "keeper-1",
            "decision": "approve",
            "keeper_note": "允许本次交换。",
            "expected_state_version": "3",
        },
        follow_redirects=False,
    )
    assert approved.status_code == 303
    assert "demo_result=clue-share-approved" in approved.headers["location"]
    target_after = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    )
    assert "潮湿账页 &lt;img src=x onerror=alert(1)&gt;" in target_after.text
    assert "指定目标现在可以查看这条线索" in target_after.text
    assert "<script>alert(2)</script>" not in target_after.text
    assert "<img src=x onerror=alert(1)>" not in target_after.text


def test_require_pending_helper_rejects_missing_and_decided_requests(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    requested = _request_share(client, session_id)
    request_action_id = requested.json()["clue_share_request_action_id"]
    session, _, _, _ = client.app.state.session_service.get_keeper_workspace(
        session_id
    )
    try:
        require_pending_clue_share_request(
            session.authoritative_actions,
            clue_share_request_action_id="missing-request",
        )
    except ValueError as exc:
        assert str(exc) == "clue_share_request_not_found"
    else:
        raise AssertionError("missing clue-share request must fail closed")

    decided = _decide_share(
        client,
        session_id,
        request_action_id,
        decision="reject",
        expected_state_version=3,
    )
    assert decided.status_code == 201
    session, _, _, _ = client.app.state.session_service.get_keeper_workspace(
        session_id
    )
    try:
        require_pending_clue_share_request(
            session.authoritative_actions,
            clue_share_request_action_id=request_action_id,
        )
    except ConflictError as exc:
        assert str(exc) == "clue_share_request_already_decided"
    else:
        raise AssertionError("decided clue-share request must not remain pending")
