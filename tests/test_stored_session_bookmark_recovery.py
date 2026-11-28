from __future__ import annotations

import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.session_autosaves import SessionAutosaveService
from coc_runner.config import Settings
from coc_runner.domain.errors import StoredSessionUnreadable
from coc_runner.domain.models import SessionStartRequest
from coc_runner.domain.session_autosave import AutosaveRestoreRequest
from coc_runner.infrastructure.models import SessionRecord, SessionSnapshotRecord
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario
from tests.restore_helpers import restore_form
from tests.test_original_scenario_follow_up import _completed_source, _create_follow_up, _form
from tests.test_session_autosave_recovery import ORIGIN, _all_rows, _join, _network, _start


PRIVATE = '未通过存档核验的私密标记'


@pytest.mark.parametrize('damage', ['json', 'identity', 'version', 'status', 'language'])
def test_bookmarks_reject_damaged_current_save_before_loading_any_role_data(tmp_path: Path, damage: str) -> None:
    path = tmp_path / 'bookmark.sqlite'
    app = create_app(Settings(db_url=f'sqlite:///{path.as_posix()}', local_llm_enabled=False))
    sid = 'session-stored-bookmark-target'
    base = f'/app/sessions/{sid}'
    autosaves = base + '/keeper/autosaves'
    with _network(app) as keeper, _network(app) as player, _network(app) as unjoined:
        access = app.state.session_role_access
        access.reserve(sid)
        service = app.state.session_service
        service.start_session(SessionStartRequest(session_id=sid, keeper_name='测试 Keeper', scenario=make_scenario(),
            participants=[make_participant('investigator-1', '测试调查员')]))
        _join(keeper, sid, 'keeper')
        _join(player, sid, 'investigator-1')
        player_url = base + '/investigator/investigator-1'
        assert player.get(player_url).status_code == 200
        with service.repository.session_factory.begin() as db:
            record = db.get(SessionRecord, sid)
            value = json.loads(record.session_json)
            value['scenario']['title'] = PRIVATE
            if damage == 'identity':
                value['session_id'] = 'different-private-session'
            elif damage == 'version':
                value['state_version'] = record.current_version + 1
            elif damage == 'status':
                value['status'] = 'active' if record.status != 'active' else 'paused'
            elif damage == 'language':
                value['language_preference'] = 'en-US' if record.language_preference != 'en-US' else 'zh-CN'
            record.session_json = '{' + PRIVATE if damage == 'json' else json.dumps(value, ensure_ascii=False)

        before = hashlib.sha256(path.read_bytes()).hexdigest()
        for url in (base, base + '/keeper', base + '/keeper/module'):
            response = keeper.get(url)
            assert response.status_code == 409
            assert response.headers['Cache-Control'] == 'no-store'
            assert f'href="{autosaves}"' in response.text
            assert '不会覆盖或删除原团' in response.text
            assert PRIVATE not in response.text and 'different-private-session' not in response.text
            assert '<form' not in response.text
        assert f'href="{autosaves}"' in keeper.get('/app/sessions').text
        assert keeper.get(autosaves).status_code == 200
        for suffix in ('', '/recap'):
            response = player.get(player_url + suffix)
            assert response.status_code == 409 and '请联系主持人' in response.text
            assert '查看历史并安全恢复' not in response.text and autosaves not in response.text
            assert PRIVATE not in response.text
        for suffix in ('/live', '/recap/export?format=json'):
            response = player.get(player_url + suffix)
            assert response.status_code == 409
            assert response.json()['detail']['code'] == 'stored_session_unreadable'
            assert 'Content-Disposition' not in response.headers and PRIVATE not in response.text
        for visitor, route in ((player, autosaves), (unjoined, base + '/keeper'), (unjoined, player_url)):
            denied = visitor.get(route)
            assert denied.status_code == 403
            assert '存档暂时无法读取' not in denied.text and PRIVATE not in denied.text
        assert hashlib.sha256(path.read_bytes()).hexdigest() == before


def test_keeper_can_restore_damaged_linked_case_without_forking_the_predecessor(client: TestClient) -> None:
    parent = _completed_source(client, count=4)
    child_id = _create_follow_up(client, parent, _form(client, parent))
    service = client.app.state.session_service
    repository = service.repository
    original = repository.get(child_id)
    saved = SessionAutosaveService(service).list_page(child_id).items[0]
    with repository.session_factory.begin() as db:
        db.get(SessionRecord, child_id).session_json = '{' + PRIVATE

    bookmark = client.get(f'/app/sessions/{child_id}/keeper')
    base = f'/app/sessions/{child_id}/keeper/autosaves'
    assert bookmark.status_code == 409 and f'href="{base}"' in bookmark.text
    assert client.get(base, params={'selected': saved.snapshot_id}).status_code == 200
    before = _all_rows(client)
    form = restore_form(client, child_id, 'autosave', saved.snapshot_id)[1]
    response = client.post(f'{base}/{saved.snapshot_id}/restore', data=form, follow_redirects=False)
    assert response.status_code == 303, response.status_code
    copied_id = urlsplit(response.headers['location']).path.split('/')[3]
    assert copied_id not in {parent, child_id}
    assert client.get(response.headers['location']).status_code == 200
    copy = repository.get(copied_id)
    assert copy.continuity is None
    assert copy.character_states == original.character_states
    assert copy.campaign_world_memory_history == original.campaign_world_memory_history
    assert repository.has_follow_up_session(parent)
    assert repository.list_follow_up_sessions(parent) == []
    assert _create_follow_up_attempt(client, parent) == 409
    assert client.post(f'{base}/{saved.snapshot_id}/restore', data=form,
                       follow_redirects=False).headers['location'].startswith(f'/app/sessions/{copied_id}/keeper')
    after = _all_rows(client)
    assert len(after[0]) == len(before[0]) + 1 and len(after[1]) == len(before[1]) + 1
    assert all(row in after[0] for row in before[0]) and all(row in after[1] for row in before[1])
    access = client.app.state.session_role_access
    original_code = access.code_for(child_id, 'investigator-4')
    assert not access.verify_code(copied_id, 'investigator-4', original_code)


def _create_follow_up_attempt(client: TestClient, parent: str) -> int:
    return client.post(f'/app/sessions/{parent}/keeper/follow-up/scenario/create', data=_form(client, parent),
                       follow_redirects=False).status_code


def test_direct_restore_helpers_also_leave_existing_campaign_relationship_intact(client: TestClient) -> None:
    parent = _completed_source(client)
    child_id = _create_follow_up(client, parent, _form(client, parent))
    service = client.app.state.session_service
    saved = SessionAutosaveService(service)
    item = saved.list_page(child_id).items[0]
    direct = saved.restore(child_id, item.snapshot_id, AutosaveRestoreRequest(
        expected_snapshot_version=item.version, restore_as_new_session_confirmed=True,
    ), new_session_id='session-independent-legacy-autosave')
    created = client.post(f'/app/sessions/{child_id}/keeper/checkpoints/create', data={'label': '独立恢复验证'})
    assert created.status_code == 200
    checkpoint = service.list_checkpoints(child_id).checkpoints[0]
    restored = client.post(f'/sessions/{child_id}/checkpoints/{checkpoint.checkpoint_id}/restore', json={})
    assert restored.status_code == 201
    for sid in (direct.new_session_id, restored.json()['new_session_id']):
        copy = service.repository.get(sid)
        assert copy.continuity is None and copy.participants == service.repository.get(child_id).participants
    assert [item.session_id for item in service.list_follow_up_sessions(parent)] == [child_id]


def test_same_database_snapshot_with_wrong_session_identity_cannot_rollback(client: TestClient) -> None:
    sid = _start(client)
    repository = client.app.state.session_service.repository
    saved = repository.list_autosaves(sid)[0]
    with repository.session_factory.begin() as db:
        row = db.get(SessionSnapshotRecord, saved.snapshot_id)
        state = json.loads(row.session_json)
        state['session_id'] = 'another-synthetic-case'
        state['scenario']['title'] = PRIVATE
        row.session_json = json.dumps(state, ensure_ascii=False)
    before = _all_rows(client)
    with pytest.raises(StoredSessionUnreadable) as error:
        repository.rollback(sid, target_version=saved.version, event_text='不应提交')
    assert PRIVATE not in str(error.value)
    assert _all_rows(client) == before
