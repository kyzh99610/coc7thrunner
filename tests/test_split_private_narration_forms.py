from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import build_player_turn_token, inspect_player_turn
from coc_runner.domain.models import BeatConsequence, GrantPrivateNoteConsequence
from coc_runner.domain.scenario_beat_outcome import REMOTE_NARRATION_REBASE_KEY
from coc_runner.main import create_app
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_authored_split_group_decisions import RESULTS, SEATS, send
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_timed_plot import move
from tests.test_split_conflict_private_check_outcomes import split, state
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


ORIGIN = {"origin": LOCAL_ORIGIN}
DRAFT = "我核对值班登记的笔迹，先不告诉远处的同伴。"


def form_tokens(page: str, path: str) -> dict[str, str]:
    form = page.split(f'action="{path}"', 1)[1].split("</form>", 1)[0]
    fields = dict(re.findall(r'name="(expected_(?:state_version|player_turn_token))" value="([^"]+)"', form))
    assert len(fields) == 2 and len(fields["expected_player_turn_token"]) == 24
    return fields


@pytest.mark.parametrize("authored", [True, False])
def test_remote_private_confirmation_does_not_reject_old_text(client: TestClient, authored: bool) -> None:
    sid, sources = split(client)
    paths = [f"/app/sessions/{sid}/investigator/{actor}" for actor in SEATS]
    before = state(client, sid)
    with _network_client(client.app) as other, _network_client(client.app) as witness:
        _join(other, SEATS[0], sid)
        _join(witness, SEATS[2], sid)
        form = form_tokens(other.get(paths[0]).text, paths[0] + "/action")
        options = {} if authored else {"confirmed_beat_id": None, "beat_outcome_confirmed": False}
        result = send(client, before, 1, sources, SEATS[2:], **options)
        assert result.status_code == 201, result.text
        after = state(client, sid)
        assert after.state_version == before.state_version + 1
        stored = after.authoritative_actions[-1].structured_action[REMOTE_NARRATION_REBASE_KEY]
        assert stored == {"actor_ids": SEATS[:2], "discount": 3}
        assert build_player_turn_token(after) != build_player_turn_token(before)
        assert RESULTS[1] not in other.get(paths[0]).text
        seen = witness.get(paths[2]).text
        assert RESULTS[1] in seen and REMOTE_NARRATION_REBASE_KEY not in seen
        stale = other.post(paths[0] + "/action", data=form | {"action_text": DRAFT, "private_action": "true"},
                           headers=ORIGIN, follow_redirects=False)
        assert stale.status_code == 303
        repeat = other.post(paths[0] + "/action", data=form | {"action_text": DRAFT, "private_action": "true"},
                            headers=ORIGIN, follow_redirects=False)
        assert repeat.status_code == 409
        (saved,) = inspect_player_turn(state(client, sid)).source_actions
        assert saved.text == DRAFT and saved.visible_to == [SEATS[0]]


def test_old_skill_form_rebases_on_the_same_declaration_after_reload(client: TestClient) -> None:
    sid, sources = split(client)
    own = submit_choice(client, sid, SEATS[0], "我仔细查看名册上的批注。")
    workspace = f"/app/sessions/{sid}/investigator/{SEATS[0]}"
    path = workspace + "/skill-check"
    with _network_client(client.app) as player:
        _join(player, SEATS[0], sid)
        form = form_tokens(player.get(workspace).text, path)
    before = state(client, sid)
    assert send(client, before, 1, sources, SEATS[2:]).status_code == 201
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as reopened:
        with _network_client(reopened.app) as player:
            _join(player, SEATS[0], sid)
            rolled = player.post(path, data=form | {"skill_name": "侦查"}, headers=ORIGIN, follow_redirects=False)
            assert rolled.status_code == 303 and "rule-check-recorded" in rolled.headers["location"]
        saved = inspect_player_turn(state(reopened, sid))
        assert saved.rule_check_source_ids == (own,)


@pytest.mark.parametrize("change", ["public_consequence", "own_move", "rollback", "wrong_actor_token"])
def test_rebase_does_not_accept_forms_across_real_changes_or_for_another_seat(client: TestClient, change: str) -> None:
    sid, sources = split(client)
    workspace = f"/app/sessions/{sid}/investigator/{SEATS[0]}"
    other_workspace = f"/app/sessions/{sid}/investigator/{SEATS[1]}"
    before = state(client, sid)
    with _network_client(client.app) as player:
        _join(player, SEATS[0], sid)
        original = form_tokens(player.get(workspace).text, workspace + "/action")
        if change == "public_consequence":
            sent = send(client, before, 1, sources, [], visibility_scope="public",
                        confirmed_beat_id=None, beat_outcome_confirmed=False)
            assert sent.status_code == 201
            assert REMOTE_NARRATION_REBASE_KEY not in state(client, sid).authoritative_actions[-1].structured_action
        else:
            assert send(client, before, 1, sources, SEATS[2:]).status_code == 201
            after = state(client, sid)
            if change == "own_move":
                move(client, after, SEATS[0], 1)
            elif change == "rollback":
                restored = client.post(f"/sessions/{sid}/rollback", json={"operator_id": before.keeper_id,
                                       "target_version": before.state_version})
                assert restored.status_code == 200, restored.text
            elif change == "wrong_actor_token":
                with _network_client(client.app) as peer:
                    _join(peer, SEATS[1], sid)
                    other = form_tokens(peer.get(other_workspace).text, other_workspace + "/action")
                original["expected_player_turn_token"] = other["expected_player_turn_token"]
        current = state(client, sid)
        stale = player.post(workspace + "/action", data=original | {"action_text": DRAFT, "private_action": "true"},
                            headers=ORIGIN, follow_redirects=False)
        assert stale.status_code == 409 and DRAFT in stale.text
        assert state(client, sid) == current


def test_hidden_result_with_a_real_effect_is_not_discounted(client: TestClient) -> None:
    sid, sources = split(client)
    before = state(client, sid)
    scene_outcome_id = before.scenario.conclusions[0].required_completed_beat_ids[1]
    beat = next(beat for beat in before.scenario.beats if beat.beat_id == scene_outcome_id)
    beat.consequences.append(BeatConsequence(grant_private_notes=[
        GrantPrivateNoteConsequence(actor_id=SEATS[2], note="只向原小组授予的背景记录。"),
    ]))
    before.state_version += 1
    client.app.state.session_service.repository.save(before, expected_version=before.state_version - 1,
                                                     reason="synthetic_extra_outcome_effect")
    workspace = f"/app/sessions/{sid}/investigator/{SEATS[0]}"
    with _network_client(client.app) as player:
        _join(player, SEATS[0], sid)
        old = form_tokens(player.get(workspace).text, workspace + "/action")
        result = send(client, state(client, sid), 1, sources, SEATS[2:])
        assert result.status_code == 201, result.text
        current = state(client, sid)
        assert current.authoritative_actions[-1].applied_effects
        assert REMOTE_NARRATION_REBASE_KEY not in current.authoritative_actions[-1].structured_action
        stale = player.post(workspace + "/action", data=old | {"action_text": DRAFT}, headers=ORIGIN)
        assert stale.status_code == 409 and state(client, sid) == current


@pytest.mark.parametrize("route", ["manual-action", "player-action"])
def test_custom_actions_cannot_supply_a_remote_turn_discount(client: TestClient, route: str) -> None:
    sid, _ = split(client)
    current = state(client, sid)
    attempted = client.post(f"/sessions/{sid}/{route}", json={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version,
        "actor_id": current.keeper_id if route == "manual-action" else SEATS[0], "actor_type": "keeper",
        "visibility_scope": "kp_only", "action_text": DRAFT,
        "structured_action": {"type": "free_text_action", REMOTE_NARRATION_REBASE_KEY: {
            "actor_ids": SEATS, "discount": 3,
        }},
    })
    assert attempted.status_code == 400 and "这项内容由系统生成" in attempted.text
    assert state(client, sid) == current
