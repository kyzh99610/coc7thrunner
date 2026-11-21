from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft, render_run_sheet
from coc_runner.domain.canonical_state import CanonicalSceneGateStatus
from coc_runner.domain.investigator_location import plan_investigator_locations
from coc_runner.domain.models import ClueProgressState, ScenarioScaffold, SessionState, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_discovery_routes import discovery_route_recipients
from coc_runner.domain.scenario_workcopy import ScenarioWorkCopy
from coc_runner.domain.scenario_runtime import scene_entry_source
from coc_runner.main import create_app
from tests.test_original_scenario_authoring import draft_payload, form_payload, create
from tests.test_keeper_supervised_clue_discovery_resolution import _start_session, _declare_and_check, _resolve
from tests.test_keeper_supervised_scene_transition import _transition


def authored() -> ScenarioAuthoringDraft:
    payload = draft_payload()
    payload['scenes'][1].update(entry_policy='open')
    payload['scenes'][2].update(entry_policy='clues', required_clues=[1])
    return ScenarioAuthoringDraft.model_validate(payload)


def test_entry_form_compile_and_private_draft_backup_roundtrip() -> None:
    draft = authored()
    fields = draft_form_values(draft)
    assert parse_draft(fields) == draft
    saved = ScenarioWorkCopy(fields=fields)
    assert parse_draft(ScenarioWorkCopy.model_validate_json(saved.model_dump_json()).fields) == draft
    scenario = draft.compile('d' * 32)
    assert ScenarioScaffold.model_validate_json(scenario.model_dump_json()) == scenario
    assert scenario.scenes[1].entry_policy == 'open' and not scenario.scenes[1].revealed
    assert scenario.scenes[2].entry_clue_ids == [scenario.clues[0].clue_id]
    assert scenario.authoring_source == draft


def test_starting_place_opt_in_roundtrips_without_revealing_other_places() -> None:
    old = authored()
    assert not old.scenes[1].known_at_start
    assert "known_at_start" not in old.scenes[1].model_dump()
    fields = draft_form_values(old)
    assert fields["scene_2_known_at_start"] == ""
    fields["scene_2_known_at_start"] = "true"
    saved = ScenarioWorkCopy.model_validate_json(ScenarioWorkCopy(fields=fields).model_dump_json())
    selected = parse_draft(saved.fields)
    assert draft_form_values(selected)["scene_2_known_at_start"] == "true"
    assert ScenarioAuthoringDraft.model_validate_json(selected.model_dump_json()) == selected
    scenario = selected.compile("a" * 32)
    assert [scene.revealed for scene in scenario.scenes] == [True, True, False]
    assert all(clue.status == ClueProgressState.UNDISCOVERED for clue in scenario.clues)


@pytest.mark.parametrize("case", ["clues", "keeper", "truthy-json", "truthy-form"])
def test_opening_place_wont_publish_a_locked_location_or_accept_implicit_true(case: str) -> None:
    payload = authored().model_dump()
    if case == "truthy-form":
        with pytest.raises(ValueError, match="开场地点公开选项无效"):
            parse_draft(draft_form_values(authored()) | {"scene_2_known_at_start": "on"})
        return
    if case == "clues":
        payload["scenes"][2]["known_at_start"] = True
    else:
        payload["scenes"][1]["known_at_start"] = True if case == "keeper" else "true"
        if case == "keeper":
            payload["scenes"][1]["entry_policy"] = "keeper"
    with pytest.raises(ValidationError, match="起初可前往|valid boolean"):
        ScenarioAuthoringDraft.model_validate(payload)


@pytest.mark.parametrize("players", [1, 2, 3, 4])
def test_all_players_can_request_authored_public_opening_place_but_get_no_secrets(
    client: TestClient, players: int,
) -> None:
    fields = form_payload(count=players) | draft_form_values(authored()) | {"scene_2_known_at_start": "true"}
    draft = parse_draft(fields)
    imported = client.post("/app/scenarios/import", files={"scenario_file": (
        "case.json", draft.model_dump_json(), "application/json",
    )})
    assert imported.status_code == 200 and 'name="scene_2_known_at_start" value="true" checked' in imported.text
    preview = client.post("/app/scenarios/preview", data=fields)
    assert preview.status_code == 200 and "地点已公开；由 Keeper 在主持台核对并安排前往" in preview.text
    sid = create(client, fields)
    exported = client.get(f"/app/sessions/{sid}/keeper/module/export")
    assert exported.status_code == 200
    assert ScenarioAuthoringDraft.model_validate(exported.json()) == draft
    initial = _state(client, sid)
    start, known, hidden = initial.scenario.scenes
    assert initial.current_scene.scene_id == start.scene_id
    gate = initial.canonical_state.scene_gate_runtime[hidden.scene_id]
    assert gate.status == CanonicalSceneGateStatus.LOCKED
    response = client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": initial.keeper_id, "expected_state_version": initial.state_version, "target_status": "active",
    }, follow_redirects=False)
    assert response.status_code == 303
    active = _state(client, sid)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        service = restarted.app.state.session_service
        for index in range(1, players + 1):
            actor = f"investigator-{index}"
            player = restarted.get(f"/app/sessions/{sid}/investigator/{actor}")
            assert player.status_code == 200
            assert f'data-adopt-travel-destination="{known.scene_id}"' in player.text
            assert 'value="' + known.scene_id + '"' in player.text
            assert "霉湿的包装绳堆在门边。" in player.text
            assert all(marker not in player.text for marker in (
                hidden.title, hidden.scene_id, "隐藏真相标记", "仓库门可由邮差协助打开",
                "两张凭条时间不同", "NPC 私密动机标记",
            ))
            safe = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
            assert safe.current_scene.scene_id == start.scene_id
        assert _state(restarted, sid) == active


@pytest.mark.parametrize('case', ['missing', 'duplicate', 'unknown', 'wrong_mode', 'start_locked', 'self_locked', 'cycle'])
def test_unplayable_or_ambiguous_entry_conditions_are_rejected(case: str) -> None:
    payload = authored().model_dump()
    third = payload['scenes'][2]
    if case == 'missing': third['required_clues'] = []
    if case == 'duplicate': third['required_clues'] = [1, 1]
    if case == 'unknown': third['required_clues'] = [15]
    if case == 'wrong_mode': third['entry_policy'] = 'open'
    if case == 'start_locked': payload['scenes'][0].update(entry_policy='clues', required_clues=[1])
    if case == 'self_locked':
        payload['scenes'][1].update(entry_policy='clues', required_clues=[1])
        payload['clues'][0].update(primary_scene=2, alternate_scene=3)
    if case == 'cycle':
        payload['clues'].append(dict(payload['clues'][0], key=2, title='第二张收据', primary_scene=3, alternate_scene=2))
        payload['scenes'][1].update(entry_policy='clues', required_clues=[2])
        payload['clues'][0].update(primary_scene=2, alternate_scene=3)
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(payload)


def test_one_reachable_route_is_not_enough_if_its_backup_requires_the_same_clue() -> None:
    payload = authored().model_dump()
    payload['scenes'][1].update(entry_policy='clues', required_clues=[1])
    with pytest.raises(ValidationError, match='取证路径被自身'):
        ScenarioAuthoringDraft.model_validate(payload)


def test_indirect_clue_dependency_cannot_lock_the_backup_route() -> None:
    payload = authored().model_dump()
    payload['scenes'][1].update(entry_policy='clues', required_clues=[2])
    payload['clues'].append(dict(payload['clues'][0], key=2, title='另一份证据', primary_scene=2, alternate_scene=3))
    with pytest.raises(ValidationError, match='取证路径被自身'):
        ScenarioAuthoringDraft.model_validate(payload)


def test_independent_two_route_evidence_chains_remain_authorable() -> None:
    payload = authored().model_dump()
    payload['scenes'].append(dict(payload['scenes'][2], key=4, title='河岸小屋', required_clues=[2]))
    payload['clues'].append(dict(payload['clues'][0], key=2, title='第二份证据', primary_scene=2, alternate_scene=3))
    assert ScenarioAuthoringDraft.model_validate(payload).compile('e' * 32)


def test_legacy_forms_and_blank_select_defaults_keep_manual_behavior() -> None:
    fields = draft_form_values(ScenarioAuthoringDraft.model_validate(draft_payload()))
    legacy = {key: value for key, value in fields.items() if not key.endswith('_entry_policy')
              and not (key.startswith('scene_') and key.endswith('_required_clues'))}
    legacy.update({f'scene_{i}_entry_policy':'keeper' for i in range(4, 9)})
    scenario = parse_draft(legacy).compile('a' * 32)
    assert len(scenario.scenes) == 3
    assert all(scene.entry_policy == 'keeper' for scene in scenario.scenes)
    assert 'entry_policy' not in scenario.scenes[1].model_dump()


def test_scaffold_rejects_unknown_and_mismatched_entry_clues() -> None:
    payload = authored().compile('a' * 32).model_dump(mode='json')
    payload['scenes'][2]['entry_clue_ids'] = ['unknown.clue']
    with pytest.raises(ValidationError, match='entry references unknown clue'):
        ScenarioScaffold.model_validate(payload)
    payload['scenes'][2]['entry_policy'] = 'open'
    with pytest.raises(ValidationError, match='entry policy'):
        ScenarioScaffold.model_validate(payload)


def test_preview_explains_conditions_and_preserves_invalid_input_without_creation(client: TestClient) -> None:
    fields = form_payload() | draft_form_values(authored())
    preview = client.post('/app/scenarios/preview', data=fields)
    assert preview.status_code == 200
    assert '进入条件（仅 Keeper）：取得全部必要线索后可前往：双份挂号凭条' in preview.text
    assert '可前往不等于已公开' in preview.text
    invalid = client.post('/app/scenarios/preview', data=fields | {'scene_3_required_clues':'不是序号'})
    assert invalid.status_code == 400 and '必要线索请填写数字序号' in invalid.text
    assert 'value="不是序号"' in invalid.text
    assert client.app.state.session_service.repository.list_sessions() == []


def test_builtin_run_sheet_explains_revealed_places_and_actual_plot_opening_nodes() -> None:
    import re
    from coc_runner.domain.scenario_examples import build_fog_harbor_bells_scenario

    scenario = build_fog_harbor_bells_scenario()
    before = scenario.model_dump(mode='json')
    html = render_run_sheet(scenario)
    expected = {
        '雾港码头': '进入条件（仅 Keeper）：开场地点',
        '潮线旅店公共厅': '地点已公开；由 Keeper 在主持台核对并安排前往',
        '旧钟楼外侧广场': '地点已公开；由 Keeper 在主持台核对并安排前往',
        '旧钟楼机械层': '完成剧情节点“连接账册与钟声矛盾”后开放',
        '退潮潮洞': '完成剧情节点“解读钟楼退潮信号”后开放',
    }
    for title, text in expected.items():
        section = re.search(r'<section class="surface"><h3>' + re.escape(title) + r'</h3>.*?</section>', html, re.DOTALL)
        assert section is not None and text in section.group()
        assert '由 Keeper 临场开放（默认）' not in section.group()
    assert scenario.model_dump(mode='json') == before


def test_run_sheet_combines_clue_and_plot_paths_as_alternatives_and_escapes_titles() -> None:
    from coc_runner.domain.models import BeatConsequence, ScenarioBeat
    from coc_runner.domain.scenario_examples import build_fog_harbor_bells_scenario

    scenario = build_fog_harbor_bells_scenario()
    scene = next(s for s in scenario.scenes if s.scene_id == 'scene.fog_harbor_tide_cave')
    scene.entry_policy = 'clues'
    scene.entry_clue_ids = [scenario.clues[0].clue_id]
    scenario.beats.append(ScenarioBeat(beat_id='alternative-entry', title='<script>另一路</script>',
        consequences=[BeatConsequence(reveal_scenes=[{'scene_ref': scene.scene_id}, {'scene_id': scene.scene_id}])]))
    before = scenario.model_dump(mode='json')
    html = render_run_sheet(scenario)
    assert '取得全部必要线索后可前往：半串潮湿脚印；或 完成剧情节点“解读钟楼退潮信号”后开放' in html
    assert html.count('完成剧情节点“&lt;script&gt;另一路&lt;/script&gt;”后开放') == 1
    assert '<script>另一路</script>' not in html
    assert scenario.model_dump(mode='json') == before


def _state(client: TestClient, sid: str) -> SessionState:
    return client.app.state.session_service.repository.get(sid)


def _discovery_receipt(client: TestClient, sid: str, event_id: str) -> str:
    page = client.get(f'/app/sessions/{sid}/keeper', params={
        'demo_result': 'keeper-clue-discovery-recorded', 'receipt_event_id': event_id,
    })
    assert page.status_code == 200
    return page.text


@pytest.mark.parametrize('public', [False, True])
def test_clue_receipt_introduction_rechecks_audience_without_moving_anyone(client: TestClient, public: bool) -> None:
    scenario = authored().compile('f' * 32)
    target = scenario.scenes[2]
    target.summary = '入口标有 <旧路>；不要打开 <script>。'
    target.keeper_notes = ['此地真正用途不得从介绍中公开。']
    sid = _start_session(client, participant_count=4, scenario=scenario.model_dump(mode='json'))
    source, receipt = _declare_and_check(client, sid)
    result = _resolve(client, sid, source_action_id=source['action_id'], receipt_action_id=receipt['action_id'],
                      clue_id=scenario.clues[0].clue_id,
                      outcome='shared_with_party' if public else 'private_to_investigator')
    assert result.status_code == 201, result.text
    event_id = result.json()['authoritative_event']['event_id']
    saved = _state(client, sid)
    panel = _discovery_receipt(client, sid, event_id).split('id="keeper-discovery-route-introductions"', 1)[1].split('</article>', 1)[0]
    assert f'name="source_discovery_event_id" value="{event_id}"' in panel
    assert f'/keeper/scenes/{target.scene_id}/introduction' in panel
    assert '入口标有 &lt;旧路&gt;；不要打开 &lt;script&gt;。' in panel
    assert '此地真正用途不得从介绍中公开。' not in panel
    assert 'name="introduce_actor__investigator-1"' in panel
    for seat in (2, 3, 4):
        assert (f'name="introduce_actor__investigator-{seat}"' in panel) is public
    assert 'checked' not in panel
    assert _state(client, sid) == saved

    url = f'/app/sessions/{sid}/keeper/scenes/{target.scene_id}/introduction'
    form = {'operator_id': saved.keeper_id, 'expected_state_version': str(saved.state_version),
            'source_discovery_event_id': event_id, 'introduce_actor__investigator-1': 'true',
            'introduction_confirmed': 'true'}
    invalid = [({'source_discovery_event_id': saved.timeline[0].event_id}, 400),
               ({'source_discovery_event_id': 'event-from-another-session'}, 400),
               ({'introduction_confirmed': 'false'}, 400),
               ({'expected_state_version': str(saved.state_version - 1)}, 409)]
    if not public:
        invalid.append(({'introduce_actor__investigator-2': 'true'}, 400))
    for altered, status_code in invalid:
        rejection = client.post(url, data=form | altered, follow_redirects=False)
        assert rejection.status_code == status_code
        assert _state(client, sid) == saved
    wrong_scene = client.post(url.replace(target.scene_id, scenario.scenes[1].scene_id), data=form,
                              follow_redirects=False)
    assert wrong_scene.status_code == 400
    assert _state(client, sid) == saved

    assert client.post(url, data=form, follow_redirects=False).status_code == 303
    after = _state(client, sid)
    assert after.timeline[-1].structured_payload == {'type': 'keeper_scene_introduction', 'scene_id': target.scene_id}
    assert after.timeline[-1].visible_to == ['investigator-1']
    assert after.scenario.scenes[2].known_to_actor_ids == ['investigator-1']
    assert after.scenario.clues == saved.scenario.clues
    assert after.canonical_state == saved.canonical_state
    assert after.current_scene == saved.current_scene and after.investigator_scenes == saved.investigator_scenes
    assert after.state_version == saved.state_version + 1
    duplicate = client.post(url, data=form | {'expected_state_version': str(after.state_version)}, follow_redirects=False)
    assert duplicate.status_code == 400
    assert _state(client, sid) == after
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert _state(restarted, sid) == after
        service = restarted.app.state.session_service
        for seat in (1, 2, 3, 4):
            view = service.get_session_view(sid, viewer_id=f'investigator-{seat}', viewer_role=ViewerRole.INVESTIGATOR)
            assert (target.title in view.model_dump_json()) is (seat == 1)


def test_clue_receipt_requires_recipient_to_know_every_prerequisite(client: TestClient) -> None:
    payload = authored().model_dump()
    payload['clues'].append(dict(payload['clues'][0], key=2, title='第二张凭条'))
    payload['scenes'][2]['required_clues'] = [1, 2]
    scenario = ScenarioAuthoringDraft.model_validate(payload).compile('c' * 32)
    target = scenario.scenes[2]
    sid = _start_session(client, participant_count=4, scenario=scenario.model_dump(mode='json'))
    event_ids: list[str] = []
    for seat, clue in zip((1, 2), scenario.clues, strict=True):
        source, receipt = _declare_and_check(client, sid, actor_id=f'investigator-{seat}')
        result = _resolve(client, sid, source_action_id=source['action_id'], receipt_action_id=receipt['action_id'],
                          clue_id=clue.clue_id, outcome='private_to_investigator')
        assert result.status_code == 201, result.text
        event_ids.append(result.json()['authoritative_event']['event_id'])
    saved = _state(client, sid)
    assert saved.canonical_state.scene_gate_runtime[target.scene_id].status == CanonicalSceneGateStatus.AVAILABLE
    for event_id in event_ids:
        assert 'id="keeper-discovery-route-introductions"' not in _discovery_receipt(client, sid, event_id)

    first, second = saved.scenario.clues
    first.visible_to.append('investigator-2')
    second.visible_to.append('investigator-1')
    assert discovery_route_recipients(saved, event_ids[1]) == {target.scene_id: ('investigator-2',)}
    gate = saved.canonical_state.scene_gate_runtime[target.scene_id]
    gate.status = CanonicalSceneGateStatus.LOCKED
    assert not discovery_route_recipients(saved, event_ids[1])
    gate.status = CanonicalSceneGateStatus.AVAILABLE
    first.status = ClueProgressState.PARTIALLY_UNDERSTOOD
    assert not discovery_route_recipients(saved, event_ids[1])


@pytest.mark.parametrize('private', [False, True])
def test_only_confirmed_discovery_opens_gate_without_revealing_or_moving_and_survives_restart(client: TestClient, private: bool) -> None:
    scenario = authored().compile('f' * 32)
    sid = _start_session(client, participant_count=4, scenario=scenario.model_dump(mode='json'))
    service = client.app.state.session_service
    first, second, target = scenario.scenes
    before = _state(client, sid)
    assert before.canonical_state.scene_gate_runtime[second.scene_id].status == CanonicalSceneGateStatus.AVAILABLE
    assert before.canonical_state.scene_gate_runtime[target.scene_id].status == CanonicalSceneGateStatus.LOCKED
    source, receipt = _declare_and_check(client, sid)
    assert _state(client, sid).canonical_state.scene_gate_runtime[target.scene_id].status == CanonicalSceneGateStatus.LOCKED
    rejected = _resolve(client, sid, source_action_id=source['action_id'], receipt_action_id=receipt['action_id'],
                        clue_id=scenario.clues[0].clue_id, confirmed=False)
    assert rejected.status_code == 400
    assert _state(client, sid).canonical_state.scene_gate_runtime[target.scene_id].status == CanonicalSceneGateStatus.LOCKED
    result = _resolve(client, sid, source_action_id=source['action_id'], receipt_action_id=receipt['action_id'],
                      clue_id=scenario.clues[0].clue_id, outcome='private_to_investigator' if private else 'shared_with_party')
    assert result.status_code == 201, result.text
    after = _state(client, sid)
    assert after.canonical_state.scene_gate_runtime[target.scene_id].status == CanonicalSceneGateStatus.AVAILABLE
    assert after.canonical_state.scene_gate_runtime[target.scene_id].source_refs == [scenario.clues[0].clue_id]
    assert after.current_scene == before.current_scene and after.investigator_scenes == before.investigator_scenes
    assert not after.scenario.scenes[2].revealed
    for actor in ('investigator-1', 'investigator-2', 'investigator-3', 'investigator-4'):
        public = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert target.title not in public and target.scene_id not in public
        assert 'entry_clue_ids' not in public and 'entry_policy' not in public
        if private and actor != 'investigator-1':
            assert scenario.clues[0].text not in public and scenario.clues[0].clue_id not in public
    placements = plan_investigator_locations(after, actor_ids=('investigator-1',), target_scene_id=target.scene_id)
    assert placements['investigator-1'].scene_id == target.scene_id
    assert placements['investigator-2'].scene_id == first.scene_id
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert _state(restarted, sid).model_dump_json() == after.model_dump_json()
        assert plan_investigator_locations(_state(restarted, sid), actor_ids=('investigator-1',), target_scene_id=target.scene_id) == placements
    moved = _transition(client, sid, expected_state_version=after.state_version, target_scene_id=target.scene_id, operator_id=after.keeper_id)
    assert moved.status_code == 201, moved.text
    assert moved.json()['keeper_override_used'] is False
    # Publishing the destination must not publish private entry prerequisites.
    if private:
        peer = service.get_session_view(sid, viewer_id='investigator-2', viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert scenario.clues[0].clue_id not in peer and scenario.clues[0].text not in peer


def test_partial_fail_forward_does_not_unlock_but_alternate_place_remains_open(client: TestClient) -> None:
    scenario = authored().compile('b' * 32)
    sid = _start_session(client, scenario=scenario.model_dump(mode='json'))
    source, receipt = _declare_and_check(client, sid, roll_total=90)
    result = _resolve(client, sid, source_action_id=source['action_id'], receipt_action_id=receipt['action_id'],
                      clue_id=scenario.clues[0].clue_id, outcome='partial_fail_forward')
    assert result.status_code == 201, result.text
    after = _state(client, sid)
    assert after.scenario.clues[0].status == ClueProgressState.PARTIALLY_UNDERSTOOD
    assert after.canonical_state.scene_gate_runtime[scenario.scenes[2].scene_id].status == CanonicalSceneGateStatus.LOCKED
    assert after.canonical_state.scene_gate_runtime[scenario.scenes[1].scene_id].status == CanonicalSceneGateStatus.AVAILABLE
    assert 'id="keeper-discovery-route-introductions"' not in _discovery_receipt(
        client, sid, result.json()['authoritative_event']['event_id'],
    )
    blocked = _transition(client, sid, expected_state_version=after.state_version, target_scene_id=scenario.scenes[2].scene_id, operator_id=after.keeper_id)
    assert blocked.status_code == 400
    assert _state(client, sid) == after
    moved = _transition(client, sid, expected_state_version=after.state_version, target_scene_id=scenario.scenes[1].scene_id, operator_id=after.keeper_id)
    assert moved.status_code == 201
    assert moved.json()['keeper_override_used'] is False


def test_entry_fields_are_preserved_by_authored_module_export(client: TestClient) -> None:
    sid = create(client, form_payload() | draft_form_values(authored()))
    exported = client.get(f'/app/sessions/{sid}/keeper/module/export')
    assert exported.status_code == 200
    assert ScenarioAuthoringDraft.model_validate(json.loads(exported.content)) == authored()


def test_all_required_clues_and_current_state_are_used_not_a_cached_unlock() -> None:
    payload = authored().model_dump()
    payload['clues'].append(dict(payload['clues'][0], key=2, title='第二张凭条'))
    payload['scenes'][2]['required_clues'] = [1, 2]
    scenario = ScenarioAuthoringDraft.model_validate(payload).compile('c' * 32)
    target = scenario.scenes[2]
    scenario.clues[0].status = ClueProgressState.PRIVATE_TO_ACTOR
    assert scene_entry_source(target, scenario)[0].value == 'unknown'
    scenario.clues[1].status = ClueProgressState.SHARED_WITH_PARTY
    assert scene_entry_source(target, scenario)[1] == [clue.clue_id for clue in scenario.clues]
    scenario.clues[0].status = ClueProgressState.PARTIALLY_UNDERSTOOD
    assert scene_entry_source(target, scenario)[0].value == 'unknown'
    scenario.clues[0].status = ClueProgressState.DISCOVERED
    assert scene_entry_source(target, scenario)[0].value == 'clue_discovery'


def test_incomplete_saved_entry_conditions_are_restorable_without_starting_a_game(client: TestClient) -> None:
    from tests.test_scenario_workcopies import _partial, _item

    form = _partial(client) | {'scene_3_entry_policy':'clues', 'scene_3_required_clues':'1, 2'}
    saved = client.post('/app/scenarios/workcopies/save', data=form)
    assert saved.status_code == 200
    item = _item(client, form['workcopy_id'])
    restored = client.get('/app/scenarios/workcopies/' + item.draft_id)
    assert restored.status_code == 200 and 'value="1, 2"' in restored.text
    assert 'value="clues" selected' in restored.text
    assert client.app.state.session_service.repository.list_sessions() == []
