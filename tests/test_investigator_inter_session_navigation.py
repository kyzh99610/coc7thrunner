from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.local_web_trust import session_role_cookie_name
from coc_runner.api.web_investigator_next_action import render_investigator_lifecycle_next_action
from coc_runner.domain.models import (
    CloseDevelopmentPhaseRequest, InvestigatorSkillCheckRequest, ParticipantKind,
    SessionStatus, ViewerRole,
)
from coc_runner.domain.secrets import project_investigator_follow_up
from tests.helpers import make_participant
from tests.test_investigator_development_workflow import (
    KEEPER_ID as DEVELOPMENT_KEEPER, _open_phase, _pause_session, _scripted_roller,
    _start_session, _scripted_development_roller,
)
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from tests.test_keeper_campaign_roster import completed_source, create_child, request_for


def card(html: str, name: str = "investigator-next-action") -> str:
    return html.split(f'<article id="{name}"', 1)[1].split('</article>', 1)[0]


@pytest.mark.parametrize("status", ["paused", "completed"])
@pytest.mark.parametrize("marks,luck_enabled,luck_done,title", [
    (1, True, False, "处理本次幕间成长"),
    (1, False, False, "处理本次幕间成长"),
    (0, True, False, "处理本次幕间成长"),
    (0, True, True, "你的幕间事项已完成"),
    (0, False, False, "你的幕间事项已完成"),
])
def test_phase_guidance_tracks_only_own_pending_work(
    status: str, marks: int, luck_enabled: bool, luck_done: bool, title: str,
) -> None:
    view = {
        "session_id": "session-navigation", "session_status": status,
        "active_development_phase": {
            "status": "open", "eligible_actor_ids": ["me", "peer"],
            "luck_recovery_enabled": luck_enabled,
            "luck_recovery_completed_actor_ids": ["peer", *(["me"] if luck_done else [])],
        },
        "own_character_state": {"skill_development_marks": [{"skill_name": "公开技能"}] * marks},
    }
    html = render_investigator_lifecycle_next_action(viewer_id="me", view=view)
    assert title in html
    assert 'href="#investigator-development-phase"' in html
    assert "等待 Keeper 开启" not in html and "恢复本局后再继续行动" not in html
    assert "peer" not in html and "公开技能" not in html
    assert "<form" not in html and "<button" not in html and "<script" not in html


def test_ineligible_actor_and_nonplaying_states_never_advertise_actions() -> None:
    view = {"session_id": "session-navigation", "session_status": "paused", "active_development_phase": {
        "status": "open", "eligible_actor_ids": ["peer"], "luck_recovery_enabled": True,
    }}
    html = render_investigator_lifecycle_next_action(viewer_id="me", view=view)
    assert "不包含你的角色" in html and "#investigator-development-phase" not in html
    for status, title in [("planned", "等待 Keeper 开始本局"), ("paused", "等待 Keeper 恢复本局"),
                          ("completed", "本局已结束，等待 Keeper 安排")]:
        html = render_investigator_lifecycle_next_action(viewer_id="me", view={"session_status": status})
        assert title in html and "查看本局回顾" in html
    assert render_investigator_lifecycle_next_action(viewer_id="me", view={"session_status": "active"}) == ""


def test_real_phase_renders_matching_first_turn_and_status_cards_without_writes(client: TestClient) -> None:
    sid = _start_session(client, participant_count=2)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    service.dice_execution_backend = LocalDiceExecutionBackend(roller=_scripted_roller([20]))
    service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id="investigator-1", skill_name="图书馆使用", expected_state_version=state.state_version,
    ))
    _pause_session(client, sid)
    _open_phase(client, sid)
    before = service.snapshot_session(sid)
    for actor, expected in [("investigator-1", "1 项技能"), ("investigator-2", "0 项技能")]:
        response = client.get(f"/app/sessions/{sid}/investigator/{actor}")
        assert response.status_code == 200
        first, progress = card(response.text), card(response.text, "investigator-turn-status")
        for rendered in (first, progress):
            assert "处理本次幕间成长" in rendered and expected in rendered
        assert "查看我的成长事项" in first
        assert 'class="investigator-first-turn-card investigator-next-action-card"' in first
        assert 'class="investigator-first-turn-card"' in progress
        assert "investigator-next-action-card" not in progress
        assert "本局状态" in progress
        assert response.text.count("查看我的成长事项") == 1
        assert response.text.count('id="investigator-development-phase"') == 1
    assert service.snapshot_session(sid) == before
    service.close_investigator_development_phase(sid, CloseDevelopmentPhaseRequest(
        operator_id=DEVELOPMENT_KEEPER, expected_state_version=before["state_version"],
        skip_remaining_confirmed=True,
    ))
    response = client.get(f"/app/sessions/{sid}/investigator/investigator-1")
    assert "等待 Keeper 恢复本局" in card(response.text)
    assert "处理本次幕间成长" not in card(response.text)


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_follow_up_entries_are_minimal_read_only_and_live_detected(client: TestClient, count: int) -> None:
    source = completed_source(client, count)
    sid = source["session_id"]
    service = client.app.state.session_service
    before_page = client.get(f"/app/sessions/{sid}/investigator/investigator-1")
    revision = re.search(r'data-visible-revision="([a-f0-9]{64})"', before_page.text).group(1)
    payload = request_for(source)
    payload["scenario"]["title"] = "CHILD-SCENARIO-TITLE-NOT-FOR-OLD-PAGE"
    child_id = create_child(client, source, payload)
    before = service.snapshot_session(sid)
    child_before = service.snapshot_session(child_id)
    assert before == source
    for index in range(1, count + 1):
        actor = f"investigator-{index}"
        view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        entries = [entry.model_dump() for entry in view.own_follow_up_sessions]
        assert entries == [{"session_id": child_id, "actor_id": actor, "sequence_number": 2}]
        response = client.get(f"/app/sessions/{sid}/investigator/{actor}")
        assert response.status_code == 200
        assert "下一场已准备好" in card(response.text)
        assert f'href="/app/sessions/{child_id}/join"' in card(response.text)
        assert "旧场权限不会自动转移" in response.text
        assert "下一步：由 Keeper 决定是否开启幕间成长" not in response.text
        assert "这是 Keeper 已确认的本局结局" in response.text
        assert "CHILD-SCENARIO-TITLE-NOT-FOR-OLD-PAGE" not in response.text
    update = client.get(f"/app/sessions/{sid}/investigator/investigator-1/live", params={
        "since": source["state_version"], "since_view": revision,
    }).json()
    assert update["changed"] and update["read_only"]
    assert update["state_version"] == source["state_version"]
    assert "下一场已准备好" in card(update["html"])
    assert service.snapshot_session(sid) == before
    assert service.snapshot_session(child_id) == child_before


def test_completed_view_does_not_deserialize_every_other_session(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sqlalchemy import event

    source = completed_source(client, 2)
    child_id = create_child(client, source, request_for(source))
    service = client.app.state.session_service
    statements: list[tuple[str, object]] = []
    engine = service.repository.session_factory.kw["bind"]

    def capture(conn: Any, cursor: Any, statement: str, parameters: object, context: Any, executemany: bool) -> None:
        statements.append((statement, parameters))

    def forbidden() -> None:
        raise AssertionError("Completed player view must not load every stored session")

    monkeypatch.setattr(service.repository, "list_sessions", forbidden)
    event.listen(engine, "before_cursor_execute", capture)
    try:
        view = service.get_session_view(source["session_id"], viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR)
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert view.own_follow_up_sessions[0].session_id == child_id
    assert any("json_extract" in sql and "WHERE" in sql and source["session_id"] in parameters
               for sql, parameters in statements)


def test_retired_character_never_receives_replacement_destination(client: TestClient) -> None:
    source = completed_source(client, 2)
    child_id = create_child(client, source, request_for(
        source, retire=["investigator-1"], new=[make_participant("investigator-new", "替补调查员")],
    ))
    service = client.app.state.session_service
    retired = service.get_session_view(source["session_id"], viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR)
    assert retired.own_follow_up_sessions == []
    page = client.get(f'/app/sessions/{source["session_id"]}/investigator/investigator-1')
    assert child_id not in card(page.text)
    kept = service.get_session_view(source["session_id"], viewer_id="investigator-2", viewer_role=ViewerRole.INVESTIGATOR)
    assert kept.own_follow_up_sessions[0].session_id == child_id


@pytest.mark.parametrize("invalid", ["parent", "resolution", "version", "keeper", "roster", "character", "kind", "source_status", "source_resolution"])
def test_corrupt_or_unrelated_continuations_fail_closed(client: TestClient, invalid: str) -> None:
    payload = completed_source(client, 2)
    child_id = create_child(client, payload, request_for(payload))
    service = client.app.state.session_service
    source = service.repository.get(payload["session_id"]).model_copy(deep=True)
    child = service.repository.get(child_id).model_copy(deep=True)
    assert project_investigator_follow_up(source, child, "investigator-1") is not None
    if invalid == "parent":
        child.continuity.previous_session_id = "session-unrelated"
    elif invalid == "resolution":
        child.continuity.previous_resolution_id = "resolution-unrelated"
    elif invalid == "version":
        child.continuity.previous_session_version += 1
    elif invalid == "keeper":
        child.keeper_id = "unrelated-keeper"
    elif invalid == "roster":
        child.continuity.carried_actor_ids = ["investigator-2"]
    elif invalid == "character":
        child.participants[0].character.id = "character-replacement"
    elif invalid == "kind":
        child.participants[0].kind = ParticipantKind.AI
    elif invalid == "source_status":
        source.status = SessionStatus.PAUSED
    else:
        source.scenario_resolution = None
    assert project_investigator_follow_up(source, child, "investigator-1") is None


def test_join_link_never_transfers_role_or_authenticates_child(client: TestClient) -> None:
    source = completed_source(client, 2)
    sid = source["session_id"]
    child_id = create_child(client, source, request_for(source))
    access = client.app.state.session_role_access
    for session_id in (sid, child_id):
        if not access.is_protected(session_id):
            assert access.reserve(session_id)
    origin = "http://127.0.0.1:8931"
    with TestClient(client.app, base_url=origin, client=("127.0.0.1", 42000)) as player:
        access = client.app.state.session_role_access
        join = f"/app/sessions/{sid}/join"
        assert player.get(join).status_code == 200
        assert player.post(join, data={"code": access.code_for(sid, "investigator-1")},
                           headers={"origin": origin}, follow_redirects=False).status_code == 303
        page = player.get(f"/app/sessions/{sid}/investigator/investigator-1")
        assert "下一场已准备好" in page.text
        child_join = f"/app/sessions/{child_id}/join"
        assert player.get(child_join).status_code == 200
        assert player.cookies.get(session_role_cookie_name(child_id, namespace=client.app.state.local_cookie_namespace)) is None
        assert player.get(f"/app/sessions/{child_id}/investigator/investigator-1").status_code == 403
        assert player.get(f"/app/sessions/{sid}/investigator/investigator-2").status_code == 403
        assert player.post(child_join, data={"code": access.code_for(sid, "investigator-1")},
                           headers={"origin": origin}).status_code in {400, 403}
        assert player.post(child_join, data={"code": access.code_for(child_id, "investigator-1")},
                           headers={"origin": origin}, follow_redirects=False).status_code == 303
        assert player.get(f"/app/sessions/{child_id}/investigator/investigator-1").status_code == 200
        assert player.get(f"/app/sessions/{child_id}/keeper").status_code == 403


def test_forward_renderer_escapes_labels_and_never_builds_external_urls() -> None:
    view: dict[str, Any] = {"session_status": "completed", "own_follow_up_sessions": [
        {"actor_id": "me", "session_id": '//evil/<script>', "sequence_number": '<img src=x onerror=alert(1)>'},
        {"actor_id": "peer", "session_id": "session-peer-private", "sequence_number": 2},
    ]}
    html = render_investigator_lifecycle_next_action(viewer_id="me", view=view)
    assert "<img" not in html and "<script" not in html
    assert "&lt;img" in html and "%2F%2Fevil%2F%3Cscript%3E" in html
    assert "session-peer-private" not in html


def test_downtime_posts_redirect_to_saved_private_receipts_and_refresh_never_rolls(client: TestClient) -> None:
    sid = _start_session(client, participant_count=2)
    service = client.app.state.session_service
    calls: list[tuple[int, int, int]] = []
    service.dice_execution_backend = LocalDiceExecutionBackend(roller=_scripted_roller([20, 97, 80], calls))
    state = service.repository.get(sid)
    service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id="investigator-1", skill_name="密码分析", expected_state_version=state.state_version,
    ))
    state = _pause_session(client, sid)
    opened = client.post(f"/app/sessions/{sid}/keeper/development/open", data={
        "operator_id": DEVELOPMENT_KEEPER, "expected_state_version": state.state_version,
        "interval_label": "明确结束的游戏聚会", "interval_confirmed": "true", "luck_recovery_enabled": "true",
    }, follow_redirects=False)
    assert opened.status_code == 303
    assert opened.headers["location"].startswith(f"/app/sessions/{sid}/keeper?")
    assert "receipt_event_id=" in opened.headers["location"]
    service.development_die_roller = _scripted_development_roller([(10, 2), (10, 4)])
    actor_path = f"/app/sessions/{sid}/investigator/investigator-1"
    receipts: dict[str, str] = {}
    for operation, title in [("skill", "技能成长已处理"), ("luck", "幸运恢复已处理")]:
        before = service.snapshot_session(sid)
        form = {"expected_state_version": before["state_version"]}
        if operation == "skill":
            form["skill_name"] = "密码分析"
        posted = client.post(actor_path + "/development/" + operation, data=form, follow_redirects=False)
        assert posted.status_code == 303
        target = posted.headers["location"]
        assert target.startswith(actor_path + "?") and target.endswith("#investigator-development-phase")
        assert "密码分析" not in target and "receipt_action_id=" in target
        receipts[operation] = target
        after = service.snapshot_session(sid)
        assert after["state_version"] == before["state_version"] + 1
        for _ in range(2):
            result = client.get(target)
            assert result.status_code == 200
            assert f"<h2>{title}</h2>" in result.text
            assert service.snapshot_session(sid) == after
        forged = client.get(target.replace("/investigator-1?", "/investigator-2?"))
        assert f"<h2>{title}</h2>" not in forged.text
        query = parse_qs(urlsplit(target).query)
        live = client.get(actor_path + "/live", params={
            "since": 1, "demo_result": query["demo_result"][0], "receipt_action_id": query["receipt_action_id"][0],
        }).json()
        assert live["read_only"] and f"<h2>{title}</h2>" in live["html"]
        assert service.snapshot_session(sid) == after
    current = service.snapshot_session(sid)
    closed = client.post(f"/app/sessions/{sid}/keeper/development/close", data={
        "operator_id": DEVELOPMENT_KEEPER, "expected_state_version": current["state_version"],
        "skip_remaining_confirmed": "true",
    }, follow_redirects=False)
    assert closed.status_code == 303
    after = service.snapshot_session(sid)
    for _ in range(2):
        assert "阶段状态：closed" in client.get(closed.headers["location"]).text
        assert "阶段状态：open" in client.get(opened.headers["location"]).text
        old_skill = client.get(receipts["skill"])
        assert "技能值：65 -&gt; 67" in old_skill.text
        assert "幸运：50 -&gt; 54" in client.get(receipts["luck"]).text
        assert service.snapshot_session(sid) == after
    assert len(calls) == 3


def test_lifecycle_receipt_keeps_original_transition_after_resume_without_repeating_it(client: TestClient) -> None:
    sid = _start_session(client, participant_count=2)
    service = client.app.state.session_service
    keeper_path = f"/app/sessions/{sid}/keeper"
    receipts = []
    for status in ("paused", "active"):
        before = service.snapshot_session(sid)
        response = client.post(keeper_path + "/lifecycle", data={
            "operator_id": DEVELOPMENT_KEEPER, "target_status": status,
            "expected_state_version": before["state_version"],
        }, follow_redirects=False)
        assert response.status_code == 303
        location = response.headers["location"]
        assert location.startswith(keeper_path + "?") and "receipt_event_id=" in location
        receipts.append(location)
        current = service.snapshot_session(sid)
        assert current["state_version"] == before["state_version"] + 1
        for _ in range(2):
            page = client.get(location)
            assert page.status_code == 200 and "会话生命周期已更新" in page.text
            assert service.snapshot_session(sid) == current
    saved = client.get(receipts[0]).text
    result = saved.split("会话生命周期已更新", 1)[1].split('</section>', 1)[0]
    assert "会话状态已切换为已暂停" in result
    assert "会话状态已切换为进行中" not in result
    assert "会话生命周期已更新" not in client.get(receipts[0].replace('/keeper?', '/investigator/investigator-1?')).text
    assert service.snapshot_session(sid) == current
