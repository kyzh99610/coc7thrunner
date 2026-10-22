from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from coc_runner.application import session_service as service_module
from coc_runner.application.demo_play_loop import build_fog_harbor_demo_turn_draft
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.source_check_workflow import pending_check_source_ids
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.action_audience import default_draft_audience
from coc_runner.domain.models import (
    CreateCheckpointRequest, DraftAction, InvestigatorSkillCheckRequest, KeeperCheckPromptCancelRequest,
    KeeperCheckPromptRequest, KeeperCombinedSkillCheckPromptCancelRequest, KeeperNarrationRequest,
    KeeperOpposedCheckPromptCancelRequest, KeeperSceneTransitionRequest, KeeperInvestigatorSceneRequest,
    KPDraftRequest, PlayerActionRequest, RestoreCheckpointRequest,
    ReviewDraftRequest, SessionState,
)
from coc_runner.main import create_app
from tests.test_keeper_supervised_combined_skill_check import KEEPER_ID, RecordingDiceBackend, _start_session
from tests.test_supervised_combined_skill_check_prompt_workflow import _declare_action, _request_prompt as _combined
from tests.test_keeper_supervised_opposed_check import _request_prompt as _opposed
from tests.test_fog_harbor_multi_investigator_round import _create_session as _fog, _start as _start_fog
from tests.test_keeper_supervised_scene_transition import PUBLIC_ARCHIVE_ID, _start_session as _start_movement


KINDS = ('ordinary', 'combined', 'opposed')


def _state(client: TestClient, sid: str) -> SessionState:
    state = client.app.state.session_service.repository.get(sid)
    assert state is not None
    return state


def _prompt(client: TestClient, sid: str, source: str, kind: str) -> str:
    service = client.app.state.session_service
    if kind == 'combined':
        return _combined(client, sid, source).authoritative_action.action_id
    if kind == 'opposed':
        return _opposed(client, sid, source).opposed_check_prompt_action_id
    return service.request_investigator_check(sid, KeeperCheckPromptRequest(
        operator_id=_state(client, sid).keeper_id, target_actor_id='investigator-1',
        source_player_action_id=source, check_kind='skill', check_name='侦查', difficulty='hard',
        expected_state_version=_state(client, sid).state_version,
    )).action_id


def _cancel(client: TestClient, sid: str, prompt: str, kind: str) -> None:
    service = client.app.state.session_service
    values = dict(operator_id=_state(client, sid).keeper_id, expected_state_version=_state(client, sid).state_version)
    if kind == 'combined':
        service.cancel_investigator_combined_skill_check(sid, prompt, KeeperCombinedSkillCheckPromptCancelRequest(**values))
    elif kind == 'opposed':
        service.cancel_investigator_opposed_check_prompt(sid, prompt, KeeperOpposedCheckPromptCancelRequest(**values))
    else:
        service.cancel_investigator_check(sid, prompt, KeeperCheckPromptCancelRequest(**values))


def _draft(client: TestClient, sid: str, sources: list[str]) -> DraftAction:
    state = _state(client, sid)
    scope, recipients = default_draft_audience(
        [action for action in state.authoritative_actions if action.action_id in sources],
        [person.actor_id for person in state.participants],
    )
    draft = client.app.state.session_service.submit_kp_draft(sid, KPDraftRequest(
        draft_text='Keeper 待审结果，不应先于已经指定的检定。',
        visibility_scope=scope, visible_to=recipients,
        expected_state_version=_state(client, sid).state_version,
        structured_action={'type': 'generic_supervised_outcome', 'source_player_action_ids': sources},
    )).draft_action
    assert draft is not None
    return draft


@pytest.mark.parametrize('kind', KINDS)
def test_pending_source_check_blocks_result_draft_without_any_write_or_roll(client: TestClient, kind: str) -> None:
    sid = _start_session(client, participants=2)
    source = _declare_action(client, sid)
    _prompt(client, sid, source, kind)
    before = _state(client, sid)
    backend = RecordingDiceBackend(20)
    client.app.state.session_service.dice_execution_backend = backend
    assert pending_check_source_ids(before) == {source}
    with pytest.raises(ConflictError, match='待执行检定'):
        _draft(client, sid, [source])
    assert _state(client, sid) == before and not backend.requests


@pytest.mark.parametrize('kind', KINDS)
def test_human_narration_must_explicitly_cancel_or_finish_selected_check(client: TestClient, kind: str) -> None:
    sid = _start_session(client, participants=2)
    source = _declare_action(client, sid)
    _prompt(client, sid, source, kind)
    before = _state(client, sid)
    with pytest.raises(ConflictError, match='待执行检定'):
        client.app.state.session_service.record_keeper_narration(sid, KeeperNarrationRequest(
            operator_id=KEEPER_ID, expected_state_version=before.state_version,
            source_player_action_ids=[source], narration_text='不能静默跳过已指定的检定。', narration_confirmed=True,
        ))
    assert _state(client, sid) == before


@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('split_party', (False, True))
def test_scene_movement_cannot_silently_close_pending_checks(
    client: TestClient, kind: str, split_party: bool,
) -> None:
    sid = _start_movement(client, participant_count=2)
    source = _declare_action(client, sid)
    prompt = _prompt(client, sid, source, kind)
    before = _state(client, sid)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(20)
    service.dice_execution_backend = backend
    values = dict(
        operator_id=before.keeper_id, expected_state_version=before.state_version,
        target_scene_id=PUBLIC_ARCHIVE_ID, source_player_action_ids=[source],
        reason='调查员希望继续前往档案室，但必须先处理已指定的检定。', transition_confirmed=True,
    )
    if split_party:
        request = KeeperInvestigatorSceneRequest(**values, actor_ids=['investigator-1'])
        move = service.move_keeper_investigators
    else:
        request = KeeperSceneTransitionRequest(**values)
        move = service.transition_keeper_scene
    with pytest.raises(ConflictError, match='待执行检定'):
        move(sid, request)
    assert _state(client, sid) == before and not backend.requests
    _cancel(client, sid, prompt, kind)
    move(sid, request.model_copy(update={'expected_state_version': _state(client, sid).state_version}))
    after = _state(client, sid)
    assert not pending_check_source_ids(after)
    assert source not in inspect_player_turn(after).source_action_ids
    assert not backend.requests


@pytest.mark.parametrize('kind', KINDS)
def test_other_investigator_can_be_reviewed_without_resolving_waiting_source(client: TestClient, kind: str) -> None:
    sid = _start_session(client, participants=2)
    waiting = _declare_action(client, sid)
    _prompt(client, sid, waiting, kind)
    ready = _declare_action(client, sid, actor_id='investigator-2', text='我在同伴检定期间整理已经知道的公开记录。')
    draft = _draft(client, sid, [ready])
    client.app.state.session_service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
        reviewer_id=KEEPER_ID, decision='approve', expected_state_version=_state(client, sid).state_version,
    ))
    after = _state(client, sid)
    assert pending_check_source_ids(after) == {waiting}
    assert waiting in inspect_player_turn(after).source_action_ids
    assert ready not in inspect_player_turn(after).source_action_ids


@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('decision', ('approve', 'edit', 'manual_override'))
def test_legacy_pending_draft_cannot_approve_edit_or_strip_binding_around_a_check(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, kind: str, decision: str,
) -> None:
    sid = _start_session(client, participants=2)
    source = _declare_action(client, sid)
    _prompt(client, sid, source, kind)
    # Reproduce an old save containing a draft made before this guard existed.
    with monkeypatch.context() as old_version:
        old_version.setattr(service_module, 'require_source_checks_finished', lambda *args: None)
        draft = _draft(client, sid, [source])
    before = _state(client, sid)
    with pytest.raises(ConflictError, match='待执行检定'):
        client.app.state.session_service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
            reviewer_id=KEEPER_ID, decision=decision, expected_state_version=before.state_version,
            final_text='编辑或 override 也不能跳过检定。',
            final_structured_action={'type': 'generic_supervised_outcome'},
        ))
    assert _state(client, sid) == before
    client.app.state.session_service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
        reviewer_id=KEEPER_ID, decision='reject', expected_state_version=before.state_version,
    ))
    assert pending_check_source_ids(_state(client, sid)) == {source}


@pytest.mark.parametrize('kind', KINDS)
def test_explicit_cancellation_allows_a_new_draft_without_rolling(client: TestClient, kind: str) -> None:
    sid = _start_session(client, participants=2)
    source = _declare_action(client, sid)
    prompt = _prompt(client, sid, source, kind)
    backend = RecordingDiceBackend(20)
    client.app.state.session_service.dice_execution_backend = backend
    _cancel(client, sid, prompt, kind)
    assert not pending_check_source_ids(_state(client, sid))
    draft = _draft(client, sid, [source])
    client.app.state.session_service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
        reviewer_id=KEEPER_ID, decision='approve', expected_state_version=_state(client, sid).state_version,
    ))
    assert source not in inspect_player_turn(_state(client, sid)).source_action_ids
    assert not backend.requests


@pytest.mark.parametrize('roll', (20, 90))
def test_completed_check_keeps_its_real_receipt_and_allows_result_draft(client: TestClient, roll: int) -> None:
    sid = _start_session(client, participants=2)
    source = _declare_action(client, sid)
    prompt = _prompt(client, sid, source, 'ordinary')
    service = client.app.state.session_service
    backend = RecordingDiceBackend(roll)
    service.dice_execution_backend = backend
    receipt = service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id='investigator-1', skill_name='侦查', source_player_action_id=source,
        check_prompt_action_id=prompt, expected_state_version=_state(client, sid).state_version,
    )).authoritative_action
    before_receipt = receipt.model_copy(deep=True)
    assert not pending_check_source_ids(_state(client, sid))
    _draft(client, sid, [source])
    assert next(a for a in _state(client, sid).authoritative_actions if a.action_id == receipt.action_id) == before_receipt
    assert len(backend.requests) == 1


@pytest.mark.parametrize('kind', KINDS)
def test_checkpoint_restore_and_restart_do_not_remove_pending_check_guard(client: TestClient, kind: str) -> None:
    sid = _start_session(client, participants=2)
    source = _declare_action(client, sid)
    _prompt(client, sid, source, kind)
    service = client.app.state.session_service
    checkpoint = service.create_checkpoint(sid, CreateCheckpointRequest(operator_id=KEEPER_ID, label='检定待执行')).checkpoint
    original = _state(client, sid)
    restored = service.restore_checkpoint(sid, checkpoint.checkpoint_id, RestoreCheckpointRequest())
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        before = _state(resumed, restored.new_session_id)
        assert pending_check_source_ids(before) == {source}
        with pytest.raises(ConflictError, match='待执行检定'):
            _draft(resumed, restored.new_session_id, [source])
        assert _state(resumed, restored.new_session_id) == before
        assert _state(resumed, sid) == original


def test_keeper_demo_filters_waiting_sources_and_forged_selection_is_rejected(client: TestClient) -> None:
    sid, keeper, actors = _fog(client, '林舟', '周岚')
    _start_fog(client, sid, keeper)
    waiting = _declare_action(client, sid)
    _prompt(client, sid, waiting, 'ordinary')
    before = _state(client, sid)
    with pytest.raises(ConflictError, match='待执行检定'):
        build_fog_harbor_demo_turn_draft(before, source_action_ids=(waiting,))
    html = client.get(f'/app/sessions/{sid}/keeper').text
    card = html.split('id="keeper-demo-turn"', 1)[1].split('</article>', 1)[0]
    assert '等待调查员执行指定检定' in card and 'demo-turn-draft' not in card
    ready = _declare_action(client, sid, actor_id=actors[1], text='我把已知情况写进笔记，不重复同伴的搜查。')
    html = client.get(f'/app/sessions/{sid}/keeper').text
    card = html.split('id="keeper-demo-turn"', 1)[1].split('</article>', 1)[0]
    assert f'name="draft_source__{waiting}"' not in card
    assert f'name="draft_source__{ready}"' in card and '等待指定检定：林舟' in card
    before = _state(client, sid)
    response = client.post(f'/app/sessions/{sid}/keeper/demo-turn-draft', data={
        'expected_state_version': before.state_version, 'select_draft_sources': 'true',
        f'draft_source__{waiting}': 'true', f'draft_source__{ready}': 'true',
    }, follow_redirects=False)
    assert response.status_code == 303 and 'error=' in response.headers['location']
    assert _state(client, sid) == before
    plan = build_fog_harbor_demo_turn_draft(before, source_action_ids=(ready,))
    assert plan.source_action_ids == (ready,)


def test_waiting_source_ids_are_keeper_only_and_private_source_does_not_leak(client: TestClient) -> None:
    from coc_runner.api.routes.web_app import _player_turn_status_payload
    sid = _start_session(client, participants=2)
    service = client.app.state.session_service
    source = service.submit_player_action(sid, PlayerActionRequest(actor_id='investigator-1',
        action_text='PRIVATE_PENDING_CHECK: 我私下检查自己的信件。', visibility_scope='investigator_private',
        visible_to=['investigator-1'], expected_state_version=_state(client, sid).state_version)).authoritative_action.action_id
    _prompt(client, sid, source, 'ordinary')
    state = _state(client, sid)
    assert _player_turn_status_payload(state)['pending_check_source_ids'] == [source]
    for actor in ('investigator-1', 'investigator-2'):
        assert 'pending_check_source_ids' not in _player_turn_status_payload(state, viewer_id=actor)
    peer = client.get(f'/app/sessions/{sid}/investigator/investigator-2').text
    assert 'PRIVATE_PENDING_CHECK' not in peer and source not in peer


def test_concurrent_prompt_and_result_draft_cannot_both_be_saved(client: TestClient) -> None:
    sid = _start_session(client, participants=2)
    source = _declare_action(client, sid)
    barrier = Barrier(2)
    def attempt(operation: str) -> bool:
        barrier.wait(timeout=5)
        try:
            _prompt(client, sid, source, 'ordinary') if operation == 'prompt' else _draft(client, sid, [source])
            return True
        except (ValueError, ConflictError):
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(attempt, ('prompt', 'draft'))).count(True) == 1
    after = _state(client, sid)
    assert bool(pending_check_source_ids(after)) != bool(after.draft_actions)
