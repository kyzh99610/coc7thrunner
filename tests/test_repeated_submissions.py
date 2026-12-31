from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from coc_runner.domain.models import ClueProgressState
from tests.helpers import all_sessions, next_fog_harbor_step, prepare_turn_draft


def _snapshot(client: TestClient, session_id: str) -> dict[str, Any]:
    return client.app.state.session_service.snapshot_session(session_id)


def _create_session(
    client: TestClient,
    *,
    suffix: str,
) -> tuple[str, str, str]:
    response = client.post(
        "/app/setup",
        data={
            "keeper_name": f"合成主持人 {suffix}",
            "playtest_group": "synthetic-self-play",
            "scenario_template": "fog_harbor_bells",
            "investigator_1_name": f"调查员 {suffix}",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    session_id = response.headers["location"].removeprefix("/app/sessions/")
    state = _snapshot(client, session_id)
    return session_id, str(state["keeper_id"]), str(state["participants"][0]["actor_id"])


def _post_versioned(
    client: TestClient,
    path: str,
    *,
    session_id: str,
    data: dict[str, Any] | None = None,
    expected_state_version: int | None = None,
) -> tuple[Any, int]:
    version = (
        int(expected_state_version)
        if expected_state_version is not None
        else int(_snapshot(client, session_id)["state_version"])
    )
    payload = dict(data or {})
    payload["expected_state_version"] = version
    response = client.post(path, data=payload, follow_redirects=False)
    assert response.status_code in {303, 400, 404, 409}
    return response, version


def _start(
    client: TestClient,
    session_id: str,
    keeper_id: str,
) -> None:
    response, _ = _post_versioned(
        client,
        f"/app/sessions/{session_id}/keeper/lifecycle",
        session_id=session_id,
        data={"operator_id": keeper_id, "target_status": "active"},
    )
    assert "done=keeper-lifecycle-updated" in response.headers["location"]


def _submit_action(
    client: TestClient,
    session_id: str,
    investigator_id: str,
    text: str,
) -> Any:
    response, _ = _post_versioned(
        client,
        f"/app/sessions/{session_id}/investigator/{investigator_id}/action",
        session_id=session_id,
        data={"action_text": text},
    )
    assert "done=action-submitted" in response.headers["location"]
    return response


def _prepare_draft(client: TestClient, session_id: str) -> dict[str, Any]:
    session = client.app.state.session_service.repository.get(session_id)
    return prepare_turn_draft(client, session_id, **next_fog_harbor_step(session))


def _review(
    client: TestClient,
    session_id: str,
    keeper_id: str,
    draft: dict[str, Any],
    *,
    decision: str,
    expected_state_version: int | None = None,
) -> Any:
    response, _ = _post_versioned(
        client,
        f"/app/sessions/{session_id}/draft-actions/{draft['draft_id']}/review",
        session_id=session_id,
        expected_state_version=expected_state_version,
        data={
            "reviewer_id": keeper_id,
            "decision": decision,
            "final_text": str(draft["draft_text"]),
            "editor_notes": "synthetic 主持人执行本次决定。",
        },
    )
    return response


def _state_signature(state: dict[str, Any]) -> tuple[int, int, int, int, int]:
    return (
        int(state["state_version"]),
        len(state["draft_actions"]),
        len(state["reviewed_actions"]),
        len(state["authoritative_actions"]),
        len(state["timeline"]),
    )


def test_setup_request_id_makes_double_submit_idempotent(
    client: TestClient,
) -> None:
    before_count = len(all_sessions(client.app.state.session_service))
    payload = {
        "start_request_id": "a" * 32,
        "keeper_name": "双击主持人",
        "playtest_group": "synthetic-self-play",
        "scenario_template": "fog_harbor_bells",
        "investigator_1_name": "双击调查员",
    }
    first = client.post("/app/setup", data=payload, follow_redirects=False)
    second = client.post("/app/setup", data=payload, follow_redirects=False)

    assert first.status_code == second.status_code == 303
    assert first.headers["location"] == second.headers["location"]
    assert first.headers["location"] == f"/app/sessions/session-web-{'a' * 32}"
    assert len(all_sessions(client.app.state.session_service)) == before_count + 1

    conflict = client.post(
        "/app/setup",
        data={**payload, "keeper_name": "碰撞主持人"},
        follow_redirects=False,
    )
    assert conflict.status_code == 409
    assert "没有成功" in conflict.text
    assert "Traceback" not in conflict.text
    assert len(all_sessions(client.app.state.session_service)) == before_count + 1


def test_refresh_and_duplicate_posts_do_not_repeat_state(
    client: TestClient,
) -> None:
    session_id, keeper_id, investigator_id = _create_session(client, suffix="prg")

    lifecycle_version = int(_snapshot(client, session_id)["state_version"])
    lifecycle, _ = _post_versioned(
        client,
        f"/app/sessions/{session_id}/keeper/lifecycle",
        session_id=session_id,
        expected_state_version=lifecycle_version,
        data={"operator_id": keeper_id, "target_status": "active"},
    )
    after_lifecycle = _state_signature(_snapshot(client, session_id))
    duplicate_lifecycle, _ = _post_versioned(
        client,
        f"/app/sessions/{session_id}/keeper/lifecycle",
        session_id=session_id,
        expected_state_version=lifecycle_version,
        data={"operator_id": keeper_id, "target_status": "active"},
    )
    assert duplicate_lifecycle.status_code in {400, 403, 409}
    assert _state_signature(_snapshot(client, session_id)) == after_lifecycle
    client.get(lifecycle.headers["location"])
    client.get(lifecycle.headers["location"])
    assert _state_signature(_snapshot(client, session_id)) == after_lifecycle

    action_version = after_lifecycle[0]
    action, _ = _post_versioned(
        client,
        f"/app/sessions/{session_id}/investigator/{investigator_id}/action",
        session_id=session_id,
        expected_state_version=action_version,
        data={"action_text": "我检查潮湿脚印。"},
    )
    after_action = _state_signature(_snapshot(client, session_id))
    duplicate_action, _ = _post_versioned(
        client,
        f"/app/sessions/{session_id}/investigator/{investigator_id}/action",
        session_id=session_id,
        expected_state_version=action_version,
        data={"action_text": "我检查潮湿脚印。"},
    )
    assert duplicate_action.status_code in {400, 403, 409}
    assert _state_signature(_snapshot(client, session_id)) == after_action
    action_page = client.get(action.headers["location"])
    assert 'name="action_text"' not in action_page.text

    draft = _prepare_draft(client, session_id)
    after_draft = _state_signature(_snapshot(client, session_id))

    review_version = after_draft[0]
    review = _review(
        client,
        session_id,
        keeper_id,
        draft,
        decision="approve",
        expected_state_version=review_version,
    )
    after_review = _state_signature(_snapshot(client, session_id))
    duplicate_review = _review(
        client,
        session_id,
        keeper_id,
        draft,
        decision="approve",
        expected_state_version=review_version,
    )
    assert duplicate_review.status_code in {400, 403, 409}
    assert _state_signature(_snapshot(client, session_id)) == after_review
    client.get(review.headers["location"])
    assert _state_signature(_snapshot(client, session_id)) == after_review


def test_rejected_draft_cannot_be_approved_from_a_stale_tab(
    client: TestClient,
) -> None:
    session_id, keeper_id, investigator_id = _create_session(client, suffix="stale")
    _start(client, session_id, keeper_id)
    _submit_action(client, session_id, investigator_id, "我检查码头脚印。")
    draft = _prepare_draft(client, session_id)
    review_version = int(_snapshot(client, session_id)["state_version"])

    rejected = _review(
        client,
        session_id,
        keeper_id,
        draft,
        decision="reject",
        expected_state_version=review_version,
    )
    assert "done=review-rejected" in rejected.headers["location"]
    after_reject = _snapshot(client, session_id)
    assert after_reject["reviewed_actions"] == []
    authoritative_count = len(after_reject["authoritative_actions"])

    stale_approve = _review(
        client,
        session_id,
        keeper_id,
        draft,
        decision="approve",
        expected_state_version=review_version,
    )
    assert stale_approve.status_code in {400, 403, 409}
    assert len(_snapshot(client, session_id)["authoritative_actions"]) == authoritative_count

    replacement = _prepare_draft(client, session_id)
    _review(client, session_id, keeper_id, replacement, decision="approve")
    final = _snapshot(client, session_id)
    assert len(final["reviewed_actions"]) == 1
    assert len(final["authoritative_actions"]) == authoritative_count + 1


def test_multi_session_and_foreign_draft_ids_remain_isolated(
    client: TestClient,
) -> None:
    session_a, keeper_a, investigator_a = _create_session(client, suffix="A")
    session_b, keeper_b, investigator_b = _create_session(client, suffix="B")
    _start(client, session_a, keeper_a)
    _start(client, session_b, keeper_b)
    _submit_action(client, session_a, investigator_a, "我调查 A 局的脚印。")
    draft_a = _prepare_draft(client, session_a)
    before_b = _state_signature(_snapshot(client, session_b))

    foreign_review, _ = _post_versioned(
        client,
        f"/app/sessions/{session_b}/draft-actions/{draft_a['draft_id']}/review",
        session_id=session_b,
        data={
            "reviewer_id": keeper_b,
            "decision": "approve",
            "final_text": str(draft_a["draft_text"]),
        },
    )
    assert foreign_review.status_code == 404
    assert _state_signature(_snapshot(client, session_b)) == before_b
    assert _snapshot(client, session_a)["draft_actions"][0]["review_status"] == "pending"
    assert investigator_a == investigator_b == "investigator-1"


def test_adversarial_action_input_is_bounded_and_html_escaped(
    client: TestClient,
) -> None:
    session_id, keeper_id, investigator_id = _create_session(client, suffix="input")
    _start(client, session_id, keeper_id)
    initial = _state_signature(_snapshot(client, session_id))

    for invalid_text in ("   ", "界" * 1201):
        response, _ = _post_versioned(
            client,
            f"/app/sessions/{session_id}/investigator/{investigator_id}/action",
            session_id=session_id,
            data={"action_text": invalid_text},
        )
        assert response.status_code in {400, 403, 409}
        assert _state_signature(_snapshot(client, session_id)) == initial

    odd_text = "夜班柜员へ質問する 🕯️ <script>alert(1)</script> ' OR 1=1 --"
    response = _submit_action(client, session_id, investigator_id, odd_text)
    page = client.get(response.headers["location"])
    assert "夜班柜员へ質問する" in page.text
    assert "🕯️" in page.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page.text
    assert "<script>alert(1)</script>" not in page.text


def test_seeded_multi_session_self_play_preserves_turn_invariants(
    client: TestClient,
) -> None:
    action_texts = (
        "我沿潮湿脚印检查石阶。",
        "我询问阿岚并核对未寄出的短信。",
        "我把阿岚的证言与第三夜账册逐项核对。",
        "我检查钟锤下的新铜销、钢索与退潮刻度。",
        "我沿钢索进入潮洞，回应三短一长信号并寻找林守潮。",
        "我核对受潮货签夹层、搬运日期与收货暗号。",
    )
    clue_ids = (
        "clue.fog_harbor_footprints",
        "clue.fog_harbor_unsent_message",
        "clue.fog_harbor_missing_ledger_page",
        "clue.fog_harbor_tide_mechanism",
        "clue.fog_harbor_cave_signal",
        "clue.fog_harbor_smuggling_manifest",
    )

    for session_index in range(8):
        session_id, keeper_id, investigator_id = _create_session(
            client,
            suffix=f"seed-{session_index}",
        )
        _start(client, session_id, keeper_id)
        for round_index, (action_text, clue_id) in enumerate(
            zip(action_texts, clue_ids, strict=True),
            start=1,
        ):
            _submit_action(client, session_id, investigator_id, action_text)
            draft = _prepare_draft(client, session_id)
            before_review = _snapshot(client, session_id)
            clue_before = next(
                clue
                for clue in before_review["scenario"]["clues"]
                if clue["clue_id"] == clue_id
            )
            assert clue_before["status"] == ClueProgressState.UNDISCOVERED.value

            if round_index == 2 and session_index % 2:
                _review(client, session_id, keeper_id, draft, decision="reject")
                rejected = _snapshot(client, session_id)
                assert len(rejected["reviewed_actions"]) == round_index - 1
                draft = _prepare_draft(client, session_id)

            decision = "edit" if (session_index + round_index) % 3 == 0 else "approve"
            _review(client, session_id, keeper_id, draft, decision=decision)
            reviewed = _snapshot(client, session_id)
            clue_after = next(
                clue
                for clue in reviewed["scenario"]["clues"]
                if clue["clue_id"] == clue_id
            )
            assert clue_after["status"] == ClueProgressState.SHARED_WITH_PARTY.value
            assert len(reviewed["reviewed_actions"]) == round_index
            assert len(
                [
                    action
                    for action in reviewed["authoritative_actions"]
                    if action["source_type"] == "reviewed_draft"
                ]
            ) == round_index

        final = _snapshot(client, session_id)
        assert all(
            clue["status"] == ClueProgressState.SHARED_WITH_PARTY.value
            for clue in final["scenario"]["clues"]
        )
        completed_page = client.get(
            f"/app/sessions/{session_id}/investigator/{investigator_id}"
        )
        assert 'name="action_text"' in completed_page.text
        completed_action, _ = _post_versioned(
            client,
            f"/app/sessions/{session_id}/investigator/{investigator_id}/action",
            session_id=session_id,
            data={"action_text": "我在结局前再次确认获救者的需要。"},
        )
        assert "done=action-submitted" in completed_action.headers["location"]
