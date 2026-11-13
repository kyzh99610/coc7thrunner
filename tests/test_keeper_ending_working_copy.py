from __future__ import annotations

import hashlib
from html import escape
import json
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlencode

import pytest
from httpx import Response

from coc_runner.api.web_keeper_ending_copy import (
    KEEPER_ENDING_COPY_SCRIPT, KeeperEndingWorkingCopy, render_keeper_ending_working_copy,
)
from tests.test_keeper_clock_resource_refresh import Table, _state, _submit
from tests.test_keeper_scenario_resolution_refresh import ending_table
from tests.test_web_session_role_access import LOCAL_ORIGIN


PUBLIC = '\n  尾声编辑：保全记录，但仍不确定幕后责任。\n不把推测写成已经核实的事实。  '
PRIVATE = '\n PRIVATE_ENDING_COPY_仅主持人编辑的备注。 '
OVERRIDE = '未提交的例外说明，不应自动成为新的授权。'
EndingTable = tuple[Table, str]


def _copy(html: str) -> str:
    return html.split('id="keeper-ending-working-copy"', 1)[1].split('</section>', 1)[0]


def _failed(table: Table, conclusion: str, **extra: object) -> Response:
    return _submit(table, 'scenario-resolution', {
        'conclusion_id': conclusion, 'public_epilogue': PUBLIC, 'keeper_note': PRIVATE,
        'resolution_confirmed': 'false', **extra,
    })


def test_stale_ending_keeps_text_only_then_explicit_fresh_retry_writes_once(ending_table: EndingTable) -> None:
    table, conclusion = ending_table
    version = _state(table).state_version
    assert _submit(table, 'narration', {'narration_text': '另一标签页已核对桌面状态。',
                                      'visibility_scope': 'public', 'narration_confirmed': 'true'}).status_code == 303
    before = _state(table)
    digest = hashlib.sha256(table[4].read_bytes()).hexdigest()
    response = _failed(table, conclusion, expected_state_version=version,
                       resolution_confirmed='true', override_reason=OVERRIDE, override_confirmed='true')
    assert response.status_code == 409
    assert '<h2>结局未提交</h2>' in response.text
    assert '不要直接刷新丢失编辑' in response.text
    copy = _copy(response.text)
    for field, value in [('public_epilogue', PUBLIC), ('keeper_note', PRIVATE), ('override_reason', OVERRIDE)]:
        assert f'data-ending-copy-field="{field}">\n{escape(value)}</textarea>' in copy
    assert 'data-ending-copy-restore' in copy and 'type="hidden"' not in copy and 'name="' not in copy
    assert '原提交版本：' in copy and f'当前版本：{before.state_version}' in copy
    assert not re.search(r'name="(?:override|resolution)_confirmed"[^>]*checked', response.text)
    assert response.headers['cache-control'] == 'no-store'
    assert response.headers['referrer-policy'] == 'same-origin'
    assert _state(table) == before and hashlib.sha256(table[4].read_bytes()).hexdigest() == digest
    assert 'keeper-ending-working-copy' not in table[1].get(f'/app/sessions/{table[3]}/keeper').text
    for index, player in enumerate(table[2], 1):
        assert PUBLIC.strip() not in player.get(f'/app/sessions/{table[3]}/investigator/investigator-{index}').text
    saved = _failed(table, conclusion, resolution_confirmed='true')
    assert saved.status_code == 303
    after = _state(table)
    assert after.state_version == before.state_version + 1
    assert after.scenario_resolution.public_epilogue == PUBLIC.strip()
    assert after.scenario_resolution.keeper_note == PRIVATE.strip()
    assert after.character_states == before.character_states
    duplicate = _failed(table, conclusion, expected_state_version=before.state_version, resolution_confirmed='true')
    assert duplicate.status_code == 409 and 'data-ending-copy-restore' not in _copy(duplicate.text)
    assert _state(table) == after
    for index, player in enumerate(table[2], 1):
        path = f'/app/sessions/{table[3]}/investigator/investigator-{index}'
        exported = player.get(path + '/recap/export?format=json')
        assert exported.status_code == 200 and 'PRIVATE_ENDING_COPY' not in exported.text
        assert 'PRIVATE_ENDING_COPY' not in player.get(path).text


def test_invalid_normal_fields_preserve_received_prose_without_authority(ending_table: EndingTable) -> None:
    table, conclusion = ending_table
    before = _state(table)
    for values in ({}, {'expected_state_version': 'bad'}, {'expected_state_version': '0'},
                   {'expected_state_version': ''}, {'conclusion_id': 'conclusion.missing'},
                   {'public_epilogue': '尾' * 1201}, {'keeper_note': '私' * 1201},
                   {'override_reason': '说明'}, {'override_reason': '因' * 601}):
        response = _failed(table, conclusion, **values)
        expected_status = 409 if conclusion.startswith('conclusion.fog_harbor_') and values.get('expected_state_version') == '0' else 400
        assert response.status_code == expected_status
        assert escape(values.get('public_epilogue', PUBLIC)) in _copy(response.text)
        assert escape(values.get('keeper_note', PRIVATE)) in _copy(response.text)
        assert 'KeeperScenarioResolutionRequest' not in response.text
        assert 'errors.pydantic.dev' not in response.text and 'input_value=' not in response.text
        if values.get('conclusion_id') == 'conclusion.missing':
            assert 'data-ending-copy-restore' not in _copy(response.text)
        assert _state(table) == before


def test_unmet_conclusion_keeps_override_prose_but_never_prechecks_approval(ending_table: EndingTable) -> None:
    table, conclusion = ending_table
    unresolved = conclusion.replace('_withdrawal', '_resolved')
    before = _state(table)
    response = _failed(table, unresolved, resolution_confirmed='true', override_reason=OVERRIDE)
    assert response.status_code == 400
    assert escape(OVERRIDE) in _copy(response.text)
    assert 'data-ending-copy-restore' in _copy(response.text)
    assert not re.search(r'name="(?:override|resolution)_confirmed"[^>]*checked', response.text)
    assert _state(table) == before


def test_wrong_role_or_origin_cannot_receive_keeper_copy(ending_table: EndingTable) -> None:
    table, conclusion = ending_table
    before = _state(table)
    data = {'operator_id': before.keeper_id, 'expected_state_version': before.state_version,
            'conclusion_id': conclusion, 'public_epilogue': PUBLIC, 'keeper_note': PRIVATE}
    for actor in [*table[2], table[1]]:
        for origin in (LOCAL_ORIGIN, 'https://evil.example', 'null'):
            response = actor.post(f'/app/sessions/{table[3]}/keeper/scenario-resolution', data=data,
                                  headers={'origin': origin}, follow_redirects=False)
            if actor is table[1] and origin == LOCAL_ORIGIN:
                assert response.status_code == 400 and '未提交的结局文字已保留' in response.text
            else:
                assert response.status_code == 403
                assert 'id="keeper-ending-working-copy"' not in response.text
                assert escape(PUBLIC) not in response.text and 'PRIVATE_ENDING_COPY' not in response.text
    assert _state(table) == before


def test_unbounded_ambiguous_and_wrong_encoding_requests_never_echo_or_write(ending_table: EndingTable) -> None:
    table, conclusion = ending_table
    before = _state(table)
    valid = urlencode({'operator_id': before.keeper_id, 'expected_state_version': before.state_version,
                       'conclusion_id': conclusion, 'public_epilogue': PUBLIC, 'keeper_note': PRIVATE})
    cases = [(valid + '&public_epilogue=duplicate', 'application/x-www-form-urlencoded'),
             (valid + '&unexpected_authority=true', 'application/x-www-form-urlencoded'),
             (valid + '&override_reason=%FF', 'application/x-www-form-urlencoded'),
             (valid + '&override_reason=%ZZ', 'application/x-www-form-urlencoded'),
             ('public_epilogue=' + 'x' * 65537, 'application/x-www-form-urlencoded'),
             (urlencode({'public_epilogue': 'x' * 2049}), 'application/x-www-form-urlencoded'),
             ('&'.join(f'a{i}=x' for i in range(9)), 'application/x-www-form-urlencoded'),
             (json.dumps({'public_epilogue': PUBLIC}), 'application/json')]
    for body, content_type in cases:
        response = table[1].post(f'/app/sessions/{table[3]}/keeper/scenario-resolution', content=body,
            headers={'origin': LOCAL_ORIGIN, 'content-type': content_type}, follow_redirects=False)
        assert response.status_code == 400 and '<h2>结局未提交</h2>' in response.text
        assert 'id="keeper-ending-working-copy"' not in response.text
        assert _state(table) == before


def test_renderer_escapes_prose_and_limits_restore_to_current_active_conclusion() -> None:
    attack = '\n</textarea><img src=x onerror="alert(1)"><script>alert(1)</script>'
    copy = KeeperEndingWorkingCopy('ending-original', '2', attack, attack, attack)
    snapshot = {'session_id': 'session-original', 'state_version': 3, 'status': 'active',
                'scenario': {'conclusions': [{'conclusion_id': 'ending-original', 'title': '<结局>'}]}}
    html = render_keeper_ending_working_copy(copy, snapshot=snapshot)
    assert html.count(escape(attack)) == 3 and '<img src=x' not in html
    assert 'name="' not in html and 'type="hidden"' not in html
    assert 'data-ending-copy-restore' in html and '&lt;结局&gt;' in html
    assert '本页文字' in html and '手动复制' in html
    for change in ({'status': 'completed'}, {'status': 'paused'}, {'scenario_resolution': {'outcome': 'resolved'}},
                   {'scenario': {'conclusions': []}}):
        assert 'data-ending-copy-restore' not in render_keeper_ending_working_copy(copy, snapshot={**snapshot, **change})
    assert render_keeper_ending_working_copy(None, snapshot=snapshot) == ''
    assert KeeperEndingWorkingCopy.from_form({'resolution_confirmed': 'true'}) is None
    assert not any(value in KEEPER_ENDING_COPY_SCRIPT for value in (
        'localStorage', 'sessionStorage', 'fetch(', 'requestSubmit', '.submit(',
    ))


@pytest.mark.parametrize('scenario', [
    'restore', 'overwrite', 'blank_edit', 'unresolved', 'adopted', 'discard',
    'navigation', 'canceled', 'no_form', 'missing_field', 'method_shadow', 'personal',
])
def test_shipped_ending_copy_script(scenario: str) -> None:
    node = shutil.which('node')
    if node is None:
        pytest.skip('Optional Node runtime unavailable for JavaScript behavior tests')
    result = subprocess.run([node, str(Path(__file__).parent / 'js/keeper_ending_copy.test.cjs')],
        input=json.dumps({'script': KEEPER_ENDING_COPY_SCRIPT, 'scenario': scenario}),
        capture_output=True, text=True, encoding='utf-8', timeout=15, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
