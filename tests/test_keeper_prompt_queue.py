from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from urllib.parse import urlencode

import pytest

from fastapi.testclient import TestClient
from tests.helpers import make_participant, make_scenario


def prepare_queue(client: TestClient, *, count: int = 23, archived: int = 2) -> tuple[str, list[str]]:
    scenes = [{'scene_id': sid, 'title': title, 'summary': title + '的调查现场', 'revealed': True}
              for sid, title in [('scene-lobby', '旅店前厅'), ('scene-warehouse', '码头仓库'), ('scene-lighthouse', '旧灯塔')]]
    prompts = [{'prompt_text': f'私密待办 {i:02d}：' + ('守灯人的旧证词' if i == count - 1 else '核对账页'),
        'category': ['npc_reaction', 'evidence_follow_up', 'scene_follow_up'][i % 3],
        'scene_id': scenes[i % 3]['scene_id'], 'priority': 'medium',
        'reason': f'Keeper-only 核对项 {i:02d}'} for i in range(count)]
    started = client.post('/sessions/start', json={'keeper_name': 'Keeper', 'keeper_id': 'keeper-1',
        'scenario': make_scenario(scenes=scenes, start_scene_id='scene-lobby',
            clues=[{'clue_id': 'ledger', 'title': '航运账页', 'text': '日期与船员证词不符。', 'visibility_scope': 'kp_only'}],
            beats=[{'beat_id': 'ledger-beat', 'title': '对照账页', 'start_unlocked': True,
                'complete_conditions': {'clue_discovered': {'clue_id': 'ledger'}},
                'consequences': [{'queue_kp_prompts': prompts}]}]),
        'participants': [make_participant(f'investigator-{i}', f'调查员{i}') for i in range(1, 5)],
    })
    assert started.status_code == 201, started.text
    sid = started.json()['session_id']
    discovered = client.post(f'/sessions/{sid}/player-action', json={'actor_id': 'investigator-1',
        'action_text': '我核对船员留下的账页。', 'structured_action': {'type': 'review_ledger'},
        'effects': {'clue_state_effects': [{'clue_id': 'ledger', 'status': 'shared_with_party',
            'share_with_party': True, 'add_discovered_by': ['investigator-1'], 'discovered_via': 'review_ledger'}]},
    })
    assert discovered.status_code == 202, discovered.text
    service = client.app.state.session_service
    ids = [p.prompt_id for p in service.repository.get(sid).progress_state.queued_kp_prompts]
    assert len(ids) == count
    for index in range(archived):
        updated = client.post(f'/sessions/{sid}/keeper-prompts/{ids[index]}/status', json={
            'operator_id': 'keeper-1', 'expected_state_version': service.repository.get(sid).state_version,
            'status': 'completed' if index % 2 == 0 else 'dismissed', 'add_notes': [f'已保存的私人说明 {index}'],
        })
        assert updated.status_code == 200, updated.text
    return sid, ids


def test_every_pending_prompt_has_a_reachable_keeper_entry(client: TestClient) -> None:
    sid, ids = prepare_queue(client)
    response = client.get(f'/app/sessions/{sid}/keeper/prompts')
    assert response.status_code == 200
    assert '完整待办' in response.text
    found: list[str] = []
    for page in range(1, 4):
        result = client.get(f'/app/sessions/{sid}/keeper/prompts?page={page}')
        assert result.status_code == 200
        found.extend(re.findall(r'data-keeper-prompt-id="([^"]+)"', result.text))
    assert len(found) == len(set(found)) == 21
    assert found == ids[2:]
    selected = client.get(f'/app/sessions/{sid}/keeper/prompts?prompt={ids[-1]}')
    assert '守灯人的旧证词' in selected.text
    assert f'action="/app/sessions/{sid}/keeper/prompts/{ids[-1]}/resolve?' in selected.text


def state(client: TestClient, sid: str):
    return client.app.state.session_service.repository.get(sid)


def submit(client: TestClient, sid: str, pid: str, **changes: object):
    form = {'operator_id': 'keeper-1', 'expected_state_version': state(client, sid).state_version,
        'status': 'completed'} | changes
    return client.post(f'/app/sessions/{sid}/keeper/prompts/{pid}/resolve?page=3', data=form, follow_redirects=False)


@pytest.mark.parametrize('filter_text,expected', [
    ('status=completed', [0]), ('status=dismissed', [1]), ('search=守灯人', [22]),
    ('search=已保存的私人说明&status=all', [0, 1]),
    ('category=npc_reaction&scene=scene-lobby', list(range(3, 23, 3))),
    ('scene=scene-lighthouse', list(range(2, 23, 3))),
    ('search=绝不存在的证词', []),
])
def test_filters_find_only_matching_saved_records_without_writing(client: TestClient, filter_text: str, expected: list[int]) -> None:
    sid, ids = prepare_queue(client)
    before = state(client, sid)
    response = client.get(f'/app/sessions/{sid}/keeper/prompts?{filter_text}')
    assert response.status_code == 200, response.text
    found = re.findall(r'data-keeper-prompt-id="([^"]+)"', response.text)
    assert set(found) == {ids[i] for i in expected}
    assert state(client, sid) == before


def test_every_archive_record_is_reachable_and_ended_detail_has_no_write_form(client: TestClient) -> None:
    sid, ids = prepare_queue(client)
    found = []
    for page in range(1, 4):
        found.extend(re.findall(r'data-keeper-prompt-id="([^"]+)"', client.get(
            f'/app/sessions/{sid}/keeper/prompts?status=all&page={page}').text))
    assert len(found) == len(set(found)) == len(ids)
    for index in [0, 1]:
        html = client.get(f'/app/sessions/{sid}/keeper/prompts?status=all&prompt={ids[index]}').text
        assert f'已保存的私人说明 {index}' in html and '此条已结束，仅供回顾' in html
        assert f'/keeper/prompts/{ids[index]}/resolve?' not in html


def test_tail_prompt_can_be_completed_without_touching_other_prompts_and_refresh_is_read_only(client: TestClient) -> None:
    sid, ids = prepare_queue(client)
    before = state(client, sid)
    response = submit(client, sid, ids[-1], note='守灯人的保密追问已核对。')
    assert response.status_code == 303, response.text
    assert response.headers['location'].startswith(f'/app/sessions/{sid}/keeper/prompts?')
    after = state(client, sid)
    assert after.state_version == before.state_version + 1
    assert after.progress_state.queued_kp_prompts[:-1] == before.progress_state.queued_kp_prompts[:-1]
    assert after.character_states == before.character_states and after.canonical_state == before.canonical_state
    for _ in range(3):
        page = client.get(response.headers['location'])
        assert page.status_code == 200
        assert '此条已结束，仅供回顾' in page.text and '守灯人的保密追问已核对。' in page.text
        assert '第 2 / 2 页' in page.text
        assert state(client, sid) == after
    assert submit(client, sid, ids[-1], expected_state_version=before.state_version).status_code == 409
    assert submit(client, sid, ids[-1], status='pending').status_code == 400
    assert state(client, sid) == after


def test_priority_and_note_change_does_not_implicitly_acknowledge_or_complete(client: TestClient) -> None:
    sid, ids = prepare_queue(client)
    before = state(client, sid)
    response = submit(client, sid, ids[-1], status='', priority='high', note='先检查这份口供。')
    assert response.status_code == 303, response.text
    after = state(client, sid)
    assert after.progress_state.queued_kp_prompts[-1].status.value == 'pending'
    assert after.progress_state.queued_kp_prompts[-1].priority.value == 'high'
    assert after.progress_state.queued_kp_prompts[-1].notes == ['先检查这份口供。']
    assert after.progress_state.queued_kp_prompts[:-1] == before.progress_state.queued_kp_prompts[:-1]
    page = client.get(f'/app/sessions/{sid}/keeper/prompts')
    assert re.findall(r'data-keeper-prompt-id="([^"]+)"', page.text)[0] == ids[-1]


@pytest.mark.parametrize('query', ['status=unknown', 'page=0', 'page=-1', 'page=10001', 'page=abc',
    'search=' + '字'*121, 'return_to=https://example.invalid', 'prompt=' + 'x'*161])
def test_invalid_queries_are_rejected_before_any_action(client: TestClient, query: str) -> None:
    sid, ids = prepare_queue(client)
    before = state(client, sid)
    assert client.get(f'/app/sessions/{sid}/keeper/prompts?{query}').status_code == 400
    result = client.post(f'/app/sessions/{sid}/keeper/prompts/{ids[-1]}/resolve?{query}', data={
        'operator_id': 'keeper-1', 'expected_state_version': before.state_version, 'status': 'completed',
    }, follow_redirects=False)
    assert result.status_code == 400
    assert 'location' not in result.headers
    assert state(client, sid) == before


@pytest.mark.parametrize('changes', [
    {'expected_state_version': ''}, {'expected_state_version': 0}, {'priority': 'urgent'},
    {'status': 'unknown'}, {'status': '', 'priority': '', 'note': ''}, {'note': '字' * 4001},
])
def test_invalid_submissions_preserve_all_state(client: TestClient, changes: dict[str, object]) -> None:
    sid, ids = prepare_queue(client)
    before = state(client, sid)
    assert submit(client, sid, ids[-1], **changes).status_code in {400, 422}
    assert state(client, sid) == before


def test_stale_note_is_visible_only_in_the_error_response_and_is_html_escaped(client: TestClient) -> None:
    sid, ids = prepare_queue(client)
    before = state(client, sid)
    note = '<script>未保存的私密口供</script>'
    failed = submit(client, sid, ids[-1], note=note, expected_state_version=before.state_version - 1)
    assert failed.status_code == 409
    assert note not in failed.text and '&lt;script&gt;未保存的私密口供&lt;/script&gt;' in failed.text
    assert '仅此页保留，未写入历史' in failed.text
    assert state(client, sid) == before
    assert '未保存的私密口供' not in client.get(f'/app/sessions/{sid}/keeper/prompts?prompt={ids[-1]}').text


@pytest.mark.parametrize('role', ['investigator-1', 'investigator-2', 'investigator-3', 'investigator-4', 'anonymous'])
def test_only_keeper_can_read_or_write_the_complete_queue(client: TestClient, role: str) -> None:
    sid, ids = prepare_queue(client)
    before = state(client, sid)
    origin = 'http://127.0.0.1'
    actor = TestClient(client.app, base_url=origin)
    try:
        actor.get(f'/app/sessions/{sid}/join')
        if role != 'anonymous':
            joined = actor.post(f'/app/sessions/{sid}/join', data={
                'code': client.app.state.session_role_access.code_for(sid, role)}, headers={'Origin': origin})
            assert joined.status_code == 200
        for query in ['status=all', 'search=私人说明', f'prompt={ids[-1]}']:
            response = actor.get(f'/app/sessions/{sid}/keeper/prompts?{query}')
            assert response.status_code == 403
            assert '私密待办' not in response.text and '已保存的私人说明' not in response.text
        forged = actor.post(f'/app/sessions/{sid}/keeper/prompts/{ids[-1]}/resolve', data={
            'operator_id': 'keeper-1', 'expected_state_version': before.state_version, 'status': 'completed',
        }, headers={'Origin': origin})
        assert forged.status_code == 403
    finally:
        actor.close()
    assert state(client, sid) == before


def test_queue_links_are_discoverable_from_both_keeper_workspaces_and_missing_items_are_safe(client: TestClient) -> None:
    sid, _ = prepare_queue(client)
    for prefix in ['/app', '/playtest']:
        assert f'href="/app/sessions/{sid}/keeper/prompts"' in client.get(f'{prefix}/sessions/{sid}/keeper').text
    assert client.get(f'/app/sessions/{sid}/keeper/prompts?prompt=missing').status_code == 404
    assert client.get('/app/sessions/missing/keeper/prompts').status_code == 404


def test_queue_never_calls_provider_and_dynamic_text_is_escaped(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, ids = prepare_queue(client)
    def forbidden(*args, **kwargs):
        raise AssertionError('queue must not call a provider')
    monkeypatch.setattr(client.app.state.local_llm_service, 'generate_assistant', forbidden)
    note = '<img src="https://example.invalid/a" onerror="alert(1)">'
    assert submit(client, sid, ids[-1], note=note).status_code == 303
    html = client.get(f'/app/sessions/{sid}/keeper/prompts?status=all&prompt={ids[-1]}&search=' + urlencode({'s': '<script>'})[2:]).text
    assert note not in html and '&lt;img' in html and '<script src=' not in html and '<img ' not in html
    assert 'value="&lt;script&gt;"' in html


def test_queue_sanity_completion_still_requires_explicit_human_ruling(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.test_supervised_san_aftermath_workflow import _create_active_session, _queue_aftermath
    sid, keeper, actors = _create_active_session(client)
    pid = _queue_aftermath(client, monkeypatch, sid, keeper, actors[0])
    before = state(client, sid)
    page = client.get(f'/app/sessions/{sid}/keeper/prompts?prompt={pid}')
    assert '人工确认的理智后续标签' in page.text
    assert submit(client, sid, pid, operator_id=keeper).status_code == 400
    assert state(client, sid) == before
    resolved = submit(client, sid, pid, operator_id=keeper, aftermath_label='害怕钟声', duration_rounds='3')
    assert resolved.status_code == 303, resolved.text
    after = state(client, sid)
    assert after.state_version == before.state_version + 1
    assert '害怕钟声' in client.get(resolved.headers['location']).text
    assert submit(client, sid, pid, operator_id=keeper, expected_state_version=before.state_version,
        aftermath_label='害怕钟声', duration_rounds='3').status_code == 409
    assert state(client, sid) == after


def test_two_concurrent_queue_decisions_save_only_one(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, ids = prepare_queue(client)
    before = state(client, sid)
    service = client.app.state.session_service
    barrier = Barrier(2)
    original = service.repository.save
    def save(session, **kwargs):
        if kwargs.get('reason') == 'keeper_prompt_status_updated': barrier.wait(timeout=10)
        return original(session, **kwargs)
    monkeypatch.setattr(service.repository, 'save', save)
    def decide(choice: str) -> int:
        return submit(client, sid, ids[-1], status=choice, expected_state_version=before.state_version, note=choice).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(decide, ['completed', 'dismissed']))
    assert sorted(outcomes) == [303, 409]
    after = state(client, sid)
    assert after.state_version == before.state_version + 1
    assert len(after.audit_log) == len(before.audit_log) + 1
    assert len(after.progress_state.queued_kp_prompts[-1].notes) == 1


def test_duplicate_priority_field_cannot_make_an_ambiguous_decision(client: TestClient) -> None:
    sid, ids = prepare_queue(client)
    before = state(client, sid)
    body = urlencode([('operator_id', 'keeper-1'), ('expected_state_version', str(before.state_version)),
        ('status', 'completed'), ('priority', 'high'), ('priority', 'low')])
    response = client.post(f'/app/sessions/{sid}/keeper/prompts/{ids[-1]}/resolve', content=body,
        headers={'content-type': 'application/x-www-form-urlencoded'})
    assert response.status_code == 400
    assert state(client, sid) == before


def test_snapshot_failure_rolls_back_queue_processing(client: TestClient) -> None:
    from sqlalchemy import event
    from coc_runner.infrastructure.models import SessionSnapshotRecord
    sid, ids = prepare_queue(client)
    before = state(client, sid)
    def fail(*args):
        raise RuntimeError('injected queue snapshot failure')
    event.listen(SessionSnapshotRecord, 'before_insert', fail)
    try:
        with pytest.raises(RuntimeError, match='queue snapshot failure'):
            submit(client, sid, ids[-1], priority='high', note='事务失败时不得保留。')
    finally:
        event.remove(SessionSnapshotRecord, 'before_insert', fail)
    assert state(client, sid) == before


def test_old_filter_values_remain_visible_after_their_items_disappear(client: TestClient) -> None:
    sid, _ = prepare_queue(client)
    html = client.get(f'/app/sessions/{sid}/keeper/prompts?category=removed-category&scene=removed-scene&page=9999').text
    assert '<option value="removed-category" selected>' in html
    assert '<option value="removed-scene" selected>' in html
    assert '第 1 / 1 页' in html and '没有符合条件的待办' in html
