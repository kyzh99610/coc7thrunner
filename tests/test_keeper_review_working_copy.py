from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.web_keeper_review_copy import (
    KEEPER_REVIEW_COPY_SCRIPT, KeeperReviewWorkingCopy, render_keeper_review_working_copy,
)
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import KPDraftRequest, ManualActionRequest, ReviewDraftRequest, VisibilityScope
from tests.test_keeper_supervised_campaign_world_memory import _start_source, SOURCE_ID, KEEPER_ID
from tests.test_web_session_role_access import _network_client, LOCAL_ORIGIN


def _draft(client: TestClient, *, text: str = "证人只确认在午夜听见钟声。") -> str:
    _start_source(client, participant_count=4)
    return client.app.state.session_service.submit_kp_draft(SOURCE_ID, KPDraftRequest(
        prompt="核对证言，不能替玩家决定。", draft_text=text,
        visibility_scope=VisibilityScope.PUBLIC,
    )).draft_action.draft_id


def _post(client: TestClient, draft_id: str, **values):
    version = client.app.state.session_service.snapshot_session(SOURCE_ID)["state_version"]
    data = {
        "reviewer_id": KEEPER_ID, "decision": "edit", "final_text": "人工改写：证人记不清第二次钟声。",
        "editor_notes": "Keeper 审阅说明，不是玩家证言。", "expected_state_version": str(version),
        "keep_review_draft": "true", "review_context_confirmed": "true", **values,
    }
    return client.post(f"/app/sessions/{SOURCE_ID}/draft-actions/{draft_id}/review", data=data, follow_redirects=False)


def test_stale_edit_retained_readonly_then_explicit_edit_finalizes_once(client: TestClient) -> None:
    draft_id = _draft(client)
    service = client.app.state.session_service
    old = service.snapshot_session(SOURCE_ID)["state_version"]
    service.submit_manual_action(SOURCE_ID, ManualActionRequest(
        operator_id=KEEPER_ID, action_text="新的调查员回应已经到达。", expected_state_version=old,
    ))
    before = service.snapshot_session(SOURCE_ID)
    response = _post(client, draft_id, expected_state_version=str(old))
    assert response.status_code in {400, 409}
    assert "桌面状态已更新，审稿未执行" in response.text
    assert "<h2>审稿未执行</h2>" in response.text
    assert "未提交的审稿文字已保留" in response.text
    assert 'readonly data-review-copy-text>人工改写：证人记不清第二次钟声。' in response.text
    assert 'readonly data-review-copy-notes>Keeper 审阅说明，不是玩家证言。' in response.text
    assert "新的调查员回应已经到达。" in response.text
    assert 'required>证人只确认在午夜听见钟声。</textarea>' in response.text
    assert 'name="expected_state_version" value="' + str(before["state_version"]) + '"' in response.text
    assert 'name="review_context_confirmed" value="true" required' in response.text
    assert 'name="review_context_confirmed" value="true" checked' not in response.text
    assert service.snapshot_session(SOURCE_ID) == before
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["referrer-policy"] == "same-origin"
    assert "人工改写：证人记不清第二次钟声。" not in client.get(
        f"/app/sessions/{SOURCE_ID}/investigator/investigator-1"
    ).text
    assert _post(client, draft_id).status_code == 303
    approved = service.snapshot_session(SOURCE_ID)
    assert approved["reviewed_actions"][-1]["final_text"] == "人工改写：证人记不清第二次钟声。"
    assert approved["draft_actions"][-1]["draft_text"] == "证人只确认在午夜听见钟声。"
    assert approved["reviewed_actions"][-1]["decision"]["editor_notes"] == "Keeper 审阅说明，不是玩家证言。"
    public = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1").text
    assert "人工改写：证人记不清第二次钟声。" in public
    assert "Keeper 审阅说明，不是玩家证言。" not in public
    duplicate = _post(client, draft_id)
    assert duplicate.status_code == 400
    # A discarded/closed target cannot fill a different pending draft.
    section = duplicate.text.split('id="keeper-review-working-copy"', 1)[1].split("</section>", 1)[0]
    assert "data-review-copy-restore" not in section
    assert service.snapshot_session(SOURCE_ID) == approved


@pytest.mark.parametrize("values, message", [
    ({"decision": "approve"}, "正文已修改"),
    ({"review_context_confirmed": "false"}, "请先确认已核对"),
    ({"expected_state_version": ""}, "未提交的审稿文字已保留"),
    ({"editor_notes": "长" * 1201}, "未提交的审稿文字已保留"),
    ({"final_text": "长" * 4001}, "未提交的审稿文字已保留"),
    ({"decision": "not-a-decision"}, "未提交的审稿文字已保留"),
    ({"final_text": "   "}, "修改后的正文不能为空"),
])
def test_refused_ui_submission_never_writes_and_preserves_text(client: TestClient, values: dict, message: str) -> None:
    draft_id = _draft(client)
    before = client.app.state.session_service.snapshot_session(SOURCE_ID)
    response = _post(client, draft_id, **values)
    assert response.status_code in {400, 409, 422}
    assert message in response.text
    assert client.app.state.session_service.snapshot_session(SOURCE_ID) == before


def test_original_approval_and_explicit_rejection_keep_existing_semantics(client: TestClient) -> None:
    draft_id = _draft(client)
    assert _post(client, draft_id, final_text="证人只确认在午夜听见钟声。", decision="approve").status_code == 303
    service = client.app.state.session_service
    another = service.submit_kp_draft(SOURCE_ID, KPDraftRequest(
        prompt="test", draft_text="另一份公开草稿", visibility_scope=VisibilityScope.PUBLIC,
    )).draft_action.draft_id
    assert _post(client, another, decision="reject").status_code == 303
    after = service.snapshot_session(SOURCE_ID)
    assert len(after["reviewed_actions"]) == 1
    assert after["draft_actions"][-1]["review_status"] == "rejected"


def test_closed_target_keeps_copy_without_retargeting_another_draft(client: TestClient) -> None:
    draft_id = _draft(client)
    service = client.app.state.session_service
    service.review_draft_action(SOURCE_ID, draft_id, ReviewDraftRequest(reviewer_id=KEEPER_ID, decision="reject"))
    other = service.submit_kp_draft(SOURCE_ID, KPDraftRequest(prompt="test", draft_text="其他草稿")).draft_action.draft_id
    before = service.snapshot_session(SOURCE_ID)
    response = _post(client, draft_id)
    assert response.status_code == 400
    section = response.text.split('id="keeper-review-working-copy"', 1)[1].split("</section>", 1)[0]
    assert "不能填回其他草稿" in section and "data-review-copy-restore" not in section
    assert f'data-draft-id="{other}"' in response.text
    assert service.snapshot_session(SOURCE_ID) == before


@pytest.mark.parametrize("closed", [False, True])
def test_explicit_refresh_carries_review_text_without_making_a_decision(client: TestClient, closed: bool) -> None:
    draft_id = _draft(client)
    service = client.app.state.session_service
    old = service.snapshot_session(SOURCE_ID)["state_version"]
    service.submit_manual_action(SOURCE_ID, ManualActionRequest(
        operator_id=KEEPER_ID, action_text="另一处调查员刚提交了新的观察。", expected_state_version=old,
    ))
    if closed:
        service.review_draft_action(SOURCE_ID, draft_id, ReviewDraftRequest(reviewer_id=KEEPER_ID, decision="reject"))
        service.submit_kp_draft(SOURCE_ID, KPDraftRequest(prompt="test", draft_text="另一份仍待审的草稿"))
    before = service.snapshot_session(SOURCE_ID)
    response = _post(client, draft_id, decision="refresh-copy", expected_state_version=str(old),
                     review_context_confirmed="", audience_expansion_confirmed="true")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store" and response.headers["referrer-policy"] == "same-origin"
    assert "已打开最新桌面。没有执行审稿，也没有发布文字。" in response.text
    assert "另一处调查员刚提交了新的观察。" in response.text
    section = response.text.split('id="keeper-review-working-copy"', 1)[1].split('</section>', 1)[0]
    assert f'data-draft-id="{draft_id}"' in section
    assert 'readonly data-review-copy-text>人工改写：证人记不清第二次钟声。' in section
    assert 'readonly data-review-copy-notes>Keeper 审阅说明，不是玩家证言。' in section
    assert ('data-review-copy-restore' in section) is not closed
    assert 'name="review_context_confirmed" value="true" checked' not in response.text
    assert 'name="audience_expansion_confirmed" value="true" checked' not in response.text
    assert service.snapshot_session(SOURCE_ID) == before


@pytest.mark.parametrize(("case", "status"), [("wrong_keeper", 403), ("unknown_draft", 404), ("oversized", 400)])
def test_refresh_refuses_invalid_scope_or_unbounded_copy(client: TestClient, case: str, status: int) -> None:
    draft_id = _draft(client)
    service = client.app.state.session_service
    before = service.snapshot_session(SOURCE_ID)
    changes = {"wrong_keeper": {"reviewer_id": "wrong"}, "unknown_draft": {},
               "oversized": {"editor_notes": "x" * 4097}}[case]
    response = _post(client, "missing-draft" if case == "unknown_draft" else draft_id,
                     decision="refresh-copy", final_text="这段未提交的文字不回显", **changes)
    assert response.status_code == status
    assert 'id="keeper-review-working-copy"' not in response.text
    assert "这段未提交的文字不回显" not in response.text
    assert service.snapshot_session(SOURCE_ID) == before


def test_html_escaping_and_oversize_retention_boundary(client: TestClient) -> None:
    draft_id = _draft(client)
    attack = '</textarea><img src=x onerror="alert(1)"><script>alert(1)</script>'
    response = _post(client, draft_id, review_context_confirmed="false", final_text=attack, editor_notes=attack)
    assert "&lt;img" in response.text and "<img src=x" not in response.text
    assert "<script>alert(1)</script>" not in response.text
    oversized = _post(client, draft_id, final_text="x" * 16385)
    assert oversized.status_code == 400
    assert "输入超出副本保留上限" in oversized.text
    assert "<h2>审稿未执行</h2>" in oversized.text
    assert "<h2>操作已提交</h2>" not in oversized.text
    assert 'id="keeper-review-working-copy"' not in _post(client, draft_id, editor_notes="x" * 4097).text


def test_working_copy_is_page_only_and_single_draft_scoped() -> None:
    copy = KeeperReviewWorkingCopy("draft-a", "编辑正文", "审阅说明")
    html = render_keeper_review_working_copy(copy, pending_draft_ids={"draft-a"})
    assert "data-review-copy-restore" in html
    assert "data-review-copy-restore" not in render_keeper_review_working_copy(copy, pending_draft_ids={"draft-b"})
    assert render_keeper_review_working_copy(None, pending_draft_ids=set()) == ""
    assert "localStorage" not in KEEPER_REVIEW_COPY_SCRIPT and "sessionStorage" not in KEEPER_REVIEW_COPY_SCRIPT
    assert "fetch(" not in KEEPER_REVIEW_COPY_SCRIPT


def test_specific_review_conflict_reason_is_not_masked_as_revision_conflict(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    draft_id = _draft(client)
    service = client.app.state.session_service
    before = service.snapshot_session(SOURCE_ID)

    def refuse(*args, **kwargs):
        raise ConflictError("草稿来源已经失效，请重新核对原行动。")

    monkeypatch.setattr(service, "review_draft_action", refuse)
    response = _post(client, draft_id)
    assert response.status_code == 409
    assert "草稿来源已经失效，请重新核对原行动。" in response.text
    assert "桌面状态已更新，审稿未执行" not in response.text
    assert "未提交的审稿文字已保留" in response.text
    assert service.snapshot_session(SOURCE_ID) == before


def test_real_network_role_and_origin_rejection_never_returns_keeper_copy(client: TestClient) -> None:
    draft_id = _draft(client, text="Keeper-only 草稿哨兵")
    before = client.app.state.session_service.snapshot_session(SOURCE_ID)
    access = client.app.state.session_role_access
    path = f"/app/sessions/{SOURCE_ID}/draft-actions/{draft_id}/review"
    with _network_client(client.app) as player:
        player.get(f"/app/sessions/{SOURCE_ID}/join")
        assert player.post(f"/app/sessions/{SOURCE_ID}/join", data={"code": access.code_for(SOURCE_ID, "investigator-1")},
                           headers={"origin": LOCAL_ORIGIN}).status_code == 200
        for decision in ("edit", "refresh-copy"):
            for headers in [{"origin": LOCAL_ORIGIN}, {"origin": "https://evil.example"}, {"origin": "null"}]:
                response = player.post(path, data={"decision": decision, "keep_review_draft": "true",
                                                  "final_text": "不应回显到调查员页面"}, headers=headers)
                assert response.status_code == 403
                assert "Keeper-only 草稿哨兵" not in response.text
                assert "不应回显到调查员页面" not in response.text
    assert client.app.state.session_service.snapshot_session(SOURCE_ID) == before


def test_authenticated_network_conflict_page_can_be_explicitly_resubmitted(client: TestClient) -> None:
    draft_id = _draft(client)
    service = client.app.state.session_service
    old = service.snapshot_session(SOURCE_ID)["state_version"]
    service.submit_manual_action(SOURCE_ID, ManualActionRequest(
        operator_id=KEEPER_ID, action_text="第二个窗口记录了新的场景观察。", expected_state_version=old,
    ))
    before = service.snapshot_session(SOURCE_ID)
    data = {
        "reviewer_id": KEEPER_ID, "decision": "edit", "final_text": "网络审阅后的公开正文",
        "editor_notes": "网络审阅的私密说明", "expected_state_version": str(old),
        "keep_review_draft": "true", "review_context_confirmed": "true",
    }
    with _network_client(client.app) as keeper:
        keeper.get(f"/app/sessions/{SOURCE_ID}/join")
        assert keeper.post(f"/app/sessions/{SOURCE_ID}/join", data={
            "code": client.app.state.session_role_access.code_for(SOURCE_ID, "keeper"),
        }, headers={"origin": LOCAL_ORIGIN}).status_code == 200
        response = keeper.post(f"/app/sessions/{SOURCE_ID}/draft-actions/{draft_id}/review", data=data,
                               headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert response.status_code == 409
        assert response.headers["referrer-policy"] == "same-origin"
        assert "未提交的审稿文字已保留" in response.text
        assert service.snapshot_session(SOURCE_ID) == before
        data["expected_state_version"] = str(before["state_version"])
        response = keeper.post(f"/app/sessions/{SOURCE_ID}/draft-actions/{draft_id}/review", data=data,
                               headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert response.status_code == 303
    after = service.snapshot_session(SOURCE_ID)
    assert after["state_version"] == before["state_version"] + 1
    assert len(after["reviewed_actions"]) == 1
    assert after["reviewed_actions"][0]["final_text"] == data["final_text"]


def test_non_demo_ui_also_requires_revision_and_preserves_failed_edit(client: TestClient) -> None:
    from tests.test_keeper_dashboard_ui import _start_keeper_dashboard_session, _advance_keeper_dashboard_session
    session_id = _start_keeper_dashboard_session(client)
    _advance_keeper_dashboard_session(client, session_id)
    service = client.app.state.session_service
    before = service.snapshot_session(session_id)
    draft = next(item for item in before["draft_actions"] if item["review_status"] == "pending")
    response = client.post(f"/app/sessions/{session_id}/draft-actions/{draft['draft_id']}/review", data={
        "reviewer_id": before["keeper_id"], "decision": "edit", "keep_review_draft": "true",
        "review_context_confirmed": "true", "final_text": "非 demo 编辑保留哨兵",
    })
    assert response.status_code == 400
    assert "审稿页面缺少版本" in response.text
    assert "非 demo 编辑保留哨兵" in response.text
    assert service.snapshot_session(session_id) == before


@pytest.mark.parametrize("scenario", ["restore", "audience", "approve", "other_edits", "navigation", "back", "canceled_navigation", "blocked_propagation", "refresh_copy"])
def test_shipped_review_script_behavior(scenario: str) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Optional Node runtime unavailable for JavaScript behavior tests")
    result = subprocess.run([node, str(Path(__file__).parent / "js" / "keeper_review_copy.test.cjs")],
                            input=json.dumps({"script": KEEPER_REVIEW_COPY_SCRIPT, "scenario": scenario}),
                            capture_output=True, text=True, encoding="utf-8", timeout=15, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
