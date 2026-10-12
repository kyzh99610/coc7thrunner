from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.dice import D100Roll, evaluate_d100_roll
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.first_aid import first_aid_combat_action
from coc_runner.domain.models import (
    AdvanceCombatTurnRequest, InvestigatorFirstAidRequest, KeeperWoundTreatmentRequest,
    InvestigatorNpcMeleeAttackRequest, SessionState, SessionWeaponState, ViewerRole,
    PendingDamageContext,
)
from coc_runner.main import create_app
from tests.test_combat_individual_withdrawal import EXIT, _request, _start
from tests.test_combat_companion_rescue import _injure, _rescue_request
from tests.test_keeper_supervised_npc_combat import NPC_ID
from tests.test_session_import import KEEPER_ID


def _setup(client: TestClient, *, total: int = 20) -> tuple[str, list[int]]:
    sid = _start(client, npc=True)
    _injure(client, sid, is_dying=True, heavy_wound_active=True, rescue_window_open=True)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    for participant in state.participants:
        participant.character.skills['急救'] = 60
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_first_aid_skills')
    calls: list[int] = []

    def roll(target: int, **kwargs: Any) -> D100Roll:
        calls.append(total)
        return D100Roll(target=target, total=total, unit_die=total % 10,
                        selected_tens=total // 10, tens_dice=[total // 10],
                        outcome=evaluate_d100_roll(total, target))

    service.dice_execution_backend = LocalDiceExecutionBackend(roller=roll)
    return sid, calls


def _aid(client: TestClient, sid: str, actor: str = 'investigator-1') -> InvestigatorFirstAidRequest:
    return InvestigatorFirstAidRequest(
        actor_id=actor, target_actor_id='investigator-2', skill_name='急救',
        expected_state_version=client.app.state.session_service.repository.get(sid).state_version,
    )


def test_out_of_turn_first_aid_is_rejected_before_dice(client: TestClient) -> None:
    sid, calls = _setup(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    with pytest.raises(ValueError, match='行动位'):
        service.perform_investigator_first_aid(sid, _aid(client, sid, 'investigator-3'))
    assert calls == [] and service.repository.get(sid) == before


@pytest.mark.parametrize('total', [20, 95])
def test_first_aid_consumes_action_on_success_and_failure(client: TestClient, total: int) -> None:
    sid, calls = _setup(client, total=total)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    result = service.perform_investigator_first_aid(sid, _aid(client, sid))
    after = service.repository.get(sid)
    assert result.success == (total == 20)
    assert after.combat_context.current_turn_action_recorded is True
    assert after.combat_context.current_actor_id == 'investigator-1'
    assert after.combat_context.round_number == before.combat_context.round_number
    assert after.state_version == before.state_version + 1 and calls == [total]
    assert after.timeline[-1].structured_payload['combat_action_consumed'] is True
    assert after.timeline[-1].structured_payload['combat_round_number'] == 1
    for actor in ('investigator-1', 'investigator-3', 'investigator-4'):
        assert after.character_states[actor].current_hit_points == before.character_states[actor].current_hit_points
    assert after.canonical_state == before.canonical_state
    assert not after.character_states['investigator-2'].death_confirmed
    assert result.combat_action_consumed and result.combat_round_number == 1
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert resumed.app.state.session_service.repository.get(sid) == after


def test_rescued_pair_can_receive_first_aid_without_consuming_stayers_action(client: TestClient) -> None:
    sid, calls = _setup(client)
    service = client.app.state.session_service
    service.withdraw_keeper_combat_investigator(sid, _rescue_request(client, sid))
    before = service.repository.get(sid)
    result = service.perform_investigator_first_aid(sid, _aid(client, sid))
    after = service.repository.get(sid)
    assert result.success and calls == [20]
    assert after.combat_context == before.combat_context
    assert after.combat_context.current_actor_id == 'investigator-3'
    assert after.timeline[-1].structured_payload['combat_action_consumed'] is False
    assert after.character_states['investigator-2'].current_hit_points == 1
    assert after.character_states['investigator-2'].is_unconscious
    assert not after.character_states['investigator-2'].is_dying
    for actor in ('investigator-3', 'investigator-4'):
        view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        assert after.timeline[-1].event_id not in {event.event_id for event in view.visible_events}


def test_keeper_first_aid_cannot_bypass_battle_action_slot(client: TestClient) -> None:
    sid, calls = _setup(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    request = KeeperWoundTreatmentRequest(
        operator_id=KEEPER_ID, expected_state_version=before.state_version,
        method='first_aid', caregiver_actor_id='investigator-3', injury_age_minutes=0,
        timing_confirmed=True, treatment_confirmed=True, treatment_minutes=0,
        dice_source='table', roll_total=20, reason='在战斗现场为同伴止血包扎。',
    )
    with pytest.raises(ValueError, match='行动位'):
        service.record_keeper_wound_treatment(sid, 'investigator-2', request)
    assert service.repository.get(sid) == before and calls == []


@pytest.mark.parametrize('entry', ['app', 'playtest'])
def test_out_of_turn_web_forms_reject_without_roll(client: TestClient, entry: str) -> None:
    sid, calls = _setup(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    response = client.post(f'/{entry}/sessions/{sid}/investigator/investigator-3/first-aid', data={
        'first_aid_target_actor_id': 'investigator-2', 'first_aid_skill_name': '急救',
        'expected_state_version': before.state_version,
    }, follow_redirects=False)
    assert response.status_code == 400 and '行动位' in response.text
    assert service.repository.get(sid) == before and calls == []
    if entry == 'app':
        html = client.get(f'/app/sessions/{sid}/investigator/investigator-3').text
        assert f'action="/app/sessions/{sid}/investigator/investigator-3/first-aid"' not in html


def test_combat_receipt_consumes_action_once_and_blocked_action_cannot_attack_or_withdraw(client: TestClient) -> None:
    sid, calls = _setup(client)
    service = client.app.state.session_service
    data = {'first_aid_target_actor_id': 'investigator-2', 'first_aid_skill_name': '急救',
            'expected_state_version': service.repository.get(sid).state_version}
    url = f'/app/sessions/{sid}/investigator/investigator-1/first-aid'
    response = client.post(url, data=data, follow_redirects=False)
    assert response.status_code == 303
    saved = service.repository.get(sid)
    location = response.headers['location']
    for _ in range(3):
        html = client.get(location).text
        assert '已占用第 1 轮完整行动' in html
        assert '本次战斗行动已经使用' in html
        assert service.repository.get(sid) == saved and calls == [20]
    assert client.post(url, data=data).status_code == 409
    with pytest.raises(ConflictError, match='行动位已经完成'):
        service.declare_investigator_npc_melee_attack(sid, InvestigatorNpcMeleeAttackRequest(
            actor_id='investigator-1', target_npc_id=NPC_ID, expected_state_version=saved.state_version,
        ))
    with pytest.raises(ValueError, match='已经使用'):
        service.withdraw_keeper_combat_investigator(sid, _request(client, sid))
    assert service.repository.get(sid) == saved
    service.advance_combat_turn(sid, AdvanceCombatTurnRequest(
        operator_id=KEEPER_ID, expected_state_version=saved.state_version,
    ))
    advanced = service.repository.get(sid)
    assert advanced.combat_context.current_actor_id == 'investigator-3'
    assert advanced.combat_context.current_turn_action_recorded is False
    assert '已占用第 1 轮完整行动' in client.get(location).text
    assert calls == [20]


@pytest.mark.parametrize('case', ['used', 'forfeited', 'restrained', 'observer', 'bad_index', 'wrong_scene', 'damage'])
def test_combat_action_validation_is_pure_and_fail_closed(client: TestClient, case: str) -> None:
    from coc_runner.domain.canonical_state import FightingManeuverEffectState

    sid, calls = _setup(client)
    state = client.app.state.session_service.repository.get(sid)
    combat = state.combat_context
    if case == 'used':
        combat.current_turn_action_recorded = True
    elif case == 'forfeited':
        combat.forfeited_action_counts['investigator-1'] = 1
    elif case == 'restrained':
        state.character_states['investigator-1'].fighting_maneuver_effects = [FightingManeuverEffectState(
            effect_id='bound', effect='restrain', effect_label='束缚', source_actor_id=NPC_ID,
            source_actor_name='对手', applied_round=1, applied_at=datetime.now(timezone.utc),
        )]
    elif case == 'observer':
        combat.turn_order = [e for e in combat.turn_order if e.actor_id != 'investigator-1']
    elif case == 'bad_index':
        combat.current_turn_index = 1
    elif case == 'wrong_scene':
        state.investigator_scenes = {p.actor_id: state.current_scene.model_copy(deep=True) for p in state.participants}
        state.investigator_scenes['investigator-1'].scene_id = EXIT
    else:
        state.character_states['investigator-3'].pending_damage_context = PendingDamageContext(
            source_actor_id=NPC_ID, target_actor_id='investigator-3', target_display_name='调查员3',
            attack_mode='melee', attack_label='待结算的打击',
        )
    before = state.model_dump_json()
    with pytest.raises(ValueError):
        first_aid_combat_action(state, 'investigator-1')
    assert state.model_dump_json() == before and calls == []


def test_pending_melee_declaration_blocks_first_aid_before_roll(client: TestClient) -> None:
    sid, calls = _setup(client)
    service = client.app.state.session_service
    service.declare_investigator_npc_melee_attack(sid, InvestigatorNpcMeleeAttackRequest(
        actor_id='investigator-1', target_npc_id=NPC_ID,
        expected_state_version=service.repository.get(sid).state_version,
    ))
    before = service.repository.get(sid)
    with pytest.raises(ValueError, match='待回应'):
        service.perform_investigator_first_aid(sid, _aid(client, sid))
    assert service.repository.get(sid) == before and calls == []


@pytest.mark.parametrize('total', [20, 95])
def test_keeper_table_first_aid_consumes_same_action_and_preserves_failure(client: TestClient, total: int) -> None:
    sid, calls = _setup(client)
    service = client.app.state.session_service
    data = dict(operator_id=KEEPER_ID, expected_state_version=service.repository.get(sid).state_version,
                method='first_aid', caregiver_actor_id='investigator-1', injury_age_minutes=0,
                timing_confirmed='true', treatment_confirmed='true', treatment_minutes=0,
                dice_source='table', roll_total=total, reason='在战斗现场为同伴止血包扎。')
    url = f'/app/sessions/{sid}/keeper/wounds/investigator-2/treat'
    response = client.post(url, data=data, follow_redirects=False)
    assert response.status_code == 303, response.text
    saved = service.repository.get(sid)
    assert saved.combat_context.current_turn_action_recorded
    assert saved.character_states['investigator-2'].is_dying == (total == 95)
    assert saved.timeline[-1].structured_payload['combat_action_consumed'] is True
    assert '已占用第 1 轮完整行动' in client.get(response.headers['location']).text
    assert client.post(url, data=data).status_code == 409
    assert service.repository.get(sid) == saved and calls == []


def test_failed_save_does_not_consume_action_or_persist_healing(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, calls = _setup(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)

    def fail(*args: Any, **kwargs: Any) -> None:
        raise ConflictError('synthetic save conflict')

    monkeypatch.setattr(service.repository, 'save', fail)
    with pytest.raises(ConflictError):
        service.perform_investigator_first_aid(sid, _aid(client, sid))
    assert service.repository.get(sid) == before and calls == [20]


def test_first_aid_clears_healer_aim_only(client: TestClient) -> None:
    sid, calls = _setup(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    for actor in ('investigator-1', 'investigator-3'):
        state.character_states[actor].weapon_states = {'pistol': SessionWeaponState(
            weapon_id='pistol', loaded_ammo=5, aimed_target_npc_id=NPC_ID,
        )}
    version = state.state_version
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_aim')
    service.perform_investigator_first_aid(sid, _aid(client, sid))
    saved = service.repository.get(sid)
    assert saved.character_states['investigator-1'].weapon_states['pistol'].aimed_target_npc_id is None
    assert saved.character_states['investigator-1'].weapon_states['pistol'].loaded_ammo == 5
    assert saved.character_states['investigator-3'] == state.character_states['investigator-3']
    assert calls == [20]


def test_two_concurrent_targets_commit_only_one_action(client: TestClient) -> None:
    sid, _ = _setup(client)
    _injure(client, sid, actor_id='investigator-3', is_dying=True)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    barrier = Barrier(2)

    def roll(target: int, **kwargs: Any) -> D100Roll:
        barrier.wait(timeout=5)
        return D100Roll(target=target, total=20, unit_die=0, selected_tens=2, tens_dice=[2],
                        outcome=evaluate_d100_roll(20, target))

    service.dice_execution_backend = LocalDiceExecutionBackend(roller=roll)

    def aid(target: str) -> str:
        try:
            service.perform_investigator_first_aid(sid, InvestigatorFirstAidRequest(
                actor_id='investigator-1', target_actor_id=target, skill_name='急救',
                expected_state_version=before.state_version,
            ))
            return 'saved'
        except ConflictError:
            return 'conflict'

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(aid, ['investigator-2', 'investigator-3'])) == ['conflict', 'saved']
    saved = service.repository.get(sid)
    assert saved.state_version == before.state_version + 1
    assert saved.combat_context.current_turn_action_recorded
    assert sum(saved.character_states[a].is_stable for a in ('investigator-2', 'investigator-3')) == 1
    assert len(saved.timeline) == len(before.timeline) + 1
    SessionState.model_validate_json(saved.model_dump_json())


def test_rescued_pair_ui_targets_only_copresent_companion_without_private_health(client: TestClient) -> None:
    sid, _ = _setup(client)
    service = client.app.state.session_service
    service.withdraw_keeper_combat_investigator(sid, _rescue_request(client, sid))
    html = client.get(f'/app/sessions/{sid}/investigator/investigator-1').text
    form = html.split('name="first_aid_target_actor_id"')[1].split('</select>')[0]
    assert 'investigator-2' in form
    for actor in ('investigator-1', 'investigator-3', 'investigator-4'):
        assert actor not in form
    assert '濒死' not in form and 'HP' not in form
    assert '撤离到别处后的抢救不消耗留守者' in html


@pytest.mark.parametrize('combat_active', [False, True])
@pytest.mark.parametrize('missing', ['investigator-1', 'investigator-2'])
def test_missing_current_wound_record_remains_readable_and_cannot_invent_healing(
    client: TestClient, combat_active: bool, missing: str,
) -> None:
    sid, calls = _setup(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    state.character_states.pop(missing)
    if not combat_active:
        state.combat_context = None
    version = state.state_version
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_legacy_missing_wound_record')
    before = service.repository.get(sid)
    page = client.get(f'/app/sessions/{sid}/investigator/{missing}')
    assert page.status_code == 200, page.text
    assert '伤势记录缺失' in page.text
    with pytest.raises(ValueError, match='伤势记录缺失'):
        service.perform_investigator_first_aid(sid, _aid(client, sid))
    assert service.repository.get(sid) == before and calls == []
