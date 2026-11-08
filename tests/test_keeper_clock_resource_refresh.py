from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.config import Settings
from coc_runner.api.routes.web_app import _saved_keeper_control_receipt
from coc_runner.domain.models import SessionState
from coc_runner.main import create_app
from tests.test_keeper_supervised_campaign_world_time import _legacy_time_storage
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


Table = tuple[FastAPI, TestClient, list[TestClient], str, Path]


@pytest.fixture
def table(tmp_path: Path) -> Iterator[Table]:
    db = tmp_path / 'campaign.sqlite'
    app = create_app(Settings(db_url=f'sqlite:///{db.as_posix()}', local_llm_enabled=False))
    with ExitStack() as stack:
        keeper = stack.enter_context(_network_client(app))
        keeper.get('/app/setup')
        made = keeper.post('/app/setup', data={
            'keeper_name': '风险路径主持人', 'scenario_template': 'fog_harbor_bells',
            'investigator_1_weapon_profile': 'field_investigator',
            **{f'investigator_{i}_name': f'调查员{i}' for i in range(1, 5)},
        }, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
        assert made.status_code == 303
        sid = made.headers['location'].split('/')[3]
        players = [stack.enter_context(_network_client(app)) for _ in range(4)]
        for index, player in enumerate(players, 1):
            player.get('/app/sessions')
            assert player.post('/app/join', data={'code': app.state.session_role_access.code_for(sid, f'investigator-{index}')},
                headers={'origin': LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        _submit((app, keeper, players, sid, db), 'lifecycle', {'target_status': 'active'})
        yield app, keeper, players, sid, db


def _state(table: Table) -> SessionState:
    result = table[0].state.session_service.repository.get(table[3])
    assert result is not None
    return result


def _submit(table: Table, leaf: str, values: dict[str, Any]) -> Response:
    _, keeper, _, sid, _ = table
    keeper.get(f'/app/sessions/{sid}/keeper')
    return keeper.post(f'/app/sessions/{sid}/keeper/{leaf}', data={
        'operator_id': _state(table).keeper_id, 'expected_state_version': _state(table).state_version, **values,
    }, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)


def _initialize(table: Table) -> Response:
    return _submit(table, 'world-time/initialize', {
        'game_day': 2, 'hour': 23, 'minute': 55,
        'reason': '雨夜抵达码头。', 'time_position_confirmed': 'true',
    })


def _advance(table: Table, minutes: int = 15) -> Response:
    return _submit(table, 'world-time/advance', {'elapsed_hours': 0, 'elapsed_minutes_remainder': minutes,
        'reason': '包扎与重新架绳耗时。', 'elapsed_interval_confirmed': 'true'})


def _adjust(table: Table, hp: int = 9) -> Response:
    current = _state(table).character_states['investigator-3']
    return _submit(table, 'investigators/investigator-3/character-state', {
        'target_hit_points': hp, 'target_magic_points': current.current_magic_points,
        'target_sanity': current.current_sanity, 'target_luck': current.current_luck,
        'reason': 'PRIVATE_KNEE_REASON_岩阶失足后的擦伤裁定。', 'adjustment_confirmed': 'true',
    })


def _receipt(page: Response) -> str:
    assert page.status_code == 200
    panels = re.findall(r'<section class="feedback-panel success">(.*?)</section>', page.text, re.S)
    return '\n'.join(panels)


@pytest.mark.parametrize('operation,title', [
    ('initialize', '游戏内时钟已设置'), ('advance', '游戏内耗时已记录'),
    ('adjust', '人物当前状态已由 Keeper 修正'),
])
def test_success_redirects_to_refreshable_scoped_get(table: Table, operation: str, title: str) -> None:
    if operation == 'advance':
        _initialize(table)
    before = _state(table).state_version
    response = {'initialize': _initialize, 'advance': _advance, 'adjust': _adjust}[operation](table)
    assert response.status_code == 303
    location = response.headers['location']
    assert urlsplit(location).path == f'/app/sessions/{table[3]}/keeper'
    assert parse_qs(urlsplit(location).query)['receipt_event_id'] == [_state(table).timeline[-1].event_id]
    saved = _state(table).model_dump(mode='json')
    digest = hashlib.sha256(table[4].read_bytes()).hexdigest()
    assert saved['state_version'] == before + 1
    for _ in range(3):
        page = table[1].get(location)
        assert title in _receipt(page) and '刷新不会再次执行' in page.text
        assert page.headers['cache-control'] == 'no-store'
        assert _state(table).model_dump(mode='json') == saved
    assert hashlib.sha256(table[4].read_bytes()).hexdigest() == digest
    for player in table[2]:
        assert player.get(location).status_code == 403


def test_saved_clock_receipt_never_reconstructs_from_later_clock(table: Table) -> None:
    _initialize(table)
    first = _advance(table)
    assert first.status_code == 303
    _advance(table, 30)
    receipt = _receipt(table[1].get(first.headers['location']))
    assert '23:55' in receipt and '00:10' in receipt
    assert '00:40' not in receipt
    assert _state(table).canonical_state.world_time_state.minute_of_day == 40


def test_saved_private_resource_receipt_is_frozen_and_never_public(table: Table) -> None:
    first = _adjust(table)
    assert first.status_code == 303
    _adjust(table, 8)
    receipt = _receipt(table[1].get(first.headers['location']))
    assert 'HP 11→9' in receipt and 'HP 9→8' not in receipt
    assert 'PRIVATE_KNEE_REASON' in receipt
    for index, player in enumerate(table[2], 1):
        page = player.get(f'/app/sessions/{table[3]}/investigator/investigator-{index}')
        assert ('PRIVATE_KNEE_REASON' in page.text) is (index == 3)
    recap = table[1].get(f'/app/sessions/{table[3]}/recap')
    public = re.search(r'<section id="session-public-recap".*?</section>', recap.text, re.S)
    assert public is not None and 'PRIVATE_KNEE_REASON' not in public.group()


@pytest.mark.parametrize('bad_id', ['missing', 'wrong-kind'])
def test_missing_or_wrong_kind_receipts_never_claim_a_saved_result(table: Table, bad_id: str) -> None:
    response = _initialize(table)
    assert response.status_code == 303
    event = _state(table).timeline[-1].event_id if bad_id == 'wrong-kind' else bad_id
    saved = _state(table).model_dump(mode='json')
    page = table[1].get(f'/app/sessions/{table[3]}/keeper', params={
        'demo_result': 'keeper-character-state-recorded', 'receipt_event_id': event,
    })
    assert not _receipt(page) and '回执已不在当前可见的正式记录中' in page.text
    assert _state(table).model_dump(mode='json') == saved


def test_stale_or_unconfirmed_clock_and_resource_forms_still_fail_without_writes(table: Table) -> None:
    _initialize(table)
    saved = _state(table).model_dump(mode='json')
    assert _submit(table, 'world-time/advance', {
        'elapsed_hours': 0, 'elapsed_minutes_remainder': 15, 'reason': '不应重复计时。',
        'elapsed_interval_confirmed': 'true', 'expected_state_version': saved['state_version'] - 1,
    }).status_code == 409
    assert _submit(table, 'investigators/investigator-3/character-state', {
        'target_hit_points': 9, 'target_magic_points': 12, 'target_sanity': 60, 'target_luck': 50,
        'reason': '没有经过主持人确认。', 'adjustment_confirmed': 'false',
    }).status_code == 400
    assert _state(table).model_dump(mode='json') == saved


def test_clock_receipt_is_not_recreated_after_rollback(table: Table) -> None:
    _initialize(table)
    version = _state(table).state_version
    result = _advance(table)
    assert result.status_code == 303
    # The existing Keeper rollback restores the prior state; the old URL stays read-only.
    undone = table[1].post(f'/sessions/{table[3]}/rollback', json={'target_version': version},
        headers={'origin': LOCAL_ORIGIN})
    assert undone.status_code == 200
    saved = _state(table).model_dump(mode='json')
    page = table[1].get(result.headers['location'])
    assert '回执已不在当前可见的正式记录中' in page.text and not _receipt(page)
    assert _state(table).model_dump(mode='json') == saved


def test_legacy_clock_adoption_redirects_and_rejects_other_session_receipt(table: Table) -> None:
    initialized = _initialize(table)
    source = table[3]
    _submit(table, 'reveal/clues/clue.fog_harbor_footprints', {'reveal_confirmed': 'true'})
    _submit(table, 'scenario-resolution', {'conclusion_id': 'conclusion.fog_harbor_withdrawal',
        'public_epilogue': '本夜停止调查，改日继续核对。', 'resolution_confirmed': 'true'})
    assert _state(table).status.value == 'completed'
    child = _submit(table, 'follow-up', {'scenario_template': 'midnight_archive', 'carryover_confirmed': 'true'})
    assert child.status_code == 303
    sid = child.headers['location'].split('/')[3]
    continuation = (table[0], table[1], table[2], sid, table[4])
    _legacy_time_storage(table[1], sid)
    _submit(continuation, 'lifecycle', {'target_status': 'active'})
    response = _submit(continuation, 'world-time/adopt-campaign', {
        'source_session_id': source, 'reason': '接续前案停止时刻。', 'adoption_confirmed': 'true',
    })
    assert response.status_code == 303
    saved = _state(continuation).model_dump(mode='json')
    for _ in range(3):
        page = table[1].get(response.headers['location'])
        assert '前案结案时间已采纳' in _receipt(page) and '第 2 日 23:55' in _receipt(page)
        assert _state(continuation).model_dump(mode='json') == saved
    source_event = parse_qs(urlsplit(initialized.headers['location']).query)['receipt_event_id'][0]
    forged = table[1].get(f'/app/sessions/{sid}/keeper', params={
        'demo_result': 'keeper-time-initialized', 'receipt_event_id': source_event,
    })
    assert not _receipt(forged) and '回执已不在当前可见的正式记录中' in forged.text
    assert _state(continuation).model_dump(mode='json') == saved


def test_saved_private_receipt_survives_restart_without_new_state(table: Table) -> None:
    response = _adjust(table)
    app = create_app(table[0].state.settings)
    with _network_client(app) as fresh:
        fresh.get('/app/sessions')
        assert fresh.post('/app/join', data={'code': app.state.session_role_access.code_for(table[3], 'keeper')},
            headers={'origin': LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        before = hashlib.sha256(table[4].read_bytes()).hexdigest()
        assert 'HP 11→9' in _receipt(fresh.get(response.headers['location']))
        assert hashlib.sha256(table[4].read_bytes()).hexdigest() == before


@pytest.mark.parametrize('payload', [
    {'control_type': {}},
    {'control_type': 'adjust_character_state', 'before': [], 'after': None},
    {'control_type': 'adjust_character_state', 'before': {}, 'after': {}},
])
def test_malformed_saved_resource_receipts_fail_closed(payload: dict[str, Any]) -> None:
    event = {'event_id': 'old', 'event_type': 'manual_action', 'actor_type': 'keeper',
             'is_authoritative': True, 'structured_payload': payload}
    assert _saved_keeper_control_receipt([event], event_id='old', result='keeper-character-state-recorded') is None
