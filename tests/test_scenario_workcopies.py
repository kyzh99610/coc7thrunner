from __future__ import annotations

import json
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from coc_runner.api.scenario_writer_access import WRITER_COOKIE
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.scenario_workcopy import ScenarioWorkCopy, SavedScenarioWorkCopy
from coc_runner.infrastructure.database import Database
from coc_runner.infrastructure.local_campaign_archive import CampaignArchiveError, create_campaign_backup, restore_campaign_backup
from coc_runner.infrastructure.models import ScenarioWorkCopyRecord
from coc_runner.main import create_app
from tests.test_original_scenario_authoring import form_payload
from tests.test_original_scenario_follow_up import _completed_source, _counts


ROOT = '/app/scenarios/workcopies'


def _hidden(html: str, name: str) -> str:
    match = re.search(r'name="' + name + r'" value="([^"]*)"', html)
    assert match is not None
    return match[1]


def _partial(client: TestClient) -> dict[str, str]:
    page = client.get('/app/scenarios/new')
    assert page.status_code == 200
    return {'start_request_id':_hidden(page.text, 'start_request_id'),
            'workcopy_id':_hidden(page.text, 'workcopy_id'), 'workcopy_revision':'0',
            'title':'雨线电报局', 'keeper_truth':'PRIVATE_WORKCOPY：不得先告诉玩家的秘密。',
            'scene_3_title':'  后院线缆室  ', 'scene_order':'3,1,2',
            'clue_1_title':'半张电报', 'clue_1_primary_scene':'3', 'clue_1_alternate_scene':'1'}


def _item(client: TestClient, draft_id: str) -> SavedScenarioWorkCopy:
    return client.app.state.scenario_workcopy_service.get(client.cookies.get(WRITER_COOKIE), draft_id)


def test_incomplete_draft_saves_without_game_or_provider_and_retains_exact_text(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    form = _partial(client)
    monkeypatch.setattr(client.app.state.session_service, 'start_session', lambda *args: pytest.fail('draft must not create a session'))
    assert client.post('/app/scenarios/preview', data=form).status_code == 400
    saved = client.post(ROOT + '/save', data=form | {'keeper_name':'不应保存', 'investigator_1_name':'不应保存', 'authoring_confirmed':'true'})
    assert saved.status_code == 200 and '未完成剧本已保存' in saved.text
    item = _item(client, form['workcopy_id'])
    assert item.revision == 1 and item.content.fields['scene_3_title'] == '  后院线缆室  '
    assert not {'keeper_name','investigator_1_name','authoring_confirmed','start_request_id','workcopy_id'} & item.content.fields.keys()
    assert _counts(client) == (0, 0)
    opened = client.get(ROOT + '/' + item.draft_id)
    assert opened.status_code == 200 and 'PRIVATE_WORKCOPY' in opened.text
    assert _hidden(opened.text, 'start_request_id') != form['start_request_id']
    assert _hidden(opened.text, 'workcopy_revision') == '1'
    assert 'name="scene_order" value="3,1,2"' in opened.text
    assert 'name="authoring_confirmed" value="true" checked' not in opened.text


def test_saved_draft_survives_app_restart_with_persistent_browser_ownership(client: TestClient) -> None:
    form = _partial(client)
    assert client.post(ROOT + '/save', data=form).status_code == 200
    token = client.cookies.get(WRITER_COOKIE)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        restarted.cookies.set(WRITER_COOKIE, token, path='/app')
        page = restarted.get(ROOT + '/' + form['workcopy_id'])
        assert page.status_code == 200 and 'PRIVATE_WORKCOPY' in page.text
        assert restarted.app.state.session_service.repository.list_sessions() == []


def test_cookie_is_private_and_only_hash_is_stored(client: TestClient) -> None:
    page = client.get('/app/scenarios/new')
    cookie = page.headers.get('set-cookie', '')
    assert WRITER_COOKIE in cookie and 'HttpOnly' in cookie and 'SameSite=strict' in cookie and 'Path=/app' in cookie
    form = _partial(client)
    client.post(ROOT + '/save', data=form)
    repository = client.app.state.session_service.repository
    with repository.session_factory() as db:
        row = db.get(ScenarioWorkCopyRecord, form['workcopy_id'])
        assert row.owner_hash != client.cookies.get(WRITER_COOKIE)
        assert len(row.owner_hash) == 64 and client.cookies.get(WRITER_COOKIE) not in row.content_json


def test_other_browser_cannot_list_read_export_or_replace_private_draft(client: TestClient) -> None:
    form = _partial(client)
    client.post(ROOT + '/save', data=form)
    before = _item(client, form['workcopy_id'])
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as other:
        other.get('/app/scenarios/new')
        assert 'PRIVATE_WORKCOPY' not in other.get(ROOT).text and '雨线电报局' not in other.get(ROOT).text
        for suffix in ('', '/export'):
            page = other.get(ROOT + '/' + form['workcopy_id'] + suffix)
            assert page.status_code == 404 and 'PRIVATE_WORKCOPY' not in page.text
        assert other.post(ROOT + '/save', data=form | {'title':'试图覆盖'}).status_code == 400
    assert _item(client, form['workcopy_id']) == before


def test_duplicate_save_and_stale_tab_never_overwrite_newer_content(client: TestClient) -> None:
    form = _partial(client)
    assert client.post(ROOT + '/save', data=form).status_code == 200
    assert client.post(ROOT + '/save', data=form).status_code == 200
    assert _item(client, form['workcopy_id']).revision == 1
    newer = form | {'workcopy_revision':'1', 'title':'新版本：雨线电报局'}
    assert client.post(ROOT + '/save', data=newer).status_code == 200
    stale = client.post(ROOT + '/save', data=form | {'workcopy_revision':'1', 'title':'旧标签页仍在编写'})
    assert stale.status_code == 409 and '旧标签页仍在编写' in stale.text and '未覆盖新版本' in stale.text
    assert _item(client, form['workcopy_id']).title == newer['title']
    copy = client.post(ROOT + '/copy', data=form | {'title':'保留旧标签页副本'})
    assert copy.status_code == 200 and _hidden(copy.text, 'workcopy_id') != form['workcopy_id']
    assert len(client.app.state.scenario_workcopy_service.list(client.cookies.get(WRITER_COOKIE))) == 2


def test_concurrent_updates_save_exactly_one_revision(client: TestClient) -> None:
    form = _partial(client)
    client.post(ROOT + '/save', data=form)
    service = client.app.state.scenario_workcopy_service
    token = client.cookies.get(WRITER_COOKIE)
    barrier = Barrier(2)
    def save(title: str) -> bool:
        barrier.wait(timeout=5)
        try:
            service.save(token, form['workcopy_id'], 1, form | {'title':title})
            return True
        except ConflictError:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(save, ('标签页一', '标签页二'))).count(True) == 1
    assert _item(client, form['workcopy_id']).revision == 2


def test_concurrent_first_save_cannot_replace_another_tabs_content(client: TestClient) -> None:
    form = _partial(client)
    service = client.app.state.scenario_workcopy_service
    token = client.cookies.get(WRITER_COOKIE)
    barrier = Barrier(2)
    def save(title: str) -> bool:
        barrier.wait(timeout=5)
        try:
            service.save(token, form['workcopy_id'], 0, form | {'title':title})
            return True
        except ConflictError:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(save, ('初稿一', '初稿二'))).count(True) == 1
    assert _item(client, form['workcopy_id']).revision == 1


def test_future_revision_is_rejected_even_when_content_matches(client: TestClient) -> None:
    form = _partial(client)
    client.post(ROOT + '/save', data=form)
    before = _item(client, form['workcopy_id'])
    assert client.post(ROOT + '/save', data=form | {'workcopy_revision':'999'}).status_code == 409
    assert _item(client, form['workcopy_id']) == before


def test_workcopy_backup_import_is_content_only_and_never_preconfirms_creation(client: TestClient) -> None:
    form = _partial(client)
    client.post(ROOT + '/save', data=form)
    backup = client.get(ROOT + '/' + form['workcopy_id'] + '/export')
    assert backup.status_code == 200 and '.cocdraft' in backup.headers['content-disposition']
    assert set(backup.json()) == {'format', 'fields'}
    assert backup.headers['cache-control'] == 'no-store'
    imported = client.post('/app/scenarios/import', files={'scenario_file':('draft.cocdraft',backup.content,'application/json')})
    assert imported.status_code == 200 and '未完成草稿已载入' in imported.text
    assert _hidden(imported.text, 'workcopy_id') != form['workcopy_id']
    assert _hidden(imported.text, 'workcopy_revision') == '0'
    assert _counts(client) == (0, 0)


@pytest.mark.parametrize('bad', [
    {'session_id':'not-writing'}, {'authoring_confirmed':'true'}, {'private_notes':'not-a-module-field'},
    {'scene_33_title':'too-many'}, {'keeper_truth':False}, {'scene_order':'1,1'},
    {'scene_order':'1,bad'}, {'title':'x'*121},
])
def test_malformed_or_state_bearing_backup_is_rejected_without_data_leak(client: TestClient, bad: dict) -> None:
    payload = {'format':'coc-scenario-workcopy/v1','fields':bad}
    with pytest.raises(ValidationError):
        ScenarioWorkCopy.model_validate(payload)
    page = client.post('/app/scenarios/import', files={'scenario_file':('bad.cocdraft',json.dumps(payload).encode(),'application/json')})
    assert page.status_code == 400 and _counts(client) == (0, 0)


def test_library_escapes_title_and_does_not_embed_hidden_truth(client: TestClient) -> None:
    form = _partial(client) | {'title':'<script>alert(1)</script>'}
    client.post(ROOT + '/save', data=form)
    page = client.get(ROOT)
    assert '&lt;script&gt;' in page.text and '<script>alert(1)</script>' not in page.text
    assert 'PRIVATE_WORKCOPY' not in page.text and '下载私有草稿备份' in page.text


def test_missing_writer_cookie_cannot_save_and_unrecognized_form_fields_fail_closed(client: TestClient) -> None:
    form = _partial(client)
    client.cookies.clear()
    assert client.post(ROOT + '/save', data=form).status_code == 403
    client.get('/app/scenarios/new')
    assert client.post(ROOT + '/save', data=form | {'session_json':'not-allowed'}).status_code == 400
    assert client.app.state.scenario_workcopy_service.list(client.cookies.get(WRITER_COOKIE)) == []


def test_saved_content_still_requires_complete_preview_and_human_confirmation(client: TestClient) -> None:
    form = _partial(client)
    client.post(ROOT + '/save', data=form)
    assert client.post('/app/scenarios/create', data=form | {'authoring_confirmed':'true'}).status_code == 400
    finished = form_payload() | {'workcopy_id':form['workcopy_id'], 'workcopy_revision':'1'}
    assert client.post(ROOT + '/save', data=finished).status_code == 200
    assert client.post('/app/scenarios/preview', data=finished).status_code == 200
    unconfirmed = {key:value for key,value in finished.items() if key != 'authoring_confirmed'}
    assert client.post('/app/scenarios/create', data=unconfirmed).status_code == 400
    assert _counts(client) == (0, 0)
    result = client.post('/app/scenarios/create', data=finished, follow_redirects=False)
    assert result.status_code == 303 and _counts(client) == (1, 1)


def test_follow_up_draft_resumes_in_original_campaign_without_parent_mutation(client: TestClient) -> None:
    sid = _completed_source(client)
    service = client.app.state.session_service
    before, counts = service.snapshot_session(sid), _counts(client)
    prefix = f'/app/sessions/{sid}/keeper/follow-up/scenario'
    page = client.get(prefix)
    values = {'title':'后续案件未写完', 'keeper_truth':'PRIVATE_FOLLOW_UP_WORKCOPY',
        'workcopy_id':_hidden(page.text,'workcopy_id'), 'workcopy_revision':'0',
        'expected_state_version':str(before['state_version']), 'carryover_confirmed':'true',
        'roster_investigator-1':'continue'}
    assert client.post(prefix + '/workcopies/save', data=values).status_code == 200
    item = _item(client, values['workcopy_id'])
    assert not {'expected_state_version','carryover_confirmed','roster_investigator-1'} & item.content.fields.keys()
    opened = client.get(ROOT + '/' + item.draft_id, params={'session_id':sid})
    assert opened.status_code == 200 and '沿用队伍与人物卡' in opened.text
    assert prefix + '/create' in opened.text and 'name="carryover_confirmed" value="true" checked' not in opened.text
    assert service.snapshot_session(sid) == before and _counts(client) == counts


def test_real_localhost_guard_rejects_cross_origin_and_investigator_library_access(client: TestClient) -> None:
    app = create_app(client.app.state.settings.model_copy(deep=True))
    origin = 'http://127.0.0.1:8949'
    with TestClient(app, base_url=origin, client=('127.0.0.1',42000)) as keeper:
        form = _partial(keeper)
        denied = keeper.post(ROOT + '/save', data=form, headers={'origin':'http://foreign.invalid'})
        assert denied.status_code == 403
        assert keeper.post(ROOT + '/save', data=form, headers={'origin':origin}).status_code == 200
        keeper.get('/app/setup')
        started = keeper.post('/app/scenarios/create', data=form_payload(), headers={'origin':origin}, follow_redirects=False)
        assert started.status_code == 303
        sid = started.headers['location'].split('/')[3]
        with TestClient(app, base_url=origin, client=('127.0.0.1',42001)) as player:
            player.get(f'/app/sessions/{sid}/join')
            response = player.post(f'/app/sessions/{sid}/join', data={'code':app.state.session_role_access.code_for(sid,'investigator-1')}, headers={'origin':origin}, follow_redirects=False)
            assert response.status_code == 303
            player.cookies.set(WRITER_COOKIE, keeper.cookies.get(WRITER_COOKIE), path='/app')
            for path in (ROOT, ROOT + '/' + form['workcopy_id'], ROOT + '/' + form['workcopy_id'] + '/export'):
                page = player.get(path)
                assert page.status_code == 403 and 'PRIVATE_WORKCOPY' not in page.text


def test_old_campaign_backup_remains_restorable_after_draft_table_added(tmp_path: Path) -> None:
    root = tmp_path / 'old-campaign'
    path = root / 'local-data/campaigns.sqlite'
    database = Database(f'sqlite:///{path.as_posix()}')
    database.create_all()
    database.engine.dispose()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('DROP TABLE scenario_workcopies')
    backup = create_campaign_backup(root)
    database.create_all()
    database.engine.dispose()
    restored = restore_campaign_backup(root, backup.path)
    assert restored.session_count == 0
    database.create_all()
    with database.engine.connect() as connection:
        assert connection.execute(select(ScenarioWorkCopyRecord)).fetchall() == []
    database.engine.dispose()


def test_restore_does_not_accept_changed_draft_table_schema(tmp_path: Path) -> None:
    root = tmp_path / 'malformed-campaign'
    path = root / 'local-data/campaigns.sqlite'
    database = Database(f'sqlite:///{path.as_posix()}')
    database.create_all()
    database.engine.dispose()
    backup = create_campaign_backup(root)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('ALTER TABLE scenario_workcopies ADD COLUMN unexpected TEXT')
    with pytest.raises(CampaignArchiveError, match='incompatible_schema'):
        restore_campaign_backup(root, backup.path)
