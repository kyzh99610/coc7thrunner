from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import ScenarioScaffold, SessionState
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.domain.scenario_beat_outcome import KEEPER_CONFIRMED_BEAT_KEY, PLAYER_DECLARATION_ROLE_PROOF
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion
from coc_runner.main import create_app
from tests.test_authored_alternative_outcome_routes import start
from tests.test_authored_ending_exclusions import submit_choice, tide_payload
from tests.test_authored_keeper_outcome import record
from tests.test_authored_npc_schedule import state
from tests.test_authored_timed_plot_ending import conclude
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_timed_plot import move
from tests.test_long_scenario_authoring import EditorForm
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def payload() -> dict[str, Any]:
    data = tide_payload()
    data['keeper_outcomes'][-1].pop('requires_player_declaration')
    data['keeper_outcomes'][-1].update(title='全队决定搭最后一班船', requires_all_player_declarations=True)
    return data


def agree(client: TestClient, snapshot: SessionState, sources: list[str], **changes: Any) -> Response:
    seats = [p.actor_id for p in snapshot.participants]
    audience = (dict(visibility_scope='shared_subset', recipient_actor_id=None, recipient_actor_ids=seats,
                     audience_expansion_confirmed=True) if len(seats) > 1 else
                dict(visibility_scope='investigator_private', recipient_actor_id=seats[0], recipient_actor_ids=[],
                     audience_expansion_confirmed=False))
    return record(client, snapshot, **(dict(
        confirmed_beat_id=f'{snapshot.scenario.scenario_id}.outcome.16', source_player_action_ids=sources,
        narration_text='Keeper 核对了每个人的决定，队伍开始登船。',
    ) | audience | changes))


@pytest.mark.parametrize('mixed', [
    {'requires_player_declaration': True}, {'personal_ending_group': '私人去留'}, {'reporter_npc': 1},
    {'requires_all_player_declarations': 'true'},
])
def test_party_decision_rejects_conflicting_or_invalid_authoring_modes(mixed: dict[str, object]) -> None:
    data = payload()
    data['keeper_outcomes'][-1].update(mixed)
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(data)


def test_party_decision_round_trips_as_an_opt_in_private_setting(client: TestClient) -> None:
    draft = ScenarioAuthoringDraft.model_validate(payload())
    field = 'result_16_requires_all_player_declarations'
    assert draft_form_values(draft)[field] == 'true'
    with pytest.raises(ValueError, match='玩家声明选项无效'):
        parse_draft(draft_form_values(draft) | {field: 'yes'})
    compiled = draft.compile('a' * 32)
    assert export_authored_draft(ScenarioScaffold.model_validate_json(compiled.model_dump_json())) == draft
    assert 'requires_all_player_declarations' not in ScenarioAuthoringDraft.model_validate(tide_payload()).portable_json()
    result = client.post('/app/scenarios/import', files={'scenario_file': ('case.json', draft.portable_json(), 'application/json')})
    assert result.status_code == 200 and '每名真人调查员须亲自声明' in result.text
    saved = client.post('/app/scenarios/workcopies/save', data=EditorForm(result.text).values)
    assert saved.status_code == 200 and parse_draft(EditorForm(saved.text).values) == draft
    assert client.app.state.session_service.repository.list_sessions() == []


def test_split_party_cannot_end_the_case_as_a_unanimous_retreat(client: TestClient) -> None:
    sid = start(client, data=payload(), count=2)
    one = submit_choice(client, sid, 'investigator-1', '我要搭末班船离岛，不替其他人决定。')
    two = submit_choice(client, sid, 'investigator-2', '我拒绝撤离，要留在岛上继续找人。')
    pending = state(client, sid)
    assert agree(client, pending, [one]).status_code == 400
    assert state(client, sid) == pending
    private_departure = agree(client, pending, [one], confirmed_beat_id=None, beat_outcome_confirmed=False,
                              visibility_scope='investigator_private', recipient_actor_id='investigator-1',
                              recipient_actor_ids=[], audience_expansion_confirmed=False,
                              narration_text='你个人决定离岛；这不结束其他人的调查。')
    assert private_departure.status_code == 201, private_departure.text
    split = state(client, sid)
    assert inspect_player_turn(split).source_action_ids == (two,)
    assert '等待所有真人调查员到场并声明（1/2）' in client.get(f'/app/sessions/{sid}/keeper').text
    assert agree(client, split, [one, two]).status_code == 400  # An already resolved declaration cannot be reused.
    staying = agree(client, split, [two], confirmed_beat_id=None, beat_outcome_confirmed=False,
                    visibility_scope='investigator_private', recipient_actor_id='investigator-2', recipient_actor_ids=[],
                    audience_expansion_confirmed=False, narration_text='你留下来，可以继续行动。')
    assert staying.status_code == 201
    still_open = state(client, sid)
    ending = still_open.scenario.conclusions[1]
    whole_page = client.get(f'/app/sessions/{sid}/keeper').text
    departure_card = whole_page.split(f'name="conclusion_id" value="{ending.conclusion_id}"', 1)[1].split('</form>', 1)[0]
    assert '缺少全队共同声明' in departure_card and 'name="override_confirmed"' not in departure_card
    assert 'type="submit" disabled>确认此结局' in departure_card
    refused = conclude(client, still_open, index=1, override_confirmed=True, override_reason='第一位调查员说要离开。')
    assert refused.status_code == 400 and '不能用 Keeper override 代签' in refused.text
    assert state(client, sid) == still_open
    assert still_open.status.value == 'active' and still_open.scenario_resolution is None


def test_alternative_route_only_blocks_override_if_every_route_requires_unconfirmed_agreement(client: TestClient) -> None:
    data = payload()
    data['endings'][1].update(required_outcomes=[], alternative_outcome_routes=[[16], [12]])
    ordinary_route = state(client, start(client, data=data, count=2))
    assert not assess_scenario_conclusion(ordinary_route, ordinary_route.scenario.conclusions[1]).missing_required_player_consensus
    outcome = next(outcome for outcome in data['keeper_outcomes'] if outcome['key'] == 12)
    outcome['requires_all_player_declarations'] = True
    unanimous_routes = state(client, start(client, data=data, count=2))
    assert assess_scenario_conclusion(unanimous_routes, unanimous_routes.scenario.conclusions[1]).missing_required_player_consensus


@pytest.mark.parametrize('count', [1, 4])
def test_entire_party_can_leave_only_on_current_independent_declarations(client: TestClient, count: int) -> None:
    sid = start(client, data=payload(), count=count)
    if count == 4:
        move(client, state(client, sid), 'investigator-4', 1)
        away = submit_choice(client, sid, 'investigator-4', '我在另一个地点，还没到码头。')
    actors = [f'investigator-{n}' for n in range(1, count + 1)]
    sources = [submit_choice(client, sid, actor, f'第 {i} 席同意搭船离岛。')
               for i, actor in enumerate(actors, 1) if count == 1 or i != 4]
    if count == 4:
        before = state(client, sid)
        assert agree(client, before, sources + [away]).status_code == 400
        assert state(client, sid) == before
        assert agree(client, before, [away], confirmed_beat_id=None, beat_outcome_confirmed=False,
                     visibility_scope='investigator_private', recipient_actor_id=actors[-1], recipient_actor_ids=[],
                     audience_expansion_confirmed=False, narration_text='确认你仍在另一地点。').status_code == 201
        move(client, state(client, sid), actors[-1], 0)
        sources.append(submit_choice(client, sid, actors[-1], '第 4 席同意搭船离岛。'))
    pending = state(client, sid)
    with _network_client(client.app) as player:
        _join(player, actors[0], sid)
        denied = player.post(f'/sessions/{sid}/keeper/narration', json={}, headers={'origin': LOCAL_ORIGIN})
        assert denied.status_code == 403
    accepted = agree(client, pending, sources)
    assert accepted.status_code == 201, accepted.text
    ready = state(client, sid)
    assert agree(client, pending, sources).status_code in {400, 409}
    assert state(client, sid) == ready
    ending = ready.scenario.conclusions[1]
    assert assess_scenario_conclusion(ready, ending).eligible
    for invalid in ([], [sources[0]] * 2, ['source-not-in-history']):
        edited = ready.model_copy(deep=True)
        (keeper_action,) = [action for action in edited.authoritative_actions if KEEPER_CONFIRMED_BEAT_KEY in action.structured_action]
        keeper_action.structured_action['source_player_action_ids'] = invalid
        assert assess_scenario_conclusion(edited, ending).missing_required_player_consensus
    changed = ready.model_copy(deep=True)
    for item in changed.authoritative_actions:
        if item.action_id == sources[0]:
            item.structured_action.pop(PLAYER_DECLARATION_ROLE_PROOF)
    assert assess_scenario_conclusion(changed, ending).missing_required_player_consensus
    undone = ready.model_copy(deep=True)
    undone.authoritative_actions[-1].invalidated_by_rollback_version = undone.state_version + 1
    assert assess_scenario_conclusion(undone, ending).missing_required_player_consensus
    assert conclude(client, ready, index=1).status_code == 201
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as reopened:
        final = state(reopened, sid)
        assert final.scenario_resolution is not None and final.scenario_resolution.eligibility_met
        assert assess_scenario_conclusion(final, ending).eligible
        public = reopened.app.state.session_service.export_readable_session_record(sid).model_dump_json()
        assert '第 1 席同意搭船离岛' not in public and 'requires_all_player_declarations' not in public
