from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.local_web_trust import local_trust_proof_cookie_name
from coc_runner.api.web_investigator_action_submit import (
    INVESTIGATOR_ACTION_SUBMIT_SCRIPT, render_action_submit_feedback,
)
from coc_runner.domain.models import ViewerRole
from tests.test_keeper_supervised_campaign_world_memory import _start_source, SOURCE_ID
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


@pytest.mark.parametrize("scenario", [
    "successful_receipt", "rejected_or_ambiguous", "receipt_scope", "network_failure",
    "timeout_and_single_flight", "interrupted_page", "other_forms_and_live_lock", "invalid_form_target",
    "edited_during_submission",
])
def test_action_submit_recovery_script(scenario: str) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Optional Node runtime unavailable for isolated JavaScript behavior tests")
    result = subprocess.run(
        [node, str(Path(__file__).parent / "js" / "investigator_action_submit.test.cjs")],
        input=json.dumps({"script": INVESTIGATOR_ACTION_SUBMIT_SCRIPT, "scenario": scenario}),
        capture_output=True, text=True, encoding="utf-8", timeout=15, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_feedback_link_is_read_only_scoped_escaped_and_does_not_contain_draft_text() -> None:
    html = render_action_submit_feedback('session/<script>"', 'player/?secret="')
    assert 'target="_blank" rel="noopener noreferrer"' in html
    assert "在新页核对当前行动（保留本页文字）" in html
    assert "关闭后不保留草稿" in html
    assert "<script>" not in html and "action_text=" not in html
    assert "session%2F%3Cscript%3E%22/investigator/player%2F%3Fsecret%3D%22" in html


def test_current_page_and_live_replacement_keep_progressive_submission_controls(client: TestClient) -> None:
    _start_source(client)
    path = f"/app/sessions/{SOURCE_ID}/investigator/investigator-1"
    before = client.app.state.session_service.snapshot_session(SOURCE_ID)
    for html in (client.get(path).text, client.get(path + "/live").json()["html"]):
        assert 'data-preserve-action-submit' in html and 'data-action-submit-feedback' in html
        assert f'href="{path}#investigator-turn-status"' in html
        assert f'method="post" action="{path}/action"' in html
        assert "localStorage" not in html and "sessionStorage" not in html
    page = client.get(path).text
    assert page.index("let checksRemaining = 720") < page.index("const attempted = new WeakSet()")
    assert client.app.state.session_service.snapshot_session(SOURCE_ID) == before


def test_expired_proof_rejects_once_and_a_fresh_get_does_not_resubmit(client: TestClient) -> None:
    _start_source(client)
    app = client.app
    path = f"/app/sessions/{SOURCE_ID}/investigator/investigator-1"
    with _network_client(app) as player:
        player.get(f"/app/sessions/{SOURCE_ID}/join")
        joined = player.post(f"/app/sessions/{SOURCE_ID}/join", headers={"origin": LOCAL_ORIGIN},
                             data={"code": app.state.session_role_access.code_for(SOURCE_ID, "investigator-1")},
                             follow_redirects=False)
        assert joined.status_code == 303
        assert player.get(path).status_code == 200
        proof = local_trust_proof_cookie_name(f"session:{SOURCE_ID}", origin=LOCAL_ORIGIN,
                                             namespace=app.state.local_cookie_namespace)
        matching = [cookie for cookie in player.cookies.jar if cookie.name == proof]
        assert len(matching) == 1
        player.cookies.delete(proof, domain=matching[0].domain, path=matching[0].path)
        before = app.state.session_service.snapshot_session(SOURCE_ID)
        form = {"action_text": "只向 Keeper 说明我的私密调查计划。", "private_action": "true",
                "expected_state_version": str(before["state_version"]), "keep_action_draft": "true"}
        rejected = player.post(path + "/action", headers={"origin": LOCAL_ORIGIN}, data=form, follow_redirects=False)
        assert rejected.status_code == 403
        assert form["action_text"] not in rejected.text
        assert app.state.session_service.snapshot_session(SOURCE_ID) == before
        assert player.get(path).status_code == 200
        assert app.state.session_service.snapshot_session(SOURCE_ID) == before
        saved = player.post(path + "/action", headers={"origin": LOCAL_ORIGIN, "x-coc-action-receipt": "1"},
                            data=form, follow_redirects=False)
        assert saved.status_code == 201 and saved.headers["cache-control"] == "no-store"
        receipt = saved.json()
        assert set(receipt) == {"saved", "session_id", "viewer_id", "receipt_action_id"}
        assert receipt["saved"] is True and receipt["session_id"] == SOURCE_ID
        assert receipt["viewer_id"] == "investigator-1" and form["action_text"] not in saved.text
        after = app.state.session_service.snapshot_session(SOURCE_ID)
        assert len(after["authoritative_actions"]) == len(before["authoritative_actions"]) + 1
        for _ in range(2):
            assert player.get(path, params={"demo_result": "action-submitted",
                                           "receipt_action_id": receipt["receipt_action_id"]}).status_code == 200
        assert app.state.session_service.snapshot_session(SOURCE_ID) == after
        duplicate = player.post(path + "/action", headers={"origin": LOCAL_ORIGIN, "x-coc-action-receipt": "1"},
                                data=form, follow_redirects=False)
        assert duplicate.status_code == 409
        assert app.state.session_service.snapshot_session(SOURCE_ID) == after
        peer = app.state.session_service.get_session_view(SOURCE_ID, viewer_id="investigator-2", viewer_role=ViewerRole.INVESTIGATOR)
        assert form["action_text"] not in peer.model_dump_json()


@pytest.mark.parametrize("attack", ["other-actor", "foreign-origin"])
def test_json_receipt_header_does_not_bypass_role_or_origin_checks(client: TestClient, attack: str) -> None:
    _start_source(client)
    app = client.app
    path = f"/app/sessions/{SOURCE_ID}/investigator/investigator-1"
    with _network_client(app) as player:
        player.get(f"/app/sessions/{SOURCE_ID}/join")
        assert player.post(f"/app/sessions/{SOURCE_ID}/join", headers={"origin": LOCAL_ORIGIN},
            data={"code": app.state.session_role_access.code_for(SOURCE_ID, "investigator-1")},
            follow_redirects=False).status_code == 303
        assert player.get(path).status_code == 200
        before = app.state.session_service.snapshot_session(SOURCE_ID)
        target = path.replace("investigator-1", "investigator-2") if attack == "other-actor" else path
        origin = "http://foreign.invalid" if attack == "foreign-origin" else LOCAL_ORIGIN
        rejected = player.post(target + "/action", headers={"origin": origin, "x-coc-action-receipt": "1"},
            data={"action_text": "不允许替别人行动或来自外部页面的提交。", "expected_state_version": before["state_version"]},
            follow_redirects=False)
        assert rejected.status_code == 403
        assert app.state.session_service.snapshot_session(SOURCE_ID) == before
