from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier, Event
from typing import Any

import pytest

from coc_runner.api.routes.character_sheet_review import review_draft_from_form
from coc_runner.api.scenario_form import draft_form_values
from coc_runner.application.imported_character_review import imported_character_fingerprint
from coc_runner.application.player_turn_resolution import build_player_turn_token
from coc_runner.application.setup_seat_card import setup_card_fingerprint
from coc_runner.config import Settings
from coc_runner.domain.models import DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE, SessionState, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion
from coc_runner.main import create_app
from tests.helpers import start_authored
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_authored_party_decisions import agree, payload as party_payload
from tests.test_authored_timed_plot_ending import conclude
from tests.test_imported_character_review import SAMPLE, _form as xlsx_review_form
from tests.test_investigator_roster_setup import _use_fixed_rolls
from tests.test_manual_investigator_creation import _draft
from tests.test_original_scenario_authoring import form_payload
from tests.test_web_session_role_access import LOCAL_ORIGIN, _copy_cookies, _network_client, _setup_payload


def test_setup_card_openapi_separates_page_and_assignment(tmp_path: Path) -> None:
    target = tmp_path / 'card-schema.sqlite'
    app = create_app(Settings(db_url=f'sqlite:///{target.as_posix()}', local_llm_enabled=False))
    with _network_client(app) as keeper:
        response = keeper.get('/openapi.json')
        assert response.status_code == 200
    path = response.json()['paths']['/app/sessions/{session_id}/keeper/setup-cards']
    assert path['get']['operationId'] != path['post']['operationId']


def test_reviewed_card_replaces_only_a_clean_planned_slot_and_keeps_invite(tmp_path: Path) -> None:
    target = tmp_path / 'planned-card-test.sqlite'
    app = create_app(Settings(db_url=f'sqlite:///{target.as_posix()}', local_llm_enabled=False))
    headers = {'origin': LOCAL_ORIGIN}
    with _network_client(app) as keeper, _network_client(app) as owner, _network_client(app) as peer:
        assert keeper.get('/app/setup').status_code == 200
        launched = keeper.post('/app/setup', data=_setup_payload(), headers=headers, follow_redirects=False)
        assert launched.status_code == 303
        sid = launched.headers['location'].split('/')[3]
        service = app.state.session_service
        before = service.repository.get(sid)
        assert before is not None and before.status.value == 'planned'
        cards = f'/app/sessions/{sid}/keeper/setup-cards'
        join = f'/app/sessions/{sid}/join'
        code = app.state.session_role_access.code_for(sid, 'investigator-1')
        for player, actor in ((owner, 'investigator-1'), (peer, 'investigator-2')):
            assert player.get(join).status_code == 200
            joined = player.post(join, data={'code': app.state.session_role_access.code_for(sid, actor)},
                                 headers=headers, follow_redirects=False)
            assert joined.status_code == 303
            assert player.get(cards).status_code == 403
        source = app.state.knowledge_service.create_manual_investigator(_draft()).source
        selection = {'actor_id': 'investigator-1', 'card': f'{source.source_id}.{setup_card_fingerprint(source)}',
                     'expected_state_version': str(before.state_version), 'assignment_confirmed': 'true'}
        visible = keeper.get(cards)
        assert visible.status_code == 200
        assert 'KEEPER-ONLY-EDITOR-TRUTH' not in visible.text and 'PLAYER-PRIVATE-INK-MARK' not in visible.text
        assert owner.post(cards, data=selection, headers=headers, follow_redirects=False).status_code == 403
        assert keeper.post(cards, data=selection | {'card': f'{source.source_id}.{"b" * 64}'}, headers=headers).status_code == 409
        assert keeper.post(cards, data=selection | {'other_seat': 'investigator-2'}, headers=headers).status_code == 400
        assert service.repository.get(sid) == before
        saved = keeper.post(cards, data=selection, headers=headers, follow_redirects=False)
        assert saved.status_code == 303, saved.status_code
        assert saved.headers['cache-control'] == 'no-store'
        assert '：已经用上做好的卡了。' in keeper.get(cards).text
        assert cards in keeper.get(f'/app/sessions/{sid}').text
        assert app.state.session_role_access.code_for(sid, 'investigator-1') == code
        current = service.repository.get(sid)
        assert current.status.value == 'planned' and current.participants[0].display_name == '沈砚'
        assert not current.participants[0].provisional_setup_card and current.participants[1].provisional_setup_card
        assert current.participants[0].character.id == before.participants[0].character.id
        assert current.character_states['investigator-1'].inventory == ['笔记本', '手电筒', '便携相机']
        assert current.character_states['investigator-1'].current_luck == 52
        assert current.character_states['investigator-2'] == before.character_states['investigator-2']
        assert current.canonical_state == before.canonical_state and current.timeline == before.timeline
        assert keeper.post(cards, data=selection, headers=headers).status_code == 409
        duplicate = selection | {'actor_id': 'investigator-2', 'expected_state_version': str(current.state_version)}
        assert keeper.post(cards, data=duplicate, headers=headers).status_code == 400
        for index, player in enumerate((owner, peer), 1):
            route = f'/app/sessions/{sid}/investigator/investigator-{index}'
            response = player.get(route)
            assert response.status_code == 200
            own_view = service.get_session_view(sid, viewer_id=f'investigator-{index}', viewer_role=ViewerRole.INVESTIGATOR)
            assert 'KEEPER-ONLY-EDITOR-TRUTH' not in own_view.model_dump_json()
            if index == 1:
                assert 'PLAYER-PRIVATE-INK-MARK' in own_view.model_dump_json()
            else:
                assert 'PLAYER-PRIVATE-INK-MARK' not in own_view.model_dump_json()
        start = keeper.post(f'/app/sessions/{sid}/keeper/lifecycle', data={
            'operator_id': current.keeper_id, 'expected_state_version': str(current.state_version), 'target_status': 'active',
        }, headers=headers, follow_redirects=False)
        assert start.status_code == 303
        active = service.repository.get(sid)
        assert active.status.value == 'active'
        assert keeper.post(cards, data=duplicate | {'expected_state_version': str(active.state_version)}, headers=headers).status_code == 400
        assert service.repository.get(sid) == active
        skill = '心理学'
        assert before.participants[0].character.skills[skill] == 50
        assert active.participants[0].character.skills[skill] == 55
        player_path = f'/app/sessions/{sid}/investigator/investigator-1'
        declaration = owner.post(player_path + '/action', data={
            'action_text': '我想从停顿和用词判断对方是不是没有把话说完。',
            'expected_state_version': str(active.state_version), 'private_action': 'true',
        }, headers=headers, follow_redirects=False)
        assert declaration.status_code == 303
        ready = service.repository.get(sid)
        _use_fixed_rolls(keeper, 53)
        check = owner.post(player_path + '/skill-check', data={
            'skill_name': skill, 'dice_modifier': 'normal', 'expected_state_version': str(ready.state_version),
            'expected_player_turn_token': build_player_turn_token(ready),
        }, headers=headers, follow_redirects=False)
        assert check.status_code == 303 and 'done=rule-check-recorded' in check.headers['location']
        resolved = service.repository.get(sid)
        receipt, = [action for action in resolved.authoritative_actions
                    if action.structured_action.get('type') == DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE]
        assert receipt.actor_id == 'investigator-1' and receipt.structured_action['success'] is True
        assert [mark.skill_name for mark in resolved.character_states['investigator-1'].skill_development_marks] == [skill]
        assert not resolved.character_states['investigator-2'].skill_development_marks


def test_unreviewed_and_npc_cards_and_customized_setup_gear_cannot_be_swapped(tmp_path: Path) -> None:
    target = tmp_path / 'planned-card-guard.sqlite'
    app = create_app(Settings(db_url=f'sqlite:///{target.as_posix()}', local_llm_enabled=False))
    headers = {'origin': LOCAL_ORIGIN}
    with _network_client(app) as keeper:
        keeper.get('/app/setup')
        start = keeper.post('/app/setup', data=_setup_payload() | {
            'investigator_2_inventory': '主持人确认保留的工具箱', 'starting_inventory_confirmed': 'true',
        }, headers=headers, follow_redirects=False)
        assert start.status_code == 303
        sid = start.headers['location'].split('/')[3]
        service = app.state.session_service
        initial = service.repository.get(sid)
        assert initial.participants[0].provisional_setup_card and not initial.participants[1].provisional_setup_card
        official = app.state.knowledge_service.create_manual_investigator(_draft()).source
        assert official.character_sheet_review is not None
        pending = official.model_copy(update={'source_id': 'pending-card', 'document_identity': 'pending-card',
            'character_sheet_review': official.character_sheet_review.model_copy(update={'manual_review_required': True})})
        npc = official.model_copy(update={'source_id': 'npc-card', 'document_identity': 'npc-card',
            'source_metadata': official.source_metadata | {'card_category': 'owned_npc'}})
        for source in (pending, npc):
            app.state.knowledge_service.repository.create_source(source)
        path = f'/app/sessions/{sid}/keeper/setup-cards'
        page = keeper.get(path)
        assert page.status_code == 200
        assert 'pending-card.' not in page.text and 'npc-card.' not in page.text
        for seat, source in (('investigator-1', pending), ('investigator-1', npc), ('investigator-2', official)):
            result = keeper.post(path, data={'actor_id': seat, 'card': f'{source.source_id}.{setup_card_fingerprint(source)}',
                'expected_state_version': str(initial.state_version), 'assignment_confirmed': 'true'}, headers=headers)
            assert result.status_code == 400
            assert service.repository.get(sid) == initial


def test_xlsx_review_revision_must_match_card_selected_for_slot(tmp_path: Path) -> None:
    target = tmp_path / 'reviewed-xlsx-slot.sqlite'
    app = create_app(Settings(db_url=f'sqlite:///{target.as_posix()}', local_llm_enabled=False))
    headers = {'origin': LOCAL_ORIGIN}
    with _network_client(app) as keeper:
        knowledge = app.state.knowledge_service
        imported = knowledge.import_uploaded_character_sheet(filename=SAMPLE.name, workbook_bytes=SAMPLE.read_bytes()).source
        keeper.get('/app/setup')
        started = keeper.post('/app/setup', data=_setup_payload(), headers=headers, follow_redirects=False)
        assert started.status_code == 303
        sid = started.headers['location'].split('/')[3]
        path = f'/app/sessions/{sid}/keeper/setup-cards'
        state = app.state.session_service.repository.get(sid)
        assert imported.source_id + '.' not in keeper.get(path).text
        first = knowledge.review_imported_character(imported.source_id, review_draft_from_form(xlsx_review_form(imported) | {
            'investigator_name': '复核卡版本甲', 'luck': '48',
        }), expected_fingerprint=imported_character_fingerprint(imported))
        original_selection = {'actor_id': 'investigator-2', 'card': f'{first.source_id}.{setup_card_fingerprint(first)}',
                              'expected_state_version': str(state.state_version), 'assignment_confirmed': 'true'}
        assert '复核卡版本甲' in keeper.get(path).text
        second = knowledge.review_imported_character(first.source_id, review_draft_from_form(xlsx_review_form(first) | {
            'investigator_name': '复核卡版本乙', 'luck': '44',
        }), expected_fingerprint=imported_character_fingerprint(first))
        stale = keeper.post(path, data=original_selection, headers=headers)
        assert stale.status_code == 409 and '复核卡版本乙' in stale.text
        assert app.state.session_service.repository.get(sid) == state
        success = keeper.post(path, data=original_selection | {
            'card': f'{second.source_id}.{setup_card_fingerprint(second)}',
        }, headers=headers, follow_redirects=False)
        assert success.status_code == 303
        now = app.state.session_service.repository.get(sid)
        assert now.participants[1].display_name == '复核卡版本乙'
        assert now.character_states['investigator-2'].current_luck == 44


@pytest.mark.parametrize('winner', ['reviewed_setup_card_assigned', 'keeper_live_control'])
def test_opening_and_late_card_from_same_version_cannot_both_win(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, winner: str,
) -> None:
    target = tmp_path / 'opening-card-race.sqlite'
    app = create_app(Settings(db_url=f'sqlite:///{target.as_posix()}', local_llm_enabled=False))
    headers = {'origin': LOCAL_ORIGIN}
    with _network_client(app) as keeper, _network_client(app) as another_tab:
        keeper.get('/app/setup')
        created = keeper.post('/app/setup', data=_setup_payload(), headers=headers, follow_redirects=False)
        assert created.status_code == 303
        sid = created.headers['location'].split('/')[3]
        base = f'/app/sessions/{sid}/keeper'
        assert keeper.get(base + '/setup-cards').status_code == 200
        _copy_cookies(keeper, another_tab)
        repo = app.state.session_service.repository
        before = repo.get(sid)
        source = app.state.knowledge_service.create_manual_investigator(_draft()).source
        form = {'actor_id': 'investigator-1', 'card': f'{source.source_id}.{setup_card_fingerprint(source)}',
                'expected_state_version': str(before.state_version), 'assignment_confirmed': 'true'}
        lifecycle = {'operator_id': before.keeper_id, 'expected_state_version': str(before.state_version),
                     'target_status': 'active'}
        together = Barrier(2)
        advanced = Event()
        save = repo.save

        def race(candidate: SessionState, *, reason: str, expected_version: int, **kwargs: Any) -> None:
            assert expected_version == before.state_version
            together.wait(timeout=8)
            if reason == winner:
                try:
                    save(candidate, reason=reason, expected_version=expected_version, **kwargs)
                finally:
                    advanced.set()
            else:
                assert advanced.wait(timeout=8)
                save(candidate, reason=reason, expected_version=expected_version, **kwargs)

        monkeypatch.setattr(repo, 'save', race)
        with ThreadPoolExecutor(max_workers=2) as pool:
            changed = pool.submit(keeper.post, base + '/setup-cards', data=form, headers=headers, follow_redirects=False)
            started = pool.submit(another_tab.post, base + '/lifecycle', data=lifecycle, headers=headers, follow_redirects=False)
            changed_status, started_status = changed.result(timeout=18).status_code, started.result(timeout=18).status_code
        after = repo.get(sid)
        assert after.state_version == before.state_version + 1
        if winner == 'reviewed_setup_card_assigned':
            assert (changed_status, started_status) == (303, 409)
            assert after.status.value == 'planned' and after.participants[0].imported_character_source_id == source.source_id
        else:
            assert (changed_status, started_status) == (409, 303)
            assert after.status.value == 'active' and after.participants[0].imported_character_source_id is None
        assert after.participants[1] == before.participants[1]


def test_original_seat_with_a_late_card_still_casts_its_own_party_decision(tmp_path: Path) -> None:
    target = tmp_path / 'late-card-party-choice.sqlite'
    app = create_app(Settings(db_url=f'sqlite:///{target.as_posix()}', local_llm_enabled=False))
    headers = {'origin': LOCAL_ORIGIN}
    with _network_client(app) as keeper:
        keeper.headers.update(headers)
        keeper.get('/app/scenarios/new')
        draft = ScenarioAuthoringDraft.model_validate(party_payload())
        created = start_authored(keeper, form_payload(count=4) | draft_form_values(draft),
                              headers=headers, follow_redirects=False)
        assert created.status_code == 303
        sid = created.headers['location'].split('/')[3]
        repository = app.state.session_service.repository
        roles = app.state.session_role_access
        original = repository.get(sid)
        who = 'investigator-2'
        invite = roles.code_for(sid, who)
        source = app.state.knowledge_service.create_manual_investigator(_draft()).source
        path = f'/app/sessions/{sid}/keeper'
        assert keeper.get(path + '/setup-cards').status_code == 200
        assert keeper.post(path + '/setup-cards', data={'actor_id': who,
            'card': f'{source.source_id}.{setup_card_fingerprint(source)}',
            'expected_state_version': str(original.state_version), 'assignment_confirmed': 'true'},
            headers=headers, follow_redirects=False).status_code == 303
        ready = repository.get(sid)
        assert roles.code_for(sid, who) == invite and ready.participants[1].display_name == '沈砚'
        assert keeper.post(path + '/lifecycle', data={'operator_id': ready.keeper_id,
            'expected_state_version': str(ready.state_version), 'target_status': 'active'},
            headers=headers, follow_redirects=False).status_code == 303
        votes = [submit_choice(keeper, sid, f'investigator-{number}', f'第 {number} 席确认我本人登船。')
                 for number in (1, 3, 4)]
        three = repository.get(sid)
        assert agree(keeper, three, votes).status_code == 400
        assert repository.get(sid) == three
        votes.append(submit_choice(keeper, sid, who, '我在原席位签字，同意和队伍乘船离开。'))
        assert agree(keeper, repository.get(sid), votes).status_code == 201
        closing = repository.get(sid)
        assert assess_scenario_conclusion(closing, closing.scenario.conclusions[1]).eligible
        assert conclude(keeper, closing, index=1).status_code == 201
