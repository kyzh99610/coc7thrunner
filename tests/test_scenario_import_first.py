from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import draft_payload
from tests.test_original_scenario_follow_up import _completed_source, _prefix


@pytest.mark.parametrize('continuing', [False, True])
def test_file_import_is_available_before_the_long_editor(client: TestClient, continuing: bool) -> None:
    page = _prefix(_completed_source(client)) if continuing else '/app/scenarios/new'
    prefix = page if continuing else '/app/scenarios'
    response = client.get(page)

    assert response.status_code == 200
    html = response.text
    heading = html.index('从本地文件导入剧本')
    form = html.index(f'action="{prefix}/import" enctype="multipart/form-data"')
    upload = html.index('type="file" name="scenario_file" accept=".json,.cocdraft,application/json"')
    submit = html.index('>导入并预览</button>')
    editor = html.index(f'action="{prefix}/preview"')
    assert heading < form < upload < submit < editor
    assert html.count('name="scenario_file"') == 1
    assert '请先保存草稿' in html[upload:submit]
    assert '主持手册预览已生成' not in html


@pytest.mark.parametrize('continuing', [False, True])
def test_import_preview_points_to_an_unconfirmed_party_form(client: TestClient, continuing: bool) -> None:
    service = client.app.state.session_service
    prefix = _prefix(_completed_source(client)) if continuing else '/app/scenarios'
    sessions = service.repository.list_session_ids()
    before = [service.snapshot_session(session_id) for session_id in sessions]
    draft = ScenarioAuthoringDraft.model_validate(draft_payload())
    uploaded = {'scenario_file': ('keeper-copy.json', draft.model_dump_json(), 'application/json')}

    response = client.post(f'{prefix}/import', files=uploaded)

    assert response.status_code == 200
    html = response.text
    step = '核对沿用队伍与下一场' if continuing else '前往填写主持人与队伍'
    assert '尚未创建场次。' in html
    assert html.index(f'href="#authoring-party">{step}</a>') < html.index('id="authoring-party" tabindex="-1"')
    assert html.index('href="#authoring-details">返回剧本内容</a>') < html.index('id="authoring-details" tabindex="-1"')
    values = EditorForm(html).values
    assert 'name="authoring_confirmed"' in html and 'authoring_confirmed' not in values
    if continuing:
        assert 'name="carryover_confirmed"' in html and 'carryover_confirmed' not in values
    assert service.repository.list_session_ids() == sessions
    assert [service.snapshot_session(session_id) for session_id in sessions] == before
