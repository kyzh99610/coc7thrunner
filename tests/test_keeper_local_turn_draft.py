from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.keeper_turn_draft import KeeperTurnDraftRequest, LocalTurnDraftUnavailable
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    KeeperCheckPromptRequest, KeeperNarrationRequest, ReviewDraftRequest,
    KeeperInvestigatorSceneRequest, ManualActionRequest, ActionEffects, ClueStateEffect,
)
from tests.test_fog_harbor_multi_investigator_round import _create_session, _start, _submit, _snapshot
from tests.test_fog_harbor_multi_investigator_round import _use_fixed_rolls
from tests.test_web_session_role_access import _network_client, LOCAL_ORIGIN


MODEL_TEXT = "模型草稿标记：柜员暂未确认时间，需要继续核对。"
FINAL_TEXT = "主持人最终改写：柜员只同意核对公开目录，没有确认任何人的行踪。"


class Provider:
    provider_kind = "ollama"
    provider_name = "ollama_local"
    model = "fixture-local-model"
    base_url = "http://127.0.0.1:11546/v1"

    def __init__(self, text: str = MODEL_TEXT) -> None:
        self.text = text
        self.calls: list[dict[str, Any]] = []
        self.callback: Any = None

    def generate_text(self, **kwargs: Any) -> str:
        self.calls.append(kwargs)
        if self.callback:
            self.callback()
        return json.dumps({"title": "候选叙事", "summary": "尚待人工审查", "draft_text": self.text}, ensure_ascii=False)


def setup(client: TestClient, count: int = 2, *, private: bool = False) -> tuple[str, str, list[str], Provider, dict[str, Any]]:
    sid, keeper, actors = _create_session(client, *["林舟", "周岚", "许宁", "陆青"][:count])
    _start(client, sid, keeper)
    if not private:
        _submit(client, sid, actors[0], "我先向柜员询问可以核对哪些公开资料。")
    if private:
        result = client.post(f'/app/sessions/{sid}/investigator/{actors[0]}/action', data={
            'action_text': '个人声明标记：我单独问柜员，不向同伴公开。', 'private_action': 'true',
            'expected_state_version': _snapshot(client, sid)['state_version']}, follow_redirects=False)
        assert result.status_code == 303
    service = client.app.state.session_service
    source = inspect_player_turn(service.repository.get(sid)).source_actions[0]
    provider = Provider()
    client.app.state.local_llm_service = LocalLLMService(provider, enabled=True)
    fields = {"operator_id": keeper, "source_player_action_id": source.action_id,
              "expected_state_version": _snapshot(client, sid)['state_version'], "authorize_local_generation": True}
    return sid, keeper, actors, provider, fields


def browser_fields(fields: dict) -> dict:
    """The same request as the desk sends it: a ticked action instead of an id."""
    rest = {key: value for key, value in fields.items() if key != 'source_player_action_id'}
    return rest | {f"resolve_player_action__{fields['source_player_action_id']}": True}


def prepare(client: TestClient, sid: str, fields: dict[str, Any]):
    return client.app.state.keeper_turn_draft_service.prepare(
        sid, KeeperTurnDraftRequest.model_validate(fields), client.app.state.local_llm_service)


@pytest.mark.parametrize('players', [1, 2, 3, 4])
def test_real_player_turn_has_review_only_effect_free_local_draft(client: TestClient, players: int) -> None:
    sid, _, actors, provider, fields = setup(client, players)
    before = _snapshot(client, sid)
    result = prepare(client, sid, fields)
    assert len(provider.calls) == 1
    after = _snapshot(client, sid)
    assert result.draft_action.review_status.value == 'pending'
    assert not any(result.draft_action.effects.model_dump().values())
    for key in ['timeline', 'authoritative_actions', 'character_states', 'progress_state', 'current_scene', 'canonical_state']:
        assert after[key] == before[key]
    assert len(inspect_player_turn(client.app.state.session_service.repository.get(sid)).source_actions) == 1
    for actor in actors:
        assert MODEL_TEXT not in client.get(f'/app/sessions/{sid}/investigator/{actor}').text
    assert '"source_action":' in provider.calls[0]['user_prompt']
    assert '我先向柜员询问可以核对哪些公开资料。' in provider.calls[0]['user_prompt']


@pytest.mark.parametrize('change,exception', [
    ({'authorize_local_generation': False}, ValueError),
    ({'operator_id': 'wrong-keeper'}, PermissionError),
    ({'expected_state_version': 1}, ConflictError),
    ({'source_player_action_id': 'unknown'}, ConflictError),
])
def test_preflight_refuses_before_any_provider_call(client: TestClient, change: dict[str, Any], exception: type[Exception]) -> None:
    sid, _, _, provider, fields = setup(client)
    before = _snapshot(client, sid)
    with pytest.raises(exception):
        prepare(client, sid, fields | change)
    assert provider.calls == [] and _snapshot(client, sid) == before


@pytest.mark.parametrize('endpoint', ['https://external.invalid/v1', 'http://127.0.0.1@external.invalid/v1', 'http://user:secret@127.0.0.1/v1', 'file:///private'])
def test_non_local_or_credential_endpoint_is_not_called(client: TestClient, endpoint: str) -> None:
    sid, _, _, provider, fields = setup(client)
    provider.base_url = endpoint
    before = _snapshot(client, sid)
    with pytest.raises(LocalTurnDraftUnavailable):
        prepare(client, sid, fields)
    assert provider.calls == [] and _snapshot(client, sid) == before


def test_pending_check_and_pending_draft_cannot_trigger_another_call(client: TestClient) -> None:
    sid, keeper, actors, provider, fields = setup(client)
    service = client.app.state.session_service
    service.request_investigator_check(sid, KeeperCheckPromptRequest(
        operator_id=keeper, target_actor_id=actors[0], source_player_action_id=fields['source_player_action_id'],
        check_kind='skill', check_name='侦查', difficulty='regular', expected_state_version=fields['expected_state_version']))
    fields['expected_state_version'] = _snapshot(client, sid)['state_version']
    with pytest.raises(ConflictError):
        prepare(client, sid, fields)
    assert provider.calls == []


def test_edit_is_the_only_narration_used_on_later_turns(client: TestClient) -> None:
    sid, keeper, actors, provider, fields = setup(client)
    first = prepare(client, sid, fields).draft_action
    service = client.app.state.session_service
    service.review_draft_action(sid, first.draft_id, ReviewDraftRequest(
        reviewer_id=keeper, decision='edit', final_text=FINAL_TEXT,
        expected_state_version=_snapshot(client, sid)['state_version']))
    assert not inspect_player_turn(service.repository.get(sid)).source_actions
    _submit(client, sid, actors[0], '我按已经确认的范围继续核对资料，不把未确认说法当事实。')
    source = inspect_player_turn(service.repository.get(sid)).source_actions[0]
    prepare(client, sid, fields | {'source_player_action_id': source.action_id, 'expected_state_version': _snapshot(client, sid)['state_version']})
    assert FINAL_TEXT in provider.calls[-1]['user_prompt']
    assert MODEL_TEXT not in provider.calls[-1]['user_prompt']


def test_rejected_draft_remains_pending_action_and_is_not_context(client: TestClient) -> None:
    sid, keeper, _, provider, fields = setup(client)
    first = prepare(client, sid, fields).draft_action
    service = client.app.state.session_service
    service.review_draft_action(sid, first.draft_id, ReviewDraftRequest(
        reviewer_id=keeper, decision='reject', expected_state_version=_snapshot(client, sid)['state_version']))
    prepare(client, sid, fields | {'expected_state_version': _snapshot(client, sid)['state_version']})
    assert MODEL_TEXT not in provider.calls[-1]['user_prompt']


def test_private_source_stays_private_and_other_players_are_not_model_context(client: TestClient) -> None:
    sid, _, actors, provider, fields = setup(client, 2, private=True)
    _submit(client, sid, actors[1], '另一位调查员的未选声明标记。')
    fields['expected_state_version'] = _snapshot(client, sid)['state_version']
    result = prepare(client, sid, fields).draft_action
    assert result.visibility_scope.value == 'investigator_private' and result.visible_to == [actors[0]]
    assert '个人声明标记' in provider.calls[0]['user_prompt']
    assert '另一位调查员的未选声明标记' not in provider.calls[0]['user_prompt']
    assert 'keeper_notes' not in provider.calls[0]['user_prompt'] and 'private_notes' not in provider.calls[0]['user_prompt']


def test_group_audience_is_frozen_to_original_witnesses_and_common_knowledge(client: TestClient) -> None:
    sid, keeper, actors = _create_session(client, '林舟', '周岚', '许宁', '陆青')
    _start(client, sid, keeper)
    service = client.app.state.session_service
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=keeper, expected_state_version=_snapshot(client, sid)['state_version'],
        actor_ids=actors[:2], target_scene_id='scene.fog_harbor_inn', reason='分头访问公共地点', transition_confirmed=True))
    _submit(client, sid, actors[0], '我们这组只核对柜台资料。')
    source = inspect_player_turn(service.repository.get(sid)).source_actions[0]
    assert source.visibility_scope.value == 'shared_subset'
    clue = _snapshot(client, sid)['scenario']['clues'][0]
    service.submit_manual_action(sid, ManualActionRequest(
        operator_id=keeper, expected_state_version=_snapshot(client, sid)['state_version'],
        action_text='仅本人已经核验这份材料。', visibility_scope='investigator_private', visible_to=[actors[0]],
        effects=ActionEffects(clue_state_effects=[ClueStateEffect(
            clue_id=clue['clue_id'], status='private_to_actor', private_to_actor_ids=[actors[0]],
        )])))
    provider = Provider()
    llm = LocalLLMService(provider, enabled=True)
    result = client.app.state.keeper_turn_draft_service.prepare(sid, KeeperTurnDraftRequest(
        operator_id=keeper, source_player_action_id=source.action_id,
        expected_state_version=_snapshot(client, sid)['state_version'], authorize_local_generation=True), llm).draft_action
    assert set(result.visible_to) == set(actors[:2]) and result.visibility_scope.value == 'shared_subset'
    assert clue['text'] not in provider.calls[0]['user_prompt']
    for actor in actors:
        assert MODEL_TEXT not in client.get(f'/app/sessions/{sid}/investigator/{actor}').text
    service.review_draft_action(sid, result.draft_id, ReviewDraftRequest(
        reviewer_id=keeper, decision='approve', expected_state_version=_snapshot(client, sid)['state_version']))
    for actor in actors:
        page = client.get(f'/app/sessions/{sid}/investigator/{actor}').text
        assert (MODEL_TEXT in page) == (actor in actors[:2])


def test_concurrent_generation_is_single_flight_and_version_change_discards_result(client: TestClient) -> None:
    sid, keeper, _, provider, fields = setup(client)
    entered, release = Event(), Event()
    def block() -> None:
        entered.set()
        assert release.wait(10)
    provider.callback = block
    service = client.app.state.session_service
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(prepare, client, sid, fields)
        assert entered.wait(5)
        try:
            with pytest.raises(ConflictError):
                prepare(client, sid, fields)
            service.record_keeper_narration(sid, KeeperNarrationRequest(
                operator_id=keeper, expected_state_version=fields['expected_state_version'],
                narration_text='主持人已先记录其他真实进展。', narration_confirmed=True))
        finally:
            release.set()
        with pytest.raises(ConflictError):
            pending.result(timeout=5)
    assert len(provider.calls) == 1 and not _snapshot(client, sid)['draft_actions']


def test_network_roles_and_origin_guard_new_generation_route(client: TestClient) -> None:
    sid, _, actors, provider, fields = setup(client)
    url = f'/app/sessions/{sid}/keeper/local-turn-draft'
    with _network_client(client.app) as peer:
        peer.get(f'/app/sessions/{sid}/join')
        assert peer.post(f'/app/sessions/{sid}/join', data={'code':client.app.state.session_role_access.code_for(sid, actors[0])}, headers={'origin':LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        data = {key: 'true' if value is True else str(value) for key, value in browser_fields(fields).items()}
        assert peer.post(url, data=data, headers={'origin':LOCAL_ORIGIN}).status_code == 403
        assert peer.post(url, data=data, headers={'origin':'https://outside.invalid'}).status_code == 403
    assert provider.calls == []


def test_browser_entry_creates_one_pending_draft_and_blocks_replay(client: TestClient) -> None:
    sid, _, _, provider, fields = setup(client)
    url = f'/app/sessions/{sid}/keeper/local-turn-draft'
    page = client.get(f'/app/sessions/{sid}/keeper')
    data = {key: 'true' if value is True else str(value) for key, value in browser_fields(fields).items()}
    response = client.post(url, data=data, follow_redirects=False)
    assert response.status_code == 303 and '#keeper-draft-review' in response.headers['location']
    after = _snapshot(client, sid)
    assert client.post(url, data=data).status_code == 409
    assert len(provider.calls) == 1 and _snapshot(client, sid) == after


@pytest.mark.parametrize('text', ['', 'x' * 1201])
def test_empty_or_overlong_validated_output_does_not_write(client: TestClient, text: str) -> None:
    sid, _, _, provider, fields = setup(client)
    provider.text = text
    before = _snapshot(client, sid)
    with pytest.raises(LocalTurnDraftUnavailable):
        prepare(client, sid, fields)
    assert len(provider.calls) == 1 and _snapshot(client, sid) == before


def test_provider_failure_is_one_attempt_and_manual_resolution_still_works(client: TestClient) -> None:
    sid, keeper, _, provider, fields = setup(client)
    def fail() -> None:
        raise RuntimeError('RAW_PROVIDER_BODY_SHOULD_NOT_BE_EXPOSED')
    provider.callback = fail
    before = _snapshot(client, sid)
    with pytest.raises(LocalTurnDraftUnavailable) as error:
        prepare(client, sid, fields)
    assert 'RAW_PROVIDER_BODY' not in str(error.value)
    assert len(provider.calls) == 1 and _snapshot(client, sid) == before
    client.app.state.session_service.record_keeper_narration(sid, KeeperNarrationRequest(
        operator_id=keeper, expected_state_version=before['state_version'],
        source_player_action_ids=[fields['source_player_action_id']], narration_text='改为人工核对本次询问。', narration_confirmed=True))
    assert not inspect_player_turn(client.app.state.session_service.repository.get(sid)).source_actions


def test_failed_deterministic_receipt_is_context_and_approval_has_no_rules_effect(client: TestClient) -> None:
    sid, keeper, actors, provider, fields = setup(client)
    _use_fixed_rolls(client, 96)
    checked = client.post(f'/app/sessions/{sid}/investigator/{actors[0]}/skill-check', data={
        'expected_state_version': _snapshot(client, sid)['state_version'], 'skill_name': '侦查',
    }, follow_redirects=False)
    assert checked.status_code == 303
    before = _snapshot(client, sid)
    draft = prepare(client, sid, fields | {'expected_state_version': before['state_version']}).draft_action
    prompt = provider.calls[0]['user_prompt']
    assert '"roll_total": 96' in prompt and '"success": false' in prompt
    service = client.app.state.session_service
    service.review_draft_action(sid, draft.draft_id, ReviewDraftRequest(
        reviewer_id=keeper, decision='approve', expected_state_version=_snapshot(client, sid)['state_version']))
    after = _snapshot(client, sid)
    for key in ['character_states', 'scenario', 'progress_state', 'current_scene']:
        assert after[key] == before[key]
    assert not inspect_player_turn(service.repository.get(sid)).source_actions


def test_arbitrary_module_uses_same_review_gate(client: TestClient) -> None:
    from tests.test_keeper_supervised_player_turn import _start_session
    from tests.test_session_import import KEEPER_ID
    sid = _start_session(client, participant_count=2)
    _submit(client, sid, 'investigator-1', '我请同伴一起查看公开目录。')
    service = client.app.state.session_service
    source = inspect_player_turn(service.repository.get(sid)).source_actions[0]
    provider = Provider()
    result = client.app.state.keeper_turn_draft_service.prepare(sid, KeeperTurnDraftRequest(
        operator_id=KEEPER_ID, source_player_action_id=source.action_id,
        expected_state_version=_snapshot(client, sid)['state_version'], authorize_local_generation=True,
    ), LocalLLMService(provider, enabled=True))
    assert len(provider.calls) == 1 and result.draft_action.review_status.value == 'pending'


def test_static_opening_is_not_replayed_as_current_turn_context(client: TestClient) -> None:
    sid, _, _, provider, fields = setup(client)
    opening = _snapshot(client, sid)['current_scene']['summary']
    assert opening
    prepare(client, sid, fields)
    prompt = provider.calls[0]['user_prompt']
    assert opening not in prompt
    assert '我先向柜员询问可以核对哪些公开资料。' in prompt
    assert '不是重新开场' in prompt and '主持人已确认的事实' in prompt


@pytest.mark.parametrize('enabled,broken', [(False, None), (True, 'not JSON'), (True, '{}')])
def test_unavailable_or_malformed_response_never_creates_draft(
    client: TestClient, enabled: bool, broken: str | None,
) -> None:
    sid, _, _, provider, fields = setup(client)
    original = provider.generate_text
    def generate(**kwargs: Any) -> str:
        original(**kwargs)
        return broken or ''
    provider.generate_text = generate
    client.app.state.local_llm_service = LocalLLMService(provider, enabled=enabled)
    before = _snapshot(client, sid)
    with pytest.raises(LocalTurnDraftUnavailable):
        prepare(client, sid, fields)
    assert len(provider.calls) == int(enabled)
    assert _snapshot(client, sid) == before
