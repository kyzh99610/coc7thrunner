from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.session_continuity import build_campaign_world_memory
from coc_runner.domain.canonical_state import NpcRuntimeState
from coc_runner.domain.combat import NpcCombatStatus
from coc_runner.domain.models import (
    CampaignNpcMemory, ScenarioNpcCombatProfile, ScenarioNpcFirearmProfile, StartCombatContextRequest,
)
from coc_runner.domain.scenario_runtime import campaign_npc_recall_physical_state
from coc_runner.main import create_app
from tests.test_authored_npc_continuity import prepare, follow_up, recall, finish
from tests.test_authored_npc_placement import state, view, update, NPC_SECRET


def profile(*, armed: bool = True) -> ScenarioNpcCombatProfile:
    firearm = ScenarioNpcFirearmProfile(
        weapon_id='npc-old-pistol', name='旧手枪', skill_name='射击（手枪）', skill_value=40,
        damage_expression='1d6', base_range_yards=10, magazine_capacity=6,
        starting_loaded_ammo=6, starting_reserve_ammo=12, malfunction_threshold=100,
    ) if armed else None
    return ScenarioNpcCombatProfile(strength=50, constitution=50, size=50,
        dexterity=50, fighting_brawl=40, dodge=30, firearm_profile=firearm)


def injured_source(
    client: TestClient, *, hp: int = 3, armed: bool = True, jammed: bool = True, count: int = 4,
) -> tuple[str, str]:
    source, npc_id = prepare(client, count)
    session = state(client, source)
    npc = next(npc for npc in session.scenario.npcs if npc.npc_id == npc_id)
    npc.combat_profile = profile(armed=armed)
    runtime = session.canonical_state.npc_runtime[npc_id]
    runtime.combat_capable = True
    runtime.max_hit_points = 10
    runtime.current_hit_points = hp
    runtime.combat_status = NpcCombatStatus.DEFEATED if hp == 0 else (
        NpcCombatStatus.WOUNDED if hp < 10 else NpcCombatStatus.READY
    )
    if armed:
        runtime.firearm_loaded_ammo = 0
        runtime.firearm_reserve_ammo = 2
        runtime.firearm_malfunctioned = jammed
        runtime.firearm_repair_actions_remaining = 2 if jammed else None
    old = session.state_version
    session.state_version += 1
    client.app.state.session_service.repository.save(session, expected_version=old, reason='synthetic_recorded_injury')
    return source, npc_id


def archive(client: TestClient, sid: str, npc_id: str) -> CampaignNpcMemory:
    return next(m for m in state(client, sid).campaign_world_memory_history[-1].npc_memories
                if m.source_npc_id == npc_id)


@pytest.mark.parametrize('count', [1, 2, 3, 4])
@pytest.mark.parametrize('hp', [0, 3, 10])
def test_reviewed_npc_keeps_physical_state_without_healing_restock_or_introduction(
    client: TestClient, count: int, hp: int,
) -> None:
    source, npc_id = injured_source(client, hp=hp, count=count)
    old_source = state(client, source)
    child = follow_up(client, source)
    before = state(client, child)
    memory = archive(client, child, npc_id)
    assert memory.keeper_combat_runtime == old_source.canonical_state.npc_runtime[npc_id]
    page = client.get(f'/app/sessions/{child}/keeper').text
    assert '原样接续伤势与装备' in page
    assert f'生命值：{hp} / 10' in page
    assert '已装 0 / 备用 2' in page and '尚需 2 次排障动作' in page
    assert 'name="physical_state_review_confirmed"' in page
    assert recall(client, child, npc_id, source).status_code == 400
    assert state(client, child) == before
    accepted = recall(client, child, npc_id, source, physical_state_review_confirmed='true')
    assert accepted.status_code == 200, accepted.text
    after = state(client, child)
    runtime = after.canonical_state.npc_runtime[npc_id]
    assert (runtime.current_hit_points, runtime.max_hit_points) == (hp, 10)
    assert runtime.combat_status == old_source.canonical_state.npc_runtime[npc_id].combat_status
    assert (runtime.firearm_loaded_ammo, runtime.firearm_reserve_ammo) == (0, 2)
    assert runtime.firearm_malfunctioned and runtime.firearm_repair_actions_remaining == 2
    assert not runtime.present_in_scene and runtime.active_scene_id is None
    assert runtime.visible_to == ([] if count == 1 else [f'investigator-{i}' for i in range(2, count + 1)])
    assert after.state_version == before.state_version + 1
    assert after.current_scene == before.current_scene
    assert after.investigator_scenes == before.investigator_scenes
    assert after.character_states == before.character_states
    assert state(client, source) == old_source
    assert after.timeline[-1].visibility_scope.value == 'kp_only'
    for i in range(1, count + 1):
        public = view(client, child, f'investigator-{i}')
        html = client.get(f'/app/sessions/{child}/investigator/investigator-{i}').text
        for secret in ('keeper_combat_runtime', 'physical_state_review_confirmed', NPC_SECRET):
            assert secret not in public and secret not in html
        assert ('老陈' in public) == (count == 1 or i > 1)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert state(restarted, child) == after
    assert recall(client, child, npc_id, source, physical_state_review_confirmed='true',
                  expected_state_version=before.state_version).status_code == 409
    assert recall(client, child, npc_id, source, physical_state_review_confirmed='true').status_code == 400
    assert state(client, child) == after


def test_combat_archive_missing_raw_evidence_never_uses_repaired_default_runtime(client: TestClient) -> None:
    source, npc_id = injured_source(client)
    session = state(client, source)
    del session.canonical_state.npc_runtime[npc_id]
    old = session.state_version
    session.state_version += 1
    client.app.state.session_service.repository.save(session, expected_version=old, reason='synthetic_missing_runtime')
    raw_source = state(client, source)
    child = follow_up(client, source)
    before = state(client, child)
    assert archive(client, child, npc_id).keeper_combat_runtime is None
    assert recall(client, child, npc_id, source, physical_state_review_confirmed='true').status_code == 400
    assert archive(client, child, npc_id).known_to_actor_ids is None
    assert state(client, child) == before and state(client, source) == raw_source


def test_physical_state_survives_third_case_and_only_latest_source_is_accepted(client: TestClient) -> None:
    source, npc_id = injured_source(client)
    child = follow_up(client, source)
    assert recall(client, child, npc_id, source, physical_state_review_confirmed='true').status_code == 200
    finish(client, child)
    third = follow_up(client, child)
    before = state(client, third)
    assert recall(client, third, npc_id, source, physical_state_review_confirmed='true').status_code == 400
    assert state(client, third) == before
    assert recall(client, third, npc_id, child, physical_state_review_confirmed='true').status_code == 200
    physical = state(client, third).canonical_state.npc_runtime[npc_id]
    assert (physical.current_hit_points, physical.firearm_loaded_ammo, physical.firearm_reserve_ammo) == (3, 0, 2)
    assert physical.firearm_malfunctioned and physical.firearm_repair_actions_remaining == 2


def test_defeated_returning_npc_cannot_rejoin_combat_by_being_reintroduced(client: TestClient) -> None:
    source, npc_id = injured_source(client, hp=0, armed=False)
    child = follow_up(client, source)
    assert recall(client, child, npc_id, source, physical_state_review_confirmed='true').status_code == 200
    assert update(client, child, npc_id).status_code == 201
    before = state(client, child)
    with pytest.raises(ValueError):
        client.app.state.session_service.start_combat_context(child, StartCombatContextRequest(
            operator_id=before.keeper_id, expected_state_version=before.state_version,
            npc_actor_ids=[npc_id], starting_actor_id=npc_id,
        ))
    assert state(client, child) == before
    assert before.canonical_state.npc_runtime[npc_id].current_hit_points == 0


def test_legacy_firearm_archive_requires_evidence_even_with_full_health(client: TestClient) -> None:
    source, npc_id = injured_source(client, hp=10, jammed=False)
    child = follow_up(client, source)
    session = state(client, child)
    memory = next(m for m in session.campaign_world_memory_history[-1].npc_memories if m.source_npc_id == npc_id)
    memory.keeper_combat_runtime = None
    old = session.state_version
    session.state_version += 1
    client.app.state.session_service.repository.save(session, expected_version=old, reason='synthetic_old_firearm_archive')
    before = state(client, child)
    page = client.get(f'/app/sessions/{child}/keeper').text
    assert '前案缺少原始战斗状态' in page and 'name="physical_state_review_confirmed"' not in page
    assert recall(client, child, npc_id, source, physical_state_review_confirmed='true').status_code == 400
    assert state(client, child) == before


def test_success_redirect_refresh_and_reentry_card_do_not_repeat_or_demand_review(client: TestClient) -> None:
    source, npc_id = injured_source(client)
    child = follow_up(client, source)
    before = state(client, child)
    response = client.post(f'/app/sessions/{child}/keeper/npcs/{npc_id}/recall', data={
        'operator_id': before.keeper_id, 'expected_state_version': before.state_version,
        'source_session_id': source, 'recall_confirmed': 'true', 'physical_state_review_confirmed': 'true',
    }, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers['location'].startswith(f'/app/sessions/{child}/keeper?')
    after = state(client, child)
    for _ in range(2):
        page = client.get(response.headers['location'])
        assert page.status_code == 200
        assert '已由 Keeper 带回本案' in page.text
        assert '本案生命值：3 / 10' in page.text
        assert '本案弹药：已装 0 / 备用 2；故障未修复' in page.text
        assert '需战斗状态复核' not in page.text
        assert 'name="physical_state_review_confirmed"' not in page.text
        assert state(client, child) == after


@pytest.mark.parametrize('override', [
    {'operator_id': 'investigator-1'}, {'recall_confirmed': 'false'},
    {'physical_state_review_confirmed': 'false'}, {'source_session_id': 'session-not-this-case'},
])
def test_invalid_review_cannot_mutate_either_case(client: TestClient, override: dict[str, str]) -> None:
    source, npc_id = injured_source(client)
    child = follow_up(client, source)
    before, original = state(client, child), state(client, source)
    result = recall(client, child, npc_id, source, **({'physical_state_review_confirmed': 'true'} | override))
    assert result.status_code in {400, 403}
    assert state(client, child) == before and state(client, source) == original


def memory_fixture(*, armed: bool = True) -> CampaignNpcMemory:
    from coc_runner.domain.models import ScenarioNPC
    return CampaignNpcMemory(source_npc_id='original.npc', name='老陈', final_stance='戒备',
        known_to_investigators=True, known_to_actor_ids=['investigator-2'],
        current_hit_points=3, max_hit_points=10, combat_status='wounded',
        keeper_npc_definition=ScenarioNPC(npc_id='original.npc', name='老陈', combat_profile=profile(armed=armed)),
        keeper_combat_runtime=NpcRuntimeState(npc_id='original.npc', combat_capable=True,
            current_hit_points=3, max_hit_points=10, combat_status='wounded',
            firearm_loaded_ammo=0 if armed else None, firearm_reserve_ammo=2 if armed else None))


@pytest.mark.parametrize('change', [
    {'combat_capable': False}, {'max_hit_points': 11}, {'current_hit_points': 10},
    {'combat_status': NpcCombatStatus.READY}, {'firearm_loaded_ammo': None},
    {'firearm_reserve_ammo': None}, {'firearm_loaded_ammo': 7},
])
def test_inconsistent_physical_records_fail_closed(change: dict[str, object]) -> None:
    memory = memory_fixture()
    memory.keeper_combat_runtime = memory.keeper_combat_runtime.model_copy(update=change)
    with pytest.raises(ValueError):
        campaign_npc_recall_physical_state(memory)


def test_legacy_combat_archive_refused_but_legacy_noncombat_remains_compatible() -> None:
    memory = memory_fixture()
    memory.keeper_combat_runtime = None
    with pytest.raises(ValueError, match='原始战斗状态'):
        campaign_npc_recall_physical_state(memory)
    memory.keeper_npc_definition.combat_profile = None
    memory.current_hit_points = memory.max_hit_points = memory.combat_status = None
    assert campaign_npc_recall_physical_state(memory) is None


def test_melee_carryover_never_invents_firearm_or_keeps_old_aim() -> None:
    memory = memory_fixture(armed=False)
    result = campaign_npc_recall_physical_state(memory)
    assert result.current_hit_points == 3 and result.firearm_loaded_ammo is None
    armed = memory_fixture()
    armed.keeper_combat_runtime.firearm_aimed_target_actor_id = 'investigator-old-target'
    restored = campaign_npc_recall_physical_state(armed)
    assert restored.firearm_aimed_target_actor_id is None
    assert armed.keeper_combat_runtime.firearm_aimed_target_actor_id == 'investigator-old-target'
    memory.keeper_combat_runtime.firearm_loaded_ammo = 1
    with pytest.raises(ValueError, match='枪械状态'):
        campaign_npc_recall_physical_state(memory)


def test_unresolved_maneuver_effect_cannot_be_silently_removed() -> None:
    from coc_runner.domain.canonical_state import FightingManeuverEffectState
    memory = memory_fixture()
    memory.keeper_combat_runtime.fighting_maneuver_effects = [FightingManeuverEffectState(
        effect_id='effect-old-grapple', effect='restrain', effect_label='受制',
        source_actor_id='investigator-1', source_actor_name='调查员一',
        applied_round=1, applied_at=datetime.now(timezone.utc),
    )]
    with pytest.raises(ValueError, match='未解除的战技效果'):
        campaign_npc_recall_physical_state(memory)


def test_archive_physical_state_must_belong_to_the_same_identity() -> None:
    data = memory_fixture().model_dump(mode='json')
    data['keeper_combat_runtime']['npc_id'] = 'somebody-else'
    with pytest.raises(ValidationError, match='archived identity'):
        CampaignNpcMemory.model_validate(data)


def test_used_firearm_resources_make_unseen_builtin_npc_worth_archiving(client: TestClient) -> None:
    source, npc_id = injured_source(client, hp=10, jammed=False)
    session = state(client, source)
    session.scenario.authoring_source = None
    npc = next(npc for npc in session.scenario.npcs if npc.npc_id == npc_id)
    npc.npc_id = 'builtin.guard'
    npc.initial_scene_id = None
    runtime = session.canonical_state.npc_runtime.pop(npc_id)
    runtime.npc_id = npc.npc_id
    runtime.known_to_investigators = False
    runtime.present_in_scene = False
    runtime.active_scene_id = None
    runtime.state_tags = []
    runtime.stance = npc.initial_attitude
    session.canonical_state.npc_runtime[npc.npc_id] = runtime
    archived = build_campaign_world_memory(session, operator_id=session.keeper_id,
        current_time=datetime.now(timezone.utc))
    record = next(m for m in archived.npc_memories if m.source_npc_id == npc.npc_id)
    assert record.keeper_combat_runtime.firearm_loaded_ammo == 0
