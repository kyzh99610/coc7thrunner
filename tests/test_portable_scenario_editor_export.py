from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from coc_runner.api.routes.scenario_authoring import draft_form_values
from coc_runner.config import Settings
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.main import create_app
from tests.test_long_scenario_authoring import EditorForm, long_payload
from tests.test_original_scenario_authoring import create, draft_payload, form_payload
from tests.test_original_scenario_follow_up import _completed_source, _form, _prefix
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def _checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _application(file: Path) -> FastAPI:
    return create_app(Settings(db_url=f'sqlite:///{file.as_posix()}', local_llm_enabled=False))


@pytest.mark.parametrize('extended', [False, True])
def test_download_before_creating_any_session_round_trips_between_installations(tmp_path: Path, extended: bool) -> None:
    source = tmp_path / 'sender/local-data/campaigns.sqlite'
    destination = tmp_path / 'receiver/local-data/campaigns.sqlite'
    with TestClient(_application(source)) as sender, TestClient(_application(destination)) as receiver:
        payload = long_payload(at_limit=True) if extended else draft_payload()
        payload['keeper_truth'] = '仅主持人须知的真相；请按原样保留。'
        if extended:
            payload['suggested_campaign_era'] = '1920s'
        draft = ScenarioAuthoringDraft.model_validate(payload)
        start = sender.get('/app/scenarios/new')
        assert '下载可开团剧本' in start.text and 'formaction="/app/scenarios/export"' in start.text
        source_before, dest_before = _checksum(source), _checksum(destination)
        form = draft_form_values(draft) | {
            'keeper_name': '不导出的主持人', 'playtest_group': '不导出的分组', 'investigator_1_name': '不导出的席位',
            'investigator_1_inventory': '不导出的物品', 'investigator_1_source_id': 'not-a-file-field',
            'investigator_1_luck': '13', 'campaign_era': 'modern', 'financial_reference': 'modern',
            'workcopy_id': 'e' * 32, 'workcopy_revision': '77', 'authoring_confirmed': 'false',
        }
        response = sender.post('/app/scenarios/export', data=form)
        assert response.status_code == 200 and response.headers['content-type'] == 'application/json'
        assert response.headers['cache-control'] == 'no-store' and response.headers['x-content-type-options'] == 'nosniff'
        assert response.headers['content-disposition'].startswith('attachment;')
        assert ScenarioAuthoringDraft.model_validate_json(response.content) == draft
        assert not any(word in response.text for word in ('不导出的', 'authoring_confirmed', 'workcopy_revision', 'investigator_1_luck'))
        assert sender.post('/app/scenarios/export', data=form | {'investigator_1_name': '又一个不要导出的名字'}).content == response.content
        imported = receiver.post('/app/scenarios/import', files={'scenario_file': (
            'original-scenario.json', response.content, 'application/json',
        )})
        assert imported.status_code == 200
        assert _checksum(source) == source_before and _checksum(destination) == dest_before
        fresh_values = EditorForm(imported.text).values
        if extended:
            assert fresh_values['campaign_era'] == '1920s'
        sid = create(receiver, fresh_values | {'keeper_name': '另一台电脑的 Keeper', 'investigator_1_name': '新的调查员',
            'authoring_confirmed': 'true', 'campaign_settings_version': '1', 'campaign_era_review_confirmed': 'true',
            'financial_reference': '1920s' if extended else 'modern'})
        session = receiver.app.state.session_service.repository.get(sid)
        assert session.scenario.authoring_source == draft and session.participants[0].display_name == '新的调查员'
        assert not sender.app.state.session_service.repository.list_session_ids()


def test_browser_newlines_preserve_full_length_notes_through_export_and_creation(client: TestClient) -> None:
    payload = draft_payload()
    payload['keeper_truth'] = '甲' * 1999 + '\n\n' + '乙' * 1999
    payload['scenes'][0]['keeper_notes'] = '先问来意。\n\n确认后再给回信。'
    original = ScenarioAuthoringDraft.model_validate(payload)
    fields = form_payload() | draft_form_values(original)
    submitted = {name: value.replace('\n', '\r\n') for name, value in fields.items()}

    excessive = submitted | {'keeper_truth': submitted['keeper_truth'] + '丙'}
    assert client.post('/app/scenarios/create', data=excessive, follow_redirects=False).status_code == 400
    assert client.post('/app/scenarios/preview', data=submitted).status_code == 200
    download = client.post('/app/scenarios/export', data=submitted)
    assert download.status_code == 200
    assert ScenarioAuthoringDraft.model_validate_json(download.content) == original
    repository = client.app.state.session_service.repository
    assert not repository.list_session_ids()
    sid = create(client, submitted)
    assert repository.get(sid).scenario.authoring_source == original


def test_follow_up_editor_can_export_without_rewriting_or_attaching_to_source(client: TestClient) -> None:
    source = _completed_source(client, count=4)
    service = client.app.state.session_service
    before = service.snapshot_session(source)
    form = _form(client, source) | {'authoring_confirmed': 'false', 'carryover_confirmed': 'false'}
    base = _prefix(source)
    assert f'formaction="{base}/export"' in client.get(base).text
    result = client.post(base + '/export', data=form)
    assert result.status_code == 200
    assert result.json()['title'] == form['title']
    assert not any(term in result.text for term in ('carryover_confirmed', 'previous_session_id', '私密治疗备注', source))
    assert service.snapshot_session(source) == before and service.repository.list_session_ids() == [source]
    assert client.post('/app/scenarios/import', files={'scenario_file': ('copy.json', result.content, 'application/json')}).status_code == 200
    assert service.repository.list_session_ids() == [source]


def test_export_refuses_incomplete_oversized_or_ambiguous_payload_without_writing(client: TestClient) -> None:
    form = form_payload() | {'title': '仍在写的案件', 'hook': '', 'keeper_truth': '<b>仅主持人</b>'}
    incomplete = client.post('/app/scenarios/export', data=form)
    assert incomplete.status_code == 400 and 'attachment' not in incomplete.headers.get('content-disposition', '')
    assert '仍在写的案件' in incomplete.text and '<b>仅主持人</b>' not in incomplete.text
    for body in ('title=first&title=second', 'authoritative_state=not-allowed', 'add_row=npc'):
        response = client.post('/app/scenarios/export', content=body,
                               headers={'content-type': 'application/x-www-form-urlencoded'})
        assert response.status_code == 400 and 'content-disposition' not in response.headers
    large = long_payload(at_limit=True)
    for scene in large['scenes']:
        scene.update(summary='雨' * 1200, keeper_notes='密' * 2000)
    too_big = client.post('/app/scenarios/export', data=draft_form_values(ScenarioAuthoringDraft.model_validate(large)))
    assert too_big.status_code == 400 and 'content-disposition' not in too_big.headers
    assert not client.app.state.session_service.repository.list_session_ids()


def test_download_actions_require_local_same_origin_and_keeper_scope(tmp_path: Path) -> None:
    path = tmp_path / 'local-data/campaigns.sqlite'
    app = create_app(Settings(db_url=f'sqlite:///{path.as_posix()}', local_llm_enabled=False))
    with _network_client(app) as keeper, _network_client(app) as player, _network_client(app) as stranger:
        keeper.headers['origin'] = LOCAL_ORIGIN
        assert keeper.get('/app/scenarios/new').status_code == 200
        assert keeper.post('/app/scenarios/export', data=form_payload(), headers={'origin': 'https://untrusted.invalid'}).status_code == 403
        sid = create(keeper, form_payload())
        access = keeper.app.state.session_role_access
        player.get(f'/app/sessions/{sid}/join')
        assert player.post(f'/app/sessions/{sid}/join', data={'code': access.code_for(sid, 'investigator-1')},
                           headers={'origin': LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        for visitor in (player, stranger):
            for route in ('/app/scenarios/export', _prefix(sid) + '/export'):
                denial = visitor.post(route, data=form_payload(), headers={'origin': LOCAL_ORIGIN})
                assert denial.status_code == 403 and 'content-disposition' not in denial.headers
