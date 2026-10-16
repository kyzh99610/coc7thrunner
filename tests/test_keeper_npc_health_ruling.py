from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.domain.canonical_state import NpcRuntimeState
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import KeeperNpcHealthRequest, SessionStatus, StartCombatContextRequest
from coc_runner.domain.npc_health import NPC_HEALTH_RULING, NpcHealthRulingRecord, npc_health_status, plan_npc_health_ruling
from coc_runner.main import create_app
from tests.test_campaign_npc_physical_carryover import injured_source
from tests.test_authored_npc_continuity import follow_up, recall, finish
from tests.test_authored_npc_placement import state, view, update


REASON = 'NPC_HEALTH_PRIVATE：医生完成包扎；尚未告知留守调查员。'


def prepared(client: TestClient, *, hp: int = 3, count: int = 4) -> tuple[str, str, str]:
    source, npc_id = injured_source(client, hp=hp, count=count)
    child = follow_up(client, source)
    assert recall(client, child, npc_id, source, physical_state_review_confirmed='true').status_code == 200
    return source, child, npc_id


def record(client: TestClient, sid: str, npc_id: str, **extra: object):
    before = state(client, sid)
    return client.post(f'/app/sessions/{sid}/keeper/npcs/{npc_id}/health', data={
        'operator_id': before.keeper_id, 'expected_state_version': before.state_version,
        'hit_points': 6, 'kind': 'treatment', 'reason': REASON, 'ruling_confirmed': 'true', **extra,
    }, follow_redirects=False)


@pytest.mark.parametrize('count', [1, 2, 3, 4])
@pytest.mark.parametrize('kind,hp', [('treatment', 6), ('rest', 10), ('injury', 0), ('correction', 1)])
def test_keeper_records_exact_private_health_ruling_without_other_state_changes(
    client: TestClient, count: int, kind: str, hp: int,
) -> None:
    source, sid, npc_id = prepared(client, count=count)
    before, original = state(client, sid), state(client, source)
    response = record(client, sid, npc_id, kind=kind, hit_points=hp)
    assert response.status_code == 303, response.text
    after = state(client, sid)
    assert after.state_version == before.state_version + 1
    old_runtime = before.canonical_state.npc_runtime[npc_id]
    new_runtime = after.canonical_state.npc_runtime[npc_id]
    assert new_runtime.current_hit_points == hp
    assert new_runtime.combat_status == npc_health_status(hp, 10)
    assert new_runtime.model_dump(exclude={'current_hit_points', 'combat_status'}) == old_runtime.model_dump(exclude={'current_hit_points', 'combat_status'})
    old_canonical = before.canonical_state.model_copy(deep=True)
    old_canonical.npc_runtime[npc_id] = new_runtime
    assert after.canonical_state == old_canonical
    for field in ('scenario', 'character_states', 'investigator_scenes', 'current_scene', 'progress_state',
                  'authoritative_actions', 'draft_actions', 'reviewed_actions', 'npc_conversations', 'campaign_world_memory_history'):
        assert getattr(after, field) == getattr(before, field), field
    assert state(client, source) == original
    event = after.timeline[-1]
    assert event.is_authoritative and event.visibility_scope.value == 'kp_only' and event.visible_to == []
    saved = NpcHealthRulingRecord.model_validate(event.structured_payload['record'])
    assert (saved.hp_before, saved.hp_after, saved.max_hit_points) == (3, hp, 10)
    assert saved.reason == REASON and saved.operator_id == before.keeper_id
    assert after.audit_log[-1].details['record_id'] == saved.record_id
    for _ in range(2):
        page = client.get(response.headers['location'])
        assert page.status_code == 200 and REASON in page.text
        assert state(client, sid) == after
    for i in range(1, count + 1):
        actor = f'investigator-{i}'
        assert REASON not in view(client, sid, actor)
        for path in (f'/app/sessions/{sid}/investigator/{actor}', f'/app/sessions/{sid}/investigator/{actor}/recap'):
            html = client.get(path).text
            assert REASON not in html and NPC_HEALTH_RULING not in html and 'NPC 生命值裁定' not in html
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert state(restarted, sid) == after
    assert record(client, sid, npc_id, expected_state_version=before.state_version).status_code == 409
    assert record(client, sid, npc_id, hit_points=hp, kind='correction').status_code == 400
    assert state(client, sid) == after


@pytest.mark.parametrize('override,status', [
    ({'operator_id':'investigator-1'}, 403), ({'ruling_confirmed':'false'}, 400),
    ({'hit_points':-1}, 400), ({'hit_points':11}, 400), ({'hit_points':3}, 400),
    ({'hit_points':'bad'}, 400), ({'reason':'     '}, 400), ({'reason':'短'}, 400),
    ({'reason':'a'*301}, 400), ({'kind':'invented'}, 400),
    ({'hit_points':2,'kind':'treatment'}, 400), ({'hit_points':7,'kind':'injury'}, 400),
])
def test_rejected_health_ruling_is_atomic(client: TestClient, override: dict[str, object], status: int) -> None:
    source, sid, npc_id = prepared(client)
    before, original = state(client, sid), state(client, source)
    assert record(client, sid, npc_id, **override).status_code == status
    assert state(client, sid) == before and state(client, source) == original


def test_zero_hp_recovery_needs_survival_review_and_can_be_used_in_a_later_encounter(client: TestClient) -> None:
    source, sid, npc_id = prepared(client, hp=0)
    before = state(client, sid)
    assert record(client, sid, npc_id).status_code == 400
    assert state(client, sid) == before
    page = client.get(f'/app/sessions/{sid}/keeper')
    assert '我确认此人仍存活' in page.text
    assert record(client, sid, npc_id, hit_points=2, survival_confirmed='true').status_code == 303
    assert update(client, sid, npc_id).status_code == 201
    current = state(client, sid)
    combat = client.app.state.session_service.start_combat_context(sid, StartCombatContextRequest(
        operator_id=current.keeper_id, expected_state_version=current.state_version,
        npc_actor_ids=[npc_id], starting_actor_id=npc_id,
    ))
    assert combat.combat_context.current_actor_id == npc_id
    after = state(client, sid)
    assert record(client, sid, npc_id, hit_points=7).status_code == 400
    assert state(client, sid) == after


@pytest.mark.parametrize('missing', ['canonical', 'npc', 'hp', 'maximum', 'status', 'identity'])
def test_no_read_repair_is_persisted_as_health_evidence(client: TestClient, missing: str) -> None:
    _, sid, npc_id = prepared(client)
    current = state(client, sid)
    if missing == 'canonical':
        current.canonical_state = None
    elif missing == 'npc':
        del current.canonical_state.npc_runtime[npc_id]
    else:
        runtime = current.canonical_state.npc_runtime[npc_id]
        if missing == 'identity':
            runtime.npc_id = 'not-this-person'
        else:
            setattr(runtime, {'hp':'current_hit_points','maximum':'max_hit_points','status':'combat_status'}[missing], None)
    old = current.state_version
    current.state_version += 1
    client.app.state.session_service.repository.save(current, expected_version=old, reason='synthetic_missing_hp')
    before = state(client, sid)
    assert record(client, sid, npc_id).status_code == 400
    assert state(client, sid) == before


def test_health_ruling_never_repairs_missing_ammunition_as_a_side_effect(client: TestClient) -> None:
    _, sid, npc_id = prepared(client)
    current = state(client, sid)
    current.canonical_state.npc_runtime[npc_id].firearm_loaded_ammo = None
    old = current.state_version
    current.state_version += 1
    client.app.state.session_service.repository.save(current, expected_version=old, reason='synthetic_missing_ammo')
    before = state(client, sid)
    assert record(client, sid, npc_id).status_code == 303
    after = state(client, sid)
    assert after.canonical_state.npc_runtime[npc_id].firearm_loaded_ammo is None
    assert after.canonical_state.npc_runtime[npc_id].firearm_reserve_ammo == 2
    assert after.character_states == before.character_states


def test_paused_session_allows_explicit_health_ruling(client: TestClient) -> None:
    _, sid, npc_id = prepared(client)
    current = state(client, sid)
    old = current.state_version
    current.status = SessionStatus.PAUSED
    current.state_version += 1
    client.app.state.session_service.repository.save(current, expected_version=old, reason='synthetic_pause')
    assert record(client, sid, npc_id).status_code == 303


@pytest.mark.parametrize('mode', ['chase', 'pending_damage'])
def test_unresolved_rules_context_cannot_be_bypassed(client: TestClient, mode: str) -> None:
    from coc_runner.domain.models import ChaseContext, ChasePursuerState, PendingDamageContext
    _, sid, npc_id = prepared(client)
    current = state(client, sid)
    if mode == 'chase':
        current.chase_context = ChaseContext(quarry_id=npc_id, quarry_name='老陈', quarry_movement_rate=7,
            pursuers=[ChasePursuerState(actor_id='investigator-1', display_name='调查员1', movement_rate=8)],
            starting_lead=2, current_gap=2, escape_threshold=8)
    else:
        current.character_states['investigator-1'].pending_damage_context = PendingDamageContext(
            source_actor_id=npc_id, target_actor_id='investigator-1', target_display_name='调查员1',
            attack_mode='melee', attack_label='待结算伤害')
    old = current.state_version
    current.state_version += 1
    client.app.state.session_service.repository.save(current, expected_version=old, reason='synthetic_unresolved_rules')
    before = state(client, sid)
    assert record(client, sid, npc_id).status_code == 400
    assert state(client, sid) == before


def test_committed_health_ruling_rolls_back_with_its_private_record(client: TestClient) -> None:
    _, sid, npc_id = prepared(client)
    before = state(client, sid)
    assert record(client, sid, npc_id).status_code == 303
    saved = state(client, sid)
    assert client.post(f'/sessions/{sid}/rollback', json={'target_version':before.state_version}).status_code == 200
    restored = state(client, sid)
    assert restored.canonical_state.npc_runtime == before.canonical_state.npc_runtime
    assert not any(e.structured_payload.get('control_type') == NPC_HEALTH_RULING for e in restored.timeline)
    assert record(client, sid, npc_id, expected_state_version=saved.state_version).status_code == 409


def test_snapshot_failure_rolls_back_health_history_and_version(client: TestClient) -> None:
    from sqlalchemy import event, func, select
    from coc_runner.infrastructure.models import SessionSnapshotRecord
    _, sid, npc_id = prepared(client)
    before = state(client, sid)
    repository = client.app.state.session_service.repository
    with repository.session_factory() as db:
        snapshot_count = db.scalar(select(func.count()).select_from(SessionSnapshotRecord))
    def fail(*args):
        raise RuntimeError('injected NPC health snapshot failure')
    event.listen(SessionSnapshotRecord, 'before_insert', fail)
    try:
        with pytest.raises(RuntimeError, match='NPC health snapshot failure'):
            record(client, sid, npc_id)
    finally:
        event.remove(SessionSnapshotRecord, 'before_insert', fail)
    assert state(client, sid) == before
    with repository.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(SessionSnapshotRecord)) == snapshot_count
    assert record(client, sid, npc_id).status_code == 303


@pytest.mark.parametrize('status', [SessionStatus.PLANNED, SessionStatus.COMPLETED])
def test_non_live_session_cannot_receive_health_ruling(client: TestClient, status: SessionStatus) -> None:
    _, sid, npc_id = prepared(client)
    current = state(client, sid)
    old = current.state_version
    current.state_version += 1
    current.status = status
    client.app.state.session_service.repository.save(current, expected_version=old, reason='synthetic_closed_session')
    before = state(client, sid)
    assert record(client, sid, npc_id).status_code == 400
    assert state(client, sid) == before


def test_new_health_carries_forward_but_old_ruling_stays_in_its_source_case(client: TestClient) -> None:
    source, sid, npc_id = prepared(client)
    assert record(client, sid, npc_id, hit_points=8).status_code == 303
    finish(client, sid)
    original = state(client, sid)
    child = follow_up(client, sid)
    assert recall(client, child, npc_id, sid, physical_state_review_confirmed='true').status_code == 200
    current = state(client, child)
    assert current.canonical_state.npc_runtime[npc_id].current_hit_points == 8
    assert current.canonical_state.npc_runtime[npc_id].firearm_loaded_ammo == 0
    assert not any(e.structured_payload.get('control_type') == NPC_HEALTH_RULING for e in current.timeline)
    assert state(client, sid) == original
    assert state(client, source).canonical_state.npc_runtime[npc_id].current_hit_points == 3


def test_hp_ui_escapes_private_reason_and_npc_name(client: TestClient) -> None:
    _, sid, npc_id = prepared(client)
    text = '仅供主持：<img src=x onerror=alert(1)>；已完成桌面裁定。'
    assert record(client, sid, npc_id, reason=text).status_code == 303
    page = client.get(f'/app/sessions/{sid}/keeper').text
    assert '&lt;img src=x onerror=alert(1)&gt;' in page and '<img src=x' not in page
    assert text not in view(client, sid, 'investigator-2')


def test_simultaneous_health_rulings_commit_only_one(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _, sid, npc_id = prepared(client)
    before = state(client, sid)
    service = client.app.state.session_service
    original_save = service.repository.save
    barrier = Barrier(2)
    def racing_save(session, **kwargs):
        if kwargs.get('reason') == NPC_HEALTH_RULING:
            barrier.wait(timeout=10)
        return original_save(session, **kwargs)
    monkeypatch.setattr(service.repository, 'save', racing_save)
    def submit(hp: int) -> str:
        try:
            service.record_keeper_npc_health(sid, npc_id, KeeperNpcHealthRequest(
                operator_id=before.keeper_id, expected_state_version=before.state_version,
                hit_points=hp, kind='treatment', reason=REASON, ruling_confirmed=True,
            ))
            return 'saved'
        except ConflictError:
            return 'conflict'
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(submit, [6, 7]))
    assert sorted(outcomes) == ['conflict', 'saved']
    after = state(client, sid)
    assert after.state_version == before.state_version + 1
    assert len(after.timeline) == len(before.timeline) + 1
    assert after.canonical_state.npc_runtime[npc_id].current_hit_points in {6, 7}


def test_pure_health_ruling_matrix_and_no_side_effects() -> None:
    checked = 0
    for old_hp in range(11):
        for new_hp in range(11):
            raw = NpcRuntimeState(npc_id='npc.test', combat_capable=True, current_hit_points=old_hp,
                max_hit_points=10, combat_status=npc_health_status(old_hp, 10),
                firearm_loaded_ammo=0, firearm_reserve_ammo=2, firearm_malfunctioned=True,
                firearm_repair_actions_remaining=2)
            before = raw.model_copy(deep=True)
            if new_hp == old_hp:
                with pytest.raises(ValueError):
                    plan_npc_health_ruling(raw, maximum=10, hit_points=new_hp, kind='correction',
                        ruling_confirmed=True, survival_confirmed=True)
                continue
            plan = plan_npc_health_ruling(raw, maximum=10, hit_points=new_hp, kind='correction',
                ruling_confirmed=True, survival_confirmed=True)
            assert plan.runtime.current_hit_points == new_hp
            assert plan.runtime.combat_status == npc_health_status(new_hp, 10)
            assert raw == before
            assert (plan.runtime.firearm_loaded_ammo, plan.runtime.firearm_reserve_ammo) == (0, 2)
            checked += 1
    assert checked == 110


def test_request_rejects_unrecognized_state_mutations() -> None:
    with pytest.raises(ValidationError):
        KeeperNpcHealthRequest(operator_id='keeper', expected_state_version=1, hit_points=5,
            kind='correction', reason=REASON, ruling_confirmed=True, max_hit_points=99)
