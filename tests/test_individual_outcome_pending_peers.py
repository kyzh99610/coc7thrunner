from __future__ import annotations

from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import KeeperCheckPromptCancelRequest, KeeperCheckPromptRequest, SessionState
from tests.test_authored_alternative_outcome_routes import confirm, start
from tests.test_authored_ending_exclusions import CHOICE_TEXT, submit_choice, tide_payload
from tests.test_authored_keeper_outcome import record
from tests.test_authored_npc_schedule import state
from tests.test_authored_timed_plot_ending import conclude, discover_clue
from tests.test_fog_harbor_multi_investigator_round import _submit
from tests.test_fog_harbor_opening_routes import _source


ANSWER = 'Keeper 确认第二位调查员亲自作出了自己的选择。'


def test_individual_outcome_keeps_other_same_site_declarations_open(client: TestClient) -> None:
    sid = start(client, data=tide_payload(), count=4)
    discover_clue(client, sid)
    confirm(client, state(client, sid), 3)
    confirm(client, state(client, sid), 12)
    initial = state(client, sid)
    outcome, = initial.scenario.conclusions[0].excluded_keeper_outcome_ids
    actor, peer, legacy = 'investigator-2', 'investigator-3', 'investigator-4'
    selected = submit_choice(client, sid, actor, CHOICE_TEXT)
    other = submit_choice(client, sid, peer, '我留在原地照看同伴，尚未作最后选择。')
    _submit(client, sid, legacy, '我核对还剩下哪些行李。')
    unauthenticated = _source(client, sid, legacy)
    before = state(client, sid)
    assert len({investigator_scene(before, who).scene_id for who in (actor, peer, legacy)}) == 1

    def choose(current: SessionState, sources: list[str], *, recipient: str = actor) -> Response:
        return record(client, current, confirmed_beat_id=outcome, source_player_action_ids=sources,
                      visibility_scope='investigator_private', recipient_actor_id=recipient, recipient_actor_ids=[],
                      narration_text=ANSWER)

    unsupported = choose(before, [selected, other])
    assert unsupported.status_code in {400, 422} and state(client, sid) == before
    assert choose(before, [unauthenticated], recipient=legacy).status_code == 400
    assert state(client, sid) == before

    service = client.app.state.session_service
    check = service.request_investigator_check(sid, KeeperCheckPromptRequest(
        operator_id=before.keeper_id, target_actor_id=actor, expected_state_version=before.state_version,
        source_player_action_id=selected, check_kind='skill', check_name='侦查',
    ))
    waiting = state(client, sid)
    assert choose(waiting, [selected]).status_code == 409 and state(client, sid) == waiting
    service.cancel_investigator_check(sid, check.action_id, KeeperCheckPromptCancelRequest(
        operator_id=waiting.keeper_id, expected_state_version=waiting.state_version,
    ))
    ready = state(client, sid)
    assert '现场确认只裁定选中的一条；同场其他声明仍待处理' in client.get(f'/app/sessions/{sid}/keeper').text
    kept = choose(ready, [selected])
    assert kept.status_code == 201, kept.text
    after = state(client, sid)
    assert inspect_player_turn(after).source_action_ids == (other, unauthenticated)
    assert after.current_scene == before.current_scene and after.investigator_scenes == before.investigator_scenes
    assert after.character_states == before.character_states and after.scenario_resolution is None
    assert after.authoritative_actions[-1].visible_to == [actor]
    assert conclude(client, after, 1).status_code == 409 and state(client, sid) == after
    for viewer in (actor, peer, legacy):
        recap = client.get(f'/app/sessions/{sid}/investigator/{viewer}/recap').text
        assert (ANSWER in recap) is (viewer == actor)
