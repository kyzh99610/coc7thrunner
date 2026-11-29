from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from threading import Barrier, Lock

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.config import Settings
from coc_runner.domain.models import ReviewDraftRequest, ReviewDraftResponse
from coc_runner.main import create_app
from tests.test_authored_npc_schedule import state
from tests.test_fog_harbor_opening_routes import EXTERIOR, INN, _move
from tests.test_keeper_supervised_scene_transition import _use_next_d100_roll
from tests.test_paused_turn_reentry import _role, isolated_db
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


@pytest.mark.parametrize('split_party', [False, True], ids=['private', 'same-location-group'])
def test_four_seats_rebuild_stale_offline_draft_without_publishing(
    isolated_db: Path, split_party: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = create_app(Settings(db_url=f'sqlite:///{isolated_db.as_posix()}', local_llm_enabled=False))
    actors = [f'investigator-{i}' for i in range(1, 5)]
    audience = actors[:2] if split_party else actors[:1]
    with _network_client(app) as keeper, ExitStack() as roles:
        keeper.headers['origin'] = LOCAL_ORIGIN
        assert keeper.get('/app/setup').status_code == 200
        created = keeper.post('/app/setup', data={'keeper_name': '四席复桌主持人',
            'scenario_template': 'fog_harbor_bells' if split_party else 'whispering_guesthouse',
            **{f'investigator_{i}_name': f'调查员 {i}' for i in range(1, 5)}}, follow_redirects=False)
        assert created.status_code == 303
        sid = created.headers['location'].split('/')[3]
        path = f'/app/sessions/{sid}/keeper'
        assert keeper.get(path).status_code == 200
        version = state(keeper, sid)
        assert keeper.post(path + '/lifecycle', data={'operator_id': version.keeper_id,
            'expected_state_version': version.state_version, 'target_status': 'active'}, follow_redirects=False).status_code == 303
        assert state(keeper, sid).status.value == 'active'
        if split_party:
            assert _move(keeper, sid, version.keeper_id, actors[:2], INN).status_code == 303
            assert _move(keeper, sid, version.keeper_id, actors[2:], EXTERIOR).status_code == 303
        draft = None
        paths = []
        for i in range(1, 5):
            role = f'investigator-{i}'
            investigator = roles.enter_context(_network_client(app))
            play = _role(investigator, sid, role, app.state.session_role_access.code_for(sid, role))
            paths.append((investigator, play))
            declared = investigator.post(play + '/action', data={
                'expected_state_version': state(keeper, sid).state_version, 'action_text': f'独立私密行动 {i}',
                'private_action': 'false' if split_party else 'true'}, follow_redirects=False)
            assert declared.status_code == 303 and 'action-submitted' in declared.headers['location'], declared.headers
            if i == 1:
                _use_next_d100_roll(keeper, 95)
                rolled = investigator.post(play + '/skill-check', data={
                    'expected_state_version': state(keeper, sid).state_version,
                    'skill_name': '侦查', 'dice_modifier': 'normal',
                }, follow_redirects=False)
                assert rolled.status_code == 303 and 'rule-check-recorded' in rolled.headers['location']
                current = state(keeper, sid)
                source, = inspect_player_turn(current).source_actions
                prepared = keeper.post(path + '/offline-turn-draft', data={'operator_id': current.keeper_id,
                    'expected_state_version': current.state_version, 'source_player_action_id': source.action_id,
                    'prepare_confirmed': 'true'}, follow_redirects=False)
                assert prepared.status_code == 303
                fresh = state(keeper, sid)
                draft, = fresh.draft_actions
                fresh_path = f'/app/sessions/{sid}/draft-actions/{draft.draft_id}/review'
                unavailable = keeper.post(fresh_path, data={
                    'reviewer_id': fresh.keeper_id, 'expected_state_version': fresh.state_version,
                    'decision': 'refresh-offline', 'final_text': '草稿尚未过期',
                    'keep_review_draft': 'true', 'review_context_confirmed': 'true',
                }, follow_redirects=False)
                assert unavailable.status_code == 409 and state(keeper, sid) == fresh
        assert draft is not None
        if split_party:
            current = state(keeper, sid)
            focused = keeper.post(path + '/scene-focus', data={
                'operator_id': current.keeper_id, 'expected_state_version': current.state_version,
                'actor_id': actors[2], 'focus_confirmed': 'true',
            }, follow_redirects=False)
            assert focused.status_code == 303 and state(keeper, sid).current_scene.scene_id == EXTERIOR
        before = state(keeper, sid)
        review = f'/app/sessions/{sid}/draft-actions/{draft.draft_id}/review'
        body = {
            'reviewer_id': before.keeper_id, 'expected_state_version': before.state_version,
            'decision': 'edit', 'final_text': '你只看见柜底几道旧刻痕；还无法确定来历。 <私人标记>',
            'editor_notes': '不向玩家送出审查备注', 'keep_review_draft': 'true', 'review_context_confirmed': 'true'}
        edited = keeper.post(review, data=body, follow_redirects=False)
        assert len(inspect_player_turn(before).source_actions) == 4
        assert edited.status_code == 409 and state(keeper, sid) == before
        assert '保留文字，重建离线草稿' in edited.text
        rebuild = body | {'decision': 'refresh-offline'}
        peer = paths[1][0].post(review, data=rebuild, follow_redirects=False)
        assert peer.status_code == 403 and '私人标记' not in peer.text
        assert keeper.post(review, data=rebuild | {'review_context_confirmed': ''}).status_code == 400
        assert keeper.post(review, data=rebuild | {'expected_state_version': before.state_version - 1}).status_code == 409
        assert state(keeper, sid) == before
        for target in ('paused', 'active'):
            at = state(keeper, sid)
            assert keeper.post(path + '/lifecycle', data={'operator_id': at.keeper_id,
                'expected_state_version': at.state_version, 'target_status': target}, follow_redirects=False).status_code == 303
            if target == 'paused':
                paused = state(keeper, sid)
                assert '保留文字，重建离线草稿' not in keeper.get(path).text
                blocked = keeper.post(review, data=rebuild | {'expected_state_version': paused.state_version})
                assert blocked.status_code == 409 and state(keeper, sid) == paused
        before = state(keeper, sid)
        rebuild['expected_state_version'] = before.state_version
        repeat_keeper = roles.enter_context(_network_client(app))
        assert _role(repeat_keeper, sid, 'keeper', app.state.session_role_access.code_for(sid, 'keeper')) == path
        sessions = app.state.session_service
        commit_review = sessions.review_draft_action
        validated, writing = Barrier(2, timeout=8), Lock()

        def interleave_same_version(session_id: str, draft_id: str, decision: ReviewDraftRequest) -> ReviewDraftResponse:
            # Make both requests pass initial checks before one replaces the old draft.
            validated.wait()
            with writing:
                return commit_review(session_id, draft_id, decision)

        def refresh_from_tab(tab: TestClient) -> Response:
            return tab.post(review, data=rebuild, follow_redirects=False)

        with monkeypatch.context() as race:
            race.setattr(sessions, 'review_draft_action', interleave_same_version)
            with ThreadPoolExecutor(max_workers=2) as tabs:
                responses = list(tabs.map(refresh_from_tab, (keeper, repeat_keeper)))
        assert sorted(item.status_code for item in responses) == [200, 409]
        assert '桌面已变化' in next(item for item in responses if item.status_code == 409).text
        response = next(item for item in responses if item.status_code == 200)
        assert response.status_code == 200, response.text[0:220]
        current = state(keeper, sid)
        old, replacement = current.draft_actions
        assert current.state_version == before.state_version + 1 and old.review_status.value == 'regenerated'
        assert replacement.review_status.value == 'pending' and replacement.supersedes_draft_id == old.draft_id
        assert replacement.structured_action == old.structured_action and replacement.visible_to == audience
        assert replacement.visibility_scope.value == ('shared_subset' if split_party else 'investigator_private')
        assert '95/' in replacement.draft_text and '失败' in replacement.draft_text
        assert len(inspect_player_turn(current).rule_check_receipts) == 1
        assert current.authoritative_actions == before.authoritative_actions and current.reviewed_actions == before.reviewed_actions
        assert '私人标记' not in current.model_dump_json() and '审查备注' not in current.model_dump_json()
        assert '填回原声明的新草稿' in response.text and '&lt;私人标记&gt;' in response.text
        assert response.headers['cache-control'] == 'no-store' and f'data-draft-id="{replacement.draft_id}"' in response.text
        assert keeper.post(review, data=rebuild, follow_redirects=False).status_code == 409
        assert state(keeper, sid) == current
        final = body | {'expected_state_version': current.state_version}
        new_review = f'/app/sessions/{sid}/draft-actions/{replacement.draft_id}/review'
        applied = keeper.post(new_review, data=final, follow_redirects=False)
        assert applied.status_code == 303, applied.status_code
        after = state(keeper, sid)
        assert after.current_scene == before.current_scene and after.investigator_scenes == before.investigator_scenes
        assert [action.actor_id for action in inspect_player_turn(after).source_actions] == ['investigator-2', 'investigator-3', 'investigator-4']
        for index, (investigator, play) in enumerate(paths):
            recap = investigator.get(play + '/recap')
            assert recap.status_code == 200 and ('私人标记' in recap.text) == (actors[index] in audience)
            assert '审查备注' not in recap.text
