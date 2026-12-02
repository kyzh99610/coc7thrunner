from contextlib import ExitStack
from html import escape
from pathlib import Path

from fastapi.testclient import TestClient

from coc_runner.application.clue_share_workflow import pending_clue_share_requests
from tests.test_investigator_clue_sharing import PRIVATE_CLUE_ID, _start_session
from tests.test_investigator_navigation_and_recap import SECRET, _links
from tests.test_lan_investigator_access import ORIGIN, SESSION, SESSION_ID, sign_in, table
from tests.test_paused_turn_reentry import _role
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


NOTE = "只给指定队友转述，不交原件。<script>share-recheck-only</script>"
BASE = {"clue_id": PRIVATE_CLUE_ID, "share_target__investigator-2": "true",
        "scene_requests_explicit": "true", "share_note": NOTE, "expected_state_version": "1"}


def _protected_party(client: TestClient, stack: ExitStack) -> tuple[str, dict[str, TestClient]]:
    sid = _start_session(client)
    access = client.app.state.session_role_access
    assert access.is_protected(sid)
    roles = {}
    for role in ("keeper", "investigator-1", "investigator-2", "investigator-3"):
        member = stack.enter_context(_network_client(client.app))
        member.headers["origin"] = LOCAL_ORIGIN
        _role(member, sid, role, access.code_for(sid, role))
        roles[role] = member
    return sid, roles


def test_stale_share_preserves_only_a_private_no_store_recheck_until_manual_submit(
    client: TestClient,
) -> None:
    with ExitStack() as stack:
        sid, party = _protected_party(client, stack)
        path = f"/app/sessions/{sid}/investigator/investigator-1"
        source = party["investigator-1"]
        service = client.app.state.session_service
        before = service.repository.get(sid)
        retry = source.post(path + "/clue-share-requests", data=BASE, follow_redirects=False)
        assert retry.status_code == 409
        assert "不提交就不会创建分享请求" in retry.text
        assert escape(NOTE) in retry.text and NOTE not in retry.text
        assert 'name="expected_state_version" value="2"' in retry.text
        assert 'name="share_target__investigator-2" value="true" checked' in retry.text
        assert 'name="share_target__investigator-3" value="true" checked' not in retry.text
        assert not retry.headers.get("location") and retry.headers["cache-control"] == "no-store"
        assert retry.headers["referrer-policy"] == "same-origin"
        assert "Cookie" in retry.headers["vary"]
        assert not pending_clue_share_requests(service.repository.get(sid).authoritative_actions)
        assert service.repository.get(sid) == before
        assert "share-recheck-only" not in source.get(path).text
        assert "share-recheck-only" not in party["keeper"].get(f"/app/sessions/{sid}/keeper").text
        target = f"/app/sessions/{sid}/investigator/investigator-2"
        assert "夜班签名与潮痕" not in party["investigator-2"].get(target).text

        submitted = source.post(path + "/clue-share-requests", data=BASE | {"expected_state_version": "2"},
                                follow_redirects=False)
        assert submitted.status_code == 303 and "demo_result=clue-share-requested" in submitted.headers["location"]
        after = service.repository.get(sid)
        request, = pending_clue_share_requests(after.authoritative_actions)
        assert request.structured_action["share_note"] == NOTE
        assert after.scenario.clues == before.scenario.clues


def test_stale_share_does_not_restore_options_the_investigator_cannot_use(
    client: TestClient,
) -> None:
    with ExitStack() as stack:
        sid, party = _protected_party(client, stack)
        source, keeper = party["investigator-1"], party["keeper"]
        base = f"/app/sessions/{sid}"
        path = base + "/investigator/investigator-1/clue-share-requests"
        submitted = source.post(path, data=BASE | {"expected_state_version": "2"}, follow_redirects=False)
        assert "demo_result=clue-share-requested" in submitted.headers["location"]
        service = client.app.state.session_service
        pending = service.repository.get(sid)
        request, = pending_clue_share_requests(pending.authoritative_actions)
        decision = keeper.post(
            f"{base}/keeper/clue-share-requests/{request.action_id}/decision",
            data={"operator_id": pending.keeper_id, "expected_state_version": str(pending.state_version),
                  "decision": "approve"}, follow_redirects=False,
        )
        assert "demo_result=clue-share-approved" in decision.headers["location"]
        before = service.repository.get(sid)
        response = source.post(path, data=BASE | {
            "share_target__investigator-3": "true", "request_scene__not-known": "true",
        }, follow_redirects=False)
        assert response.status_code == 409 and "请重新勾选" in response.text
        assert 'name="share_target__investigator-2"' not in response.text
        assert 'name="share_target__investigator-3" value="true" checked' not in response.text
        assert "request_scene__not-known" not in response.text
        assert service.repository.get(sid) == before


def test_stale_recheck_of_an_unseen_clue_does_not_return_the_clue_or_echo_the_note(
    client: TestClient,
) -> None:
    with ExitStack() as stack:
        sid, party = _protected_party(client, stack)
        service = client.app.state.session_service
        before = service.repository.get(sid)
        owner_path = f"/app/sessions/{sid}/investigator/investigator-1/clue-share-requests"
        outsider_path = f"/app/sessions/{sid}/investigator/investigator-3/clue-share-requests"
        outsider = party["investigator-3"]
        denied = outsider.post(owner_path, data=BASE, follow_redirects=False)
        assert denied.status_code == 403 and "share-recheck-only" not in denied.text
        stale = outsider.post(outsider_path, data=BASE, follow_redirects=False)
        assert stale.status_code == 409
        assert "夜班签名与潮痕" not in stale.text and "share-recheck-only" not in stale.text
        assert 'name="share_target__investigator-2"' not in stale.text
        assert service.repository.get(sid) == before


def test_lan_recheck_only_links_to_the_current_investigator_and_does_not_relax_origin(
    table: tuple[TestClient, TestClient, Path],
) -> None:
    keeper, guest, _ = table
    assert sign_in(keeper, guest, "investigator-1").status_code == 303
    service = keeper.app.state.session_service
    before = service.repository.get(SESSION_ID)
    clue = next(clue for clue in before.scenario.clues if clue.title == "调查员1专属证据")
    own = SESSION + "/investigator/investigator-1"
    endpoint = own + "/clue-share-requests"
    attempt = BASE | {"clue_id": clue.clue_id, "expected_state_version": str(before.state_version - 1)}
    retry = guest.post(endpoint, headers={"origin": ORIGIN}, data=attempt, follow_redirects=False)
    assert retry.status_code == 409 and escape(NOTE) in retry.text
    assert retry.headers["referrer-policy"] == "same-origin"
    assert SECRET not in retry.text and "只能告知调查员2的证据内容" not in retry.text
    assert own in _links(retry.text)
    assert all(href in {"/app/sessions", SESSION + "/join"} or href.startswith(own)
               for href in _links(retry.text))

    fresh = attempt | {"expected_state_version": str(before.state_version)}
    denied = guest.post(endpoint, headers={"origin": "null"}, data=fresh, follow_redirects=False)
    assert denied.status_code == 403 and "share-recheck-only" not in denied.text
    assert service.repository.get(SESSION_ID) == before

    accepted = guest.post(endpoint, headers={"origin": ORIGIN}, data=fresh, follow_redirects=False)
    assert accepted.status_code == 303 and "demo_result=clue-share-requested" in accepted.headers["location"]
    after = service.repository.get(SESSION_ID)
    assert len(pending_clue_share_requests(after.authoritative_actions)) == 1
    assert after.scenario.clues == before.scenario.clues
