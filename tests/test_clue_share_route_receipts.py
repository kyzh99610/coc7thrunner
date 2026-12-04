from __future__ import annotations

from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.routes.scenario_authoring import draft_form_values
from coc_runner.application.clue_share_workflow import pending_clue_share_requests
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_discovery_routes import clue_share_route_recipients
from tests.conftest import client as client
from tests.test_authored_alternative_clue_routes import route_payload
from tests.test_authored_opening_time import activate
from tests.test_fog_harbor_multi_investigator_round import _submit
from tests.test_fog_harbor_opening_routes import _move, _resolve, _source
from tests.test_investigator_navigation_and_recap import _join
from tests.test_investigator_travel_request import state
from tests.test_original_scenario_authoring import create, form_payload
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


@pytest.mark.parametrize('queue', [False, True])
def test_saved_delivery_offers_complete_routes_only_to_eligible_recipients(client: TestClient, queue: bool) -> None:
    data = route_payload()
    data['scenes'][1]['known_at_start'] = True
    secret = '地图真正用处永不出现在地点介绍里'
    data['scenes'][2].update(title='石槽路 <旧入口>', summary='入口标有 <药师的路牌>。', keeper_notes=secret)
    draft = ScenarioAuthoringDraft.model_validate(data)
    sid = create(client, form_payload(count=4) | draft_form_values(draft))
    activate(client, sid)
    initial = state(client, sid)
    first, receiver, incomplete, outsider = [p.actor_id for p in initial.participants]
    keep = initial.keeper_id
    world = f'/app/sessions/{sid}'
    workspace = world + '/keeper'
    target = initial.scenario.scenes[2]
    common, supplied, *_ = initial.scenario.clues
    for person, clue in [(receiver, common), (first, common), (first, supplied)]:
        _submit(client, sid, person, '我查看获准在此查找的记录，并核对可见字样。')
        response = _resolve(client, sid, keep, _source(client, sid, person), clue.clue_id, outcome='private_to_investigator')
        assert response.status_code == 303 and 'keeper-clue-discovery-recorded' in response.headers['location']
    assert _move(client, sid, keep, [receiver, incomplete], initial.scenario.scenes[1].scene_id).status_code == 303
    with _network_client(client.app) as sender:
        _join(sender, first, sid)
        requested = sender.post(f'{world}/investigator/{first}/clue-share-requests', data={
            'clue_id': supplied.clue_id, 'expected_state_version': state(client, sid).state_version,
            f'share_target__{receiver}': 'true', f'share_target__{incomplete}': 'true', 'scene_requests_explicit': 'true',
        }, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
        assert 'clue-share-requested' in requested.headers['location']
    pending = state(client, sid)
    request, = pending_clue_share_requests(pending.authoritative_actions)
    params = urlencode({'source': 'collaboration', 'prompt': f'clue_share:{request.action_id}'})
    endpoint = f'{workspace}/clue-share-requests/{request.action_id}/decision'
    if queue:
        endpoint += '?' + params + '&return_to_queue=true'
    posted = client.post(endpoint, data={'operator_id': keep, 'decision': 'approve', 'decision_confirmed': 'true',
        'expected_state_version': pending.state_version, 'remote_contact_channel': 'courier', 'remote_contact_confirmed': 'true'},
        follow_redirects=False)
    assert posted.status_code == 303 and 'demo_error' not in posted.headers['location']
    approved = state(client, sid)
    receipt = approved.timeline[-1]
    assert clue_share_route_recipients(approved, receipt.event_id) == {target.scene_id: (receiver,)}
    for broken in ('no-action', 'invalidated', 'wrong-scope', 'partial-route', 'different-session'):
        clone = approved.model_copy(deep=True)
        if broken == 'no-action':
            clone.authoritative_actions.pop()
        elif broken == 'invalidated':
            clone.authoritative_actions[-1].invalidated_by_rollback_version = clone.state_version
        elif broken == 'wrong-scope':
            clone.timeline[-1].visible_to.append(outsider)
        elif broken == 'partial-route':
            clone.scenario.clues[0].visible_to.remove(receiver)
        else:
            clone.timeline.pop()
        assert not clue_share_route_recipients(clone, receipt.event_id), broken
    href = workspace + '?' + urlencode({'demo_result': 'clue-share-approved', 'receipt_event_id': receipt.event_id})
    assert f'{href.replace("&", "&amp;")}#keeper-clue-share-receipt' in client.get(f'{workspace}/prompts?{params}').text
    if not queue:
        assert parse_qs(urlsplit(posted.headers['location']).query)['receipt_event_id'] == [receipt.event_id]
    result = client.get(href)
    panel = result.text.split('id="keeper-clue-share-route-introductions"', 1)[1].split('</article>', 1)[0]
    assert '交接后可介绍的地点' in panel and '入口标有 &lt;药师的路牌&gt;' in panel
    assert f'name="introduce_actor__{receiver}"' in panel and 'checked' not in panel and secret not in panel
    assert all(f'name="introduce_actor__{person}"' not in panel for person in (first, incomplete, outsider))
    assert state(client, sid) == approved

    url = f'{workspace}/scenes/{target.scene_id}/introduction'
    form = {'operator_id': keep, 'expected_state_version': approved.state_version,
            'source_clue_share_event_id': receipt.event_id, 'introduction_confirmed': 'true'}
    for actor in (first, incomplete, outsider):
        assert client.post(url, data=form | {f'introduce_actor__{actor}': 'true'}, follow_redirects=False).status_code == 400
    valid = form | {f'introduce_actor__{receiver}': 'true'}
    for changed, expected in [({'source_clue_share_event_id': 'unrelated'}, 400),
                              ({'source_discovery_event_id': receipt.event_id}, 400),
                              ({'expected_state_version': approved.state_version - 1}, 409)]:
        assert client.post(url, data=valid | changed, follow_redirects=False).status_code == expected
    with _network_client(client.app) as member:
        _join(member, receiver, sid)
        assert member.get(href).status_code == 403
        assert member.post(url, data=valid, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False).status_code == 403
    assert state(client, sid) == approved
    assert client.post(url, data=valid, follow_redirects=False).status_code == 303
    after = state(client, sid)
    assert after.investigator_scenes == approved.investigator_scenes
    assert after.canonical_state.world_time_state == approved.canonical_state.world_time_state
    assert after.scenario.clues == approved.scenario.clues
    assert after.timeline[-1].visible_to == [receiver]
    assert 'keeper-clue-share-route-introductions' not in client.get(href).text
    for actor in (first, receiver, incomplete, outsider):
        with _network_client(client.app) as member:
            _join(member, actor, sid)
            safe = member.get(f'{world}/investigator/{actor}/recap').text
            export = member.get(f'{world}/investigator/{actor}/recap/export?scope=public&format=json').text
            assert '药师的路牌' not in export and secret not in safe
            assert ('药师的路牌' in safe) is (actor == receiver)
