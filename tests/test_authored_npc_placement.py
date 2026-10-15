from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.domain.models import (
    KeeperInvestigatorSceneRequest, KeeperSceneFocusRequest, PlayerActionRequest,
    ScenarioScaffold, SessionState, ViewerRole,
)
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.domain.scenario_workcopy import ScenarioWorkCopy
from coc_runner.main import create_app
from tests.test_original_scenario_authoring import draft_payload, form_payload
from tests.test_keeper_supervised_clue_discovery_resolution import _start_session


STANCE = '谨慎，只愿意先核对收件记录'
NPC_SECRET = 'NPC_PLACEMENT_SECRET：保护家人，不供出住址。'


def authored() -> ScenarioAuthoringDraft:
    payload = draft_payload()
    for scene in payload['scenes'][1:]:
        scene['entry_policy'] = 'open'
    payload['npcs'][0].update(initial_scene=2, initial_attitude=STANCE, motive=NPC_SECRET)
    return ScenarioAuthoringDraft.model_validate(payload)


def state(client: TestClient, sid: str) -> SessionState:
    return client.app.state.session_service.repository.get(sid)


def setup(client: TestClient, count: int = 4) -> tuple[str, str]:
    scenario = authored().compile('b' * 32)
    sid = _start_session(client, participant_count=count, scenario=scenario.model_dump(mode='json'))
    return sid, scenario.npcs[0].npc_id


def view(client: TestClient, sid: str, actor: str) -> str:
    return client.app.state.session_service.get_session_view(
        sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump_json()


def move(client: TestClient, sid: str, actors: list[str], scene: int) -> None:
    session = state(client, sid)
    client.app.state.session_service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=session.keeper_id, expected_state_version=session.state_version, actor_ids=actors,
        target_scene_id=session.scenario.scenes[scene-1].scene_id,
        reason='分头核对登记记录', transition_confirmed=True,
    ))


def focus(client: TestClient, sid: str, actor: str) -> None:
    session = state(client, sid)
    client.app.state.session_service.focus_keeper_investigator_scene(sid, KeeperSceneFocusRequest(
        operator_id=session.keeper_id, expected_state_version=session.state_version,
        actor_id=actor, focus_confirmed=True,
    ))


def update(client: TestClient, sid: str, npc_id: str, **extra: object) -> Response:
    session = state(client, sid)
    return client.post(f'/sessions/{sid}/keeper/npcs/{npc_id}/state', json={
        'operator_id':session.keeper_id, 'expected_state_version':session.state_version,
        'stance':STANCE, 'known_to_investigators':True, 'present_in_current_scene':True,
        'public_note':'老陈在仓库整理收件记录，愿意先核对凭条。', 'update_confirmed':True, **extra,
    })


def test_npc_fields_compile_and_export_without_runtime_or_identity() -> None:
    draft = authored()
    fields = draft_form_values(draft)
    assert parse_draft(fields) == draft
    backup = ScenarioWorkCopy.model_validate_json(ScenarioWorkCopy(fields=fields).model_dump_json())
    assert parse_draft(backup.fields) == draft
    scenario = draft.compile('c' * 32)
    assert scenario.npcs[0].initial_scene_id == scenario.scenes[1].scene_id
    assert scenario.npcs[0].initial_attitude == STANCE
    assert export_authored_draft(ScenarioScaffold.model_validate_json(scenario.model_dump_json())) == draft
    assert draft.compile('d' * 32).npcs[0].initial_scene_id != scenario.npcs[0].initial_scene_id
    assert not {'known_to_investigators','present_in_scene','active_scene_id'} & scenario.npcs[0].model_dump().keys()


@pytest.mark.parametrize('reference', [0, 4, 9, -1])
def test_unknown_or_out_of_range_initial_scene_is_rejected(reference: int) -> None:
    payload = authored().model_dump()
    payload['npcs'][0]['initial_scene'] = reference
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(payload)


def test_scaffold_rejects_a_foreign_initial_scene() -> None:
    payload = authored().compile('a' * 32).model_dump(mode='json')
    payload['npcs'][0]['initial_scene_id'] = 'another-session.private-room'
    with pytest.raises(ValidationError, match='initial scene was not found'):
        ScenarioScaffold.model_validate(payload)


def test_legacy_forms_keep_npcs_offstage_and_optional_rows_empty(client: TestClient) -> None:
    form = draft_form_values(ScenarioAuthoringDraft.model_validate(draft_payload()))
    form = {key:value for key,value in form.items() if not key.endswith(('_initial_scene','_initial_attitude'))}
    scenario = parse_draft(form).compile('e' * 32)
    assert len(scenario.npcs) == 1 and scenario.npcs[0].initial_scene_id is None
    assert 'initial_scene_id' not in scenario.npcs[0].model_dump()
    assert draft_form_values(parse_draft(form))['npc_1_initial_scene'] == ''
    sid = _start_session(client, scenario=scenario.model_dump(mode='json'))
    runtime = state(client, sid).canonical_state.npc_runtime[scenario.npcs[0].npc_id]
    assert not runtime.present_in_scene and runtime.active_scene_id is None


def test_preview_lists_residents_escapes_scene_labels_and_preserves_errors(client: TestClient) -> None:
    fields = form_payload() | draft_form_values(authored())
    fields['scene_2_title'] = '仓库 <img src=x onerror=alert(1)>'
    result = client.post('/app/scenarios/preview', data=fields)
    assert result.status_code == 200
    assert '初始驻留 NPC（仅 Keeper）：老陈' in result.text
    assert '初始可见态度：' + STANCE in result.text
    assert '&lt;img src=x onerror=alert(1)&gt;' in result.text
    assert '<img src=x' not in result.text
    invalid = client.post('/app/scenarios/preview', data=fields | {'npc_1_initial_scene':'8'})
    assert invalid.status_code == 400 and '初始地点指向了未填写的场景' in invalid.text
    assert 'value="8" selected' in invalid.text
    assert client.app.state.session_service.repository.list_sessions() == []


@pytest.mark.parametrize('count', [1, 2, 3, 4])
def test_initial_placement_is_keeper_only_and_survives_restart(client: TestClient, count: int) -> None:
    sid, npc_id = setup(client, count)
    session = state(client, sid)
    runtime = session.canonical_state.npc_runtime[npc_id]
    assert runtime.present_in_scene and runtime.active_scene_id == session.scenario.scenes[1].scene_id
    assert runtime.stance == STANCE and not runtime.known_to_investigators
    assert runtime.visibility_scope.value == 'kp_only'
    assert session.canonical_state.npc_last_seen_by_actor == {}
    for i in range(1,count+1):
        public = view(client, sid, f'investigator-{i}')
        for secret in ('老陈', npc_id, NPC_SECRET, STANCE, 'initial_scene_id'):
            assert secret not in public
    before = session.model_dump_json()
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert state(restarted, sid).model_dump_json() == before


@pytest.mark.parametrize('known,present', [(False,False), (False,True), (True,False), (True,True)])
def test_remote_presence_control_cannot_teleport_or_remove_preplaced_npc(client: TestClient, known: bool, present: bool) -> None:
    sid, npc_id = setup(client)
    before = state(client, sid)
    result = update(client, sid, npc_id, known_to_investigators=known,
                    present_in_current_scene=present, public_note='公开介绍' if known else None)
    assert result.status_code == 400 and '另一地点' in result.text
    assert state(client, sid) == before


def test_first_introduction_and_later_reintroduction_only_add_local_witnesses(client: TestClient) -> None:
    sid, npc_id = setup(client)
    move(client, sid, ['investigator-1','investigator-2'], 2)
    for actor in ('investigator-1','investigator-2'):
        assert '老陈' not in view(client, sid, actor)
    focus(client, sid, 'investigator-1')
    before = state(client, sid)
    assert update(client, sid, npc_id, update_confirmed=False).status_code == 400
    assert state(client, sid) == before
    assert update(client, sid, npc_id).status_code == 201
    introduced = state(client, sid)
    runtime = introduced.canonical_state.npc_runtime[npc_id]
    assert runtime.visible_to == ['investigator-1','investigator-2']
    assert runtime.visibility_scope.value == 'shared_subset'
    assert introduced.timeline[-1].visible_to == runtime.visible_to
    assert introduced.investigator_scenes == before.investigator_scenes
    assert introduced.scenario == before.scenario
    for i in range(1,5):
        public = view(client, sid, f'investigator-{i}')
        assert ('老陈' in public) is (i<=2)
        assert NPC_SECRET not in public
    stale = update(client, sid, npc_id, expected_state_version=before.state_version)
    assert stale.status_code == 409 and state(client, sid) == introduced
    move(client, sid, ['investigator-3','investigator-4'], 2)
    assert '老陈' not in view(client, sid, 'investigator-3')
    assert update(client, sid, npc_id).status_code == 201
    assert state(client, sid).canonical_state.npc_runtime[npc_id].visibility_scope.value == 'public'
    assert all('老陈' in view(client, sid, f'investigator-{i}') for i in range(1,5))


def test_dialogue_stays_with_present_introduced_group_not_keeper_secrets(client: TestClient) -> None:
    sid, npc_id = setup(client)
    move(client, sid, ['investigator-1','investigator-2'], 2)
    focus(client, sid, 'investigator-1')
    assert update(client, sid, npc_id).status_code == 201
    service = client.app.state.session_service
    source = service.submit_player_action(sid, PlayerActionRequest(
        actor_id='investigator-1', expected_state_version=state(client, sid).state_version,
        action_text='我请老陈解释两份交接单为什么时间不同。',
    )).authoritative_action
    before = state(client, sid)
    response = client.post(f'/app/sessions/{sid}/keeper/npc-dialogue-resolution', data={
        'operator_id':before.keeper_id, 'expected_state_version':before.state_version,
        'source_player_action_id':source.action_id, 'npc_id':npc_id,
        'kind':'statement', 'text':'我见过第二份交接单，但没有核对过签字。', 'dialogue_confirmed':'true',
    })
    assert response.status_code == 200, response.text
    after = state(client, sid)
    assert after.npc_conversations[-1].heard_by_actor_ids == ['investigator-1','investigator-2']
    for i in range(1,5):
        public = view(client, sid, f'investigator-{i}')
        assert ('没有核对过签字' in public) is (i<=2)
        assert NPC_SECRET not in public
    assert after.canonical_state.npc_runtime[npc_id].active_scene_id == before.canonical_state.npc_runtime[npc_id].active_scene_id


def test_departure_does_not_reapply_initial_placement_after_sync_or_restart(client: TestClient) -> None:
    sid, npc_id = setup(client)
    move(client, sid, ['investigator-1','investigator-2'], 2)
    focus(client, sid, 'investigator-1')
    assert update(client, sid, npc_id).status_code == 201
    assert update(client, sid, npc_id, present_in_current_scene=False,
                  public_note='老陈暂时离开仓库，没有说明去向。').status_code == 201
    before = state(client, sid)
    assert not before.canonical_state.npc_runtime[npc_id].present_in_scene
    assert before.canonical_state.npc_runtime[npc_id].active_scene_id is None
    focus(client, sid, 'investigator-3')
    after = state(client, sid)
    assert not after.canonical_state.npc_runtime[npc_id].present_in_scene
    assert after.scenario.npcs[0].initial_scene_id == after.scenario.scenes[1].scene_id
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert state(restarted, sid).model_dump_json() == after.model_dump_json()


def test_old_case_initial_location_is_not_reused_when_recalling_definition(client: TestClient) -> None:
    from tests.test_keeper_supervised_improvised_npc_continuity import _source, _recall
    from tests.test_keeper_supervised_campaign_world_memory import _follow_up
    from tests.test_keeper_supervised_returning_npc_reentry import _activate
    from tests.test_keeper_npc_relocation import _save

    source, npc_id = _source(client)
    child = _activate(client, _follow_up(client, source))
    session = state(client, child['session_id'])
    memory = next(npc for npc in session.campaign_world_memory_history[-1].npc_memories if npc.source_npc_id == npc_id)
    memory.keeper_npc_definition.initial_scene_id = 'scene.previous-case-only'
    _save(client, session.session_id, session)
    current = client.app.state.session_service.snapshot_session(session.session_id)
    assert _recall(client, current, npc_id).status_code == 200
    after = state(client, session.session_id)
    recalled = next(npc for npc in after.scenario.npcs if npc.npc_id == npc_id)
    assert recalled.initial_scene_id is None
    assert after.canonical_state.npc_runtime[npc_id].active_scene_id is None
    assert not after.canonical_state.npc_runtime[npc_id].present_in_scene
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert state(restarted, session.session_id) == after


def test_authored_offstage_npc_is_also_introduced_only_to_local_group(client: TestClient) -> None:
    draft = authored()
    draft.npcs[0].initial_scene = None
    scenario = draft.compile('f' * 32)
    sid = _start_session(client, participant_count=4, scenario=scenario.model_dump(mode='json'))
    move(client, sid, ['investigator-3', 'investigator-4'], 2)
    assert update(client, sid, scenario.npcs[0].npc_id).status_code == 201
    runtime = state(client, sid).canonical_state.npc_runtime[scenario.npcs[0].npc_id]
    assert runtime.visible_to == ['investigator-1', 'investigator-2']
    for i in range(1, 5):
        assert ('老陈' in view(client, sid, f'investigator-{i}')) is (i <= 2)


def test_incomplete_npc_placement_and_stance_survive_workcopy_backup_and_restart(client: TestClient) -> None:
    from coc_runner.api.scenario_writer_access import WRITER_COOKIE
    from tests.test_scenario_workcopies import ROOT, _item, _partial

    form = _partial(client) | {
        'npc_2_name': '尚未写完的柜员', 'npc_2_initial_scene': '3',
        'npc_2_initial_attitude': STANCE, 'npc_2_motive': NPC_SECRET,
    }
    assert client.post('/app/scenarios/preview', data=form).status_code == 400
    assert client.post(ROOT + '/save', data=form).status_code == 200
    backup = client.get(ROOT + '/' + form['workcopy_id'] + '/export')
    restored = ScenarioWorkCopy.model_validate_json(backup.content)
    for field in ('name', 'initial_scene', 'initial_attitude', 'motive'):
        key = 'npc_2_' + field
        assert restored.fields[key] == form[key]
    token = client.cookies.get(WRITER_COOKIE)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        restarted.cookies.set(WRITER_COOKIE, token, path='/app')
        item = _item(restarted, form['workcopy_id'])
        assert item.content == restored
        page = restarted.get(ROOT + '/' + item.draft_id)
        assert page.status_code == 200 and STANCE in page.text
        assert 'value="3" selected' in page.text
        assert restarted.app.state.session_service.repository.list_sessions() == []
