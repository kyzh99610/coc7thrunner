from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from urllib.parse import urlencode

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import UpdateKeeperPromptRequest
from tests.test_supervised_san_aftermath_workflow import _create_active_session, _queue_aftermath, _resolve

from tests.test_scenario_progression import _start_session_with_keeper_prompt_assignment, _get_snapshot


def prepared(client: TestClient) -> tuple[str, str, int]:
    sid, view = _start_session_with_keeper_prompt_assignment(client, keeper_id='keeper-1')
    return sid, view['keeper_workflow']['active_prompts'][0]['prompt_id'], _get_snapshot(client, sid)['state_version']


@pytest.mark.parametrize('prefix', ['/app', '/playtest'])
def test_stale_keeper_form_cannot_complete_an_updated_prompt(client: TestClient, prefix: str) -> None:
    sid, pid, version = prepared(client)
    first = client.post(f'/sessions/{sid}/keeper-prompts/{pid}/status', json={
        'operator_id': 'keeper-1', 'expected_state_version': version, 'status': 'acknowledged',
        'add_notes': ['最新裁定：先核对证词。'],
    })
    assert first.status_code == 200, first.text
    before = _get_snapshot(client, sid)
    stale = client.post(f'{prefix}/sessions/{sid}/keeper/prompts/{pid}/status', data={
        'operator_id': 'keeper-1', 'expected_state_version': str(version), 'status': 'completed',
        'note': '旧页尚未保存的私人备注。',
    })
    assert stale.status_code == 409, stale.text[:300]
    assert _get_snapshot(client, sid) == before
    assert '旧页尚未保存的私人备注。' in stale.text


@pytest.mark.parametrize('prefix', ['/app', '/playtest'])
def test_rendered_form_carries_its_actual_version(client: TestClient, prefix: str) -> None:
    sid, pid, version = prepared(client)
    html = client.get(f'{prefix}/sessions/{sid}/keeper').text
    form = html.split(f'action="{prefix}/sessions/{sid}/keeper/prompts/{pid}/status', 1)[1].split('</form>', 1)[0]
    assert f'name="expected_state_version" value="{version}"' in form
    assert '不会自动重试' in form


@pytest.mark.parametrize('prefix', ['/app', '/playtest', ''])
@pytest.mark.parametrize('version', [None, '', 0, -1, 1.5, True])
def test_missing_or_invalid_version_never_updates_state(client: TestClient, prefix: str, version: object) -> None:
    sid, pid, _ = prepared(client)
    before = _get_snapshot(client, sid)
    payload = {'operator_id': 'keeper-1', 'status': 'completed'}
    if version is not None:
        payload['expected_state_version'] = version
    path = f'{prefix}/sessions/{sid}/keeper/prompts/{pid}/status' if prefix else f'/sessions/{sid}/keeper-prompts/{pid}/status'
    response = client.post(path, **({'data': payload} if prefix else {'json': payload}))
    assert response.status_code in {400, 422}, response.text[:300]
    assert _get_snapshot(client, sid) == before
    if prefix:
        assert '尚未保存' in response.text


@pytest.mark.parametrize('prefix', ['/app', '/playtest', ''])
def test_saved_submission_cannot_be_replayed_or_reopen_terminal_prompt(client: TestClient, prefix: str) -> None:
    sid, pid, version = prepared(client)
    payload = {'operator_id': 'keeper-1', 'expected_state_version': version, 'status': 'completed'}
    path = f'{prefix}/sessions/{sid}/keeper/prompts/{pid}/status' if prefix else f'/sessions/{sid}/keeper-prompts/{pid}/status'
    kwargs = {'data': payload} if prefix else {'json': payload}
    assert client.post(path, **kwargs).status_code == 200
    before = _get_snapshot(client, sid)
    assert client.post(path, **kwargs).status_code == 409
    assert _get_snapshot(client, sid) == before


@pytest.mark.parametrize('prefix', ['/app', '/playtest'])
@pytest.mark.parametrize('fault', ['duplicate_version', 'duplicate_status', 'unknown', 'long_note', 'many_fields', 'large_body', 'bad_utf8'])
def test_ambiguous_or_unbounded_form_is_rejected(client: TestClient, prefix: str, fault: str) -> None:
    sid, pid, version = prepared(client)
    before = _get_snapshot(client, sid)
    pairs = [('operator_id', 'keeper-1'), ('expected_state_version', str(version)), ('status', 'completed')]
    if fault == 'duplicate_version': pairs.append(('expected_state_version', str(version)))
    if fault == 'duplicate_status': pairs.append(('status', 'dismissed'))
    if fault == 'unknown': pairs.append(('raw_state', '{}'))
    if fault == 'long_note': pairs.append(('note', '字' * 4001))
    if fault == 'many_fields': pairs.extend((f'field-{i}', 'x') for i in range(10))
    body = urlencode(pairs).encode()
    if fault == 'large_body': body += b'&note=' + b'x' * (65 * 1024)
    if fault == 'bad_utf8': body += b'&note=%FF'
    response = client.post(f'{prefix}/sessions/{sid}/keeper/prompts/{pid}/status', content=body,
        headers={'content-type': 'application/x-www-form-urlencoded'})
    assert response.status_code == 400
    assert _get_snapshot(client, sid) == before


@pytest.mark.parametrize('prefix', ['/app', '/playtest'])
def test_failed_private_note_is_escaped_and_not_persisted_or_shared(client: TestClient, prefix: str) -> None:
    sid, pid, version = prepared(client)
    secret = '<script>keeper-private-unsubmitted</script>'
    before = _get_snapshot(client, sid)
    response = client.post(f'{prefix}/sessions/{sid}/keeper/prompts/{pid}/status', data={
        'operator_id': 'keeper-1', 'expected_state_version': version + 1, 'status': 'completed', 'note': secret,
    })
    assert response.status_code == 409
    assert secret not in response.text and '&lt;script&gt;keeper-private-unsubmitted&lt;/script&gt;' in response.text
    assert '仅此页保留，未写入历史' in response.text
    assert _get_snapshot(client, sid) == before
    for path in [f'/app/sessions/{sid}/keeper', f'/app/sessions/{sid}/investigator/investigator-1',
                 f'/sessions/{sid}/state?viewer_role=investigator&viewer_id=investigator-1', f'/app/sessions/{sid}/recap']:
        assert 'keeper-private-unsubmitted' not in client.get(path).text


def test_concurrent_keeper_decisions_commit_only_one(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, pid, version = prepared(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    barrier = Barrier(2)
    original = service.repository.save
    def save(session, **kwargs):
        if kwargs.get('reason') == 'keeper_prompt_status_updated': barrier.wait(timeout=10)
        return original(session, **kwargs)
    monkeypatch.setattr(service.repository, 'save', save)
    def submit(decision: str) -> str:
        try:
            service.update_keeper_prompt_status(sid, pid, UpdateKeeperPromptRequest(
                operator_id='keeper-1', expected_state_version=version, status=decision, add_notes=[decision],
            ))
            return 'saved'
        except ConflictError:
            return 'conflict'
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, ['completed', 'dismissed']))
    assert sorted(results) == ['conflict', 'saved']
    after = service.repository.get(sid)
    assert after.state_version == version + 1
    assert len(after.audit_log) == len(before.audit_log) + 1
    assert len(after.progress_state.queued_kp_prompts[0].notes) == 1


def test_failed_snapshot_rolls_back_status_note_and_audit(client: TestClient) -> None:
    from sqlalchemy import event
    from coc_runner.infrastructure.models import SessionSnapshotRecord
    sid, pid, version = prepared(client)
    before = _get_snapshot(client, sid)
    def fail(*args):
        raise RuntimeError('injected prompt snapshot failure')
    event.listen(SessionSnapshotRecord, 'before_insert', fail)
    try:
        with pytest.raises(RuntimeError, match='prompt snapshot failure'):
            client.post(f'/sessions/{sid}/keeper-prompts/{pid}/status', json={
                'operator_id': 'keeper-1', 'expected_state_version': version, 'status': 'completed', 'add_notes': ['未能保存'],
            })
    finally:
        event.remove(SessionSnapshotRecord, 'before_insert', fail)
    assert _get_snapshot(client, sid) == before


@pytest.mark.parametrize('prefix', ['/app', '/playtest'])
def test_stale_sanity_completion_does_not_apply_a_condition(client: TestClient, monkeypatch: pytest.MonkeyPatch, prefix: str) -> None:
    sid, keeper, actors = _create_active_session(client)
    pid = _queue_aftermath(client, monkeypatch, sid, keeper, actors[0])
    version = _get_snapshot(client, sid)['state_version']
    first = client.post(f'/sessions/{sid}/keeper-prompts/{pid}/status', json={
        'operator_id': keeper, 'expected_state_version': version, 'status': 'acknowledged',
    })
    assert first.status_code == 200
    before = _get_snapshot(client, sid)
    response = client.post(f'{prefix}/sessions/{sid}/keeper/prompts/{pid}/status', data={
        'operator_id': keeper, 'expected_state_version': version, 'status': 'completed',
        'aftermath_label': '未获确认的旧页标签', 'duration_rounds': '3',
    })
    assert response.status_code == 409
    assert _get_snapshot(client, sid) == before
    assert _resolve(client, sid, keeper, pid).status_code in {200, 303}
    resolved = _get_snapshot(client, sid)
    assert client.post(f'{prefix}/sessions/{sid}/keeper/prompts/{pid}/status', data={
        'operator_id': keeper, 'expected_state_version': before['state_version'], 'status': 'completed',
        'aftermath_label': '未获确认的旧页标签', 'duration_rounds': '3',
    }).status_code == 409
    assert _get_snapshot(client, sid) == resolved


def test_prompt_acknowledgement_does_not_save_unrelated_read_repairs(client: TestClient) -> None:
    sid, pid, _ = prepared(client)
    service = client.app.state.session_service
    raw = service.repository.get(sid)
    version = raw.state_version
    raw.canonical_state = None
    raw.state_version += 1
    service.repository.save(raw, expected_version=version, reason='synthetic_missing_canonical')
    assert service.repository.get(sid).canonical_state is None
    service.update_keeper_prompt_status(sid, pid, UpdateKeeperPromptRequest(
        operator_id='keeper-1', expected_state_version=raw.state_version, status='acknowledged',
    ))
    assert service.repository.get(sid).canonical_state is None


@pytest.mark.parametrize('prefix', ['/app', '/playtest', ''])
def test_investigator_cannot_use_any_prompt_write_entry(client: TestClient, prefix: str) -> None:
    sid, pid, version = prepared(client)
    before = _get_snapshot(client, sid)
    access = client.app.state.session_role_access
    origin = 'http://127.0.0.1'
    actor = TestClient(client.app, base_url=origin)
    try:
        actor.get(f'/app/sessions/{sid}/join')
        joined = actor.post(f'/app/sessions/{sid}/join', data={'code': access.code_for(sid, 'investigator-1')}, headers={'Origin': origin})
        assert joined.status_code == 200
        payload = {'operator_id': 'keeper-1', 'expected_state_version': version, 'status': 'completed'}
        path = f'{prefix}/sessions/{sid}/keeper/prompts/{pid}/status' if prefix else f'/sessions/{sid}/keeper-prompts/{pid}/status'
        response = actor.post(path, **({'data': payload} if prefix else {'json': payload}), headers={'Origin': origin})
        assert response.status_code == 403
    finally:
        actor.close()
    assert _get_snapshot(client, sid) == before


def test_saved_prompt_and_private_note_survive_app_restart(client: TestClient) -> None:
    from coc_runner.main import create_app
    from coc_runner.config import Settings
    sid, pid, version = prepared(client)
    response = client.post(f'/sessions/{sid}/keeper-prompts/{pid}/status', json={
        'operator_id': 'keeper-1', 'expected_state_version': version, 'status': 'completed',
        'add_notes': ['Keeper 私密裁定：证人需复核，不能对全队公开。'],
    })
    assert response.status_code == 200
    before = _get_snapshot(client, sid)
    engine = client.app.state.session_service.repository.session_factory.kw['bind']
    with TestClient(create_app(Settings(db_url=str(engine.url)))) as restarted:
        assert _get_snapshot(restarted, sid) == before
        assert restarted.post(f'/sessions/{sid}/keeper-prompts/{pid}/status', json={
            'operator_id': 'keeper-1', 'expected_state_version': version, 'status': 'completed',
        }).status_code == 409
        assert _get_snapshot(restarted, sid) == before
        assert 'Keeper 私密裁定' not in restarted.get(f'/sessions/{sid}/state', params={
            'viewer_role': 'investigator', 'viewer_id': 'investigator-1',
        }).text
