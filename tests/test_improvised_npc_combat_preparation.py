from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.web_scenario_npc_profile import npc_profile_form_values
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    EndCombatContextRequest, InvestigatorNpcFirearmResponseRequest, KeeperNpcAttackDeclarationRequest,
    KeeperNpcCreateRequest, SessionStatus, StartCombatContextRequest,
)
from coc_runner.main import create_app
from tests.test_authored_npc_combat_preparation import authored
from tests.test_keeper_npc_preparation import _start_session, ARCHIVE_SCENE_ID
from tests.test_authored_npc_placement import state, view, update, move
from tests.test_authored_npc_continuity import finish, follow_up, recall
from tests.test_keeper_npc_health_ruling import prepared, record
from tests.test_keeper_supervised_npc_firearm_combat import _use_rolls


NAME='外港临时巡守'
SECRET='IMPROVISED_COMBAT_PRIVATE：怕被查出伪造值班记录。'


def fields(client: TestClient, sid: str, **extra: object) -> dict[str, object]:
    current=state(client,sid)
    return {'operator_id':current.keeper_id,'expected_state_version':current.state_version,
        'name':NAME,'role':'渡口巡守','initial_attitude':'戒备','keeper_motivation':SECRET,
        'registration_confirmed':'true',
        **{f'npc_1_{key}':value for key,value in npc_profile_form_values(authored().npcs[0].combat_profile).items()},
        **extra}


def post(client: TestClient, sid: str, **extra: object):
    return client.post(f'/app/sessions/{sid}/keeper/npcs',data=fields(client,sid,**extra),follow_redirects=False)


@pytest.mark.parametrize('count',[1,2,3,4])
@pytest.mark.parametrize('status',['planned','active','paused'])
def test_keeper_prepares_exact_private_combat_state_without_starting_conflict(client: TestClient, count: int, status: str) -> None:
    sid=_start_session(client,participant_count=count)
    current=state(client,sid)
    if current.status.value != status:
        previous=current.state_version
        current.status=SessionStatus(status)
        current.state_version+=1
        client.app.state.session_service.repository.save(current,expected_version=previous,reason='synthetic_lifecycle')
    before=state(client,sid)
    result=post(client,sid,target_scene_id=ARCHIVE_SCENE_ID)
    assert result.status_code==303,result.text
    after=state(client,sid)
    npc=after.scenario.npcs[-1]
    assert npc.name==NAME and npc.combat_profile==authored().npcs[0].combat_profile
    runtime=after.canonical_state.npc_runtime[npc.npc_id]
    assert (runtime.current_hit_points,runtime.max_hit_points,runtime.firearm_loaded_ammo,runtime.firearm_reserve_ammo)==(10,10,6,12)
    assert runtime.active_scene_id==ARCHIVE_SCENE_ID and not runtime.known_to_investigators
    assert runtime.visibility_scope.value=='kp_only'
    assert after.combat_context==before.combat_context and after.chase_context==before.chase_context
    assert after.current_scene==before.current_scene and after.investigator_scenes==before.investigator_scenes
    assert after.character_states==before.character_states and after.authoritative_actions==before.authoritative_actions
    assert after.canonical_state.npc_runtime.keys()==before.canonical_state.npc_runtime.keys()|{npc.npc_id}
    for key,value in before.canonical_state.npc_runtime.items():
        assert after.canonical_state.npc_runtime[key]==value
    for index in range(1,count+1):
        public=view(client,sid,f'investigator-{index}')
        assert NAME not in public and SECRET not in public and 'combat_profile' not in public
    saved=after.model_dump_json()
    for _ in range(2):
        page=client.get(result.headers['location'])
        assert page.status_code==200 and 'NPC 已登记' in page.text
        assert state(client,sid).model_dump_json()==saved
    assert post(client,sid,expected_state_version=before.state_version).status_code==409
    assert post(client,sid).status_code==400
    assert state(client,sid).model_dump_json()==saved
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert state(restarted,sid).model_dump_json()==saved


@pytest.mark.parametrize('override',[
    {'npc_1_strength':'bad'}, {'npc_1_strength':'100'}, {'npc_1_firearm_loaded':'7'},
    {'npc_1_damage_expression':'0d6'}, {'npc_1_damage_expression':'10000000d6'},
    {'npc_1_firearm_damage':'1d6+db'}, {'npc_1_combat_enabled':'false'},
    {'registration_confirmed':'false'}, {'introduce_now':'true'},
    {'npc_1_current_hit_points':'1'}, {'existing_npc_id':'npc.other'},
])
def test_bad_or_unreviewed_fields_are_atomic_and_inputs_are_retained(client: TestClient, override: dict[str,str]) -> None:
    sid=_start_session(client)
    before=state(client,sid)
    result=post(client,sid,**override)
    assert result.status_code==400,result.text
    assert state(client,sid)==before
    if override.get('npc_1_strength')=='bad':
        assert '请填写有效的整数' in result.text
        assert 'name="npc_1_strength" value="bad"' in result.text and 'inputmode="numeric"' in result.text
        assert 'Keeper-only 动机' in result.text and SECRET in result.text
        assert 'name="registration_confirmed" value="true" checked' not in result.text
    if 'npc_1_current_hit_points' in override:
        assert '不支持的字段' in result.text


@pytest.mark.parametrize('level',['combat','firearm','band'])
def test_typed_create_contract_rejects_runtime_state_and_requires_separate_review(level: str) -> None:
    config=authored('shotgun').npcs[0].combat_profile.model_dump(exclude_computed_fields=True)
    request={'operator_id':'keeper-1','expected_state_version':1,'name':NAME,'role':'巡守',
             'initial_attitude':'戒备','keeper_motivation':SECRET,'registration_confirmed':True,
             'combat_profile':config,'combat_profile_confirmed':True}
    target=config if level=='combat' else config['firearm_profile'] if level=='firearm' else config['firearm_profile']['range_damage_bands'][0]
    target['current_hit_points']=1
    with pytest.raises(ValidationError):
        KeeperNpcCreateRequest.model_validate(request)
    request['combat_profile']=authored().npcs[0].combat_profile
    request['combat_profile_confirmed']=False
    with pytest.raises(ValidationError,match='单独核对'):
        KeeperNpcCreateRequest.model_validate(request)


def test_duplicate_form_fields_and_wrong_body_types_fail_closed(client: TestClient) -> None:
    sid=_start_session(client)
    before=state(client,sid)
    url=f'/app/sessions/{sid}/keeper/npcs'
    body=urlencode(fields(client,sid))+'&npc_1_strength=99'
    assert client.post(url,content=body,headers={'content-type':'application/x-www-form-urlencoded'}).status_code==400
    assert client.post(url,json=fields(client,sid)).status_code==400
    assert client.post(url,content=b'\xff',headers={'content-type':'application/x-www-form-urlencoded'}).status_code==400
    assert client.post(url,data={'name':'x'*17000}).status_code==400
    assert state(client,sid)==before


@pytest.mark.parametrize('missing',[None,'hp','ammo','canonical'])
def test_registration_never_persists_repaired_health_or_ammo_for_an_old_npc(client: TestClient, missing: str | None) -> None:
    _,sid,old_id=prepared(client)
    current=state(client,sid)
    if missing is not None:
        version=current.state_version
        if missing=='canonical': current.canonical_state=None
        elif missing=='hp': current.canonical_state.npc_runtime[old_id].current_hit_points=None
        else: current.canonical_state.npc_runtime[old_id].firearm_loaded_ammo=None
        current.state_version+=1
        client.app.state.session_service.repository.save(current,expected_version=version,reason='synthetic_missing_evidence')
    before=state(client,sid)
    result=post(client,sid)
    assert result.status_code==(400 if missing=='canonical' else 303),result.text
    after=state(client,sid)
    if missing=='canonical':
        assert after==before
    else:
        assert after.canonical_state.npc_runtime[old_id]==before.canonical_state.npc_runtime[old_id]
        assert after.scenario.npcs[:-1]==before.scenario.npcs


@pytest.mark.parametrize('count',[1,2,3,4])
def test_improvised_npc_can_fight_and_returns_with_actual_wounds_and_ammo(client: TestClient, count: int) -> None:
    # Authored scenario is created through the public form, not injected combat fixtures.
    from tests.test_original_scenario_authoring import form_payload,create
    from coc_runner.api.routes.scenario_authoring import draft_form_values
    from coc_runner.domain.models import UpdateSessionLifecycleRequest
    draft=authored('unarmed')
    sid=create(client,form_payload(count=count)|draft_form_values(draft))
    service=client.app.state.session_service
    current=state(client,sid)
    service.update_keeper_session_lifecycle(sid,UpdateSessionLifecycleRequest(operator_id=current.keeper_id,
        expected_state_version=current.state_version,target_status='active'))
    if count==4: move(client,sid,['investigator-4'],2)
    result=post(client,sid,introduce_now='true',introduction_confirmed='true',public_note='巡守在候船厅亮出旧手枪。')
    assert result.status_code==303,result.text
    current=state(client,sid)
    npc=current.scenario.npcs[-1]
    for index in range(1,count+1):
        public=view(client,sid,f'investigator-{index}')
        assert SECRET not in public and 'combat_profile' not in public
        assert (NAME in public)==(index<4)
    started=service.start_combat_context(sid,StartCombatContextRequest(operator_id=current.keeper_id,
        expected_state_version=current.state_version,npc_actor_ids=[npc.npc_id],starting_actor_id=npc.npc_id,
        npc_distance_feet={npc.npc_id:15}))
    context=state(client,sid).combat_context
    assert post(client,sid,name='战斗旁观者',introduce_now='true',introduction_confirmed='true',public_note='旁观者留在门边。').status_code==303
    assert state(client,sid).combat_context==context
    now=state(client,sid)
    declared=service.declare_keeper_npc_attack(sid,KeeperNpcAttackDeclarationRequest(operator_id=now.keeper_id,
        expected_state_version=now.state_version,npc_id=npc.npc_id,target_actor_id='investigator-1',
        attack_mode='firearm',declaration_confirmed=True))
    _use_rolls(client,80)
    service.resolve_investigator_npc_firearm_response(sid,InvestigatorNpcFirearmResponseRequest(actor_id='investigator-1',
        expected_state_version=declared.state_version,response_mode='do_not_dive'))
    now=state(client,sid)
    assert now.canonical_state.npc_runtime[npc.npc_id].firearm_loaded_ammo==5
    service.end_combat_context(sid,EndCombatContextRequest(operator_id=now.keeper_id,expected_state_version=now.state_version,
        end_reason='deescalated',end_confirmed=True))
    assert record(client,sid,npc.npc_id,kind='injury',hit_points=6).status_code==303
    finish(client,sid)
    child=follow_up(client,sid)
    assert recall(client,child,npc.npc_id,sid,physical_state_review_confirmed='true').status_code==200
    runtime=state(client,child).canonical_state.npc_runtime[npc.npc_id]
    assert (runtime.current_hit_points,runtime.firearm_loaded_ammo,runtime.firearm_reserve_ammo)==(6,5,12)
    assert not runtime.present_in_scene


def test_registration_transaction_rolls_back_if_snapshot_write_fails(client: TestClient) -> None:
    from sqlalchemy import event
    from coc_runner.infrastructure.models import SessionSnapshotRecord
    sid=_start_session(client)
    before=state(client,sid)
    def fail(*args): raise RuntimeError('injected NPC registration snapshot failure')
    event.listen(SessionSnapshotRecord,'before_insert',fail)
    try:
        with pytest.raises(RuntimeError,match='registration snapshot failure'):
            post(client,sid)
    finally:
        event.remove(SessionSnapshotRecord,'before_insert',fail)
    assert state(client,sid)==before
    assert post(client,sid).status_code==303


def test_concurrent_registration_commits_only_one_identity_and_profile(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid=_start_session(client)
    service=client.app.state.session_service
    before=state(client,sid)
    barrier=Barrier(2)
    original=service.repository.save
    def save(session,**kwargs):
        if kwargs.get('reason')=='keeper_npc_registered': barrier.wait(timeout=10)
        return original(session,**kwargs)
    monkeypatch.setattr(service.repository,'save',save)
    def submit(name: str) -> str:
        try:
            service.create_keeper_npc(sid,KeeperNpcCreateRequest(operator_id=before.keeper_id,
                expected_state_version=before.state_version,name=name,role='巡守',initial_attitude='戒备',
                keeper_motivation=SECRET,registration_confirmed=True,combat_profile=authored().npcs[0].combat_profile,
                combat_profile_confirmed=True))
            return 'saved'
        except ConflictError: return 'conflict'
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes=list(pool.map(submit,['甲巡守','乙巡守']))
    assert sorted(outcomes)==['conflict','saved']
    after=state(client,sid)
    assert after.state_version==before.state_version+1 and len(after.scenario.npcs)==len(before.scenario.npcs)+1
    assert len(after.timeline)==len(before.timeline)+1
    assert after.scenario.npcs[-1].npc_id in after.canonical_state.npc_runtime
