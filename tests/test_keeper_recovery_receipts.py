from __future__ import annotations

import hashlib
from html import escape
import re
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from httpx import Response

import coc_runner.application.session_service as service_module
from coc_runner.api.routes.web_app import _saved_keeper_control_receipt
from coc_runner.api.web_recovery_receipts import recovery_receipt_href
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.models import SessionEvent
from coc_runner.main import create_app
from tests.test_keeper_clock_resource_refresh import Table, _receipt, _state, _submit, table
from tests.test_keeper_supervised_wound_recovery import _injure, _scripted_roller
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def _prepare(table: Table) -> None:
    state = _state(table).character_states['investigator-1']
    response = _submit(table, 'investigators/investigator-1/character-state', {
        'target_hit_points': 6, 'target_magic_points': 5,
        'target_sanity': state.current_sanity, 'target_luck': state.current_luck,
        'reason': 'PRIVATE_RECOVERY_FIXTURE_之前的擦伤与已裁定资源消耗。',
        'adjustment_confirmed': 'true',
    })
    assert response.status_code == 303


def _recover(table: Table, resource: str, **extra: Any) -> Response:
    leaf, interval = ('wounds', {'elapsed_days': 2, 'rest_quality': 'standard'}) if resource == 'hp' else (
        'magic-points', {'elapsed_hours': 3})
    return _submit(table, f'{leaf}/investigator-1/recover', {
        **interval, 'elapsed_interval_confirmed': 'true', **extra,
    })


@pytest.mark.parametrize('resource,title,summary', [
    ('hp', '伤势恢复已保存', '当时 HP：6 → 8'),
    ('mp', '魔法值恢复已保存', '当时 MP：5 → 8'),
])
def test_recovery_redirects_to_exact_saved_get_and_refresh_never_writes(
    table: Table, resource: str, title: str, summary: str,
) -> None:
    _prepare(table)
    version = _state(table).state_version
    response = _recover(table, resource)
    assert response.status_code == 303
    location = response.headers['location']
    assert urlsplit(location).path == f'/app/sessions/{table[3]}/keeper'
    assert urlsplit(location).fragment == 'keeper-recovery-receipt'
    state = _state(table)
    assert state.state_version == version + 1
    event = state.timeline[-1]
    assert parse_qs(urlsplit(location).query)['receipt_event_id'] == [event.event_id]
    record = event.structured_payload['recovery']
    assert record['recovery_id'] == event.structured_payload['recovery_id']
    history = (state.character_states['investigator-1'].wound_recovery_history if resource == 'hp'
               else state.character_states['investigator-1'].magic_point_recovery_history)
    assert record == history[-1].model_dump(mode='json')
    digest = hashlib.sha256(table[4].read_bytes()).hexdigest()
    for _ in range(3):
        page = table[1].get(location)
        assert page.status_code == 200 and page.headers['cache-control'] == 'no-store'
        assert title in _receipt(page) and summary in _receipt(page)
        assert '刷新不会重交表单' in _receipt(page)
        assert _state(table) == state
    assert hashlib.sha256(table[4].read_bytes()).hexdigest() == digest
    for player in table[2]:
        assert player.get(location).status_code == 403
    stale = _recover(table, resource, expected_state_version=version)
    assert stale.status_code == 409 and _state(table) == state


@pytest.mark.parametrize('resource,first,second', [
    ('hp', '当时 HP：6 → 8', '当时 HP：8 → 9'),
    ('mp', '当时 MP：5 → 8', '当时 MP：8 → 9'),
])
def test_old_recovery_receipt_is_not_reconstructed_from_latest_character(
    table: Table, resource: str, first: str, second: str,
) -> None:
    _prepare(table)
    initial = _recover(table, resource)
    assert initial.status_code == 303
    later = _recover(table, resource, **({'elapsed_days': 1} if resource == 'hp' else {'elapsed_hours': 1}))
    assert later.status_code == 303
    before = _state(table)
    receipt = _receipt(table[1].get(initial.headers['location']))
    assert first in receipt and second not in receipt
    history = table[1].get(f'/app/sessions/{table[3]}/keeper/history', params={'q': '恢复'})
    assert history.status_code == 200
    assert escape(initial.headers['location'], quote=True) in history.text
    assert escape(later.headers['location'], quote=True) in history.text
    assert history.text.count('查看恢复回执') == 2
    assert _state(table) == before


def test_weekly_receipt_keeps_medicine_constitution_and_healing_dice(
    table: Table, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _injure(table[1], table[3], hit_points=1, heavy_wound=True, stable_unconscious=True)
    captured: list[tuple[int, int, int]] = []
    table[0].state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=_scripted_roller([20, 10], captured))
    healing = iter([2, 3])
    monkeypatch.setattr(service_module, 'roll_damage_expression',
                        lambda expression, *, db_expression=None, seed=None: next(healing))
    response = _recover(table, 'hp', elapsed_days=7, rest_quality='good',
                        medical_caregiver_actor_id='investigator-3')
    assert response.status_code == 303
    before = _state(table)
    record = before.character_states['investigator-1'].wound_recovery_history[-1]
    assert record.recovery_die_results == [2, 3] and record.hp_after == 6
    assert before.timeline[-1].visible_to == ['investigator-1', 'investigator-3']
    for _ in range(3):
        receipt = _receipt(table[1].get(response.headers['location']))
        assert '每周重伤恢复' in receipt and '医学照护：20/' in receipt and '体质检定：10/' in receipt
        assert '极难成功' in receipt and '2d3' in receipt and '2、3' in receipt
        assert '奖励 2；惩罚 0' in receipt and '当时 HP：1 → 6' in receipt
    assert len(captured) == 2 and _state(table) == before
    event_text = before.timeline[-1].text
    for index, player in enumerate(table[2], 1):
        page = player.get(f'/app/sessions/{table[3]}/investigator/investigator-{index}')
        assert (event_text in page.text) is (index in {1, 3})
        assert 'keeper-recovery-receipt' not in page.text
        exported = player.get(f'/app/sessions/{table[3]}/investigator/investigator-{index}/recap/export?format=json')
        assert exported.status_code == 200
        assert (event_text in exported.text) is (index in {1, 3})
    recap = table[1].get(f'/app/sessions/{table[3]}/recap')
    public = re.search(r'<section id="session-public-recap".*?</section>', recap.text, re.S)
    assert public is not None and event_text not in public[0]


@pytest.mark.parametrize('resource', ['hp', 'mp'])
def test_recovery_receipt_survives_restart_but_not_rollback(table: Table, resource: str) -> None:
    _prepare(table)
    version = _state(table).state_version
    response = _recover(table, resource)
    assert response.status_code == 303
    app = create_app(table[0].state.settings)
    with _network_client(app) as fresh:
        fresh.get('/app/sessions')
        assert fresh.post('/app/join', data={'code': app.state.session_role_access.code_for(table[3], 'keeper')},
                          headers={'origin': LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        digest = hashlib.sha256(table[4].read_bytes()).hexdigest()
        assert '恢复已保存' in _receipt(fresh.get(response.headers['location']))
        assert hashlib.sha256(table[4].read_bytes()).hexdigest() == digest
    assert table[1].post(f'/sessions/{table[3]}/rollback', json={'target_version': version},
                         headers={'origin': LOCAL_ORIGIN}).status_code == 200
    before = _state(table)
    page = table[1].get(response.headers['location'])
    assert not _receipt(page) and '回执已不在当前可见的正式记录中' in page.text
    assert _state(table) == before


@pytest.mark.parametrize('resource', ['hp', 'mp'])
def test_unconfirmed_foreign_or_wrong_kind_cannot_create_recovery(table: Table, resource: str) -> None:
    _prepare(table)
    before = _state(table)
    assert _recover(table, resource, elapsed_interval_confirmed='false').status_code == 400
    assert _state(table) == before
    response = _recover(table, resource)
    assert response.status_code == 303
    result = 'keeper-magic-point-recovery-recorded' if resource == 'hp' else 'keeper-wound-recovery-recorded'
    before = _state(table)
    for event_id in ('unknown', before.timeline[-1].event_id):
        page = table[1].get(f'/app/sessions/{table[3]}/keeper', params={
            'demo_result': result, 'receipt_event_id': event_id})
        assert not _receipt(page) and '回执已不在当前可见的正式记录中' in page.text
    assert _state(table) == before


def test_legacy_recovery_has_explicit_missing_detail_notice_and_escaped_text(table: Table) -> None:
    _prepare(table)
    response = _recover(table, 'hp')
    assert response.status_code == 303
    event = _state(table).timeline[-1].model_copy(deep=True)
    event.text = '<script>这不是脚本</script>'
    event.structured_payload.pop('recovery')
    event.structured_payload.pop('recovery_id')
    receipt = _saved_keeper_control_receipt([event.model_dump(mode='json')],
        event_id=event.event_id, result='keeper-wound-recovery-recorded')
    assert receipt is not None and '早期记录未保存详细骰点快照' in ''.join(receipt['payload']['lines'])
    from coc_runner.api.routes.web_app import _render_keeper_operation_result
    rendered = _render_keeper_operation_result(receipt)
    assert '&lt;script&gt;' in rendered and '<script>' not in rendered
    assert recovery_receipt_href(table[3], event) is not None


@pytest.mark.parametrize('change', [
    {'hp_before': True}, {'hp_after': -1}, {'hp_after': 100}, {'recovery': None},
    {'recovery': []}, {'recovery': {}}, {'recovery_id': 'different'},
    {'track': 'major_weekly'},
    {'world_clock_bound': True, 'world_time_accounted_from_elapsed_minute': 30,
     'world_time_accounted_through_elapsed_minute': 20},
])
def test_corrupted_recovery_receipts_fail_closed(table: Table, change: dict[str, Any]) -> None:
    _prepare(table)
    assert _recover(table, 'hp').status_code == 303
    event = _state(table).timeline[-1].model_dump(mode='json')
    event['structured_payload'].update(change)
    assert _saved_keeper_control_receipt([event], event_id=event['event_id'],
                                        result='keeper-wound-recovery-recorded') is None


def test_history_ignores_malformed_control_type() -> None:
    event = SessionEvent(event_type='manual_action', actor_type='keeper', text='旧管理记录',
                         structured_payload={'control_type': {}})
    assert recovery_receipt_href('test-session', event) is None


@pytest.mark.parametrize('resource', ['hp', 'mp'])
def test_saved_recovery_does_not_depend_on_retained_character_history(table: Table, resource: str) -> None:
    _prepare(table)
    response = _recover(table, resource)
    assert response.status_code == 303
    current = _state(table)
    version = current.state_version
    sheet = current.character_states['investigator-1']
    if resource == 'hp':
        sheet.wound_recovery_history.clear()
    else:
        sheet.magic_point_recovery_history.clear()
    current.state_version += 1
    table[0].state.session_service.repository.save(current, reason='test_trimmed_recovery_history', expected_version=version)
    page = table[1].get(response.headers['location'])
    assert '恢复已保存' in _receipt(page) and '早期记录未保存' not in _receipt(page)
    assert _state(table) == current
