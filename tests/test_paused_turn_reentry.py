from __future__ import annotations

from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.config import Settings
from coc_runner.domain.draft_review_context import draft_context_version_drift
from coc_runner.domain.models import SessionState
from coc_runner.main import create_app
from tests.test_session_import import KEEPER_ID
from tests.helpers import can_act, enqueue_ai_draft, part, start_guesthouse
from tests.test_authored_npc_schedule import state
from tests.test_keeper_supervised_scene_transition import _use_next_d100_roll
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


OWNER = '我私下核对柜子里的旧记号 <只给主持人看>'
PEER = '这条分队证词当前只给第二位调查员'
FINAL = '你核对了柜上的刻痕，词尾的部分仍然看不清。'
ROLES = ('keeper', 'investigator-1', 'investigator-2', 'investigator-3')
START_ID = '0' * 30 + '17'


def _role(client: TestClient, sid: str, role: str, code: str) -> str:
    client.headers['origin'] = LOCAL_ORIGIN
    assert client.get('/app/sessions').status_code == 200
    reply = client.post('/app/join', data={'code':code}, follow_redirects=False)
    path = f'/app/sessions/{sid}/' + ('keeper' if role == 'keeper' else f'investigator/{role}')
    assert reply.status_code == 303 and reply.headers['location'] == path
    assert client.get(path).status_code == 200
    return path


def _prepare_paused_case(
    settings: Settings, template: str, *, start_request_id: str = '',
) -> tuple[str, str, dict[str, str], SessionState]:
    first = create_app(settings)
    with _network_client(first) as keeper, ExitStack() as guests:
        keeper.headers['origin'] = LOCAL_ORIGIN
        assert keeper.get('/app/setup').status_code == 200
        created = keeper.post('/app/setup', follow_redirects=False, data={
            'keeper_name':'隔离复桌主持人','scenario_template':template,
            **({'start_request_id': start_request_id} if start_request_id else {}),
            **{f'investigator_{i}_name':f'复桌调查员 {i}' for i in range(1,4)},
        })
        assert created.status_code == 303
        sid = created.headers['location'].split('/')[3]
        base = f'/app/sessions/{sid}'
        assert keeper.get(base+'/keeper').status_code == 200
        current = state(keeper,sid)
        assert keeper.post(base+'/keeper/lifecycle', data={
            'operator_id':current.keeper_id,'expected_state_version':current.state_version,'target_status':'active',
        },follow_redirects=False).status_code == 303
        role_access = first.state.session_role_access
        codes = {role: role_access.code_for(sid,role) for role in ROLES}
        for role, text in zip(ROLES[1:3],(OWNER,PEER),strict=True):
            actor = _network_client(first)
            guests.callback(actor.close)
            path = _role(actor,sid,role,codes[role])
            response = actor.post(path+'/action',follow_redirects=False,data={
                'expected_state_version':state(keeper,sid).state_version,'action_text':text,'private_action':'true',
            })
            assert response.status_code == 303
            target = next(source for source in inspect_player_turn(state(keeper,sid)).source_actions if source.actor_id == role)
            if role == 'investigator-1':
                _use_next_d100_roll(keeper,17)
                check = actor.post(path+'/skill-check',data={
                    'expected_state_version':state(keeper,sid).state_version,'skill_name':'侦查','dice_modifier':'normal',
                },follow_redirects=False)
                assert check.status_code == 303
                current = state(keeper,sid)
                prepared = keeper.post(base+'/keeper/offline-turn-draft', data={
                    'operator_id':current.keeper_id,'expected_state_version':current.state_version,
                    f'resolve_player_action__{target.action_id}':'true',
                },follow_redirects=False)
                assert prepared.status_code == 303
                pending_id = state(keeper,sid).draft_actions[-1].draft_id
            else:
                current = state(keeper,sid)
                prompt = keeper.post(base+'/keeper/check-prompts', data={
                    'operator_id':current.keeper_id,'expected_state_version':current.state_version,
                    'target_actor_id':role,'source_player_action_id':target.action_id,'check_selection':'skill:侦查',
                },follow_redirects=False)
                assert prompt.status_code == 303
        current = state(keeper,sid)
        assert keeper.post(base+'/keeper/lifecycle', data={
            'operator_id':current.keeper_id,'expected_state_version':current.state_version,'target_status':'paused',
        },follow_redirects=False).status_code == 303
        before = state(keeper,sid)
    return sid,pending_id,codes,before


@pytest.mark.parametrize('template', ['whispering_guesthouse', 'fog_harbor_bells'])
def test_paused_reentry_preserves_only_own_pending_work(isolated_db: Path, template: str) -> None:
    settings = Settings(db_url='sqlite:///' + isolated_db.as_posix(), local_llm_enabled=False)
    sid,pending_id,codes,before = _prepare_paused_case(settings,template,start_request_id=START_ID)
    assert sid == f'session-web-{START_ID}'
    base = f'/app/sessions/{sid}'
    rebooted = create_app(settings)
    with _network_client(rebooted) as keeper, ExitStack() as guests:
        live = _role(keeper,sid,'keeper',codes['keeper'])
        assert '本局暂停中' in part(keeper.get(live).text, 'keeper-next-step')
        pages: dict[str, tuple[TestClient,str]] = {}
        for role in ROLES[1:]:
            who = _network_client(rebooted)
            guests.callback(who.close)
            pages[role] = who,_role(who,sid,role,codes[role])
        for role, (who, path) in pages.items():
            page = who.get(path).text
            turn = part(page, 'investigator-turn-status')
            assert '本局暂停中' in turn and not can_act(page)
            assert f'href="{path}/recap"' in page
            assert re.search(r'\b17\s*/', turn) is None
            if role == 'investigator-1':
                assert OWNER in turn and OWNER not in page and PEER not in page
                assert '主持人正在写结果' in turn and '掷骰结果已经记下' in turn
            elif role == 'investigator-2':
                assert PEER in turn and '还有一次检定没掷' in turn
                assert '我私下核对柜子里的旧记号' not in page and '主持人正在写结果' not in turn
            else:
                assert PEER not in page and '我私下核对柜子里的旧记号' not in page
                assert '你的行动已经交给主持人' not in turn
        assert state(keeper,sid) == before

        assert keeper.post(live+'/lifecycle', data={
            'operator_id':before.keeper_id,'expected_state_version':before.state_version,'target_status':'active',
        },follow_redirects=False).status_code == 303
        after = state(keeper,sid)
        assert after.authoritative_actions == before.authoritative_actions and after.draft_actions == before.draft_actions
        assert pending_id in keeper.get(live).text
        review_path = base+f'/draft-actions/{pending_id}/review'
        review_form = {
            'reviewer_id':after.keeper_id,'expected_state_version':after.state_version,'decision':'edit',
            'final_text':FINAL,
        }
        stale = keeper.post(review_path, data=review_form | {'expected_state_version':before.state_version}, follow_redirects=False)
        assert stale.status_code == 409 and state(keeper,sid) == after
        review = keeper.post(review_path,data=review_form,follow_redirects=False)
        assert review.status_code == 303
        finished = state(keeper,sid)
        pending = inspect_player_turn(finished)
        assert pending.submitted_actor_ids == ('investigator-2',)
        assert len(pending.rule_check_receipts) == 0
        assert finished.reviewed_actions[-1].final_text == FINAL
        for role,(who,path) in pages.items():
            recall = who.get(path+'/recap')
            assert recall.status_code == 200 and (FINAL in recall.text) == (role == 'investigator-1')


@pytest.mark.parametrize('change_table', [False, True])
def test_pause_resume_preserves_fresh_ai_context_but_never_hides_a_real_change(client: TestClient, change_table: bool) -> None:
    sid = start_guesthouse(client)
    started = client.post(f'/app/sessions/{sid}/keeper/lifecycle', data={
        'operator_id':KEEPER_ID,'expected_state_version':state(client,sid).state_version,'target_status':'active',
    },follow_redirects=False)
    assert started.status_code == 303
    draft_id = enqueue_ai_draft(client, sid)
    original = state(client,sid).state_version
    for target in ('paused','active','paused','active'):
        changed = client.post(f'/app/sessions/{sid}/keeper/lifecycle', data={
            'operator_id':KEEPER_ID,'expected_state_version':state(client,sid).state_version,'target_status':target,
        },follow_redirects=False)
        assert changed.status_code == 303
        if target == 'paused':
            paused = state(client,sid)
            rejected = client.post(f'/sessions/{sid}/draft-actions/{draft_id}/review',json={
                'reviewer_id':KEEPER_ID,'expected_state_version':paused.state_version,'decision':'approve',
            })
            assert rejected.status_code in {400,409} and state(client,sid) == paused
    resumed = state(client,sid)
    assert resumed.state_version == original+4 and draft_context_version_drift(resumed, original) == 0

    # A missing/foreign audit-timeline pair must not erase a gameplay write from the version count.
    absent_event = resumed.model_copy(deep=True)
    absent_event.timeline.pop()
    assert draft_context_version_drift(absent_event, original) == 2
    foreign_audit = resumed.model_copy(deep=True)
    foreign_audit.audit_log[-1].subject_id = 'former-campaign'
    assert draft_context_version_drift(foreign_audit, original) == 2
    no_stamp = resumed.model_copy(deep=True)
    no_stamp.audit_log[-1].details.pop('saved_at_version')
    no_stamp.timeline[-1].structured_payload.pop('saved_at_version')
    assert draft_context_version_drift(no_stamp, original) == 2

    if change_table:
        result = client.post(f'/sessions/{sid}/keeper/world-time/initialize', json={
            'operator_id':KEEPER_ID,'expected_state_version':resumed.state_version,'game_day':2,'hour':21,'minute':30,
            'reason':'主持人核对后确认现在已到第二天夜晚。','time_position_confirmed':True,
        })
        assert result.status_code == 201
    current = state(client,sid)
    page = client.get(f'/app/sessions/{sid}/keeper').text
    assert ('写这份草稿之后又有了变化' in page) is change_table
    resolved = client.post(f'/sessions/{sid}/draft-actions/{draft_id}/review', json={
        'reviewer_id':KEEPER_ID,'expected_state_version':current.state_version,'decision':'approve',
    })
    if change_table:
        assert resolved.status_code == 409 and resolved.json()['detail']['code'] == 'stale_ai_provenance'
        assert state(client,sid) == current
    else:
        assert resolved.status_code == 200 and resolved.json()['authoritative_action']['draft_id'] == draft_id


@pytest.fixture
def isolated_db() -> Iterator[Path]:
    artifacts = Path(__file__).resolve().parents[1] / 'test-artifacts'
    artifacts.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix='paused-turn-reentry-', dir=artifacts, ignore_cleanup_errors=True) as directory:
        yield Path(directory) / 'campaigns.sqlite'
