from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.web_keeper_review_receipt import saved_review_receipt
from coc_runner.config import Settings
from coc_runner.domain.models import KPDraftRequest, ManualActionRequest, VisibilityScope
from coc_runner.main import create_app
from tests.test_keeper_current_turn_guidance import start
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


FINAL = "人工最终版：证人仅确认午夜听见脚步，来源仍需调查。"
NOTES = "主持人私密审阅说明_RECEIPT"


def draft(client: TestClient, sid: str, **values: object) -> str:
    return client.app.state.session_service.submit_kp_draft(sid, KPDraftRequest(
        prompt="固定测试，不调用模型", draft_text="尚未获批的原始草稿_RECEIPT", **values,
    )).draft_action.draft_id


def review(client: TestClient, sid: str, did: str, decision: str = "edit", **values: object):
    snapshot = client.app.state.session_service.snapshot_session(sid)
    return client.post(f"/app/sessions/{sid}/draft-actions/{did}/review", data={
        "reviewer_id": snapshot["keeper_id"], "decision": decision, "final_text": FINAL,
        "editor_notes": NOTES, "expected_state_version": snapshot["state_version"],
        "keep_review_draft": "true", "review_context_confirmed": "true", **values,
    }, follow_redirects=False)


def receipt_panel(html: str) -> str:
    return html.split('id="review-decision-feedback"', 1)[1].split(
        '<section class="post-review-next-step">', 1,
    )[0]


@pytest.mark.parametrize("template", ["fog_harbor_bells", "whispering_guesthouse", "midnight_archive", "blackout_clinic"])
@pytest.mark.parametrize("decision", ["approve", "edit", "reject"])
def test_all_modules_redirect_to_persisted_readonly_review(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, template: str, decision: str,
) -> None:
    sid = start(client, template)
    did = draft(client, sid, visibility_scope=VisibilityScope.PUBLIC)
    original = "尚未获批的原始草稿_RECEIPT"
    response = review(client, sid, did, decision, final_text=original if decision == "approve" else FINAL)
    assert response.status_code == 303
    assert response.headers["cache-control"] == "no-store"
    location = response.headers["location"]
    parsed = urlsplit(location)
    query = parse_qs(parsed.query)
    assert parsed.path == f"/app/sessions/{sid}/keeper"
    assert parsed.fragment == "review-decision-feedback"
    assert set(query) == {"demo_result", "receipt_review_audit_id"}
    assert FINAL not in location and NOTES not in location
    service = client.app.state.session_service
    after = service.snapshot_session(sid)
    assert len(after["reviewed_actions"]) == (0 if decision == "reject" else 1)
    assert len(after["authoritative_actions"]) == (0 if decision == "reject" else 1)
    db = Path(client.app.state.settings.db_url.removeprefix("sqlite:///"))
    before_hash = sha256(db.read_bytes()).hexdigest()
    monkeypatch.setattr(service, "review_draft_action", lambda *a, **k: pytest.fail("GET attempted review"))
    for _ in range(3):
        page = client.get(location)
        assert page.status_code == 200 and page.request.method == "GET"
        panel = receipt_panel(page.text)
        assert "刷新不会再次审稿" in panel and NOTES in panel
        assert f'decision：<code>{decision}</code>' in page.text
        assert f'state version：<span class="mono">{after["state_version"]}</span>' in page.text
        if decision == "edit":
            assert FINAL in panel and original not in panel
        if decision == "reject":
            assert "草稿已退回" in panel and FINAL not in panel and original not in panel
        assert service.snapshot_session(sid) == after
    assert sha256(db.read_bytes()).hexdigest() == before_hash


def test_saved_decision_survives_later_work_and_application_restart(client: TestClient) -> None:
    sid = start(client)
    did = draft(client, sid)
    response = review(client, sid, did)
    location = response.headers["location"]
    service = client.app.state.session_service
    saved_version = service.snapshot_session(sid)["state_version"]
    service.submit_manual_action(sid, ManualActionRequest(
        operator_id=service.snapshot_session(sid)["keeper_id"], action_text="之后发生的新事件。",
    ))
    draft(client, sid)
    before = service.snapshot_session(sid)
    with TestClient(create_app(Settings(db_url=client.app.state.settings.db_url))) as restarted:
        page = restarted.get(location)
        assert "刷新不会再次审稿" in page.text and FINAL in receipt_panel(page.text)
        assert "审查 1 条待审草稿" in page.text
        assert f'state version：<span class="mono">{saved_version}</span>' in page.text
        assert restarted.app.state.session_service.snapshot_session(sid) == before


@pytest.mark.parametrize("decision", ["edit", "reject"])
def test_rollback_and_new_review_never_revive_old_receipt(client: TestClient, decision: str) -> None:
    sid = start(client)
    did = draft(client, sid)
    service = client.app.state.session_service
    pending_version = service.snapshot_session(sid)["state_version"]
    old = review(client, sid, did, decision).headers["location"]
    rolled = client.post(f"/sessions/{sid}/rollback", json={"target_version": pending_version})
    assert rolled.status_code == 200
    before = service.snapshot_session(sid)
    page = client.get(old)
    assert "这条审稿回执已不在当前有效记录中" in page.text
    assert "刷新不会再次审稿" not in page.text
    assert service.snapshot_session(sid) == before
    fresh = review(client, sid, did, decision).headers["location"]
    assert fresh != old
    assert "这条审稿回执已不在当前有效记录中" in client.get(old).text
    assert "刷新不会再次审稿" in client.get(fresh).text


def test_forged_missing_wrong_session_and_oversized_receipts_are_readonly(client: TestClient) -> None:
    sid = start(client)
    did = draft(client, sid)
    location = review(client, sid, did).headers["location"]
    service = client.app.state.session_service
    before = service.snapshot_session(sid)
    for query in ("demo_result=review-approved", "demo_result=review-rejected&receipt_review_audit_id=made-up",
                  "demo_result=review-edited&receipt_review_audit_id=%3Cscript%3E"):
        page = client.get(f"/app/sessions/{sid}/keeper?{query}")
        assert page.status_code == 200
        assert "刷新不会再次审稿" not in page.text
        assert 'data-review-receipt-final' not in page.text
    oversized = client.get(f"/app/sessions/{sid}/keeper?receipt_review_audit_id=" + "a" * 97)
    assert oversized.status_code == 422
    other = start(client, "blackout_clinic")
    page = client.get(location.replace(f"/{sid}/", f"/{other}/"))
    assert "这条审稿回执已不在当前有效记录中" in page.text
    assert FINAL not in page.text and NOTES not in page.text
    assert service.snapshot_session(sid) == before


def test_receipt_uses_saved_decision_not_url_hint_and_escapes_text(client: TestClient) -> None:
    sid = start(client)
    attack = '<img src=x onerror="alert(1)"><script>bad()</script>'
    location = review(client, sid, draft(client, sid), final_text=attack, editor_notes=attack).headers["location"]
    page = client.get(location.replace("review-edited", "review-rejected").split("#", 1)[0] + "&decision=approve")
    assert "decision：<code>edit</code>" in page.text
    assert "修改后的文本已采纳" in page.text
    assert "&lt;img" in receipt_panel(page.text)
    assert '<img src=x' not in page.text and '<script>bad()' not in page.text


@pytest.mark.parametrize("decision", ["manual_override", "regenerate"])
def test_legacy_review_decisions_also_return_saved_receipts(client: TestClient, decision: str) -> None:
    sid = start(client)
    response = review(client, sid, draft(client, sid), decision)
    assert response.status_code == 303
    before = client.app.state.session_service.snapshot_session(sid)
    page = client.get(response.headers["location"])
    assert page.status_code == 200 and "刷新不会再次审稿" in page.text
    if decision == "regenerate":
        assert "替代草稿已保存，尚待审查" in page.text
        assert 'data-review-receipt-final' not in page.text
        assert len(before["reviewed_actions"]) == 0
    else:
        assert FINAL in receipt_panel(page.text)
    assert client.app.state.session_service.snapshot_session(sid) == before


def test_private_review_receipt_requires_keeper_and_preserves_audience(client: TestClient) -> None:
    sid = start(client)
    location = review(client, sid, draft(client, sid, visibility_scope=VisibilityScope.KP_ONLY)).headers["location"]
    before = client.app.state.session_service.snapshot_session(sid)
    with _network_client(client.app) as player:
        player.get("/app/sessions")
        player.post("/app/join", data={
            "code": client.app.state.session_role_access.code_for(sid, "investigator-1"),
        }, headers={"Origin": LOCAL_ORIGIN})
        denied = player.get(location)
        assert denied.status_code == 403 and FINAL not in denied.text and NOTES not in denied.text
        for route in ("investigator/investigator-1", "investigator/investigator-1/recap"):
            page = player.get(f"/app/sessions/{sid}/{route}")
            assert page.status_code == 200
            assert FINAL not in page.text and NOTES not in page.text
    assert client.app.state.session_service.snapshot_session(sid) == before


@pytest.mark.parametrize("mutation", ["no_action", "invalid_action", "wrong_text", "wrong_scope", "wrong_link", "wrong_review"])
def test_inconsistent_record_chain_cannot_claim_success(client: TestClient, mutation: str) -> None:
    sid = start(client)
    response = review(client, sid, draft(client, sid))
    audit_id = parse_qs(urlsplit(response.headers["location"]).query)["receipt_review_audit_id"][0]
    saved = client.app.state.session_service.repository.get(sid).model_copy(deep=True)
    action = saved.authoritative_actions[-1]
    if mutation == "no_action":
        saved.authoritative_actions = []
    elif mutation == "invalid_action":
        action.invalidated_by_rollback_version = saved.state_version + 1
    elif mutation == "wrong_text":
        action.text = "不同正文"
    elif mutation == "wrong_scope":
        action.visibility_scope = VisibilityScope.PUBLIC
    elif mutation == "wrong_link":
        action.review_id = "unrelated"
    elif mutation == "wrong_review":
        saved.reviewed_actions[-1].invalidated_by_rollback_version = saved.state_version + 1
    assert saved_review_receipt(saved, audit_id) is None
