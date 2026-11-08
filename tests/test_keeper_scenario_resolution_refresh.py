from __future__ import annotations

from collections.abc import Iterator
from contextlib import ExitStack
import hashlib
from pathlib import Path
import re
from urllib.parse import urlsplit

import pytest
from httpx import Response

from coc_runner.config import Settings
from coc_runner.main import create_app
from tests.test_keeper_clock_resource_refresh import Table, _state, _submit
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


@pytest.fixture(params=[
    ('midnight_archive', 'conclusion.archive_withdrawal'),
    ('whispering_guesthouse', 'conclusion.guesthouse_withdrawal'),
    ('blackout_clinic', 'conclusion.clinic_withdrawal'),
    ('fog_harbor_bells', 'conclusion.fog_harbor_withdrawal'),
])
def ending_table(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[tuple[Table, str]]:
    template, conclusion = request.param
    db = tmp_path / 'campaign.sqlite'
    app = create_app(Settings(db_url=f'sqlite:///{db.as_posix()}', local_llm_enabled=False))
    with ExitStack() as stack:
        keeper = stack.enter_context(_network_client(app))
        keeper.get('/app/setup')
        made = keeper.post('/app/setup', data={
            'keeper_name': '结局刷新验收主持人', 'scenario_template': template,
            **{f'investigator_{i}_name': f'调查员{i}' for i in range(1, 5)},
        }, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
        assert made.status_code == 303
        sid = made.headers['location'].split('/')[3]
        players = [stack.enter_context(_network_client(app)) for _ in range(4)]
        for index, player in enumerate(players, 1):
            player.get('/app/sessions')
            joined = player.post('/app/join', data={
                'code': app.state.session_role_access.code_for(sid, f'investigator-{index}'),
            }, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
            assert joined.status_code == 303
        table = (app, keeper, players, sid, db)
        assert _submit(table, 'lifecycle', {'target_status': 'active'}).status_code == 303
        if template == 'fog_harbor_bells':
            assert _submit(table, 'reveal/clues/clue.fog_harbor_footprints', {
                'reveal_confirmed': 'true',
            }).status_code == 303
            assert 'beat.fog_harbor_arrival' in _state(table).progress_state.completed_beats
        yield table, conclusion


def _resolve(table: Table, conclusion: str, **extra: object) -> Response:
    return _submit(table, 'scenario-resolution', {
        'conclusion_id': conclusion, 'public_epilogue': '四人保留已核实记录，暂时撤离现场。',
        'keeper_note': 'PRIVATE_ENDING_NOTE_不能进入调查员视图。',
        'resolution_confirmed': 'true', **extra,
    })


def test_every_builtin_ending_redirects_to_saved_get_without_exposing_form_values(
    ending_table: tuple[Table, str],
) -> None:
    table, conclusion = ending_table
    before = _state(table)
    response = _resolve(table, conclusion)
    assert response.status_code == 303
    href = response.headers['location']
    assert urlsplit(href).path == f'/app/sessions/{table[3]}/keeper'
    assert urlsplit(href).fragment == 'keeper-scenario-resolution'
    assert 'PRIVATE_ENDING_NOTE' not in href and '四人保留' not in href
    saved = _state(table)
    assert saved.state_version == before.state_version + 1
    assert saved.status.value == 'completed'
    assert saved.scenario_resolution is not None
    assert saved.scenario_resolution.conclusion_id == conclusion
    assert saved.scenario_resolution.keeper_note == 'PRIVATE_ENDING_NOTE_不能进入调查员视图。'
    assert saved.character_states == before.character_states
    digest = hashlib.sha256(table[4].read_bytes()).hexdigest()
    for _ in range(3):
        page = table[1].get(href)
        assert page.status_code == 200 and page.headers['cache-control'] == 'no-store'
        assert '四人保留已核实记录，暂时撤离现场。' in page.text
        assert '本局结局' in page.text and 'Keeper 已确认' in page.text
        assert _state(table) == saved
    assert hashlib.sha256(table[4].read_bytes()).hexdigest() == digest
    for index, player in enumerate(table[2], 1):
        assert player.get(href).status_code == 403
        path = f'/app/sessions/{table[3]}/investigator/investigator-{index}'
        for url in (path, path + '/recap/export?format=json'):
            page = player.get(url)
            assert page.status_code == 200 and 'PRIVATE_ENDING_NOTE' not in page.text
    duplicate = _resolve(table, conclusion, expected_state_version=before.state_version)
    assert duplicate.status_code in (303, 409)
    assert _state(table) == saved


def test_saved_ending_get_survives_restart_and_does_not_reapply_conclusion(
    ending_table: tuple[Table, str],
) -> None:
    table, conclusion = ending_table
    response = _resolve(table, conclusion)
    assert response.status_code == 303
    saved = _state(table)
    restarted = create_app(table[0].state.settings.model_copy(deep=True))
    with _network_client(restarted) as keeper:
        keeper.get('/app/sessions')
        assert keeper.post('/app/join', data={
            'code': restarted.state.session_role_access.code_for(table[3], 'keeper'),
        }, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        digest = hashlib.sha256(table[4].read_bytes()).hexdigest()
        for _ in range(2):
            page = keeper.get(response.headers['location'])
            assert page.status_code == 200 and '四人保留已核实记录' in page.text
        assert hashlib.sha256(table[4].read_bytes()).hexdigest() == digest
        assert restarted.state.session_service.repository.get(table[3]) == saved


def test_unconfirmed_or_wrong_role_cannot_end_session(ending_table: tuple[Table, str]) -> None:
    table, conclusion = ending_table
    before = _state(table)
    invalid = _resolve(table, conclusion, resolution_confirmed='false')
    assert invalid.status_code in (303, 400)
    assert _state(table) == before
    for player in table[2]:
        denied = player.post(f'/app/sessions/{table[3]}/keeper/scenario-resolution', data={
            'operator_id': before.keeper_id, 'expected_state_version': before.state_version,
            'conclusion_id': conclusion, 'public_epilogue': '越权结局不得保存。',
            'resolution_confirmed': 'true',
        }, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
        assert denied.status_code == 403
    assert _state(table) == before


def test_old_ending_link_after_rollback_reports_current_state_without_false_success(
    ending_table: tuple[Table, str],
) -> None:
    table, conclusion = ending_table
    version = _state(table).state_version
    response = _resolve(table, conclusion)
    assert response.status_code == 303
    assert table[1].post(f'/sessions/{table[3]}/rollback', json={
        'target_version': version,
    }, headers={'origin': LOCAL_ORIGIN}).status_code == 200
    restored = _state(table)
    assert restored.status.value == 'active' and restored.scenario_resolution is None
    page = table[1].get(response.headers['location'])
    assert page.status_code == 200 and '当前没有有效的已确认结局' in page.text
    controls = re.search(r'<article id="keeper-scenario-resolution".*?</article>', page.text, re.S)
    assert controls is not None
    assert '四人保留已核实记录，暂时撤离现场。' not in controls[0]
    assert 'Keeper 结局确认' in controls[0] and 'Keeper 已确认' not in controls[0]
    assert _state(table) == restored
