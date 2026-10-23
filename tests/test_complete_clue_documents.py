from __future__ import annotations

import hashlib
from contextlib import ExitStack
from html import escape
from pathlib import Path

import pytest
from pydantic import ValidationError

from coc_runner.api.web_case_memory import render_case_history_archive
from coc_runner.application.ai_turn_context import _player_character_state
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.config import Settings
from coc_runner.domain.clue_correction import MAX_CLUE_CORRECTION_TEXT
from coc_runner.domain.models import ArchivedClueMemory, ClueProgressState, VisibilityScope
from coc_runner.main import create_app
from tests.test_original_scenario_authoring import form_payload
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


TAIL = "灯塔副联核对码 LANTERN-947"
ORIGINAL = "第一张交接手札\n\n" + ("值班员逐条核对收据，只记录亲眼看见的运单和日期。" * 36) + "\n\n" + TAIL
CORRECTED = ORIGINAL.replace("第一张", "核对后的第一张")


@pytest.fixture
def campaign(tmp_path: Path):
    db = tmp_path / 'documents.sqlite'
    settings = Settings(db_url=f"sqlite:///{db.as_posix()}", local_llm_enabled=False)
    app = create_app(settings)
    with ExitStack() as stack:
        keeper = stack.enter_context(_network_client(app))
        keeper.get('/app/scenarios/new')
        form = form_payload(count=4)
        form['clue_1_text'] = ORIGINAL
        response = keeper.post('/app/scenarios/create', data=form, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
        assert response.status_code == 303
        sid = response.headers['location'].split('/')[3]
        service = app.state.session_service

        def state():
            return service.repository.get(sid)

        def post(leaf: str, values: dict):
            keeper.get(f'/app/sessions/{sid}/keeper')
            return keeper.post(f'/app/sessions/{sid}/keeper/{leaf}', data={
                'operator_id': state().keeper_id, 'expected_state_version': state().state_version, **values,
            }, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)

        assert post('lifecycle', {'target_status': 'active'}).status_code == 303
        players = [stack.enter_context(_network_client(app)) for _ in range(4)]
        for i, player in enumerate(players, 1):
            player.get('/app/sessions')
            assert player.post('/app/join', data={'code': app.state.session_role_access.code_for(sid, f'investigator-{i}')},
                               headers={'origin': LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        players[0].get(f'/app/sessions/{sid}/investigator/investigator-1')
        declared = players[0].post(f'/app/sessions/{sid}/investigator/investigator-1/action',
                                  data={'action_text': '我请值班员出示自己的运单手札并核对末尾的副联码。',
                                        'expected_state_version': state().state_version},
                                  headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
        assert declared.status_code == 303
        source = inspect_player_turn(state()).source_action_ids[0]
        clue = state().scenario.clues[0]
        assert post(f'clues/{clue.clue_id}/discovery-resolution', {
            'source_player_action_id': source, 'no_check_required_confirmed': 'true',
            'no_check_reason': '对方自愿交出可读的原件，可以直接核对，不额外要求掷骰。',
            'outcome': 'private_to_investigator', 'result_narration': '你核对了手札的原件与副联编号。',
            'resolution_confirmed': 'true',
        }).status_code == 303
        yield app, keeper, players, sid, db, settings, post


def _finish_and_continue(app, sid: str, post) -> str:
    state = app.state.session_service.repository.get(sid)
    assert post('scenario-resolution', {'conclusion_id': state.scenario.conclusions[0].conclusion_id,
        'public_epilogue': '队伍核对了材料，保留各自已知内容，前往下一案。', 'resolution_confirmed': 'true'}).status_code in {200, 303}
    assert app.state.session_service.repository.get(sid).status.value == 'completed'
    response = post('follow-up', {'scenario_template': 'midnight_archive', 'carryover_confirmed': 'true'})
    assert response.status_code == 303
    return response.headers['location'].split('/')[3]


def test_complete_original_document_survives_follow_up_and_tail_search(campaign) -> None:
    app, keeper, players, sid, _, _, post = campaign
    child = _finish_and_continue(app, sid, post)
    memory = app.state.session_service.repository.get(child).character_states['investigator-1'].case_memory_history[0]
    assert memory.known_clues[0].full_text == ORIGINAL
    assert len(memory.known_clues[0].summary) <= 600
    page = keeper.get(f'/app/sessions/{child}/keeper/case-history', params={'actor_id': 'investigator-1', 'q': TAIL})
    assert page.status_code == 200
    assert escape(ORIGINAL) in page.text
    assert '查看归档原文' in page.text and '<details open' in page.text


def test_authored_length_document_can_be_corrected_without_losing_its_tail(campaign) -> None:
    app, keeper, _, sid, _, _, _ = campaign
    state = app.state.session_service.repository.get(sid)
    clue = state.scenario.clues[0]
    url = f'/app/sessions/{sid}/keeper/clues/{clue.clue_id}/correction'
    assert keeper.get(url).status_code == 200
    response = keeper.post(url, data={
        'operator_id': state.keeper_id, 'expected_state_version': state.state_version,
        'text': CORRECTED, 'reason': '核对抬头笔误；末尾副联编号和原知情范围不变。', 'correction_confirmed': 'true',
    }, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
    assert response.status_code == 303
    after = app.state.session_service.repository.get(sid)
    assert after.scenario.clues[0].text == CORRECTED
    assert after.scenario.clues[0].visible_to == ['investigator-1']
    child = _finish_and_continue(app, sid, campaign[-1])
    memory = app.state.session_service.repository.get(child).character_states['investigator-1'].case_memory_history[0]
    assert memory.known_clues[0].full_text == CORRECTED
    assert memory.investigation_findings[0].correction_summary.endswith('…')
    assert len(memory.investigation_findings[0].correction_summary) <= 600


def _join_child(app, player, child: str, actor: str) -> None:
    player.get('/app/sessions')
    response = player.post('/app/join', data={'code': app.state.session_role_access.code_for(child, actor)},
                           headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
    assert response.status_code == 303


@pytest.mark.parametrize('index', range(4))
def test_full_document_search_is_scoped_and_read_only_for_each_role(campaign, index: int) -> None:
    app, keeper, players, sid, db, _, post = campaign
    child = _finish_and_continue(app, sid, post)
    player = players[index]
    actor = f'investigator-{index + 1}'
    _join_child(app, player, child, actor)
    before = hashlib.sha256(db.read_bytes()).hexdigest()
    url = f'/app/sessions/{child}/investigator/{actor}/case-history'
    page = player.get(url, params={'q': TAIL})
    assert page.status_code == 200
    assert (escape(ORIGINAL) in page.text) is (index == 0)
    assert ('没有找到匹配的往期案件' in page.text) is (index != 0)
    if index != 0:
        assert 'LANTERN-947' not in page.text.replace(escape(TAIL), '')
    for forbidden in (f'/app/sessions/{child}/keeper/case-history',
                      f'/app/sessions/{child}/investigator/investigator-{2 if index == 0 else 1}/case-history'):
        assert player.get(forbidden, params={'q': TAIL}).status_code == 403
    assert ORIGINAL not in keeper.get(f'/app/sessions/{child}/recap').text
    assert page.headers['cache-control'] == 'no-store'
    assert hashlib.sha256(db.read_bytes()).hexdigest() == before


def test_approved_share_recipient_gets_full_copy_but_rejected_recipient_does_not(campaign) -> None:
    app, keeper, players, sid, _, _, post = campaign
    service = app.state.session_service
    clue = service.repository.get(sid).scenario.clues[0]
    for recipient, decision in (('investigator-2', 'approve'), ('investigator-4', 'reject')):
        players[0].get(f'/app/sessions/{sid}/investigator/investigator-1')
        response = players[0].post(f'/app/sessions/{sid}/investigator/investigator-1/clue-share-requests', data={
            'clue_id': clue.clue_id, f'share_target__{recipient}': 'true',
            'expected_state_version': service.repository.get(sid).state_version,
        }, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
        assert response.status_code == 303 and 'demo_error=' not in response.headers['location']
        share = service.repository.get(sid).authoritative_actions[-1].action_id
        assert post(f'clue-share-requests/{share}/decision', {
            'decision': decision,
            'keeper_note': 'PRIVATE_SHARE_REVIEW 只属于主持人的审阅理由。',
        }).status_code == 303
    child = _finish_and_continue(app, sid, post)
    memory = service.repository.get(child).character_states
    for index in range(1, 5):
        serialized = memory[f'investigator-{index}'].model_dump_json()
        assert (TAIL in serialized) is (index <= 2)
        assert 'PRIVATE_SHARE_REVIEW' not in serialized


def test_complete_document_survives_app_restart_and_second_handoff(campaign) -> None:
    app, keeper, _, sid, _, settings, post = campaign
    child = _finish_and_continue(app, sid, post)
    resumed = create_app(settings)
    with _network_client(resumed) as fresh:
        _join_child(resumed, fresh, child, 'keeper')
        service = resumed.state.session_service
        current = service.repository.get(child)
        fresh.get(f'/app/sessions/{child}/keeper')
        assert fresh.post(f'/app/sessions/{child}/keeper/lifecycle', data={
            'operator_id': current.keeper_id, 'target_status': 'active', 'expected_state_version': current.state_version,
        }, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        current = service.repository.get(child)
        resolved = fresh.post(f'/sessions/{child}/keeper/scenario-resolution', json={
            'operator_id': current.keeper_id, 'expected_state_version': current.state_version,
            'conclusion_id': current.scenario.conclusions[-1].conclusion_id,
            'public_epilogue': '主持人暂停本案，在新一场继续核对资料。',
            'resolution_confirmed': True, 'override_confirmed': False,
        }, headers={'origin': LOCAL_ORIGIN})
        assert resolved.status_code == 201, resolved.text
        current = service.repository.get(child)
        follow = fresh.post(f'/app/sessions/{child}/keeper/follow-up', data={
            'operator_id': current.keeper_id, 'expected_state_version': current.state_version,
            'scenario_template': 'whispering_guesthouse', 'carryover_confirmed': 'true',
        }, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
        assert follow.status_code == 303
        third = follow.headers['location'].split('/')[3]
        archived = service.repository.get(third).character_states['investigator-1'].case_memory_history[0]
        assert archived.known_clues[0].full_text == ORIGINAL
        page = fresh.get(f'/app/sessions/{third}/keeper/case-history', params={'actor_id': 'investigator-1', 'q': 'lantern-947'})
        assert page.status_code == 200 and escape(ORIGINAL) in page.text


def test_partial_fail_forward_does_not_archive_the_unread_original(campaign) -> None:
    app, _, _, sid, _, _, post = campaign
    _finish_and_continue(app, sid, post)
    # A partial record retains only the actual Keeper narration, not the unread clue.
    state = app.state.session_service.repository.get(sid)
    clue = state.scenario.clues[0].model_copy(update={'status': ClueProgressState.PARTIALLY_UNDERSTOOD,
        'visibility_scope': VisibilityScope.KP_ONLY, 'visible_to': []})
    state.scenario.clues = [clue]
    from coc_runner.application.session_continuity import build_investigator_case_memory
    memory = build_investigator_case_memory(state, actor_id='investigator-1')
    assert memory.known_clues == [] and TAIL not in memory.model_dump_json()


@pytest.mark.parametrize('length', [1200, MAX_CLUE_CORRECTION_TEXT])
def test_unicode_document_correction_accepts_supported_length_without_byte_truncation(campaign, length: int) -> None:
    app, keeper, players, sid, _, _, _ = campaign
    state = app.state.session_service.repository.get(sid)
    text = '核' * (length - len(TAIL)) + TAIL
    url = f'/app/sessions/{sid}/keeper/clues/{state.scenario.clues[0].clue_id}/correction'
    page = keeper.get(url)
    assert f'maxlength="{MAX_CLUE_CORRECTION_TEXT}"' in page.text
    response = keeper.post(url, data={'operator_id': state.keeper_id, 'expected_state_version': state.state_version,
        'text': text, 'reason': '因' * 400, 'correction_confirmed': 'true'},
        headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
    assert response.status_code == 303
    after = app.state.session_service.repository.get(sid)
    assert after.scenario.clues[0].text == text
    for i, player in enumerate(players, 1):
        view = player.get(f'/app/sessions/{sid}/investigator/investigator-{i}')
        assert (escape(text) in view.text) is (i == 1)


def test_oversize_correction_fails_without_changing_source(campaign) -> None:
    app, keeper, _, sid, _, _, _ = campaign
    before = app.state.session_service.snapshot_session(sid)
    clue = before['scenario']['clues'][0]
    url = f'/app/sessions/{sid}/keeper/clues/{clue["clue_id"]}/correction'
    keeper.get(url)
    response = keeper.post(url, data={'operator_id': before['keeper_id'], 'expected_state_version': before['state_version'],
        'text': '长' * (MAX_CLUE_CORRECTION_TEXT + 1), 'reason': '不应截断后保存。', 'correction_confirmed': 'true'},
        headers={'origin': LOCAL_ORIGIN})
    assert response.status_code == 400
    assert app.state.session_service.snapshot_session(sid) == before


def test_stale_long_document_keeps_unsaved_text_without_reusing_confirmation(campaign) -> None:
    app, keeper, _, sid, _, _, _ = campaign
    service = app.state.session_service
    before = service.repository.get(sid)
    url = f'/app/sessions/{sid}/keeper/clues/{before.scenario.clues[0].clue_id}/correction'
    keeper.get(url)
    fields = {'operator_id': before.keeper_id, 'expected_state_version': before.state_version,
              'text': CORRECTED, 'reason': '已确认的长文校对。', 'correction_confirmed': 'true'}
    assert keeper.post(url, data=fields, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
    committed = service.snapshot_session(sid)
    unsaved = CORRECTED.replace('核对后的', '另一份未提交的')
    rejected = keeper.post(url, data=fields | {'text': unsaved}, headers={'origin': LOCAL_ORIGIN})
    assert rejected.status_code == 409 and escape(unsaved) in rejected.text
    assert 'name="correction_confirmed" value="true" required checked' not in rejected.text
    assert service.snapshot_session(sid) == committed


def test_legacy_summary_is_not_misrepresented_as_an_original_or_backfilled() -> None:
    legacy = ArchivedClueMemory(title='旧信件', summary='只有这段旧摘要。')
    assert legacy.full_text is None and 'full_text' not in legacy.model_dump(mode='json')
    history = [{'scenario_title': '旧案件', 'known_clues': [legacy.model_dump(mode='json')]}]
    html = render_case_history_archive(history, base_href='/local', query='旧摘要', page=1)
    assert '仅保留线索摘要' in html and '查看归档原文' not in html
    assert legacy.model_dump(mode='json') == {'title': '旧信件', 'summary': '只有这段旧摘要。', 'shared_with_party': False}


def test_original_preserves_format_is_escaped_and_does_not_expand_ai_context() -> None:
    text = '  首行\n\n' + '已知资料' * 3000 + '\n<svg onload="bad">末尾核对</svg>\n  '
    clue = ArchivedClueMemory(title='旧手札', summary='简短摘要。', full_text=text)
    assert ArchivedClueMemory.model_validate_json(clue.model_dump_json()).full_text == text
    html = render_case_history_archive([{'known_clues': [clue.model_dump(mode='json')]}],
                                      base_href='/local', query='末尾核对', page=1)
    assert escape(text) in html and '<svg ' not in html
    assert '<details open' in html and 'white-space:pre-wrap' in html
    context = _player_character_state({'own_character_state': {'case_memory_history': [{'known_clues': [clue.model_dump()]}]}})
    assert text not in str(context) and 'case_memory_history' not in context


@pytest.mark.parametrize('text', ['', '  \n\t'])
def test_empty_original_is_not_accepted_as_complete(text: str) -> None:
    with pytest.raises(ValidationError):
        ArchivedClueMemory(title='旧手札', summary='摘要。', full_text=text)
