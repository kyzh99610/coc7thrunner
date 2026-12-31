from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from tests.test_original_scenario_authoring import draft_payload
from tests.test_original_scenario_follow_up import _completed_source, _prefix


@pytest.mark.parametrize('continuing', [False, True])
def test_a_scenario_file_can_be_opened_without_starting_to_write(client: TestClient, continuing: bool) -> None:
    source = _completed_source(client) if continuing else ''
    prefix = _prefix(source) if continuing else '/app/scenarios'
    html = client.get('/app/scenarios/workcopies' + (f'?session_id={source}' if continuing else '')).text
    assert re.search(rf'<form[^>]*action="{prefix}/import"[^>]*enctype="multipart/form-data"', html)
    assert html.count('name="scenario_file"') == 1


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
    assert ('name="roster_investigator-1"' in html) is continuing
    assert service.repository.list_session_ids() == sessions
    assert [service.snapshot_session(session_id) for session_id in sessions] == before
