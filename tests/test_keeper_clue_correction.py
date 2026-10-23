from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape
from threading import Barrier
from typing import Any
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import event

from coc_runner.api.web_keeper_clue_correction import clue_correction_href
from coc_runner.domain.clue_correction import CLUE_CORRECTION, KeeperClueCorrectionRequest
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigation_memory import archive_investigation_findings
from coc_runner.domain.models import (
    ActionEffects, ClueStateEffect, KeeperClueCreateRequest, KeeperClueDiscoveryResolutionRequest, KPDraftRequest,
    ReviewDecisionType, ReviewDraftRequest, SessionState, UpdateSessionLifecycleRequest, ViewerRole,
)
from coc_runner.domain.scenario_examples import midnight_archive_payload
from coc_runner.main import create_app
from tests.test_fog_harbor_multi_investigator_round import _create_session, _start, _session, _submit
from tests.test_investigator_notebook_communication import join
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


OLD = '蓝色收据上的时间被读成六点十五分；签名只有“许”字。'
NEW = '核对票面后，时间应为六点四十五分；“许”字仍不足以确认付款人身份。'
PRIVATE_REASON = 'Keeper 私密校对：雾灯-72，原本把四误读成一。'


def setup(client: TestClient, scope: str = "subset", *, active: bool = True) -> tuple[str, str, list[str], str]:
    sid, keeper, actors = _create_session(client, "林舟", "周岚", "许宁", "赵秋")
    if active:
        _start(client, sid, keeper)
    service = client.app.state.session_service
    created = service.create_keeper_clue(sid, KeeperClueCreateRequest(
        operator_id=keeper, expected_state_version=_session(client, sid).state_version,
        title="蓝色收据", text=OLD, core_clue_flag=True, alternate_paths=["核对候船台存根"],
        fail_forward_text="还可核对票面原件。", registration_confirmed=True,
    ))
    if scope != "hidden":
        _submit(client, sid, actors[2], "我核对蓝色收据上的出发时间。")
        source = _session(client, sid).authoritative_actions[-1]
        service.resolve_keeper_clue_discovery(sid, created.clue_id, KeeperClueDiscoveryResolutionRequest(
            operator_id=keeper, expected_state_version=_session(client, sid).state_version,
            source_player_action_id=source.action_id, no_check_required_confirmed=True,
            no_check_reason='阅读完整原件，不存在技能挑战。',
            outcome='shared_with_party' if scope == 'public' else 'private_to_investigator',
            result_narration=OLD, resolution_confirmed=True,
        ))
        if scope == 'subset':
            shared = client.post(f'/sessions/{sid}/investigator/clue-share-requests', json={
                'actor_id': actors[2], 'clue_id': created.clue_id, 'target_actor_ids': [actors[3]],
                'expected_state_version': _session(client, sid).state_version,
            })
            assert shared.status_code == 201, shared.text
            decided = client.post(f'/sessions/{sid}/keeper/clue-share-requests/{shared.json()["clue_share_request_action_id"]}/decision', json={
                'operator_id': keeper, 'expected_state_version': _session(client, sid).state_version, 'decision': 'approve',
            })
            assert decided.status_code == 201, decided.text
    return sid, keeper, actors, created.clue_id


def submit(client: TestClient, sid: str, cid: str, **extra: str) -> Response:
    state = _session(client, sid)
    return client.post(clue_correction_href(sid, cid), data={
        "operator_id": state.keeper_id, "expected_state_version": str(state.state_version),
        "text": NEW, "reason": PRIVATE_REASON, "correction_confirmed": "true", **extra,
    }, follow_redirects=False)


@pytest.mark.parametrize("scope,known", [("hidden", []), ("private", [2]), ("subset", [2, 3]), ("public", [0, 1, 2, 3])])
def test_correction_changes_only_current_text_and_notifies_original_knowledge(
    client: TestClient, scope: str, known: list[int],
) -> None:
    sid, keeper, actors, cid = setup(client, scope)
    before = _session(client, sid).model_copy(deep=True)
    url = clue_correction_href(sid, cid)
    page = client.get(url)
    assert page.status_code == 200 and OLD in page.text
    assert _session(client, sid) == before
    assert url in client.get(f"/app/sessions/{sid}/keeper").text
    response = submit(client, sid, cid)
    assert response.status_code == 303, response.text
    after = _session(client, sid)
    assert after.state_version == before.state_version + 1
    assert after.timeline[:-1] == before.timeline
    assert after.audit_log[:-1] == before.audit_log
    for key in type(before).model_fields:
        if key not in {"scenario", "timeline", "audit_log", "state_version", "updated_at"}:
            assert getattr(after, key) == getattr(before, key), key
    for original, current in zip(before.scenario.clues, after.scenario.clues, strict=True):
        assert current == (original.model_copy(update={"text": NEW, "last_updated_at": current.last_updated_at}) if original.clue_id == cid else original)
    assert after.audit_log[-1].details["previous_text"] == OLD
    assert after.audit_log[-1].details["reason"] == PRIVATE_REASON
    correction = after.timeline[-1]
    assert correction.structured_payload == {"type": CLUE_CORRECTION, "clue_id": cid, "text": NEW}
    for i, actor in enumerate(actors):
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert (NEW in view) == (i in known)
        assert PRIVATE_REASON not in view
        assert (correction.text in view) == (i in known)
    assert "更正已保存" in client.get(response.headers["location"]).text
    for _ in range(2): assert client.get(response.headers["location"]).status_code == 200
    assert _session(client, sid) == after
    duplicate = submit(client, sid, cid)
    assert duplicate.status_code == 400 and "没有变化" in duplicate.text
    assert _session(client, sid) == after
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert _session(resumed, sid) == after
        assert NEW in resumed.get(url).text
        assert _session(resumed, sid) == after


def test_invalid_confirmation_version_fields_and_unknown_clue_never_write(client: TestClient) -> None:
    sid, keeper, actors, cid = setup(client)
    before = _session(client, sid).model_copy(deep=True)
    for fields in [
        {"correction_confirmed": "false"}, {"expected_state_version": ""}, {"expected_state_version": "1"},
        {"operator_id": actors[0]}, {"text": "   "}, {"reason": ""}, {"text": "长" * 8193}, {"extra": "x"},
    ]:
        response = submit(client, sid, cid, **fields)
        assert response.status_code in {400, 403, 409}
        assert _session(client, sid) == before
    fields = {"operator_id": keeper, "expected_state_version": str(before.state_version),
              "text": NEW, "reason": PRIVATE_REASON, "correction_confirmed": "true"}
    duplicated = client.post(clue_correction_href(sid, cid), content=urlencode(fields) + '&text=second',
                             headers={"content-type": "application/x-www-form-urlencoded"})
    assert duplicated.status_code == 400
    assert client.post(clue_correction_href(sid, cid), json=fields).status_code == 400
    assert client.post(clue_correction_href(sid, cid), content=b'x' * 33000,
                       headers={"content-type": "application/x-www-form-urlencoded"}).status_code == 400
    assert submit(client, sid, "missing").status_code == 404
    assert client.get(clue_correction_href(sid, "missing")).status_code == 404
    assert _session(client, sid) == before
    assert "更正已保存" not in client.get(clue_correction_href(sid, cid), params={"saved_event": "invented"}).text


def test_stale_editor_preserves_unsaved_input_without_replaying_consent(client: TestClient) -> None:
    sid, _, _, cid = setup(client)
    version = _session(client, sid).state_version
    assert submit(client, sid, cid).status_code == 303
    before = _session(client, sid).model_copy(deep=True)
    unsaved = "核对后的另一个说法，仍须重新确认。"
    stale = submit(client, sid, cid, expected_state_version=str(version), text=unsaved)
    assert stale.status_code == 409
    assert NEW in stale.text and unsaved in stale.text and "本次更正未保存" in stale.text
    assert '<label class="checkbox-line"><input type="checkbox" name="correction_confirmed"' in stale.text
    assert 'name="correction_confirmed" value="true" required' in stale.text
    assert 'name="correction_confirmed" value="true" required checked' not in stale.text
    assert _session(client, sid) == before


def test_role_and_origin_gate_protect_both_editor_and_submit(client: TestClient) -> None:
    sid, _, _, cid = setup(client)
    before = _session(client, sid).model_copy(deep=True)
    with _network_client(client.app) as keeper, _network_client(client.app) as player:
        for peer, role in [(keeper, "keeper"), (player, "investigator-3")]:
            peer.headers['origin'] = LOCAL_ORIGIN
            join(peer, role, sid)
        assert player.get(clue_correction_href(sid, cid)).status_code == 403
        assert submit(player, sid, cid).status_code == 403
        rejected = keeper.post(clue_correction_href(sid, cid), data={}, headers={'origin': 'http://invalid.example'})
        assert rejected.status_code == 403
    assert _session(client, sid) == before


def test_two_confirmed_corrections_race_to_only_one_committed_revision(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, keeper, _, cid = setup(client)
    before = _session(client, sid).model_copy(deep=True)
    service = client.app.state.session_service
    original = service.repository.save
    barrier = Barrier(2)
    def save(session: SessionState, **kwargs: Any) -> None:
        if kwargs.get('reason') == CLUE_CORRECTION: barrier.wait(timeout=10)
        return original(session, **kwargs)
    monkeypatch.setattr(service.repository, 'save', save)
    def correct(text: str) -> int:
        try:
            service.correct_keeper_clue(sid, cid, KeeperClueCorrectionRequest(
                operator_id=keeper, expected_state_version=before.state_version, text=text,
                reason=PRIVATE_REASON, correction_confirmed=True))
            return 200
        except ConflictError:
            return 409
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(correct, [NEW, "第二张票面仍需人工复核。 "])) == [200, 409]
    after = _session(client, sid)
    assert after.state_version == before.state_version + 1
    assert len(after.timeline) == len(before.timeline) + 1
    assert len(after.audit_log) == len(before.audit_log) + 1


def test_snapshot_failure_rolls_back_text_event_and_audit(client: TestClient) -> None:
    from coc_runner.infrastructure.models import SessionSnapshotRecord
    sid, _, _, cid = setup(client)
    before = _session(client, sid).model_copy(deep=True)
    def fail(*args: Any) -> None: raise RuntimeError('correction snapshot failure')
    event.listen(SessionSnapshotRecord, 'before_insert', fail)
    try:
        with pytest.raises(RuntimeError, match='correction snapshot failure'):
            submit(client, sid, cid)
    finally:
        event.remove(SessionSnapshotRecord, 'before_insert', fail)
    assert _session(client, sid) == before


def test_html_is_escaped_and_no_provider_or_secret_reason_is_used(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, _, actors, cid = setup(client)
    def forbidden(*args: Any, **kwargs: Any) -> None: raise AssertionError('clue correction must not call AI')
    monkeypatch.setattr(client.app.state.local_llm_service, 'generate_assistant', forbidden)
    text = '<script>alert("fact")</script><img src="https://invalid.example">'
    response = submit(client, sid, cid, text=text)
    assert response.status_code == 303
    for path in (response.headers['location'], f'/app/sessions/{sid}/investigator/{actors[2]}'):
        page = client.get(path).text
        assert escape(text) in page and text not in page
        if '/investigator/' in path:
            assert PRIVATE_REASON not in page
        else:
            assert PRIVATE_REASON in page and escape(OLD) in page


@pytest.mark.parametrize('reference', ['id', 'title', 'metadata'])
def test_old_pending_draft_must_be_decided_before_correcting_its_clue(client: TestClient, reference: str) -> None:
    sid, keeper, _, cid = setup(client)
    service = client.app.state.session_service
    service.submit_kp_draft(sid, KPDraftRequest(
        draft_text='这条票据仍按旧时间理解。',
        expected_state_version=_session(client, sid).state_version,
        structured_action={'type': 'kp_note', **({'clue_id': cid} if reference == 'metadata' else {})},
        effects=ActionEffects(clue_state_effects=[ClueStateEffect(**({'clue_id': cid} if reference == 'id' else {'clue_title': '蓝色收据'}))] if reference != 'metadata' else []),
    ))
    before = _session(client, sid).model_copy(deep=True)
    blocked = submit(client, sid, cid)
    assert blocked.status_code == 400 and '关联待审草稿' in blocked.text
    assert _session(client, sid) == before
    service.review_draft_action(sid, before.draft_actions[-1].draft_id, ReviewDraftRequest(
        reviewer_id=keeper, expected_state_version=before.state_version, decision=ReviewDecisionType.REJECT))
    assert submit(client, sid, cid).status_code == 303


def test_unrelated_pending_draft_does_not_block_correction(client: TestClient) -> None:
    sid, _, _, cid = setup(client)
    service = client.app.state.session_service
    service.submit_kp_draft(sid, KPDraftRequest(draft_text='远处的风声渐大。', expected_state_version=_session(client, sid).state_version))
    before = _session(client, sid).draft_actions
    assert submit(client, sid, cid).status_code == 303
    assert _session(client, sid).draft_actions == before


@pytest.mark.parametrize('phase', ['planned', 'paused'])
def test_preparation_and_paused_corrections_stay_private(client: TestClient, phase: str) -> None:
    sid, keeper, actors, cid = setup(client, 'hidden', active=phase != 'planned')
    if phase == 'paused':
        client.app.state.session_service.update_keeper_session_lifecycle(sid, UpdateSessionLifecycleRequest(
            operator_id=keeper, expected_state_version=_session(client, sid).state_version, target_status='paused'))
    assert submit(client, sid, cid).status_code == 303
    after = _session(client, sid)
    assert after.status.value == phase
    for actor in actors:
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert NEW not in view


def test_rollback_restores_old_text_and_removes_current_correction_notice(client: TestClient) -> None:
    sid, _, _, cid = setup(client)
    before = _session(client, sid).model_copy(deep=True)
    result = submit(client, sid, cid)
    assert result.status_code == 303
    restored = client.post(f'/sessions/{sid}/rollback', json={'target_version': before.state_version})
    assert restored.status_code == 200, restored.text
    after = _session(client, sid)
    assert next(c.text for c in after.scenario.clues if c.clue_id == cid) == OLD
    assert not any(e.structured_payload.get('type') == CLUE_CORRECTION for e in after.timeline)
    assert '更正已保存' not in client.get(result.headers['location']).text


def test_followup_archives_the_corrected_fact_only_for_known_investigators(client: TestClient) -> None:
    sid, keeper, actors, cid = setup(client)
    assert submit(client, sid, cid).status_code == 303
    current = _session(client, sid)
    finished = client.post(f'/sessions/{sid}/keeper/scenario-resolution', json={
        'operator_id': keeper, 'expected_state_version': current.state_version,
        'conclusion_id': 'conclusion.fog_harbor_resolved', 'public_epilogue': '调查暂告一段落，仍有疑点留待后续核对。',
        'keeper_note': '私密结案标记。', 'override_reason': 'Keeper 确认本场在此收束，未解问题留待后续。',
        'resolution_confirmed': True, 'override_confirmed': True,
    })
    assert finished.status_code == 201, finished.text
    source = _session(client, sid).model_copy(deep=True)
    followed = client.post(f'/sessions/{sid}/keeper/follow-up', json={
        'operator_id': keeper, 'expected_state_version': source.state_version,
        'scenario': midnight_archive_payload(), 'carryover_confirmed': True,
    })
    assert followed.status_code == 201, followed.text
    child = _session(client, followed.json()['session_id'])
    for i, actor in enumerate(actors):
        memory = child.character_states[actor].case_memory_history[0]
        memories = memory.model_dump_json()
        assert (NEW in memories) == (i in (2, 3))
        assert PRIVATE_REASON not in memories
        if i == 2:
            assert memory.investigation_findings[0].summary == OLD
            assert memory.investigation_findings[0].correction_summary == NEW
            page = client.get(f'/app/sessions/{child.session_id}/investigator/{actor}/case-history').text
            assert '后续更正（原记录保留）' in page and NEW in page and OLD in page
        else:
            assert not memory.investigation_findings
    assert submit(client, sid, cid, text='不应修改封存前案。').status_code == 400
    assert 'name="correction_confirmed"' not in client.get(clue_correction_href(sid, cid)).text
    assert _session(client, sid) == source


@pytest.mark.parametrize('tamper', ['missing_audit', 'mismatched_audit', 'different_fact', 'wrong_audience', 'duplicate_event', 'hidden_clue'])
def test_archive_does_not_invent_or_declassify_a_correction(client: TestClient, tamper: str) -> None:
    sid, _, actors, cid = setup(client)
    assert submit(client, sid, cid).status_code == 303
    original = _session(client, sid).model_copy(deep=True)
    assert archive_investigation_findings(original, actor_id=actors[2])[0].correction_summary == NEW
    session = original.model_copy(deep=True)
    event = session.timeline[-1]
    if tamper == 'missing_audit': session.audit_log.pop()
    elif tamper == 'mismatched_audit': session.audit_log[-1].subject_id = 'another-clue'
    elif tamper == 'different_fact': event.structured_payload['text'] = '未核实的秘密不能进入摘要。'
    elif tamper == 'wrong_audience': event.visible_to = [actors[3]]
    elif tamper == 'duplicate_event': session.timeline.append(event.model_copy(deep=True))
    else: next(c for c in session.scenario.clues if c.clue_id == cid).visibility_scope = 'kp_only'
    findings = archive_investigation_findings(session, actor_id=actors[2])
    assert findings[0].summary == OLD and findings[0].correction_summary is None


def test_correcting_hidden_full_clue_cannot_expand_a_partial_finding(client: TestClient) -> None:
    sid, keeper, actors, cid = setup(client, 'hidden')
    service = client.app.state.session_service
    _submit(client, sid, actors[2], '我核对票据，但是无法辨认时间。')
    source = _session(client, sid).authoritative_actions[-1]
    service.resolve_keeper_clue_discovery(sid, cid, KeeperClueDiscoveryResolutionRequest(
        operator_id=keeper, expected_state_version=_session(client, sid).state_version,
        source_player_action_id=source.action_id, no_check_required_confirmed=True, no_check_reason='Keeper 确认原件不全，只给后续路径。',
        outcome='partial_fail_forward', result_narration='票面模糊，先找候船台的存根。', resolution_confirmed=True,
    ))
    assert submit(client, sid, cid).status_code == 303
    for actor in actors:
        findings = archive_investigation_findings(_session(client, sid), actor_id=actor)
        assert findings[0].summary == '票面模糊，先找候船台的存根。'
        assert findings[0].correction_summary is None
