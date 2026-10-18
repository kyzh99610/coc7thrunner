from __future__ import annotations

from contextlib import contextmanager
from copy import copy
from pathlib import Path
import json
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.local_web_trust import session_role_cookie_name
from coc_runner.api.web_keeper_arrivals import KEEPER_ARRIVALS_SCRIPT, keeper_arrivals_payload, render_keeper_arrivals
from coc_runner.domain.models import (
    KeeperNarrationRequest, PlayerActionRequest, KPDraftRequest, ReviewDraftRequest,
    UpdateSessionLifecycleRequest, RollbackRequest, KeeperCheckPromptRequest,
)
from coc_runner.domain.player_declaration import PlayerDeclarationWithdrawalRequest
from tests.test_fog_harbor_multi_investigator_round import _create_session, _start, _session
from tests.test_web_session_role_access import _network_client, LOCAL_ORIGIN


@contextmanager
def role(client: TestClient, sid: str, value: str):
    key = session_role_cookie_name(sid)
    old = [copy(cookie) for cookie in client.cookies.jar if cookie.name == key]
    if old:
        del client.cookies[key]
    client.cookies.set(key, f'{value}.{client.app.state.session_role_access.code_for(sid, value)}', domain='testserver.local')
    try:
        yield
    finally:
        if any(cookie.name == key for cookie in client.cookies.jar):
            del client.cookies[key]
        for cookie in old:
            client.cookies.jar.set_cookie(cookie)


def poll(client: TestClient, sid: str, **params):
    with role(client, sid, 'keeper'):
        return client.get(f'/app/sessions/{sid}/keeper/arrivals', params=params)


def declare(client: TestClient, sid: str, actor: str, **extra):
    return client.app.state.session_service.submit_player_action(sid, PlayerActionRequest(
        actor_id=actor, action_text='先问摆渡员末班船时间，不追查脚印。',
        expected_state_version=_session(client, sid).state_version, **extra,
    )).authoritative_action


@pytest.mark.parametrize('players', [1, 2, 3, 4])
def test_arrivals_are_actual_pending_declarations_and_polling_never_writes(client: TestClient, monkeypatch, players: int) -> None:
    sid, keeper, actors = _create_session(client, *['林舟', '周岚', '许宁', '赵秋'][:players])
    _start(client, sid, keeper)
    initial = poll(client, sid).json()
    assert initial['actions'] == [] and initial['pending_count'] == 0
    assert len(initial['waiting_names']) == players
    action = declare(client, sid, actors[0])
    before = client.app.state.session_service.repository.get(sid)
    def forbidden(*args, **kwargs):
        raise AssertionError('Read-only arrivals must not save or generate')
    monkeypatch.setattr(client.app.state.session_service.repository, 'save', forbidden)
    monkeypatch.setattr(client.app.state.local_llm_service, 'generate_assistant', forbidden)
    response = poll(client, sid, since=initial['state_version'])
    assert response.status_code == 200
    data = response.json()
    assert data['read_only'] and data['changed']
    assert data['session_id'] == sid and data['keeper_id'] == keeper
    assert data['pending_count'] == 1 and data['actions'][0]['action_id'] == action.action_id
    assert data['actions'][0]['text'] == action.text and data['actions'][0]['stage'] == '待 Keeper 裁定'
    assert data['actions'][0]['actor_name'] == '林舟'
    assert data['actions'][0]['location'] == '雾港码头'
    assert len(data['waiting_names']) == players - 1
    assert response.headers['cache-control'] == 'no-store' and response.headers['vary'] == 'Cookie'
    unchanged = poll(client, sid, since=data['state_version']).json()
    assert unchanged == {key: data[key] for key in ('session_id', 'keeper_id', 'state_version', 'read_only')} | {'changed': False}
    assert client.app.state.session_service.repository.get(sid) == before


def test_real_network_roles_and_cross_site_fail_closed(client: TestClient) -> None:
    sid, _, actors = _create_session(client, '林舟', '周岚', '许宁', '赵秋')
    url = f'/app/sessions/{sid}/keeper/arrivals'
    access = client.app.state.session_role_access
    before = _session(client, sid).model_copy(deep=True)
    with _network_client(client.app) as peer:
        assert peer.get(url).status_code == 403
        for current_role in [*actors, 'keeper']:
            peer.get(f'/app/sessions/{sid}/join')
            assert peer.post(f'/app/sessions/{sid}/join', data={'code': access.code_for(sid, current_role)},
                             headers={'origin': LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
            reply = peer.get(url, params={'viewer_role': 'keeper', 'viewer_id': 'keeper'})
            assert reply.status_code == (200 if current_role == 'keeper' else 403)
        assert peer.get(url, headers={'sec-fetch-site': 'cross-site'}).status_code == 403
        assert peer.get(url, headers={'host': 'untrusted.example'}).status_code == 403
    assert _session(client, sid) == before


@pytest.mark.parametrize('since', ['0', '-1', 'NaN', '9007199254740992'])
def test_invalid_revision_never_mutates(client: TestClient, since: str) -> None:
    sid, _, _ = _create_session(client, '林舟')
    before = _session(client, sid).model_copy(deep=True)
    assert poll(client, sid, since=since).status_code == 422
    assert _session(client, sid) == before


def test_current_status_and_pending_check_or_draft_are_not_invented(client: TestClient) -> None:
    sid, keeper, actors = _create_session(client, '林舟')
    _start(client, sid, keeper)
    service = client.app.state.session_service
    action = declare(client, sid, actors[0])
    service.request_investigator_check(sid, KeeperCheckPromptRequest(
        operator_id=keeper, target_actor_id=actors[0], source_player_action_id=action.action_id,
        check_kind='skill', check_name='侦查', difficulty='regular',
        expected_state_version=_session(client, sid).state_version,
    ))
    assert poll(client, sid).json()['actions'][0]['stage'] == '等待执行检定'


def test_draft_review_and_manual_resolution_update_existing_inbox(client: TestClient) -> None:
    sid, keeper, actors = _create_session(client, '林舟', '周岚')
    _start(client, sid, keeper)
    service = client.app.state.session_service
    action = declare(client, sid, actors[0])
    draft = service.submit_kp_draft(sid, KPDraftRequest(
        draft_text='尚未批准的候选叙事，不能作为玩家已收到结果。',
        structured_action={'type': 'keeper_narration', 'source_player_action_ids': [action.action_id], 'resolves_player_actions': True},
        expected_state_version=_session(client, sid).state_version,
    )).draft_action
    pending = poll(client, sid).json()
    assert pending['actions'][0]['stage'] == '草稿待审'
    assert draft.draft_text not in json.dumps(pending, ensure_ascii=False)
    service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
        reviewer_id=keeper, decision='reject', expected_state_version=_session(client, sid).state_version))
    assert poll(client, sid).json()['actions'][0]['stage'] == '待 Keeper 裁定'
    service.record_keeper_narration(sid, KeeperNarrationRequest(
        operator_id=keeper, expected_state_version=_session(client, sid).state_version,
        narration_text='摆渡员还没能给出可核验的回答。', source_player_action_ids=[action.action_id], narration_confirmed=True))
    assert poll(client, sid).json()['actions'] == []


def test_withdrawal_pause_and_rollback_read_current_game_state(client: TestClient) -> None:
    sid, keeper, actors = _create_session(client, '林舟')
    _start(client, sid, keeper)
    service = client.app.state.session_service
    action = declare(client, sid, actors[0])
    version = _session(client, sid).state_version
    service.withdraw_player_declaration(sid, PlayerDeclarationWithdrawalRequest(
        actor_id=actors[0], source_player_action_id=action.action_id, expected_state_version=version,
        reason='我要先核对原件再决定怎么问。', withdrawal_confirmed=True))
    assert poll(client, sid).json()['actions'] == []
    service.rollback_session(sid, RollbackRequest(target_version=version))
    assert poll(client, sid).json()['actions'][0]['action_id'] == action.action_id
    service.update_keeper_session_lifecycle(sid, UpdateSessionLifecycleRequest(
        operator_id=keeper, target_status='paused', expected_state_version=_session(client, sid).state_version))
    assert poll(client, sid).json()['status'] == 'paused'


def test_private_declaration_escaped_html_and_no_raw_profile_in_json(client: TestClient) -> None:
    sid, keeper, actors = _create_session(client, '林舟', '周岚')
    _start(client, sid, keeper)
    marker = '<img src="https://untrusted.example" onerror="alert(1)">'
    service = client.app.state.session_service
    service.submit_player_action(sid, PlayerActionRequest(
        actor_id=actors[0], action_text=marker, visibility_scope='investigator_private', visible_to=[actors[0]],
        expected_state_version=_session(client, sid).state_version))
    data = poll(client, sid).json()
    assert data['actions'][0]['audience'] == '仅本人和 Keeper'
    assert set(data['actions'][0]) == {'action_id', 'actor_name', 'text', 'location', 'audience', 'stage'}
    page = client.get(f'/app/sessions/{sid}/keeper').text
    assert '&lt;img' in page and marker not in page
    assert '新行动接收区' in page and 'target="_blank" rel="noopener noreferrer"' in page
    assert 'localStorage' not in KEEPER_ARRIVALS_SCRIPT and 'sessionStorage' not in KEEPER_ARRIVALS_SCRIPT
    with role(client, sid, actors[1]):
        assert client.get(f'/app/sessions/{sid}/keeper/arrivals').status_code == 403
        assert marker not in client.get(f'/app/sessions/{sid}/investigator/{actors[1]}').text


def test_projection_has_display_limit_without_hiding_pending_count() -> None:
    sample = {'session_id': 's', 'keeper_id': 'k', 'state_version': 1, 'status': 'active',
              'player_turn_status': {'pending_actions': [
                  {'action_id': str(i), 'actor_id': 'a', 'text': '声明', 'visibility_scope': 'public'} for i in range(25)]}}
    data = keeper_arrivals_payload(sample)
    assert data['pending_count'] == 25 and len(data['actions']) == 20


@pytest.mark.parametrize('status,copy', [
    ('planned', '本局尚未开始'), ('paused', '本局已暂停'), ('completed', '本局已结束'),
])
def test_non_active_inbox_does_not_request_new_declarations(status: str, copy: str) -> None:
    sample = {'session_id': 's', 'keeper_id': 'k', 'state_version': 4, 'status': status,
              'participants': [{'actor_id': 'a', 'display_name': '林舟'}],
              'player_turn_status': {'waiting_actor_ids': ['a']}}
    assert keeper_arrivals_payload(sample)['waiting_names'] == []
    html = render_keeper_arrivals(sample)
    assert copy in html and '尚待声明：林舟' not in html
    assert '正在接收调查员声明' not in html
    assert ('id="keeper-arrivals-check" disabled' in html) == (status == 'completed')
    assert ('id="keeper-arrivals-pause" disabled' in html) == (status == 'completed')


@pytest.mark.parametrize('scenario', ['updates', 'authority', 'invalid', 'lifecycle', 'bounded', 'single_flight', 'dirty_navigation', 'completed', 'completed_transition', 'paused_status'])
def test_shipped_keeper_arrival_script(scenario: str) -> None:
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node runtime unavailable for isolated JavaScript behavior test')
    result = subprocess.run([node, str(Path(__file__).parent / 'js/keeper_arrivals.test.cjs')],
        input=json.dumps({'script': KEEPER_ARRIVALS_SCRIPT, 'scenario': scenario}),
        capture_output=True, text=True, encoding='utf-8', timeout=15, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
