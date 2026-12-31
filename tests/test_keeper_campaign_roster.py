from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
from contextlib import closing
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import event, func, select

from coc_runner.api.web_campaign_roster import parse_follow_up_roster
from coc_runner.application.session_continuity import collect_follow_up_session_blockers
from coc_runner.domain.campaign_roster import roster_request_digest
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_notebook import InvestigatorNotebookRequest
from coc_runner.domain.npc_conversation import NpcConversationRecord
from coc_runner.domain.sanity_condition import SanityCondition
from coc_runner.domain.models import KeeperFollowUpSessionRequest, SessionParticipant, SessionStatus, UpdateSessionLifecycleRequest, ViewerRole, VisibilityScope
from coc_runner.domain.scenario_examples import build_fog_harbor_bells_scenario, midnight_archive_payload
from coc_runner.main import create_app
from coc_runner.infrastructure.models import SessionRecord, SessionSnapshotRecord
from tests.helpers import all_sessions, make_participant
from tests.test_character_import_session_integration import _import_integrated_workbook
from tests.test_keeper_supervised_follow_up_session import KEEPER_ID, _resolve_source
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def completed_source(client: TestClient, count: int = 2) -> dict:
    participants = [make_participant(f"investigator-{i}", f"旧角色{i}") for i in range(1, count + 1)]
    response = client.post('/sessions/start', json={
        'session_id': 'session-roster-source', 'keeper_id': KEEPER_ID, 'keeper_name': '名单主持人',
        'scenario': build_fog_harbor_bells_scenario().model_dump(mode='json'), 'participants': participants,
    })
    assert response.status_code == 201, response.text
    service = client.app.state.session_service
    service.update_keeper_session_lifecycle('session-roster-source', UpdateSessionLifecycleRequest(
        operator_id=KEEPER_ID, target_status=SessionStatus.ACTIVE, expected_state_version=1,
    ))
    for i in range(1, count + 1):
        source = service.snapshot_session('session-roster-source')
        service.save_investigator_notebook('session-roster-source', InvestigatorNotebookRequest(
            actor_id=f'investigator-{i}', expected_state_version=source['state_version'],
            title=f'私有笔记{i}', text=f'绝不可继承的旧角色笔记{i}',
        ))
    return _resolve_source(client, 'session-roster-source')


def request_for(source: dict, *, retire: list[str] | None = None, new: list[dict] | None = None) -> dict:
    return {
        'operator_id': KEEPER_ID, 'expected_state_version': source['state_version'],
        'scenario': midnight_archive_payload(), 'carryover_confirmed': True,
        'retirements': [{'actor_id': actor, 'keeper_reason': f'主持人私密退场依据:{actor}'} for actor in retire or []],
        'new_participants': new or [], 'roster_change_confirmed': bool(retire or new),
    }


def create_child(client: TestClient, source: dict, request: dict) -> str:
    response = client.post(f"/sessions/{source['session_id']}/keeper/follow-up", json=request)
    assert response.status_code == 201, response.text
    return response.json()['session_id']


def seed_state(client: TestClient, source: dict, **updates: object) -> dict:
    service = client.app.state.session_service
    session = service.repository.get(source['session_id'])
    version = session.state_version
    for field, value in updates.items():
        setattr(session.character_states['investigator-1'], field, value)
    session.state_version += 1
    session.updated_at = datetime.now(timezone.utc)
    service.repository.save(session, reason='test_roster_condition', expected_version=version)
    return service.snapshot_session(source['session_id'])


@pytest.mark.parametrize('count', [1, 2, 3, 4])
def test_replace_one_in_1_to_4_party_preserves_source_and_survivors(client: TestClient, count: int) -> None:
    source = completed_source(client, count)
    source = seed_state(client, source, current_hit_points=4, current_sanity=0, death_confirmed=True,
                        private_notes=['旧角色医疗秘密'], inventory=['旧角色钥匙'])
    service = client.app.state.session_service
    before = service.snapshot_session(source['session_id'])
    new = make_participant('investigator-new-journalist', '替补记者')
    child_id = create_child(client, source, request_for(source, retire=['investigator-1'], new=[new]))
    child = service.repository.get(child_id)
    assert child.status == SessionStatus.PLANNED
    assert len(child.participants) == count
    assert child.continuity.retired_actor_ids == ['investigator-1']
    assert child.continuity.new_actor_ids == ['investigator-new-journalist']
    assert child.continuity.carried_actor_ids == [f'investigator-{i}' for i in range(2, count + 1)]
    assert 'investigator-1' not in child.character_states
    assert 'investigator-1' not in child.investigator_notebooks
    fresh = child.character_states['investigator-new-journalist']
    assert fresh.current_sanity == 60 and fresh.current_hit_points == SessionParticipant.model_validate(new).character.max_hit_points
    assert fresh.inventory == [] and fresh.private_notes == [] and fresh.case_memory_history == []
    assert fresh.sanity_condition is None and fresh.sanity_treatment is None
    assert 'investigator-new-journalist' not in child.investigator_notebooks
    assert service.snapshot_session(source['session_id']) == before
    own = service.get_session_view(child_id, viewer_id='investigator-new-journalist', viewer_role=ViewerRole.INVESTIGATOR)
    peers = [service.get_session_view(child_id, viewer_id=f'investigator-{i}', viewer_role=ViewerRole.INVESTIGATOR)
             for i in range(2, count + 1)]
    for view in (own, *peers):
        text = view.model_dump_json()
        assert '主持人私密退场依据' not in text and '旧角色医疗秘密' not in text
        assert '绝不可继承的旧角色笔记1' not in text and '旧角色1 的私有线索' not in text
    assert '主持人私密退场依据' not in json.dumps(child.timeline, default=str, ensure_ascii=False)
    assert '替补记者 的私有线索' in own.model_dump_json()
    for i in range(2, count + 1):
        assert child.character_states[f'investigator-{i}'].private_notes == before['character_states'][f'investigator-{i}']['private_notes']
        assert child.investigator_notebooks[f'investigator-{i}'][0].latest.text == f'绝不可继承的旧角色笔记{i}'


@pytest.mark.parametrize('updates,code', [
    ({'death_confirmed': True}, 'investigator_death_confirmed'),
    ({'current_sanity': 0}, 'investigator_san_zero'),
])
def test_unreviewed_retirement_is_not_automatic(client: TestClient, updates: dict, code: str) -> None:
    source = seed_state(client, completed_source(client), **updates)
    session = client.app.state.session_service.repository.get(source['session_id'])
    assert f'{code}:investigator-1' in collect_follow_up_session_blockers(session)
    response = client.post(f"/sessions/{source['session_id']}/keeper/follow-up", json=request_for(source))
    assert response.status_code == 409
    assert len(all_sessions(client.app.state.session_service)) == 1


@pytest.mark.parametrize('variant', ['missing_confirm', 'missing_reason', 'unknown_retire', 'zero_party',
                                     'five_party', 'reuse_identity', 'ai_newcomer', 'duplicate_newcomer', 'bad_id'])
def test_invalid_rosters_fail_before_any_creation(client: TestClient, variant: str) -> None:
    source = completed_source(client)
    request = request_for(source, retire=['investigator-1'], new=[make_participant('investigator-new', '新人')])
    if variant == 'missing_confirm':
        request['roster_change_confirmed'] = False
    elif variant == 'missing_reason':
        request['retirements'][0]['keeper_reason'] = ''
    elif variant == 'unknown_retire':
        request['retirements'][0]['actor_id'] = KEEPER_ID
    elif variant == 'zero_party':
        request = request_for(source, retire=['investigator-1', 'investigator-2'])
    elif variant == 'five_party':
        request = request_for(source, new=[make_participant(f'investigator-new-{i}', f'新人{i}') for i in range(3)])
        request['new_participants'].append(make_participant('investigator-last', '超额新人'))
    elif variant == 'reuse_identity':
        request['new_participants'][0]['actor_id'] = 'investigator-2'
    elif variant == 'ai_newcomer':
        request['new_participants'][0]['kind'] = 'ai'
    elif variant == 'duplicate_newcomer':
        request['new_participants'].append(deepcopy(request['new_participants'][0]))
    else:
        request['new_participants'][0]['actor_id'] = '../keeper'
    response = client.post(f"/sessions/{source['session_id']}/keeper/follow-up", json=request)
    assert response.status_code in {400, 422}, response.text
    service = client.app.state.session_service
    assert service.snapshot_session(source['session_id']) == source and len(all_sessions(service)) == 1


def test_identical_retry_is_idempotent_changed_roster_or_reason_conflicts(client: TestClient) -> None:
    source = completed_source(client)
    request = request_for(source, retire=['investigator-1'], new=[make_participant('investigator-new', '新人')])
    child_id = create_child(client, source, request)
    assert create_child(client, source, request) == child_id
    for variant in ('reason', 'name', 'skill', 'secret', 'plain'):
        changed = deepcopy(request)
        if variant == 'reason':
            changed['retirements'][0]['keeper_reason'] = '另一个不能默默取代的退场理由'
        elif variant == 'name':
            changed['new_participants'][0]['display_name'] = '另外一人'
        elif variant == 'skill':
            changed['new_participants'][0]['character']['skills']['侦查'] = 90
        elif variant == 'secret':
            changed['new_participants'][0]['secrets']['private_notes'].append('不同秘密')
        else:
            changed = request_for(source)
        response = client.post(f"/sessions/{source['session_id']}/keeper/follow-up", json=changed)
        assert response.status_code == 409, response.text
    assert len(all_sessions(client.app.state.session_service)) == 2


def test_digest_excludes_generated_card_id_and_includes_private_roster_inputs() -> None:
    payload = request_for({'state_version': 3}, retire=['investigator-1'], new=[make_participant('investigator-new', '新人')])
    first, second = KeeperFollowUpSessionRequest.model_validate(payload), KeeperFollowUpSessionRequest.model_validate(payload)
    assert first.new_participants[0].character.id != second.new_participants[0].character.id
    assert roster_request_digest(first) == roster_request_digest(second)
    payload['new_participants'][0]['secrets']['personal_clues'] = ['另一份初始秘密']
    assert roster_request_digest(first) != roster_request_digest(KeeperFollowUpSessionRequest.model_validate(payload))
    with pytest.raises(ValidationError):
        KeeperFollowUpSessionRequest.model_validate({**payload, 'roster_change_confirmed': False})


def test_retirement_does_not_bypass_global_pending_draft(client: TestClient) -> None:
    source = completed_source(client)
    service = client.app.state.session_service
    # Retiring everybody must not discard a pending review for the campaign.
    session = service.repository.get(source['session_id'])
    from coc_runner.domain.models import DraftAction, ActorType
    draft = DraftAction(actor_id='investigator-1', actor_type=ActorType.INVESTIGATOR,
                        visibility_scope=VisibilityScope.PUBLIC, draft_text='未批准的调查行动',
                        structured_action={'type': 'free_text_action'})
    session.draft_actions.append(draft)
    version = session.state_version
    session.state_version += 1
    service.repository.save(session, reason='test_pending_review', expected_version=version)
    source = service.snapshot_session(source['session_id'])
    response = client.post(f"/sessions/{source['session_id']}/keeper/follow-up", json=request_for(
        source, retire=['investigator-1', 'investigator-2'], new=[make_participant('investigator-new', '新人')],
    ))
    assert response.status_code == 409 and '还有草稿没审' in response.text


def test_people_who_cannot_go_on_are_already_set_to_leave(client: TestClient) -> None:
    source = completed_source(client)
    service = client.app.state.session_service
    session = service.repository.get(source['session_id'])
    session.character_states['investigator-1'].current_sanity = 0
    version = session.state_version
    session.state_version += 1
    service.repository.save(session, reason='test_lost_mind', expected_version=version)
    html = client.get(f"/app/sessions/{source['session_id']}/keeper").text
    gone = html.split('name="roster_investigator-1"', 1)[1].split('</select>', 1)[0]
    stays = html.split('name="roster_investigator-2"', 1)[1].split('</select>', 1)[0]
    assert 'value="continue"' not in gone and 'value="continue" selected' in stays
    assert 'name="retirement_reason_investigator-1" maxlength="300" value="理智归零"' in html
    retirements, new = parse_follow_up_roster({'roster_investigator-1': 'retire', 'replacement_count': '0'}, session)
    assert retirements[0].keeper_reason and new == []


def test_form_has_explicit_roster_choices_and_safe_new_identity(client: TestClient) -> None:
    source = completed_source(client)
    html = client.get(f"/app/sessions/{source['session_id']}/keeper").text
    assert 'name="replacement_1_name"' in html and 'name="replacement_4_name"' in html
    assert 'data-when="replacement_count=1|2|3|4"' in html and 'data-when="replacement_count=4"' in html
    assert 'name="roster_investigator-1"' in html
    form = {'scenario_template': 'midnight_archive', 'roster_investigator-1': 'retire',
            'retirement_reason_investigator-1': '只有主持人看得到可知的手工退场', 'replacement_1_name': '新人',
            'replacement_1_profile': 'field_investigator'}
    service = client.app.state.session_service
    session = service.repository.get(source['session_id'])
    retirements, new = parse_follow_up_roster(form, session)
    assert retirements[0].actor_id == 'investigator-1'
    assert new[0].actor_id.startswith('investigator-new-')
    assert parse_follow_up_roster(form, session)[1][0].actor_id == new[0].actor_id
    response = client.post(f"/app/sessions/{source['session_id']}/keeper/follow-up", data={
        **form, 'operator_id': KEEPER_ID, 'expected_state_version': source['state_version'],
        'carryover_confirmed': 'true', 'roster_change_confirmed': 'true',
    })
    assert response.status_code == 200, response.text
    child = next(s for s in all_sessions(service.repository) if s.session_id != source['session_id'])
    assert response.url.path == f'/app/sessions/{child.session_id}/keeper'
    assert client.get(str(response.url)).status_code == 200
    assert child.continuity.new_actor_ids == [new[0].actor_id]
    assert service.snapshot_session(source['session_id']) == source


def test_failed_atomic_create_and_stale_request_leave_source_unchanged(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    source = completed_source(client)
    service = client.app.state.session_service
    payload = request_for(source, retire=['investigator-1'], new=[make_participant('investigator-new', '新人')])
    stale = client.post(f"/sessions/{source['session_id']}/keeper/follow-up", json={**payload, 'expected_state_version': 1})
    assert stale.status_code == 409
    with monkeypatch.context() as patch:
        def fail(*args, **kwargs):
            raise RuntimeError('injected create failure')
        patch.setattr(service.repository, 'create', fail)
        with pytest.raises(RuntimeError, match='injected'):
            service.start_follow_up_session(source['session_id'], KeeperFollowUpSessionRequest.model_validate(payload))
    assert service.snapshot_session(source['session_id']) == source and len(all_sessions(service)) == 1
    create_child(client, source, payload)


@pytest.mark.parametrize('identical', [True, False])
def test_concurrent_rosters_create_one_child(client: TestClient, monkeypatch: pytest.MonkeyPatch, identical: bool) -> None:
    source = completed_source(client)
    service = client.app.state.session_service
    payload = request_for(source, retire=['investigator-1'], new=[make_participant('investigator-new', '新人')])
    barrier = Barrier(2)
    create = service.repository.create
    def delayed_create(*args, **kwargs):
        barrier.wait(timeout=10)
        return create(*args, **kwargs)
    monkeypatch.setattr(service.repository, 'create', delayed_create)
    def invoke(index):
        request = deepcopy(payload)
        if index and not identical:
            request['retirements'][0]['keeper_reason'] = '另一份不能覆写的人工退场确认'
        try:
            return service.start_follow_up_session(source['session_id'], KeeperFollowUpSessionRequest.model_validate(request)).session_id
        except ConflictError:
            return 'conflict'
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(invoke, range(2)))
    if identical:
        assert results[0] == results[1] and results[0] != 'conflict'
    else:
        assert results.count('conflict') == 1
    assert len(all_sessions(service)) == 2
    assert service.snapshot_session(source['session_id']) == source


def test_permanent_insanity_requires_explicit_retirement(client: TestClient) -> None:
    source = completed_source(client)
    now = datetime.now(timezone.utc)
    condition = SanityCondition(
        condition_id='confirmed-permanent', actor_id='investigator-1', kind='permanent', phase='underlying',
        origin_session_id=source['session_id'], source_prompt_id='original-san-prompt', source_action_id='original-san-receipt',
        latest_trigger_session_id=source['session_id'], latest_trigger_action_id='original-san-receipt',
        confirmed_by=KEEPER_ID, confirmed_at=now, updated_at=now,
        manifestation='只有主持人看得到与本人知悉的病情', reason='已有人工确认的永久性疯狂',
    )
    source = seed_state(client, source, sanity_condition=condition)
    rejected = client.post(f"/sessions/{source['session_id']}/keeper/follow-up", json=request_for(source))
    assert rejected.status_code == 409 and '永久疯狂，只能退场' in rejected.text
    child_id = create_child(client, source, request_for(source, retire=['investigator-1']))
    assert client.app.state.session_service.snapshot_session(child_id)['continuity']['carried_actor_ids'] == ['investigator-2']
    assert client.app.state.session_service.snapshot_session(source['session_id']) == source


@pytest.mark.parametrize('count', [1, 2, 3, 4])
def test_all_retired_new_party_works_after_restart_without_private_npc_inheritance(client: TestClient, count: int) -> None:
    source = completed_source(client, count)
    service = client.app.state.session_service
    old = service.repository.get(source['session_id'])
    version = old.state_version
    old.npc_conversations.append(NpcConversationRecord(
        record_id='old-personal-testimony', npc_id='npc.fog_harbor.he', npc_name='旧证人', kind='statement',
        text='旧角色独自听到的私密证词', source_session_id=old.session_id, source_scene_id=old.current_scene.scene_id,
        source_event_id=old.timeline[0].event_id, heard_by_actor_ids=['investigator-1'], created_at=datetime.now(timezone.utc),
    ))
    old.state_version += 1
    service.repository.save(old, reason='test_private_npc_knowledge', expected_version=version)
    source = service.snapshot_session(old.session_id)
    payload = request_for(source, retire=[f'investigator-{i}' for i in range(1, count + 1)],
                          new=[make_participant(f'investigator-new-{i}', f'替补{i}') for i in range(1, count + 1)])
    child_id = create_child(client, source, payload)
    child = service.snapshot_session(child_id)
    assert child['continuity']['carried_actor_ids'] == [] and child.get('investigator_notebooks', {}) == {}
    assert child['npc_conversations'][0]['text'] == '旧角色独自听到的私密证词'
    with TestClient(create_app(client.app.state.settings)) as restarted:
        restored = restarted.app.state.session_service
        assert restored.snapshot_session(source['session_id']) == source
        assert restored.snapshot_session(child_id) == child
        assert create_child(restarted, source, payload) == child_id
        for i in range(1, count + 1):
            view = restored.get_session_view(child_id, viewer_id=f'investigator-new-{i}', viewer_role=ViewerRole.INVESTIGATOR)
            assert '旧角色独自听到的私密证词' not in view.model_dump_json()
            assert '绝不可继承的旧角色笔记' not in view.model_dump_json()
            assert '主持人私密退场依据' not in view.model_dump_json()


def test_ancestral_identity_cannot_return_after_retirement_and_missing_ancestor_fails_closed(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    source = completed_source(client, 1)
    request = request_for(source, retire=['investigator-1'], new=[make_participant('investigator-new', '第二场角色')])
    request['scenario'] = build_fog_harbor_bells_scenario().model_dump(mode='json')
    child_id = create_child(client, source, request)
    service = client.app.state.session_service
    service.update_keeper_session_lifecycle(child_id, UpdateSessionLifecycleRequest(
        operator_id=KEEPER_ID, target_status=SessionStatus.ACTIVE, expected_state_version=1,
    ))
    child = _resolve_source(client, child_id)
    reuse = request_for(child, retire=['investigator-new'], new=[make_participant('investigator-1', '复用旧身份')])
    rejected = client.post(f'/sessions/{child_id}/keeper/follow-up', json=reuse)
    assert rejected.status_code == 400 and '历史身份' in rejected.text
    payload = request_for(child, new=[make_participant('investigator-third', '第三場角色')])
    get = service.repository.get
    with monkeypatch.context() as patch:
        patch.setattr(service.repository, 'get', lambda sid: None if sid == source['session_id'] else get(sid))
        missing = client.post(f'/sessions/{child_id}/keeper/follow-up', json=payload)
        assert missing.status_code == 409 and "上一场的存档不见了" in missing.text
    assert len(all_sessions(service)) == 2 and service.snapshot_session(child_id) == child


def test_imported_new_card_initialized_but_survivor_never_resynced(client: TestClient) -> None:
    imported = _import_integrated_workbook(client, source_id='roster-new-card')['extraction']
    source = completed_source(client)
    service = client.app.state.session_service
    old = service.repository.get(source['session_id'])
    version = old.state_version
    old.participants[1].imported_character_source_id = 'roster-new-card'
    survivor = old.character_states['investigator-2']
    survivor.import_source_id = 'roster-new-card'
    survivor.current_sanity, survivor.current_hit_points = 37, 3
    old.state_version += 1
    service.repository.save(old, reason='test_survivor_imported_card', expected_version=version)
    source = service.snapshot_session(old.session_id)
    html = client.get(f"/app/sessions/{old.session_id}/keeper").text
    assert 'roster-new-card' in html and imported['investigator_name'] in html
    new = make_participant('investigator-imported-new', '新卡占位', imported_character_source_id='roster-new-card')
    child_id = create_child(client, source, request_for(source, retire=['investigator-1'], new=[new]))
    child = service.snapshot_session(child_id)
    assert (child['character_states']['investigator-2']['current_sanity'], child['character_states']['investigator-2']['current_hit_points']) == (37, 3)
    new_state = child['character_states']['investigator-imported-new']
    assert new_state['current_sanity'] == imported['derived_stats']['san']
    assert new_state['current_hit_points'] == imported['derived_stats']['hp']
    assert new_state['import_review_pending'] is True
    assert child['participants'][1]['display_name'] == imported['investigator_name']
    assert service.snapshot_session(source['session_id']) == source


def test_new_card_failure_creates_nothing_and_form_errors_escape_html(client: TestClient) -> None:
    source = completed_source(client)
    new = make_participant('investigator-new', '新卡占位', imported_character_source_id='missing-roster-card')
    failure = client.post(f"/sessions/{source['session_id']}/keeper/follow-up", json=request_for(source, retire=['investigator-1'], new=[new]))
    assert failure.status_code == 404
    form = {'operator_id': KEEPER_ID, 'expected_state_version': source['state_version'], 'scenario_template': 'midnight_archive',
            'carryover_confirmed': 'true', 'roster_investigator-1': '<script>alert(1)</script>'}
    bad = client.post(f"/app/sessions/{source['session_id']}/keeper/follow-up", data=form)
    assert bad.status_code == 400 and '<script>alert(1)</script>' not in bad.text
    assert client.app.state.session_service.snapshot_session(source['session_id']) == source
    assert len(all_sessions(client.app.state.session_service)) == 1


def test_role_codes_do_not_grant_replacement_access_to_source_or_retired_identity(client: TestClient) -> None:
    source = completed_source(client)
    app = client.app
    access = app.state.session_role_access
    access.reserve(source['session_id'])
    with closing(_network_client(app)) as keeper, closing(_network_client(app)) as old_player, closing(_network_client(app)) as newcomer:
        for peer, actor in ((keeper, 'keeper'), (old_player, 'investigator-1')):
            peer.get(f"/app/sessions/{source['session_id']}/join")
            joined = peer.post(f"/app/sessions/{source['session_id']}/join", data={'code': access.code_for(source['session_id'], actor)},
                               headers={'Origin': LOCAL_ORIGIN}, follow_redirects=False)
            assert joined.status_code == 303
        form = {'operator_id': KEEPER_ID, 'expected_state_version': source['state_version'], 'scenario_template': 'midnight_archive',
                'carryover_confirmed': 'true', 'roster_change_confirmed': 'true', 'roster_investigator-1': 'retire',
                'retirement_reason_investigator-1': '只有主持人看得到的秘密退场理由', 'replacement_1_name': '独立替补'}
        denied = old_player.post(f"/app/sessions/{source['session_id']}/keeper/follow-up", data=form,
                                 headers={'Origin': LOCAL_ORIGIN})
        assert denied.status_code == 403
        created = keeper.post(f"/app/sessions/{source['session_id']}/keeper/follow-up", data=form,
                              headers={'Origin': LOCAL_ORIGIN}, follow_redirects=False)
        assert created.status_code == 303, created.text
        child = next(s for s in all_sessions(app.state.session_service.repository) if s.session_id != source['session_id'])
        assert created.headers['location'].startswith(f'/app/sessions/{child.session_id}/keeper?')
        assert keeper.get(created.headers['location']).status_code == 200
        actor = child.continuity.new_actor_ids[0]
        assert old_player.get(f'/app/sessions/{child.session_id}/investigator/{actor}').status_code == 403
        newcomer.get(f'/app/sessions/{child.session_id}/join')
        assert newcomer.post(f'/app/sessions/{child.session_id}/join', data={'code': access.code_for(child.session_id, actor)},
                             headers={'Origin': LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        page = newcomer.get(f'/app/sessions/{child.session_id}/investigator/{actor}')
        assert page.status_code == 200 and '独立替补' in page.text
        assert '只有主持人看得到的秘密退场理由' not in page.text and '绝不可继承的旧角色笔记1' not in page.text
        assert newcomer.get(f"/app/sessions/{source['session_id']}/investigator/investigator-1").status_code == 403
        assert newcomer.get(f'/app/sessions/{child.session_id}/keeper').status_code == 403
        assert newcomer.get(f'/app/sessions/{child.session_id}/investigator/investigator-1').status_code in {403, 404}
    assert app.state.session_service.snapshot_session(source['session_id']) == source


def test_source_changed_after_service_validation_is_rejected_inside_create_transaction(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    source = completed_source(client)
    service = client.app.state.session_service
    create = service.repository.create
    expected_parent = {}
    def change_source_then_create(*args, **kwargs):
        expected_parent.update(seed_state(client, source, current_sanity=0))
        return create(*args, **kwargs)
    monkeypatch.setattr(service.repository, 'create', change_source_then_create)
    response = client.post(f"/sessions/{source['session_id']}/keeper/follow-up", json=request_for(source))
    assert response.status_code == 409 and "上一场的记录变了" in response.text
    assert len(all_sessions(service)) == 1
    assert service.snapshot_session(source['session_id']) == expected_parent


def test_follow_up_transaction_failure_rolls_back_child_and_releases_lock(client: TestClient) -> None:
    source = completed_source(client)
    repository = client.app.state.session_service.repository
    with repository.session_factory() as db:
        snapshots_before = db.scalar(select(func.count()).select_from(SessionSnapshotRecord))
        row_before = dict(db.execute(select(SessionRecord.__table__).where(SessionRecord.session_id == source['session_id'])).mappings().one())
    def fail_snapshot(*args):
        raise RuntimeError('injected snapshot flush failure')
    event.listen(SessionSnapshotRecord, 'before_insert', fail_snapshot)
    try:
        with pytest.raises(RuntimeError, match='snapshot flush failure'):
            client.app.state.session_service.start_follow_up_session(source['session_id'], KeeperFollowUpSessionRequest.model_validate(request_for(source)))
    finally:
        event.remove(SessionSnapshotRecord, 'before_insert', fail_snapshot)
    with repository.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(SessionRecord)) == 1
        assert db.scalar(select(func.count()).select_from(SessionSnapshotRecord)) == snapshots_before
        row_after = dict(db.execute(select(SessionRecord.__table__).where(SessionRecord.session_id == source['session_id'])).mappings().one())
        assert row_after == row_before
    child_id = create_child(client, source, request_for(source))
    with repository.session_factory() as db:
        row_after_success = dict(db.execute(select(SessionRecord.__table__).where(SessionRecord.session_id == source['session_id'])).mappings().one())
        assert row_after_success == row_before
    assert repository.get(child_id) is not None
