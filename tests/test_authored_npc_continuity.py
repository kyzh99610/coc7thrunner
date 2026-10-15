from __future__ import annotations

from datetime import datetime, timezone
from html import unescape
import re

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.application.session_continuity import build_campaign_world_memory
from coc_runner.domain.models import (
    CampaignNpcMemory, KeeperNpcConversationRequest, SessionStatus,
    UpdateSessionLifecycleRequest,
)
from coc_runner.domain.scenario_authoring import export_authored_draft
from coc_runner.domain.scenario_examples import midnight_archive_payload
from coc_runner.domain.scenario_runtime import campaign_npc_can_be_recalled
from coc_runner.main import create_app
from tests.test_authored_npc_placement import authored, focus, move, state, update, view, NPC_SECRET
from tests.test_keeper_supervised_clue_discovery_resolution import _start_session
from tests.test_original_scenario_follow_up import _form


CLAIM = '我明晚会把完整值班簿带到灯塔。'
PRIVATE_CLAIM = 'PRIVATE_ARCHIVED_CLAIM：不得把家属的行踪交给调查员。'


def finish(client: TestClient, sid: str) -> None:
    current = state(client, sid)
    response = client.post(f'/sessions/{sid}/keeper/scenario-resolution', json={
        'operator_id': current.keeper_id, 'expected_state_version': current.state_version,
        'conclusion_id': current.scenario.conclusions[0].conclusion_id,
        'public_epilogue': '调查员带着未解的疑点前往外港。',
        'resolution_confirmed': True, 'override_confirmed': True,
        'override_reason': 'Keeper 选择提前收束当前案件，保留未解事项。',
    })
    assert response.status_code == 201, response.text


def prepare(client: TestClient, count: int = 4, *, hidden: bool = False) -> tuple[str, str]:
    module = authored().compile('c' * 32)
    sid = _start_session(client, participant_count=count, scenario=module.model_dump(mode='json'))
    actors = [f'investigator-{i}' for i in range(2 if count > 1 else 1, count + 1)]
    move(client, sid, actors, 2)
    focus(client, sid, actors[0])
    npc_id = module.npcs[0].npc_id
    if not hidden:
        assert update(client, sid, npc_id).status_code == 201
    current = state(client, sid)
    client.app.state.session_service.record_keeper_npc_conversation(sid, npc_id, KeeperNpcConversationRequest(
        operator_id=current.keeper_id, expected_state_version=current.state_version,
        kind='promise', text=PRIVATE_CLAIM if hidden else CLAIM,
        publish_to_witnesses=not hidden, record_confirmed=True,
    ))
    finish(client, sid)
    return sid, npc_id


def follow_up(client: TestClient, source: str, **extra: str) -> str:
    fields = _form(client, source) | {'npc_1_name': '新案接待员', **extra}
    response = client.post(f'/app/sessions/{source}/keeper/follow-up/scenario/create', data=fields, follow_redirects=False)
    errors = re.findall(r'<section class="detail-error".*?</section>', response.text, re.S)
    assert response.status_code == 303, unescape(re.sub('<[^>]+>', '', ''.join(errors)))
    sid = response.headers['location'].split('/')[3]
    current = state(client, sid)
    client.app.state.session_service.update_keeper_session_lifecycle(sid, UpdateSessionLifecycleRequest(
        operator_id=current.keeper_id, expected_state_version=current.state_version,
        target_status=SessionStatus.ACTIVE,
    ))
    return sid


def recall(client: TestClient, sid: str, npc_id: str, source: str, **extra: object) -> Response:
    current = state(client, sid)
    return client.post(f'/app/sessions/{sid}/keeper/npcs/{npc_id}/recall', data={
        'operator_id': current.keeper_id, 'expected_state_version': current.state_version,
        'source_session_id': source, 'recall_confirmed': 'true', **extra,
    })


@pytest.mark.parametrize('count', [1, 2, 3, 4])
def test_authored_person_returns_with_identity_and_original_audience_not_old_location(
    client: TestClient, count: int,
) -> None:
    source, npc_id = prepare(client, count)
    before_source = state(client, source)
    sid = follow_up(client, source)
    before = state(client, sid)
    memory = next(item for item in before.campaign_world_memory_history[-1].npc_memories if item.source_npc_id == npc_id)
    assert memory.keeper_npc_definition == before_source.scenario.npcs[0]
    assert memory.known_to_actor_ids == [f'investigator-{i}' for i in range(2 if count > 1 else 1, count + 1)]
    page = client.get(f'/app/sessions/{sid}/keeper')
    assert '带回前案人物' in page.text and '前案人物 · 保留原身份' in page.text
    assert recall(client, sid, npc_id, source).status_code == 200
    after = state(client, sid)
    definition = next(npc for npc in after.scenario.npcs if npc.npc_id == npc_id)
    assert definition.keeper_notes == before_source.scenario.npcs[0].keeper_notes
    assert definition.initial_scene_id is None
    runtime = after.canonical_state.npc_runtime[npc_id]
    assert not runtime.present_in_scene and runtime.active_scene_id is None
    assert runtime.stance == memory.final_stance
    assert after.current_scene == before.current_scene
    assert after.investigator_scenes == before.investigator_scenes
    assert after.npc_conversations == before_source.npc_conversations
    assert after.timeline[-1].visibility_scope.value == 'kp_only'
    assert state(client, source) == before_source
    assert export_authored_draft(after.scenario) == export_authored_draft(before.scenario)
    for i in range(1, count + 1):
        public = view(client, sid, f'investigator-{i}')
        known = count == 1 or i >= 2
        assert ('老陈' in public) is known
        assert (CLAIM in public) is known
        for secret in (NPC_SECRET, PRIVATE_CLAIM, 'keeper_npc_definition', 'initial_scene_id'):
            assert secret not in public
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert state(restarted, sid) == after
    assert recall(client, sid, npc_id, source, expected_state_version=before.state_version).status_code == 409
    assert recall(client, sid, npc_id, source).status_code == 400
    assert state(client, sid) == after


def test_hidden_authored_person_survives_third_case_without_becoming_known(client: TestClient) -> None:
    source, npc_id = prepare(client, hidden=True)
    second = follow_up(client, source)
    assert recall(client, second, npc_id, source).status_code == 200
    finish(client, second)
    third = follow_up(client, second)
    before = state(client, third)
    assert recall(client, third, npc_id, source).status_code == 400
    assert state(client, third) == before
    assert recall(client, third, npc_id, second).status_code == 200
    current = state(client, third)
    npc = current.canonical_state.npc_runtime[npc_id]
    assert not npc.known_to_investigators and not npc.present_in_scene
    assert npc.active_scene_id is None
    for i in range(1, 5):
        public = view(client, third, f'investigator-{i}')
        assert '老陈' not in public and PRIVATE_CLAIM not in public and NPC_SECRET not in public
    assert current.npc_conversations[0].heard_by_actor_ids == []


def test_unused_authored_npc_is_archived_privately_not_discarded(client: TestClient) -> None:
    module = authored().compile('d' * 32)
    module.npcs[0].initial_scene_id = None
    sid = _start_session(client, scenario=module.model_dump(mode='json'))
    finish(client, sid)
    child = follow_up(client, sid)
    memory = next(item for item in state(client, child).campaign_world_memory_history[-1].npc_memories
                  if item.source_npc_id == module.npcs[0].npc_id)
    assert memory.known_to_actor_ids == [] and memory.keeper_npc_definition is not None
    assert recall(client, child, memory.source_npc_id, sid).status_code == 200
    assert '老陈' not in view(client, child, 'investigator-1')


def test_replacement_with_same_display_name_does_not_inherit_knowledge_or_claim(client: TestClient) -> None:
    source, npc_id = prepare(client, 2)
    child = follow_up(client, source, **{
        'roster_investigator-2': 'retire', 'retirement_reason_investigator-2': '离队休养原有伤势',
        'replacement_1_name': state(client, source).participants[1].display_name,
        'replacement_1_luck': '42', 'roster_change_confirmed': 'true',
    })
    assert recall(client, child, npc_id, source).status_code == 200
    current = state(client, child)
    newcomer = current.continuity.new_actor_ids[0]
    assert newcomer != 'investigator-2'
    assert not current.canonical_state.npc_runtime[npc_id].known_to_investigators
    for actor in ('investigator-1', newcomer):
        assert '老陈' not in view(client, child, actor) and CLAIM not in view(client, child, actor)
    assert current.npc_conversations[0].heard_by_actor_ids == ['investigator-2']


@pytest.mark.parametrize('missing', ['keeper_npc_definition', 'known_to_actor_ids'])
def test_incomplete_old_archive_does_not_guess_or_offer_reconstruction(client: TestClient, missing: str) -> None:
    from tests.test_keeper_npc_relocation import _save

    source, npc_id = prepare(client)
    child = follow_up(client, source)
    current = state(client, child)
    memory = next(item for item in current.campaign_world_memory_history[-1].npc_memories if item.source_npc_id == npc_id)
    setattr(memory, missing, None)
    _save(client, child, current)
    before = state(client, child)
    assert '带回前案人物</button>' not in client.get(f'/app/sessions/{child}/keeper').text
    assert recall(client, child, npc_id, source).status_code == 400
    assert state(client, child) == before


@pytest.mark.parametrize('extra,status', [
    ({'recall_confirmed': 'false'}, 400), ({'operator_id': 'investigator-1'}, 403),
    ({'source_session_id': 'session-unrelated'}, 400),
])
def test_unconfirmed_unauthorized_and_unrelated_recall_are_atomic(client: TestClient, extra: dict, status: int) -> None:
    source, npc_id = prepare(client)
    child = follow_up(client, source)
    before = state(client, child)
    assert recall(client, child, npc_id, source, **extra).status_code == status
    assert state(client, child) == before


def test_builtin_module_npc_complete_archive_can_be_recalled_without_id_prefix(client: TestClient) -> None:
    from tests.test_keeper_supervised_campaign_world_memory import _start_source, _resolve, _follow_up, KEEPER_ID
    from tests.test_keeper_supervised_returning_npc_reentry import _activate
    from coc_runner.domain.models import KeeperNpcStateRequest

    source = _start_source(client)
    service = client.app.state.session_service
    npc_id = 'npc.fog_harbor.alan'
    service.update_keeper_npc_state(source, npc_id, KeeperNpcStateRequest(
        operator_id=KEEPER_ID, expected_state_version=state(client, source).state_version,
        stance='谨慎合作', known_to_investigators=True, present_in_current_scene=True,
        public_note='阿岚向在场调查员介绍自己的值班职责。', update_confirmed=True,
    ))
    child = _activate(client, _follow_up(client, _resolve(client, source)))
    assert recall(client, child['session_id'], npc_id, source).status_code == 200
    definition = next(npc for npc in state(client, child['session_id']).scenario.npcs if npc.npc_id == npc_id)
    assert definition.name == '阿岚'
    assert not state(client, child['session_id']).canonical_state.npc_runtime[npc_id].present_in_scene


def test_offstage_recalled_authored_identity_is_retained_even_in_non_authored_next_case(client: TestClient) -> None:
    source, npc_id = prepare(client, hidden=True)
    current = state(client, source)
    response = client.post(f'/sessions/{source}/keeper/follow-up', json={
        'operator_id': current.keeper_id, 'expected_state_version': current.state_version,
        'scenario': midnight_archive_payload(), 'carryover_confirmed': True,
    })
    assert response.status_code == 201
    child = response.json()['session_id']
    session = state(client, child)
    client.app.state.session_service.update_keeper_session_lifecycle(child, UpdateSessionLifecycleRequest(
        operator_id=session.keeper_id, expected_state_version=session.state_version, target_status='active',
    ))
    assert recall(client, child, npc_id, source).status_code == 200
    # The next reviewed world handoff must retain the private identity, even if it never entered a scene.
    session = state(client, child)
    from coc_runner.domain.models import ScenarioResolutionRecord
    original_resolution = state(client, source).scenario_resolution
    session.scenario_resolution = ScenarioResolutionRecord.model_validate({
        **original_resolution.model_dump(mode='json'), 'conclusion_id': session.scenario.conclusions[0].conclusion_id,
    })
    archive = build_campaign_world_memory(session, operator_id=session.keeper_id, current_time=datetime.now(timezone.utc))
    memory = next(item for item in archive.npc_memories if item.source_npc_id == npc_id)
    assert campaign_npc_can_be_recalled(memory) and memory.known_to_actor_ids == []


@pytest.mark.parametrize('npc_id', ['npc.keeper-one', 'original.case.npc.1', 'npc.fog_harbor.alan'])
def test_recall_policy_depends_on_complete_reviewed_archive_not_identifier_shape(npc_id: str) -> None:
    memory = CampaignNpcMemory(source_npc_id=npc_id, name='同一人物', final_stance='谨慎',
        known_to_actor_ids=[], keeper_npc_definition={'npc_id': npc_id, 'name': '同一人物'})
    assert campaign_npc_can_be_recalled(memory)
    memory.keeper_npc_definition = None
    assert not campaign_npc_can_be_recalled(memory)


@pytest.mark.parametrize('visibility', [None, 'kp_only', 'empty_subset'])
def test_legacy_or_contradictory_visibility_does_not_invent_an_all_party_audience(
    client: TestClient, visibility: str | None,
) -> None:
    from coc_runner.domain.canonical_state import CanonicalVisibilityScope

    source, npc_id = prepare(client)
    current = state(client, source)
    if visibility is None:
        current.canonical_state = None
    else:
        npc = current.canonical_state.npc_runtime[npc_id]
        npc.visibility_scope = (CanonicalVisibilityScope.SHARED_SUBSET
                                if visibility == 'empty_subset' else CanonicalVisibilityScope.KP_ONLY)
        npc.visible_to = []
    archive = build_campaign_world_memory(current, operator_id=current.keeper_id, current_time=datetime.now(timezone.utc))
    memory = next(item for item in archive.npc_memories if item.source_npc_id == npc_id)
    assert memory.known_to_investigators
    assert memory.keeper_npc_definition is not None
    assert memory.known_to_actor_ids is None
    assert not campaign_npc_can_be_recalled(memory)


@pytest.mark.parametrize('missing', ['canonical_state', 'npc_runtime'])
def test_follow_up_does_not_treat_display_runtime_repair_as_archived_knowledge(
    client: TestClient, missing: str,
) -> None:
    from tests.test_keeper_npc_relocation import _save

    source, npc_id = prepare(client)
    legacy = state(client, source)
    if missing == 'canonical_state':
        legacy.canonical_state = None
    else:
        del legacy.canonical_state.npc_runtime[npc_id]
    _save(client, source, legacy)
    before_source = state(client, source)
    child = follow_up(client, source)
    before = state(client, child)
    memory = next(item for item in before.campaign_world_memory_history[-1].npc_memories if item.source_npc_id == npc_id)
    assert memory.keeper_npc_definition is not None and memory.known_to_actor_ids is None
    assert not campaign_npc_can_be_recalled(memory)
    assert '带回前案人物</button>' not in client.get(f'/app/sessions/{child}/keeper').text
    assert recall(client, child, npc_id, source).status_code == 400
    assert state(client, child) == before
    assert state(client, source) == before_source
