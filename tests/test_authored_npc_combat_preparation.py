from __future__ import annotations

import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.domain.models import (
    EndCombatContextRequest, InvestigatorNpcFirearmResponseRequest, KeeperNpcAttackDeclarationRequest,
    ScenarioNpcCombatProfile, SessionStatus, StartCombatContextRequest, UpdateSessionLifecycleRequest,
)
from coc_runner.domain.npc_combat_profile import ScenarioNpcCombatProfile as SharedProfile
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.domain.scenario_workcopy import NPC_COMBAT_FIELDS, ROW_FIELDS, ROW_LIMITS, ScenarioWorkCopy
from coc_runner.main import create_app
from tests.test_original_scenario_authoring import create, draft_payload, form_payload
from tests.test_campaign_npc_physical_carryover import profile
from tests.test_authored_npc_placement import state, update, view, move
from tests.test_authored_npc_continuity import finish, follow_up, recall
from tests.test_keeper_npc_health_ruling import record
from tests.test_keeper_supervised_npc_firearm_combat import _use_rolls
from tests.test_scenario_workcopies import _hidden, _item


def authored(weapon: str = 'pistol') -> ScenarioAuthoringDraft:
    payload = draft_payload()
    for scene in payload['scenes'][1:]:
        scene['entry_policy'] = 'open'
    combat = profile(armed=weapon != 'unarmed').model_dump(exclude_computed_fields=True)
    if weapon == 'shotgun':
        combat['firearm_profile'].update(damage_expression='4d6', base_range_yards=10,
            range_damage_bands=[{'maximum_range_yards': distance, 'damage_expression': damage}
                               for distance, damage in [(10,'4d6'),(20,'2d6'),(50,'1d6')]])
    if weapon == 'automatic':
        combat['firearm_profile'].update(skill_name='射击（步枪/霰弹枪）', full_auto_skill_name='射击（冲锋枪）', full_auto_skill_value=30)
    payload['npcs'][0].update(initial_scene=1, combat_profile=combat)
    return ScenarioAuthoringDraft.model_validate(payload)


@pytest.mark.parametrize('weapon', ['pistol', 'shotgun', 'automatic', 'unarmed'])
def test_typed_preparation_round_trips_form_workcopy_compile_export_and_import(client: TestClient, weapon: str) -> None:
    draft = authored(weapon)
    assert SharedProfile is ScenarioNpcCombatProfile
    fields = draft_form_values(draft)
    assert parse_draft(fields) == draft
    workcopy = ScenarioWorkCopy.model_validate_json(ScenarioWorkCopy(fields=fields).model_dump_json())
    assert parse_draft(workcopy.fields) == draft
    module = draft.compile('e' * 32)
    assert module.npcs[0].combat_profile == draft.npcs[0].combat_profile
    assert module.npcs[0].combat_profile is not draft.npcs[0].combat_profile
    assert export_authored_draft(type(module).model_validate_json(module.model_dump_json())) == draft
    exported = draft.model_dump_json()
    assert 'max_hit_points' not in exported
    assert ScenarioAuthoringDraft.model_validate_json(exported) == draft
    imported = client.post('/app/scenarios/import', files={'scenario_file':('mine.json', exported, 'application/json')})
    assert imported.status_code == 200, imported.text
    assert '战斗资料（仅 Keeper，初始配置）' in imported.text and '初始 HP' in imported.text
    assert 'name="npc_1_combat_enabled" value="true" checked' in imported.text
    assert client.app.state.session_service.repository.list_sessions() == []


@pytest.mark.parametrize('field,value', [
    ('strength','0'), ('constitution','100'), ('size','-1'), ('dexterity','bad'),
    ('fighting_brawl',''), ('dodge','1.5'), ('armor_value','-1'), ('damage_expression','0d6'),
    ('damage_expression','999999999d6'), ('damage_expression','1d1001'),
    ('damage_expression','fetch(url)'), ('firearm_loaded','7'), ('firearm_range','0'),
    ('firearm_damage','1d6+db'), ('firearm_auto_skill_name','射击（冲锋枪）'),
    ('combat_enabled','yes'), ('combat_enabled',''),
])
def test_invalid_preparation_is_rejected_without_creating_a_game(client: TestClient, field: str, value: str) -> None:
    fields = form_payload() | draft_form_values(authored()) | {f'npc_1_{field}': value}
    result = client.post('/app/scenarios/create', data=fields)
    assert result.status_code == 400, result.text
    assert client.app.state.session_service.repository.list_sessions() == []
    if field == 'firearm_loaded':
        assert '初始装填弹药不能超过容量' in result.text
        assert 'name="npc_1_firearm_loaded" value="7"' in result.text


@pytest.mark.parametrize('level', ['combat', 'firearm', 'band'])
def test_import_cannot_smuggle_runtime_state_into_preparation(level: str) -> None:
    payload = authored('shotgun').model_dump(mode='json')
    combat = payload['npcs'][0]['combat_profile']
    target = combat if level == 'combat' else combat['firearm_profile'] if level == 'firearm' else combat['firearm_profile']['range_damage_bands'][0]
    target['current_hit_points'] = 1
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(payload)


@pytest.mark.parametrize('bands', [None, 5, 'invalid', {'maximum_range_yards':10}])
def test_malformed_import_remains_validation_error(client: TestClient, bands: object) -> None:
    payload = authored().model_dump(mode='json')
    payload['npcs'][0]['combat_profile']['firearm_profile']['range_damage_bands'] = bands
    imported = client.post('/app/scenarios/import', files={'scenario_file':('bad.json', json.dumps(payload), 'application/json')})
    assert imported.status_code == 400 and not client.app.state.session_service.repository.list_sessions()


def test_empty_slots_and_legacy_forms_do_not_gain_combat_profiles(client: TestClient) -> None:
    fields = {f'{kind}_{index}_{field}': '' for kind, names in ROW_FIELDS.items()
              for index in range(1, ROW_LIMITS[kind]+1) for field in names}
    for index in range(1, 9):
        fields.update({f'npc_{index}_armor_value':'0', f'npc_{index}_damage_expression':'1d3+db', f'npc_{index}_attack_label':'格斗（斗殴）'})
    fields.update(form_payload())
    assert len(fields) > 400
    assert len(parse_draft(fields).npcs) == 1
    sid = create(client, fields)
    assert state(client, sid).scenario.npcs[0].combat_profile is None
    legacy = ScenarioAuthoringDraft.model_validate(draft_payload())
    assert 'combat_profile' not in json.loads(legacy.model_dump_json())['npcs'][0]


def test_nameless_enabled_slot_is_not_silently_discarded(client: TestClient) -> None:
    fields = form_payload() | {'npc_2_combat_enabled':'true', 'npc_2_strength':'50'}
    result = client.post('/app/scenarios/create', data=fields)
    assert result.status_code == 400 and not client.app.state.session_service.repository.list_sessions()


def test_incomplete_profile_saves_as_private_workcopy_without_enabling_it(client: TestClient) -> None:
    page = client.get('/app/scenarios/new')
    fields = {'title':'尚未定稿', 'npc_1_combat_enabled':'true', 'npc_1_name':'老陈',
        'npc_1_strength':'还没决定', 'workcopy_id':_hidden(page.text,'workcopy_id'), 'workcopy_revision':'0'}
    assert client.post('/app/scenarios/workcopies/save', data=fields).status_code == 200
    saved = _item(client, fields['workcopy_id'])
    assert saved.content.fields['npc_1_strength'] == '还没决定'
    assert not client.app.state.session_service.repository.list_sessions()
    opened = client.get('/app/scenarios/workcopies/' + fields['workcopy_id'])
    assert 'name="npc_1_strength" value="还没决定"' in opened.text
    assert 'name="npc_1_combat_enabled" value="true" checked' in opened.text
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert restarted.app.state.session_service.repository.list_sessions() == []


def test_dynamic_profile_text_is_escaped_in_editor_and_run_sheet(client: TestClient) -> None:
    fields = form_payload() | draft_form_values(authored()) | {'npc_1_attack_label':'<img src=x onerror=bad()>'}
    result = client.post('/app/scenarios/preview', data=fields)
    assert result.status_code == 200 and '&lt;img src=x onerror=bad()&gt;' in result.text
    assert '<img src=x' not in result.text


@pytest.mark.parametrize('count', [1,2,3,4])
def test_form_created_npc_is_playable_without_fixture_mutation_and_carries_real_resources(client: TestClient, count: int) -> None:
    fields = form_payload(count=count, token=uuid4().hex) | draft_form_values(authored())
    sid = create(client, fields)
    service = client.app.state.session_service
    current = state(client, sid)
    npc_id = current.scenario.npcs[0].npc_id
    service.update_keeper_session_lifecycle(sid, UpdateSessionLifecycleRequest(
        operator_id=current.keeper_id, expected_state_version=current.state_version, target_status=SessionStatus.ACTIVE))
    current = state(client, sid)
    runtime = current.canonical_state.npc_runtime[npc_id]
    assert (runtime.current_hit_points, runtime.firearm_loaded_ammo, runtime.firearm_reserve_ammo) == (10,6,12)
    assert not runtime.known_to_investigators and current.combat_context is None
    if count == 4:
        move(client, sid, ['investigator-4'], 2)
    before = state(client, sid)
    with pytest.raises(ValueError):
        service.start_combat_context(sid, StartCombatContextRequest(operator_id=before.keeper_id,
            expected_state_version=before.state_version, npc_actor_ids=[npc_id]))
    assert state(client, sid) == before
    assert update(client, sid, npc_id).status_code == 201
    before = state(client, sid)
    started = service.start_combat_context(sid, StartCombatContextRequest(operator_id=before.keeper_id,
        expected_state_version=before.state_version, npc_actor_ids=[npc_id], starting_actor_id=npc_id,
        npc_distance_feet={npc_id:15}))
    declared = service.declare_keeper_npc_attack(sid, KeeperNpcAttackDeclarationRequest(
        operator_id=before.keeper_id, expected_state_version=started.state_version, npc_id=npc_id,
        target_actor_id='investigator-1', attack_mode='firearm', declaration_confirmed=True))
    _use_rolls(client, 80)
    service.resolve_investigator_npc_firearm_response(sid, InvestigatorNpcFirearmResponseRequest(
        actor_id='investigator-1', expected_state_version=declared.state_version, response_mode='do_not_dive'))
    current = state(client, sid)
    assert current.canonical_state.npc_runtime[npc_id].firearm_loaded_ammo == 5
    for index in range(1,count+1):
        public = view(client, sid, f'investigator-{index}')
        assert 'combat_profile' not in public and 'firearm_loaded_ammo' not in public and 'NPC 私密动机标记' not in public
    if count == 4:
        assert '老陈' not in view(client, sid, 'investigator-4')
    service.end_combat_context(sid, EndCombatContextRequest(operator_id=current.keeper_id,
        expected_state_version=current.state_version, end_reason='deescalated', end_confirmed=True))
    assert record(client, sid, npc_id, kind='injury', hit_points=6).status_code == 303
    original = state(client, sid)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert state(restarted, sid) == original
    finish(client, sid)
    child = follow_up(client, sid)
    assert recall(client, child, npc_id, sid, physical_state_review_confirmed='true').status_code == 200
    retained = state(client, child).canonical_state.npc_runtime[npc_id]
    assert (retained.current_hit_points, retained.firearm_loaded_ammo, retained.firearm_reserve_ammo) == (6,5,12)
    assert not retained.present_in_scene
    # Module export deliberately retains starting values, not injuries/ammo from this campaign.
    exported = client.get(f'/app/sessions/{sid}/keeper/module/export').json()
    assert exported['npcs'][0]['combat_profile']['firearm_profile']['starting_loaded_ammo'] == 6
    assert 'current_hit_points' not in json.dumps(exported)
