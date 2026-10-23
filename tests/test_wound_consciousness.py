from __future__ import annotations

import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any

import pytest
from fastapi.testclient import TestClient

import coc_runner.application.session_service as service_module
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.dice import roll_d100
from coc_runner.domain.models import KeeperPromptStatus
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.wound_consciousness import KeeperWoundConsciousnessRequest, consciousness_after_check
from coc_runner.main import create_app
from tests.test_keeper_clock_resource_refresh import Table, _state, _submit, table
from tests.test_web_session_role_access import LOCAL_ORIGIN


NPC = 'npc.fog_harbor.he'
ACTOR = 'investigator-1'


def _injure(table: Table, monkeypatch: pytest.MonkeyPatch) -> str:
    assert _submit(table, f'npcs/{NPC}/state', {
        'stance': '拦住窄道', 'known_to_investigators': 'true', 'present_in_current_scene': 'true',
        'public_note': '贺凛持棍拦路。', 'update_confirmed': 'true',
    }).status_code == 303
    assert _submit(table, 'combat/start', {
        'npc_actor_id': NPC, 'npc_distance_feet': 3, 'starting_actor_id': NPC,
    }).status_code == 303
    assert _submit(table, 'combat/npc-attack/declare', {
        'npc_id': NPC, 'target_actor_id': ACTOR, 'declaration_confirmed': 'true',
    }).status_code == 303
    seeds = iter((7, 1))
    table[0].state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=lambda target, **kw: roll_d100(target, **(kw | {'seed': next(seeds)})),
    )
    monkeypatch.setattr(service_module, 'roll_damage_expression', lambda *a, **kw: 6)
    player = table[2][0]
    player.get(f'/app/sessions/{table[3]}/investigator/{ACTOR}')
    hit = player.post(f'/app/sessions/{table[3]}/investigator/{ACTOR}/npc-defense', data={
        'defense_mode': 'dodge', 'expected_state_version': _state(table).state_version,
    }, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
    assert hit.status_code == 303
    state = _state(table)
    assert state.character_states[ACTOR].current_hit_points == 5
    return next(p.prompt_id for p in state.progress_state.queued_kp_prompts if p.combat_actor_id == ACTOR)


def _roller(table: Table, seed: int) -> list[int]:
    calls: list[int] = []
    def roll(target: int, **kw: Any) -> Any:
        calls.append(target)
        return roll_d100(target, **(kw | {'seed': seed}))
    table[0].state.session_service.dice_execution_backend = LocalDiceExecutionBackend(roller=roll)
    return calls


def _check(table: Table, pid: str, **fields: Any) -> Any:
    return _submit(table, f'wounds/{ACTOR}/consciousness', {
        'prompt_id': pid, 'check_confirmed': 'true', **fields,
    })


@pytest.mark.parametrize('seed,unconscious', [(7, False), (1, True)])
def test_actual_major_wound_check_is_scoped_saved_and_not_healing(
    table: Table, monkeypatch: pytest.MonkeyPatch, seed: int, unconscious: bool,
) -> None:
    pid = _injure(table, monkeypatch)
    calls = _roller(table, seed)
    before = _state(table)
    result = _check(table, pid)
    assert result.status_code == 303
    after = _state(table)
    wound = after.character_states[ACTOR]
    assert calls == [before.participants[0].character.attributes.constitution]
    assert wound.current_hit_points == 5 and wound.heavy_wound_active
    assert wound.is_unconscious is unconscious
    assert not wound.is_dying and not wound.death_confirmed and not wound.rescue_window_open
    assert wound.current_luck == before.character_states[ACTOR].current_luck
    assert after.combat_context == before.combat_context
    # Runtime loading refreshes the advisory prompt-pressure projection.
    excluded = {'threat_clock_state': {'pressure_level'}}
    assert after.canonical_state.model_dump(exclude=excluded) == before.canonical_state.model_dump(exclude=excluded)
    assert after.progress_state.queued_kp_prompts[-1].status == KeeperPromptStatus.COMPLETED
    for actor in ('investigator-2', 'investigator-3', 'investigator-4'):
        assert after.character_states[actor] == before.character_states[actor]
    receipt = after.timeline[-1]
    assert receipt.structured_payload['control_type'] == 'keeper_wound_consciousness'
    assert receipt.structured_payload['prompt_id'] == pid
    assert receipt.structured_payload['roll']['total'] == (25 if seed == 7 else 92)
    assert receipt.visible_to == [ACTOR] and receipt.is_authoritative
    assert after.audit_log[-1].subject_id == pid
    frozen = after.model_dump(mode='json')
    digest = hashlib.sha256(table[4].read_bytes()).hexdigest()
    for _ in range(2):
        page = table[1].get(result.headers['location'])
        assert '重伤意识检定已记录' in page.text
        assert ('陷入昏迷' if unconscious else '保持清醒') in page.text
        assert _state(table).model_dump(mode='json') == frozen
    assert hashlib.sha256(table[4].read_bytes()).hexdigest() == digest
    assert _check(table, pid).status_code == 400
    assert calls == [before.participants[0].character.attributes.constitution]
    for i, player in enumerate(table[2], 1):
        own = player.get(f'/app/sessions/{table[3]}/investigator/investigator-{i}')
        assert ('重伤意识检定：' in own.text) is (i == 1)
        assert player.get(result.headers['location']).status_code == 403
    recap = table[1].get(f'/app/sessions/{table[3]}/recap')
    public = re.search(r'<section id="session-public-recap".*?</section>', recap.text, re.S)
    assert public is not None and '重伤意识检定：' not in public.group()
    with TestClient(create_app(table[0].state.settings.model_copy(deep=True))) as resumed:
        assert resumed.app.state.session_service.repository.get(table[3]).model_dump(mode='json') == frozen


@pytest.mark.parametrize('fields,status', [
    ({'check_confirmed': 'false'}, 400), ({'expected_state_version': 1}, 409),
    ({'prompt_id': 'missing'}, 400), ({'roll_total': 1}, 400), ({'pushed': 'true'}, 400),
])
def test_rejected_check_never_rolls_or_mutates(table: Table, monkeypatch: pytest.MonkeyPatch,
                                            fields: dict[str, Any], status: int) -> None:
    pid = _injure(table, monkeypatch)
    calls = _roller(table, 7)
    before = _state(table)
    assert _check(table, pid, **fields).status_code == status
    assert _state(table) == before and calls == []


def test_only_keeper_can_confirm_and_form_exists_in_full_queue(table: Table, monkeypatch: pytest.MonkeyPatch) -> None:
    pid = _injure(table, monkeypatch)
    calls = _roller(table, 7)
    before = _state(table)
    for index, player in enumerate(table[2], 1):
        player.get(f'/app/sessions/{table[3]}/investigator/investigator-{index}')
        assert player.post(f'/app/sessions/{table[3]}/keeper/wounds/{ACTOR}/consciousness', data={
            'operator_id': before.keeper_id, 'expected_state_version': before.state_version,
            'prompt_id': pid, 'check_confirmed': 'true',
        }, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False).status_code == 403
    for path in ('keeper', f'keeper/prompts?prompt={pid}'):
        html = table[1].get(f'/app/sessions/{table[3]}/{path}').text
        assert '确认并进行重伤意识检定' in html
        assert '不恢复 HP' in html and '不能孤注一掷' in html
        assert '可选的幸运改骰不在此入口处理' in html
        assert '不能孤注一掷或消耗幸运' not in html
        assert f'value="{pid}"' in html
    assert calls == [] and _state(table) == before


def test_finished_or_legacy_prompt_cannot_be_used_as_reroll(table: Table, monkeypatch: pytest.MonkeyPatch) -> None:
    pid = _injure(table, monkeypatch)
    service = table[0].state.session_service
    state = _state(table)
    version = state.state_version
    prompt = next(p for p in state.progress_state.queued_kp_prompts if p.prompt_id == pid)
    prompt.wound_consciousness_pending = None
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='legacy_missing_consciousness_binding')
    assert 'wound_consciousness_pending' not in prompt.model_dump(mode='json')
    before = _state(table)
    calls = _roller(table, 7)
    assert _check(table, pid).status_code == 400
    assert calls == [] and _state(table) == before


@pytest.mark.parametrize('change', ['zero-hp', 'unconscious', 'dying', 'dead', 'no-wound', 'wrong-actor', 'wrong-category'])
def test_changed_wound_context_is_checked_before_dice(table: Table, monkeypatch: pytest.MonkeyPatch, change: str) -> None:
    pid = _injure(table, monkeypatch)
    state = _state(table)
    version = state.state_version
    target = state.character_states[ACTOR]
    prompt = next(p for p in state.progress_state.queued_kp_prompts if p.prompt_id == pid)
    if change == 'zero-hp':
        target.current_hit_points = 0
    elif change in {'unconscious', 'dying', 'dead'}:
        setattr(target, {'unconscious': 'is_unconscious', 'dying': 'is_dying', 'dead': 'death_confirmed'}[change], True)
    elif change == 'no-wound':
        target.heavy_wound_active = False
    elif change == 'wrong-actor':
        prompt.combat_actor_id = 'investigator-2'
    else:
        prompt.category = 'npc_reaction'
    state.state_version += 1
    table[0].state.session_service.repository.save(state, expected_version=version, reason='synthetic_changed_wound')
    before = _state(table)
    calls = _roller(table, 7)
    assert _check(table, pid).status_code == 400
    assert _state(table) == before and calls == []


def test_concurrent_keeper_tabs_only_roll_and_save_once(table: Table, monkeypatch: pytest.MonkeyPatch) -> None:
    pid = _injure(table, monkeypatch)
    calls = _roller(table, 7)
    before = _state(table)
    request = KeeperWoundConsciousnessRequest(operator_id=before.keeper_id,
        expected_state_version=before.state_version, prompt_id=pid, check_confirmed=True)
    barrier = Barrier(2)
    def submit() -> str:
        barrier.wait(timeout=10)
        try:
            return table[0].state.session_service.record_keeper_wound_consciousness(table[3], ACTOR, request)
        except ConflictError:
            return 'stale'
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: submit(), range(2)))
    assert outcomes.count('stale') == 1 and len(calls) == 1
    after = _state(table)
    assert after.state_version == before.state_version + 1
    assert len(after.timeline) == len(before.timeline) + 1


def test_unavailable_dice_leaves_wound_and_prompt_unprocessed(table: Table, monkeypatch: pytest.MonkeyPatch) -> None:
    from coc_runner.application.dice_execution import DiceExecutionUnavailableError
    pid = _injure(table, monkeypatch)
    calls: list[int] = []
    def unavailable(target: int, **kw: Any) -> Any:
        calls.append(target)
        raise DiceExecutionUnavailableError('synthetic dice unavailable')
    table[0].state.session_service.dice_execution_backend = LocalDiceExecutionBackend(roller=unavailable)
    before = _state(table)
    assert _check(table, pid).status_code == 400
    assert len(calls) == 1 and _state(table) == before


@pytest.mark.parametrize('total,expected', [(1, False), (25, False), (50, False), (51, True), (100, True)])
def test_consciousness_rule_uses_regular_con_without_healing(total: int, expected: bool) -> None:
    from coc_runner.domain.dice import evaluate_d100_roll
    assert consciousness_after_check(evaluate_d100_roll(total, 50)) is expected
