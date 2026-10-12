from __future__ import annotations

import json
from contextlib import ExitStack
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.dice import D100Roll, evaluate_d100_roll
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    EndCombatContextRequest, InvestigatorNpcFirearmAttackRequest,
    KeeperInvestigatorSceneRequest, KeeperNpcStateRequest, KeeperWeaponTransferRequest,
    ParticipantKind, SessionStatus, StartCombatContextRequest, ViewerRole,
)
from coc_runner.domain.weapon_transfer import WEAPON_TRANSFER, plan_weapon_transfer
from coc_runner.main import create_app
from tests.helpers import make_participant
from tests.test_keeper_supervised_firearm_combat import _weapon, _scenario, NPC_ID, WEAPON_ID
from tests.test_session_import import KEEPER_ID


MELEE_ID = "knife-custody"
SOURCE = "investigator-1"
DEST = "investigator-2"
PEER = "investigator-3"


def _setup(client: TestClient, *, same_template: bool = False, second_scene: bool = False) -> str:
    participants = [make_participant(f"investigator-{i}", f"调查员{i}") for i in range(1, 5)]
    participants[0]["character"].update({
        "weapons": [{**_weapon(), "name": "私有测试左轮", "card_skill_value": 80}],
        "melee_weapons": [{
            "weapon_id": MELEE_ID, "name": "折叠短刀", "skill_name": "格斗（斗殴）",
            "card_skill_value": 75, "damage_expression": "1d4", "damage_bonus_mode": "full",
            "impaling": True,
        }],
    })
    participants[0]["character"]["skills"].update({"射击（手枪）": 80, "格斗（斗殴）": 75})
    participants[1]["character"]["skills"].update({"射击(手枪)": 25, "格斗(斗殴)": 35})
    if same_template:
        participants[1]["character"]["weapons"] = [_weapon()]
    scenario = _scenario()
    if second_scene:
        scenario['scenes'].append({
            'scene_id': 'scene.safe-room', 'title': '休息室', 'summary': '走廊另一侧的休息室。',
            'phase': 'investigation', 'revealed': True,
        })
    started = client.post('/sessions/start', json={
        "keeper_name": "武器交接 Keeper", "keeper_id": KEEPER_ID,
        "scenario": scenario, "participants": participants,
    })
    assert started.status_code == 201, started.text
    sid = started.json()["session_id"]
    assert client.post(f'/playtest/sessions/{sid}/keeper/lifecycle', data={
        'operator_id': KEEPER_ID, 'target_status': 'active',
    }).status_code == 200
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    weapon = state.character_states[SOURCE].weapon_states[WEAPON_ID]
    weapon.loaded_ammo = 3
    weapon.reserve_ammo = 2
    weapon.malfunctioned = True
    weapon.aimed_target_npc_id = NPC_ID
    state.character_states[SOURCE].inventory = ['来源私密物品']
    state.character_states[DEST].inventory = ['接收者私密物品']
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_used_weapon')
    return sid


def _request(client: TestClient, sid: str, **changes: Any) -> dict[str, Any]:
    return {
        'operator_id': KEEPER_ID,
        'expected_state_version': client.app.state.session_service.repository.get(sid).state_version,
        'weapon_kind': 'firearm', 'weapon_id': WEAPON_ID, 'destination_actor_id': DEST,
        'reason': '调查员在现场当面交接武器，由同伴保管。', 'transfer_confirmed': True,
        **changes,
    }


def _transfer(client: TestClient, sid: str, **changes: Any):
    return client.post(f'/sessions/{sid}/keeper/investigators/{SOURCE}/weapon-transfer',
                       json=_request(client, sid, **changes))


@pytest.mark.parametrize('kind,weapon_id,skill', [('firearm', WEAPON_ID, 25), ('melee', MELEE_ID, 35)])
def test_transfer_moves_existing_weapon_without_copying_donor_skill(client: TestClient, kind: str, weapon_id: str, skill: int) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    plan = plan_weapon_transfer(before, source_actor_id=SOURCE, destination_actor_id=DEST,
                                weapon_kind=kind, weapon_id=weapon_id)
    assert plan.destination_skill_value == skill
    assert before == service.repository.get(sid)
    result = _transfer(client, sid, weapon_kind=kind, weapon_id=weapon_id)
    assert result.status_code == 201, result.text
    payload = result.json()
    after = service.repository.get(sid)
    field = 'weapons' if kind == 'firearm' else 'melee_weapons'
    source, destination = after.participants[:2]
    assert getattr(source.character, field) == []
    moved = getattr(destination.character, field)[0]
    assert moved.weapon_id == payload['destination_weapon_id'] != weapon_id
    assert moved.card_skill_value == skill
    assert moved.damage_expression == plan.weapon.damage_expression
    assert after.state_version == before.state_version + 1
    assert len(after.authoritative_actions) == len(before.authoritative_actions) + 1
    event = after.timeline[-1]
    assert event.visible_to == [SOURCE, DEST]
    assert event.structured_payload['type'] == WEAPON_TRANSFER
    assert after.canonical_state == before.canonical_state
    for actor in (SOURCE, DEST, PEER, 'investigator-4'):
        assert after.character_states[actor].inventory == before.character_states[actor].inventory
        assert after.character_states[actor].current_hit_points == before.character_states[actor].current_hit_points
    if kind == 'firearm':
        assert WEAPON_ID not in after.character_states[SOURCE].weapon_states
        runtime = after.character_states[DEST].weapon_states[moved.weapon_id]
        assert (runtime.loaded_ammo, runtime.reserve_ammo, runtime.malfunctioned, runtime.aimed_target_npc_id) == (3, 2, True, None)
        assert payload['weapon_state']['weapon_id'] == moved.weapon_id
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert resumed.app.state.session_service.repository.get(sid) == after


def test_identical_template_ids_do_not_overwrite_recipients_existing_gun(client: TestClient) -> None:
    sid = _setup(client, same_template=True)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    assert _transfer(client, sid).status_code == 201
    after = service.repository.get(sid)
    assert len(after.participants[1].character.weapons) == 2
    assert after.character_states[DEST].weapon_states[WEAPON_ID] == before.character_states[DEST].weapon_states[WEAPON_ID]
    assert sorted(w.loaded_ammo for w in after.character_states[DEST].weapon_states.values()) == [3, 6]


@pytest.mark.parametrize('changes,status', [
    ({'transfer_confirmed': False}, 400), ({'operator_id': SOURCE}, 403),
    ({'destination_actor_id': SOURCE}, 400), ({'destination_actor_id': 'missing'}, 400),
    ({'weapon_id': 'missing'}, 400), ({'weapon_kind': 'invalid'}, 422),
    ({'reason': '     '}, 422), ({'expected_state_version': 1}, 409),
])
def test_invalid_and_stale_requests_leave_all_state_unchanged(client: TestClient, changes: dict, status: int) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    assert _transfer(client, sid, **changes).status_code == status
    assert service.repository.get(sid) == before


@pytest.mark.parametrize('broken', ['missing_ammo', 'over_capacity', 'skill_missing', 'skill_zero', 'full', 'ai', 'paused'])
def test_inconsistent_or_ineligible_state_fails_closed(client: TestClient, broken: str) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    if broken == 'missing_ammo':
        state.character_states[SOURCE].weapon_states.pop(WEAPON_ID)
    elif broken == 'over_capacity':
        state.character_states[SOURCE].weapon_states[WEAPON_ID].loaded_ammo = 8
    elif broken in {'skill_missing', 'skill_zero'}:
        state.participants[1].character.skills.pop('射击(手枪)')
        if broken == 'skill_zero':
            state.participants[1].character.skills['射击(手枪)'] = 0
        else:
            state.participants[0].character.weapons[0].skill_name = '射击（未知专长）'
    elif broken == 'full':
        state.participants[1].character.weapons = [state.participants[0].character.weapons[0].model_copy(update={'weapon_id': f'full-{i}'}) for i in range(12)]
    elif broken == 'ai':
        state.participants[1].kind = ParticipantKind.AI
        state.participant_attendance.pop(DEST, None)
    else:
        state.status = SessionStatus.PAUSED
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_invalid_custody')
    before = service.repository.get(sid)
    assert _transfer(client, sid).status_code == 400
    assert service.repository.get(sid) == before


def test_duplicate_submit_and_rollback_restore_both_card_rows_and_ammo(client: TestClient) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    request = _request(client, sid)
    endpoint = f'/sessions/{sid}/keeper/investigators/{SOURCE}/weapon-transfer'
    assert client.post(endpoint, json=request).status_code == 201
    transferred = service.repository.get(sid)
    assert client.post(endpoint, json=request).status_code == 409
    assert service.repository.get(sid) == transferred
    assert _transfer(client, sid).status_code == 400
    assert client.post(f'/sessions/{sid}/rollback', json={'target_version': before.state_version}).status_code == 200
    restored = service.repository.get(sid)
    assert restored.participants == before.participants
    assert restored.character_states == before.character_states
    assert restored.authoritative_actions == before.authoritative_actions


def test_save_failure_does_not_commit_partial_weapon_or_history(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    request = KeeperWeaponTransferRequest(**_request(client, sid))
    def fail(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError('synthetic_save_failure')
    monkeypatch.setattr(service.repository, 'save', fail)
    with pytest.raises(RuntimeError, match='synthetic_save_failure'):
        service.transfer_keeper_weapon(sid, SOURCE, request)
    assert service.repository.get(sid) == before


def test_concurrent_transfer_can_move_the_weapon_only_once(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    request = KeeperWeaponTransferRequest(**_request(client, sid))
    save = service._save_session
    barrier = Barrier(2)
    def synchronized_save(*args: Any, **kwargs: Any):
        barrier.wait(timeout=10)
        return save(*args, **kwargs)
    monkeypatch.setattr(service, '_save_session', synchronized_save)
    def transfer() -> str:
        try:
            service.transfer_keeper_weapon(sid, SOURCE, request)
            return 'saved'
        except ConflictError:
            return 'conflict'
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: transfer(), range(2)))
    assert sorted(results) == ['conflict', 'saved']
    after = service.repository.get(sid)
    assert after.participants[0].character.weapons == []
    assert len(after.participants[1].character.weapons) == 1
    assert len([a for a in after.authoritative_actions if a.structured_action.get('type') == WEAPON_TRANSFER]) == 1


def test_only_affected_investigators_see_transfer_and_not_each_others_inventory(client: TestClient) -> None:
    sid = _setup(client)
    result = _transfer(client, sid)
    assert result.status_code == 201
    for actor in (SOURCE, DEST, PEER, 'investigator-4'):
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        events = [event for event in view.visible_events if event.structured_payload.get('type') == WEAPON_TRANSFER]
        assert len(events) == int(actor in {SOURCE, DEST})
        text = json.dumps(view.model_dump(mode='json'), ensure_ascii=False)
        assert 'KEEPER-ONLY-FIREARM-HP' not in text
        assert ('来源私密物品' in text) == (actor == SOURCE)
        assert ('接收者私密物品' in text) == (actor == DEST)
        if actor in {PEER, 'investigator-4'}:
            assert '私有测试左轮' not in text


def test_web_ui_escapes_weapon_names_and_updates_both_views(client: TestClient) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    state.participants[0].character.weapons[0].name = '<img src=x onerror=alert(1)>'
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_weapon_escape')
    page = client.get(f'/app/sessions/{sid}/keeper')
    assert page.status_code == 200
    assert 'id="keeper-weapon-transfer"' in page.text
    assert '&lt;img src=x onerror=alert(1)&gt;' in page.text and '<img src=x' not in page.text
    request = _request(client, sid)
    request['transfer_confirmed'] = 'true'
    result = client.post(f'/app/sessions/{sid}/keeper/investigators/{SOURCE}/weapon-transfer', data=request)
    assert result.status_code == 200, result.text
    assert '原持有者不再持有' in result.text
    source = client.get(f'/app/sessions/{sid}/investigator/{SOURCE}').text
    destination = client.get(f'/app/sessions/{sid}/investigator/{DEST}').text
    assert '当前武器与弹药' in source and '当前武器与弹药' in destination
    assert '装填 3 · 备用 2' in destination
    assert '<img src=x' not in destination


def test_split_party_must_reunite_before_weapon_transfer(client: TestClient) -> None:
    sid = _setup(client, second_scene=True)
    service = client.app.state.session_service
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=KEEPER_ID, expected_state_version=service.repository.get(sid).state_version,
        actor_ids=[DEST], target_scene_id='scene.safe-room',
        reason='调查员去走廊另一侧核实门锁。', transition_confirmed=True,
    ))
    before = service.repository.get(sid)
    assert _transfer(client, sid).status_code == 400
    assert service.repository.get(sid) == before
    page = client.get(f'/app/sessions/{sid}/keeper').text
    transfer_section = page.split('id="keeper-weapon-transfer"', 1)[1].split('</article>', 1)[0]
    assert f'value="{DEST}" disabled' in transfer_section and '异地，需先汇合' in transfer_section
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=KEEPER_ID, expected_state_version=before.state_version,
        actor_ids=[DEST], target_scene_id='scene.firearm-test',
        reason='调查员核实后返回现场与同伴汇合。', transition_confirmed=True,
    ))
    assert _transfer(client, sid).status_code == 201


def test_chase_blocks_weapon_transfer(client: TestClient) -> None:
    from tests.test_supervised_chase_workflow import _start_active_chase_session, _start_chase
    sid, version = _start_active_chase_session(client)
    service = client.app.state.session_service
    _start_chase(client, sid, version)
    before = service.repository.get(sid)
    request = KeeperWeaponTransferRequest(**_request(client, sid))
    with pytest.raises(ValueError, match='追逐'):
        service.transfer_keeper_weapon(sid, SOURCE, request)
    assert service.repository.get(sid) == before


def test_protected_table_requires_keeper_and_same_origin(client: TestClient) -> None:
    from tests.test_web_session_role_access import _network_client, LOCAL_ORIGIN
    sid = _setup(client)
    app = client.app
    access = app.state.session_role_access
    access.reserve(sid)
    service = app.state.session_service
    before = service.repository.get(sid)
    with ExitStack() as stack:
        keeper, player, stranger = [stack.enter_context(_network_client(app)) for _ in range(3)]
        for browser, role in ((keeper, 'keeper'), (player, SOURCE)):
            assert browser.get(f'/app/sessions/{sid}/join').status_code == 200
            assert browser.post(f'/app/sessions/{sid}/join', data={'code': access.code_for(sid, role)},
                                headers={'origin': LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        endpoint = f'/sessions/{sid}/keeper/investigators/{SOURCE}/weapon-transfer'
        payload = _request(client, sid)
        assert player.post(endpoint, json=payload, headers={'origin': LOCAL_ORIGIN}).status_code == 403
        assert stranger.post(endpoint, json=payload, headers={'origin': LOCAL_ORIGIN}).status_code == 403
        assert keeper.get(f'/app/sessions/{sid}/keeper').status_code == 200
        assert keeper.post(endpoint, json=payload, headers={'origin': 'http://attacker.invalid'}).status_code == 403
        assert service.repository.get(sid) == before
        assert keeper.post(endpoint, json=payload, headers={'origin': LOCAL_ORIGIN}).status_code == 201


@pytest.mark.parametrize('skill_label', ['射击(手枪)', '手枪', 'handgun'])
def test_combat_blocks_transfer_before_mutation_and_receiver_can_fire_after_handoff(client: TestClient, skill_label: str) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    service.start_combat_context(sid, StartCombatContextRequest(
        operator_id=KEEPER_ID, starting_actor_id=SOURCE, expected_state_version=before.state_version,
    ))
    blocked = service.repository.get(sid)
    assert _transfer(client, sid).status_code == 400
    assert service.repository.get(sid) == blocked
    assert f'action="/app/sessions/{sid}/keeper/investigators/{SOURCE}/weapon-transfer"' not in client.get(f'/app/sessions/{sid}/keeper').text
    service.end_combat_context(sid, EndCombatContextRequest(
        operator_id=KEEPER_ID, expected_state_version=blocked.state_version, end_reason='deescalated',
    ))
    state = service.repository.get(sid)
    version = state.state_version
    state.character_states[SOURCE].weapon_states[WEAPON_ID].malfunctioned = False
    for skills in (state.participants[1].character.skills, state.character_states[DEST].skill_baseline):
        skills.pop('射击(手枪)', None)
        skills[skill_label] = 25
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_repaired_gun')
    result = _transfer(client, sid)
    assert result.status_code == 201, result.text
    transferred_id = result.json()['destination_weapon_id']
    state = service.repository.get(sid)
    service.update_keeper_npc_state(sid, NPC_ID, KeeperNpcStateRequest(
        operator_id=KEEPER_ID, expected_state_version=state.state_version,
        stance='敌对', known_to_investigators=True, present_in_current_scene=True,
        public_note='持械嫌疑人在走廊另一端出现。', update_confirmed=True,
    ))
    state = service.repository.get(sid)
    service.start_combat_context(sid, StartCombatContextRequest(
        operator_id=KEEPER_ID, starting_actor_id=DEST, expected_state_version=state.state_version,
        npc_actor_ids=[NPC_ID], npc_distance_feet={NPC_ID: 30},
    ))
    targets: list[int] = []
    def roll(target: int, **kwargs: Any) -> D100Roll:
        targets.append(target)
        return D100Roll(target=target, total=60, unit_die=0, selected_tens=6,
                        tens_dice=[6], outcome=evaluate_d100_roll(60, target))
    service.dice_execution_backend = LocalDiceExecutionBackend(roller=roll)
    state = service.repository.get(sid)
    service.perform_investigator_npc_firearm_attack(sid, InvestigatorNpcFirearmAttackRequest(
        actor_id=DEST, target_npc_id=NPC_ID, weapon_id=transferred_id,
        expected_state_version=state.state_version,
    ))
    assert targets == [25]
    after = service.repository.get(sid)
    assert after.character_states[DEST].weapon_states[transferred_id].loaded_ammo == 2
    assert after.character_states[SOURCE].weapon_states == {}


def test_skill_label_aliases_and_growth_override_base_without_duplicate_values() -> None:
    from coc_runner.domain.character_creation import effective_investigator_skill_scores
    from coc_runner.domain.models import Character
    from tests.helpers import make_character
    character = Character.model_validate(make_character('技能测试调查员'))
    scores = effective_investigator_skill_scores(
        attributes=character.attributes, listed_skills={'射击(手枪)': 25, '格斗(斗殴)': 35},
        current_skills={'射击（手枪）': 45},
    )
    assert scores['射击（手枪）'] == 45 and '射击(手枪)' not in scores
    assert scores['格斗(斗殴)'] == 35 and '格斗（斗殴）' not in scores
    assert scores['急救'] == 30


@pytest.mark.parametrize('mode,expected', [('growth', 45), ('base', 20), ('bare', 45), ('english', 45), ('zero', 0)])
def test_recipient_uses_current_growth_or_sheet_base_not_donor_skill(client: TestClient, mode: str, expected: int) -> None:
    sid = _setup(client)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    version = state.state_version
    if mode == 'growth':
        state.character_states[DEST].skill_baseline['射击（手枪）'] = expected
    elif mode == 'base':
        state.participants[1].character.skills.pop('射击(手枪)')
    else:
        label = 'handgun' if mode == 'english' else '手枪'
        state.participants[1].character.skills.pop('射击(手枪)')
        state.participants[1].character.skills[label] = 25
        state.character_states[DEST].skill_baseline[label] = expected
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason='synthetic_recipient_training')
    result = _transfer(client, sid)
    if mode == 'zero':
        assert result.status_code == 400
        assert service.repository.get(sid) == state
        return
    assert result.status_code == 201
    assert result.json()['destination_skill_value'] == expected
    assert f'射击（手枪） {expected}' in client.get(f'/app/sessions/{sid}/investigator/{DEST}').text


def test_bare_melee_skill_and_current_growth_replace_the_sheet_base() -> None:
    from coc_runner.domain.character_creation import effective_investigator_skill_scores
    from coc_runner.domain.models import Character
    from tests.helpers import make_character
    character = Character.model_validate(make_character('近战技能测试调查员'))
    scores = effective_investigator_skill_scores(
        attributes=character.attributes, listed_skills={'斗殴': 35}, current_skills={'格斗(斗殴)': 55},
    )
    assert scores['格斗(斗殴)'] == 55 and '斗殴' not in scores and '格斗（斗殴）' not in scores
