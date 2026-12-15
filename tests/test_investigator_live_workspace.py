from __future__ import annotations

from copy import copy
from contextlib import contextmanager
from pathlib import Path
import json
import re
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.local_web_trust import session_role_cookie_name
from coc_runner.domain.models import (
    PlayerActionRequest, ManualActionRequest, VisibilityScope,
    UpdateSessionLifecycleRequest, SessionStatus, RollbackRequest,
)
from coc_runner.domain.investigator_notebook import InvestigatorNotebookRequest
from tests.test_keeper_supervised_campaign_world_memory import _start_source, SOURCE_ID, KEEPER_ID
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


@pytest.mark.parametrize("scenario", [
    "dirty", "focus_and_clean", "recovered_post", "parameters_and_pause",
    "authorization_and_invalid_scope", "stored_save_unreadable", "foreground_single_flight", "bounded",
    "saved_receipt_selector",
    "invisible_prompt", "visible_revision_validation", "scoped_receipt_selector",
    "private_action_retention",
    "private_travel_retention",
    "comparison_retention",
    "new_travel_destination_review", "new_travel_destination_conflicts",
    "peer_declarations_keep_draft_submittable", "meaningful_changes_still_block_declaration",
    "peer_declarations_reconnect",
    "detached_form_action",
    "preselected_archive_reference",
])
def test_shipped_live_script_behavior(scenario: str) -> None:
    from coc_runner.api.web_investigator_live import INVESTIGATOR_LIVE_SCRIPT

    node = shutil.which("node")
    if node is None:
        pytest.skip("Optional Node runtime unavailable for isolated JavaScript behavior tests")
    result = subprocess.run(
        [node, str(Path(__file__).parent / "js" / "investigator_live.test.cjs")],
        input=json.dumps({"script": INVESTIGATOR_LIVE_SCRIPT, "scenario": scenario}),
        capture_output=True, text=True, encoding="utf-8", timeout=15, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _url(actor: str = "investigator-1") -> str:
    return f"/app/sessions/{SOURCE_ID}/investigator/{actor}/live"


@contextmanager
def _role(client: TestClient, role: str):
    key = session_role_cookie_name(SOURCE_ID)
    old = [copy(cookie) for cookie in client.cookies.jar if cookie.name == key]
    if old:
        del client.cookies[key]
    access = client.app.state.session_role_access
    client.cookies.set(key, f"{role}.{access.code_for(SOURCE_ID, role)}", domain="testserver.local")
    try:
        yield
    finally:
        if any(cookie.name == key for cookie in client.cookies.jar):
            del client.cookies[key]
        for cookie in old:
            client.cookies.jar.set_cookie(cookie)


def _get(client: TestClient, actor: str = "investigator-1", **kwargs):
    with _role(client, actor):
        return client.get(_url(actor), **kwargs)


def _declaration_form(client: TestClient, sid: str, actor: str, *, demo: bool) -> dict[str, str]:
    html = client.get(f"/app/sessions/{sid}/investigator/{actor}").text
    form = re.search(r'<form[^>]*data-preserve-action-submit[^>]*>(.*?)</form>', html, re.DOTALL)
    assert form is not None
    fields = dict(re.findall(r'<input type="hidden" name="([a-z_]+)" value="([^"]*)"', form.group(1)))
    assert "expected_state_version" in fields and "expected_player_turn_token" in fields
    assert ("expected_demo_round_token" in fields) is demo
    return fields


def _initial_declaration_form(client: TestClient, demo: bool) -> tuple[str, dict[str, str]]:
    if demo:
        sid = _start_source(client, participant_count=4)
    else:
        from tests.test_keeper_supervised_player_turn import _start_session
        sid = _start_session(client, participant_count=4)
    return sid, _declaration_form(client, sid, "investigator-1", demo=demo)


@pytest.mark.parametrize("demo", [False, True])
def test_four_player_original_form_survives_peer_declarations_without_rewriting_it(client: TestClient, demo: bool) -> None:
    sid, fields = _initial_declaration_form(client, demo)
    service = client.app.state.session_service
    before = service.snapshot_session(sid)
    original_forms = {actor: _declaration_form(client, sid, actor, demo=demo)
                      for actor in ("investigator-2", "investigator-3", "investigator-4")}
    for actor, peer_fields in original_forms.items():
        response = client.post(f"/app/sessions/{sid}/investigator/{actor}/action",
            headers={"X-CoC-Action-Receipt": "1"},
            data=peer_fields | {"action_text": f"{actor} 先说明自己的调查意图，不决定其他人的行动。"},
            follow_redirects=False)
        assert response.status_code == 201
    changed = client.get(f"/app/sessions/{sid}/investigator/investigator-1/live",
                         params={"since": fields["expected_state_version"]}).json()
    assert changed["changed"] is True
    for name in ("expected_player_turn_token", "expected_demo_round_token"):
        if name in fields:
            assert f'name="{name}" value="{fields[name]}"' in changed["html"]
    own = fields | {"action_text": "我保留自己的私密调查计划，稍后再决定是否向同伴说明。", "private_action": "true"}
    response = client.post(f"/app/sessions/{sid}/investigator/investigator-1/action",
                           headers={"X-CoC-Action-Receipt": "1"}, data=own, follow_redirects=False)
    assert response.status_code == 201
    after = service.snapshot_session(sid)
    assert after["state_version"] == before["state_version"] + 4
    for name in ("character_states", "canonical_state", "current_scene", "progress_state"):
        assert after[name] == before[name]
    duplicate = client.post(f"/app/sessions/{sid}/investigator/investigator-1/action",
                           headers={"X-CoC-Action-Receipt": "1"}, data=own, follow_redirects=False)
    assert duplicate.status_code == 409 and service.snapshot_session(sid) == after
    for actor in ("investigator-2", "investigator-3", "investigator-4"):
        assert own["action_text"] not in client.get(f"/app/sessions/{sid}/investigator/{actor}/live").text


@pytest.mark.parametrize("demo", [False, True])
@pytest.mark.parametrize("change", ["pause", "attendance", "own_declaration"])
def test_original_form_still_rejects_changed_authority_or_already_submitted_actor(
    client: TestClient, demo: bool, change: str,
) -> None:
    from coc_runner.domain.models import KeeperParticipantAttendanceRequest

    sid, fields = _initial_declaration_form(client, demo)
    service = client.app.state.session_service
    snapshot = service.snapshot_session(sid)
    if change == "pause":
        service.update_keeper_session_lifecycle(sid, UpdateSessionLifecycleRequest(
            operator_id=snapshot["keeper_id"], target_status=SessionStatus.PAUSED,
            expected_state_version=snapshot["state_version"],
        ))
    elif change == "attendance":
        service.update_keeper_participant_attendance(sid, KeeperParticipantAttendanceRequest(
            operator_id=snapshot["keeper_id"], actor_id="investigator-1", status="absent",
            absence_reason="仅本人和 Keeper 可见的离席原因", expected_state_version=snapshot["state_version"],
        ))
    else:
        assert client.post(f"/app/sessions/{sid}/investigator/investigator-1/action",
            headers={"X-CoC-Action-Receipt": "1"}, data=fields | {"action_text": "已在另一标签页提交的行动。"},
            follow_redirects=False).status_code == 201
    before = service.snapshot_session(sid)
    response = client.post(f"/app/sessions/{sid}/investigator/investigator-1/action",
        headers={"X-CoC-Action-Receipt": "1"}, data=fields | {"action_text": "不应从旧表单执行的重复或失效意图。"},
        follow_redirects=False)
    assert response.status_code == 409
    assert service.snapshot_session(sid) == before


@pytest.mark.parametrize("players", [1, 2, 3, 4])
def test_live_poll_is_scoped_readonly_and_does_not_write(client: TestClient, players: int) -> None:
    _start_source(client, participant_count=players)
    service = client.app.state.session_service
    before = service.snapshot_session(SOURCE_ID)
    response = _get(client)
    assert response.status_code == 200
    data = response.json()
    assert data["read_only"] is True and data["changed"] is True
    assert data["viewer_id"] == "investigator-1" and data["session_id"] == SOURCE_ID
    assert data["state_version"] == before["state_version"]
    assert 'id="investigator-live-reading"' in data["html"]
    assert 'id="investigator-first-turn-surface"' in data["html"]
    assert 'id="investigator-live-workspace"' in data["html"]
    assert "<script" not in data["html"] and "http://" not in data["html"]
    assert response.headers["cache-control"] == "no-store" and response.headers["vary"] == "Cookie"
    repeat = _get(client, params={"since": data["state_version"]})
    assert repeat.json() == {key: value for key, value in data.items() if key != "html"} | {"changed": False}
    assert service.snapshot_session(SOURCE_ID) == before


def test_update_after_review_contains_new_result_but_not_pending_draft(client: TestClient) -> None:
    _start_source(client)
    service = client.app.state.session_service
    old = _get(client).json()
    source = service.submit_player_action(SOURCE_ID, PlayerActionRequest(
        actor_id="investigator-1", action_text="我询问目击者。", expected_state_version=old["state_version"],
    )).authoritative_action
    from coc_runner.domain.models import KPDraftRequest, ReviewDraftRequest
    draft = service.submit_kp_draft(SOURCE_ID, KPDraftRequest(
        prompt="尚未公开的候选结果，不可视作已经裁定。",
        draft_text="已批准的回答：船员听见两次钟声。",
        structured_action={"type": "keeper_narration", "source_player_action_ids": [source.action_id], "resolves_player_actions": True},
        visibility_scope=VisibilityScope.PUBLIC,
    )).draft_action
    pending = _get(client).json()
    assert "已批准的回答：船员听见两次钟声。" not in pending["html"]
    service.review_draft_action(SOURCE_ID, draft.draft_id, ReviewDraftRequest(
        reviewer_id=KEEPER_ID, decision="approve", expected_state_version=pending["state_version"],
    ))
    approved = _get(client, params={"since": pending["state_version"]}).json()
    assert approved["changed"] is True
    assert "已批准的回答：船员听见两次钟声。" in approved["html"]
    assert "尚未公开的候选结果" not in approved["html"]


def test_private_messages_and_notebooks_never_cross_live_role_views(client: TestClient) -> None:
    _start_source(client, participant_count=4)
    service = client.app.state.session_service
    for actor in ["investigator-1", "investigator-2"]:
        service.save_investigator_notebook(SOURCE_ID, InvestigatorNotebookRequest(
            actor_id=actor, expected_state_version=service.snapshot_session(SOURCE_ID)["state_version"],
            title=f"{actor} 的秘密猜想", text=f"PRIVATE-{actor}-NOTE",
        ))
    for scope, visible, text in [(VisibilityScope.KP_ONLY, [], "KEEPER-ONLY-SECRET"),
                                 (VisibilityScope.SHARED_SUBSET, ["investigator-1"], "PRIVATE-WITNESS-ANSWER")]:
        service.submit_manual_action(SOURCE_ID, ManualActionRequest(
            operator_id=KEEPER_ID, action_text=text, visibility_scope=scope, visible_to=visible,
            expected_state_version=service.snapshot_session(SOURCE_ID)["state_version"],
        ))
    for actor in ["investigator-1", "investigator-2", "investigator-3", "investigator-4"]:
        html = _get(client, actor).json()["html"]
        assert "KEEPER-ONLY-SECRET" not in html
        assert ("PRIVATE-WITNESS-ANSWER" in html) is (actor == "investigator-1")
        for owner in ["investigator-1", "investigator-2"]:
            assert (f"PRIVATE-{owner}-NOTE" in html) is (actor == owner)


@pytest.mark.parametrize("since", ["0", "-1", "NaN", "9007199254740992"])
def test_bad_revision_rejected_without_mutation(client: TestClient, since: str) -> None:
    _start_source(client)
    before = client.app.state.session_service.snapshot_session(SOURCE_ID)
    assert _get(client, params={"since": since}).status_code == 422
    assert client.app.state.session_service.snapshot_session(SOURCE_ID) == before


@pytest.mark.parametrize("revision", ["", "a" * 63, "a" * 65, "G" * 64, "<script>"])
def test_bad_visible_revision_rejected_without_mutation(client: TestClient, revision: str) -> None:
    _start_source(client)
    before = client.app.state.session_service.snapshot_session(SOURCE_ID)
    assert _get(client, params={"since_view": revision}).status_code == 422
    assert client.app.state.session_service.snapshot_session(SOURCE_ID) == before


def test_visible_revision_is_scoped_readonly_and_cannot_hide_future_version(client: TestClient) -> None:
    _start_source(client)
    service = client.app.state.session_service
    before = service.snapshot_session(SOURCE_ID)
    initial = _get(client).json()
    revision = re.search(r'data-visible-revision="([a-f0-9]{64})"', initial["html"]).group(1)
    version = initial["state_version"]
    same = _get(client, params={"since": version, "since_view": revision}).json()
    assert same["visible_revision"] == revision and same["changed"] is False
    assert "html" not in same
    for params in [
        {"since": version + 1, "since_view": revision},
        {"since_view": revision},
        {"since": version, "since_view": "0" * 64},
    ]:
        changed = _get(client, params=params).json()
        assert changed["changed"] is True and "html" in changed
        assert changed["visible_revision"] == revision
    with _role(client, "investigator-2"):
        assert client.get(_url(), params={"since": version, "since_view": revision}).status_code == 403
    assert service.snapshot_session(SOURCE_ID) == before


def test_visible_revision_tracks_content_and_turn_token_not_storage_bookkeeping() -> None:
    from coc_runner.api.web_investigator_live import investigator_live_revision

    original = {"state_version": 3, "updated_at": "before", "scene": {"title": "当前现场"},
                "player_turn_status": {"turn_token": "turn-1", "state_version": 3}}
    bookkeeping = original | {"state_version": 4, "updated_at": "after",
                              "player_turn_status": {"turn_token": "turn-1", "state_version": 4}}
    assert investigator_live_revision(original) == investigator_live_revision(bookkeeping)
    assert investigator_live_revision(original) != investigator_live_revision(original | {"scene": {"title": "新现场"}})
    assert investigator_live_revision(original) != investigator_live_revision(original | {
        "player_turn_status": {"turn_token": "turn-2", "state_version": 3},
    })


def test_identity_and_cross_site_fail_closed(client: TestClient) -> None:
    _start_source(client)
    with _role(client, "investigator-2"):
        assert client.get(_url()).status_code == 403
    with _role(client, "investigator-1"):
        assert client.get(_url(), headers={"sec-fetch-site": "cross-site"}).status_code == 403
        assert client.get(_url("outsider")).status_code == 403
    assert client.get(_url("outsider")).status_code == 404  # Keeper still gets only a player projection.
    assert client.get("/app/sessions/session-unknown/investigator/investigator-1/live").status_code == 404


def test_network_roles_require_actual_invite_and_query_cannot_elevate_view(client: TestClient) -> None:
    _start_source(client)
    app = client.app
    access = app.state.session_role_access
    with _network_client(app) as player, _network_client(app) as stranger:
        assert stranger.get(_url()).status_code == 403
        player.get(f"/app/sessions/{SOURCE_ID}/join")
        joined = player.post(f"/app/sessions/{SOURCE_ID}/join", data={"code": access.code_for(SOURCE_ID, "investigator-1")},
                             headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert joined.status_code == 303
        assert player.get(_url(), params={"viewer_role": "keeper", "viewer_id": "investigator-2"}).status_code == 200
        assert player.get(_url("investigator-2")).status_code == 403
        assert player.get(_url(), headers={"host": "external.example"}).status_code == 403


def test_poll_uses_one_repository_snapshot(client: TestClient, monkeypatch) -> None:
    _start_source(client)
    repository = client.app.state.session_service.repository
    original = repository.get
    loads = []
    def get(session_id: str):
        loads.append(session_id)
        return original(session_id)
    monkeypatch.setattr(repository, "get", get)
    assert _get(client).status_code == 200
    assert loads == [SOURCE_ID]


def test_lifecycle_and_rollback_refresh_without_resurrecting_old_state(client: TestClient) -> None:
    _start_source(client)
    service = client.app.state.session_service
    initial = _get(client).json()
    service.update_keeper_session_lifecycle(SOURCE_ID, UpdateSessionLifecycleRequest(
        operator_id=KEEPER_ID, target_status=SessionStatus.PAUSED, expected_state_version=initial["state_version"],
    ))
    paused = _get(client, params={"since": initial["state_version"]}).json()
    assert paused["changed"] and "本局已暂停" in paused["html"]
    service.rollback_session(SOURCE_ID, RollbackRequest(target_version=initial["state_version"]))
    restored = _get(client, params={"since": paused["state_version"]}).json()
    assert restored["changed"] and "本局已暂停" not in restored["html"]


def test_xss_is_escaped_in_live_html_and_page_has_no_external_assets(client: TestClient) -> None:
    _start_source(client)
    service = client.app.state.session_service
    payload = '</textarea><script>alert(1)</script><img src=x onerror="alert(2)">'
    service.submit_player_action(SOURCE_ID, PlayerActionRequest(actor_id="investigator-1", action_text=payload))
    data = _get(client).json()
    assert "&lt;script&gt;" in data["html"]
    assert "<script" not in data["html"] and "<img" not in data["html"]
    page = client.get(_url().removesuffix("/live")).text
    assert 'id="investigator-live-controls"' in page
    rejoin = re.search(r'<a id="investigator-live-rejoin"[^>]+>', page)
    assert rejoin is not None
    assert f'href="/app/sessions/{SOURCE_ID}/join"' in rejoin.group(0)
    assert 'target="_blank" rel="noopener noreferrer" hidden' in rejoin.group(0)
    assert 'method: "GET"' in page and "checksRemaining = 720" in page
    assert "localStorage" not in page and "sessionStorage" not in page
    assert "<script src=" not in page and "<img" not in page
    assert "<noscript>" in page


def test_action_submission_race_keeps_unsent_text_without_retry_or_storage(client: TestClient) -> None:
    _start_source(client)
    service = client.app.state.session_service
    old = service.snapshot_session(SOURCE_ID)
    service.update_keeper_session_lifecycle(SOURCE_ID, UpdateSessionLifecycleRequest(
        operator_id=KEEPER_ID, target_status=SessionStatus.PAUSED, expected_state_version=old["state_version"],
    ))
    before = service.snapshot_session(SOURCE_ID)
    text = '</textarea><script>alert("never")</script>我仍想核对脚印。'
    with _role(client, "investigator-1"):
        response = client.post(_url().removesuffix("/live") + "/action", data={
            "action_text": text, "expected_state_version": str(old["state_version"]), "keep_action_draft": "true",
        }, follow_redirects=False)
    assert response.status_code == 409
    assert "这次行动没有提交" in response.text and 'aria-label="未提交的行动文字"' in response.text
    assert "原行动文字已保留，请核对最新情况后重新决定" in response.text
    assert "&lt;script&gt;" in response.text and '<script>alert("never")</script>' not in response.text
    assert 'data-preserve-draft="true"' in response.text
    assert 'location.pathname + "/live"' not in response.text
    assert 'encodeURIComponent(identity.session)' in response.text
    assert service.snapshot_session(SOURCE_ID) == before


def test_locked_withdrawal_reason_remains_available_to_explicit_update() -> None:
    from coc_runner.api.web_player_declaration import render_declaration_withdrawal

    html = render_declaration_withdrawal(SOURCE_ID, "investigator-1", {"player_turn_status": {}}, draft_reason="还未核对目击证词。")
    assert 'data-live-draft-name="reason"' in html and 'readonly' in html
    assert 'data-live-draft-action="/app/sessions/' in html
    assert '<form' not in html


def test_single_snapshot_load_keeps_web_render_race_free(client: TestClient, monkeypatch) -> None:
    _start_source(client)
    service = client.app.state.session_service
    def forbidden(*args, **kwargs):
        raise AssertionError("Player web reads must not reload a separate Keeper snapshot")
    monkeypatch.setattr(service, "get_keeper_workspace", forbidden)
    assert client.get(_url().removesuffix("/live")).status_code == 200
    assert _get(client).status_code == 200
