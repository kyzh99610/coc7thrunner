from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import ScenarioScaffold, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_beat_outcome import KEEPER_CONFIRMED_BEAT_KEY, PLAYER_DECLARATION_ROLE_PROOF
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion
from coc_runner.main import create_app
from tests.test_authored_alternative_outcome_routes import confirm, routes_payload, start
from tests.test_authored_keeper_outcome import record
from tests.test_authored_npc_schedule import state
from tests.test_authored_timed_plot_ending import conclude, discover_clue, end_payload, ending_card
from tests.test_fog_harbor_multi_investigator_round import _submit
from tests.test_fog_harbor_opening_routes import _source
from tests.test_keeper_timed_plot import move
from tests.test_long_scenario_authoring import EditorForm
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


CHOICE = "渡口的约定 <仅主持人可见>"
CHOICE_TEXT = "我决定跟对岸的人走；不用再劝我。"
PRIVATE_REASON = "本桌明确改写了尾声 <不向玩家公布理由>。"


def tide_payload() -> dict[str, Any]:
    data = routes_payload()
    data["keeper_outcomes"].append({"key": 16, "title": CHOICE, "scene": 1,
                                    "keeper_note": "只在玩家明确选择并由 Keeper 裁定后记下，不替玩家决定。",
                                    "requires_player_declaration": True})
    data["endings"][0].update(title="留在岸上", excluded_outcomes=[16])
    data["endings"][1].update(title="走向海的另一边", required_outcomes=[16])
    return data


def submit_choice(client: TestClient, sid: str, actor: str, text: str) -> str:
    join = f"/app/sessions/{sid}/join"
    with _network_client(client.app) as player:
        assert player.get(join).status_code == 200
        code = client.app.state.session_role_access.code_for(sid, actor)
        headers = {"origin": LOCAL_ORIGIN, "x-coc-action-receipt": "1"}
        assert player.post(join, data={"code": code}, headers=headers, follow_redirects=False).status_code == 303
        response = player.post(f"/app/sessions/{sid}/investigator/{actor}/action", data={
            "expected_state_version": state(client, sid).state_version,
            "action_text": text, "private_action": "true",
        }, headers=headers)
        assert response.status_code == 201, response.text
        return response.json()["receipt_action_id"]


@pytest.mark.parametrize("refs", [[0], [32], [16, 16], ["16"], [True], [3], [7], [12]])
def test_import_rejects_unknown_duplicate_and_conflicting_exclusions(refs: list[object]) -> None:
    data = tide_payload()
    data["endings"][0]["excluded_outcomes"] = refs
    with pytest.raises(ValidationError, match="excluded_outcomes|排除结果"):
        ScenarioAuthoringDraft.model_validate(data)


def test_editor_preview_workcopy_and_module_keep_exclusions_private(client: TestClient) -> None:
    authored = ScenarioAuthoringDraft.model_validate(tide_payload())
    fields = draft_form_values(authored)
    assert fields["ending_1_excluded_outcomes"] == "16"
    assert fields["result_16_requires_player_declaration"] == "true"
    assert parse_draft(fields) == authored
    with pytest.raises(ValueError, match="排除结果"):
        parse_draft(fields | {"ending_1_excluded_outcomes": "十六"})
    imported = client.post("/app/scenarios/import", files={
        "scenario_file": ("tide.json", authored.model_dump_json().encode(), "application/json"),
    })
    assert imported.status_code == 200 and "以下任一结果经 Keeper 确认后，即排除此结局" in imported.text
    assert "渡口的约定 &lt;仅主持人可见&gt;" in imported.text
    assert "须关联一条在场真人调查员亲自提交的声明" in imported.text
    saved = client.post("/app/scenarios/workcopies/save", data=EditorForm(imported.text).values)
    assert saved.status_code == 200 and parse_draft(EditorForm(saved.text).values) == authored
    module = authored.compile("c" * 32)
    assert ScenarioScaffold.model_validate_json(module.model_dump_json()) == module
    dump = module.model_dump(mode="json")
    dump["conclusions"][0]["excluded_keeper_outcome_ids"] = ["not-a-keeper-outcome"]
    with pytest.raises(ValidationError, match="只能引用已定义"):
        ScenarioScaffold.model_validate(dump)
    legacy = ScenarioAuthoringDraft.model_validate(routes_payload())
    assert "excluded_outcomes" not in legacy.model_dump_json()
    assert "excluded_keeper_outcome_ids" not in legacy.compile("c" * 32).model_dump_json()
    data = tide_payload()
    data["keeper_outcomes"][-1]["reporter_npc"] = 1
    with pytest.raises(ValidationError, match="不能由 NPC"):
        ScenarioAuthoringDraft.model_validate(data)


@pytest.mark.parametrize("ending", ["stay", "leave", "rollback", "override"])
def test_late_player_choice_after_backup_light_changes_eligible_ending(client: TestClient, ending: str) -> None:
    sid = start(client, data=tide_payload(), count=2)
    discover_clue(client, sid)
    confirm(client, state(client, sid), 3)
    confirm(client, state(client, sid), 12)
    ready = state(client, sid)
    safe_ending, departure = ready.scenario.conclusions
    choice_id, = safe_ending.excluded_keeper_outcome_ids
    assert assess_scenario_conclusion(ready, safe_ending).eligible
    assert not assess_scenario_conclusion(ready, departure).eligible
    assert conclude(client, ready, 1).status_code == 400

    progress_without_confirmation = ready.model_copy(deep=True)
    progress_without_confirmation.progress_state.completed_beats.append(choice_id)
    assert not assess_scenario_conclusion(
        progress_without_confirmation, safe_ending,
    ).confirmed_excluded_outcome_ids

    if ending != "stay":
        source = submit_choice(client, sid, "investigator-2", CHOICE_TEXT)
        declared = state(client, sid)
        assert _source(client, sid, "investigator-2") == source
        assert assess_scenario_conclusion(declared, safe_ending).eligible
        assert not assess_scenario_conclusion(declared, departure).eligible
        assert conclude(client, declared).status_code == 409
        attempted = record(client, declared, confirmed_beat_id=choice_id,
                           source_player_action_ids=[source], visibility_scope="investigator_private",
                           recipient_actor_ids=[], recipient_actor_id="investigator-1")
        assert attempted.status_code == 400 and state(client, sid) == declared
        recorded = record(client, declared, confirmed_beat_id=choice_id,
                          source_player_action_ids=[source], visibility_scope="investigator_private",
                          recipient_actor_ids=[], recipient_actor_id="investigator-2",
                          narration_text="Keeper 确认了该调查员亲自作出的最后选择。")
        assert recorded.status_code == 201, recorded.text
        decided = state(client, sid)
        assert decided.scenario_resolution is None
        assert assess_scenario_conclusion(decided, departure).eligible
        assessed = assess_scenario_conclusion(decided, safe_ending)
        assert not assessed.eligible and assessed.confirmed_excluded_outcome_ids == (choice_id,)
        assert assessed.satisfied_outcome_route_numbers == (2,)
        assert "此结局被已确认的结果排除：渡口的约定 &lt;仅主持人可见&gt;" in ending_card(client, decided)
        assert conclude(client, decided).status_code == 400
        assert state(client, sid) == decided

        without_progress = decided.model_copy(deep=True)
        without_progress.progress_state.completed_beats.remove(choice_id)
        assert assess_scenario_conclusion(without_progress, safe_ending).confirmed_excluded_outcome_ids == (choice_id,)
        without_source = decided.model_copy(deep=True)
        receipt = next(action for action in without_source.authoritative_actions
                       if action.structured_action.get(KEEPER_CONFIRMED_BEAT_KEY) == choice_id)
        receipt.structured_action["source_player_action_ids"] = ["missing-player-declaration"]
        assert not assess_scenario_conclusion(without_source, departure).eligible
        assert not assess_scenario_conclusion(without_source, safe_ending).eligible
        if ending == "rollback":
            rollback = client.post(f"/sessions/{sid}/rollback", json={"target_version": ready.state_version})
            assert rollback.status_code == 200, rollback.text
            ready = state(client, sid)
            assert assess_scenario_conclusion(ready, safe_ending).eligible
            assert not assess_scenario_conclusion(ready, departure).eligible
        else:
            ready = decided

    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        ending_index = int(ending == "leave")
        assert state(resumed, sid) == ready
        changes = {"override_confirmed": True, "override_reason": PRIVATE_REASON} if ending == "override" else {}
        done = conclude(resumed, ready, ending_index, **changes)
        assert done.status_code == 201, done.text
        saved = state(resumed, sid).scenario_resolution
        assert saved is not None and saved.conclusion_id == ready.scenario.conclusions[ending_index].conclusion_id
        assert saved.eligibility_met is (ending != "override")
        keeper_html = resumed.get(f"/app/sessions/{sid}/keeper").text
        if ending == "override":
            assert "确认时原本排除此结局的结果：渡口的约定 &lt;仅主持人可见&gt;" in keeper_html
            assert "例外结案理由：本桌明确改写了尾声 &lt;不向玩家公布理由&gt;。" in keeper_html
        for actor in ("investigator-1", "investigator-2"):
            public = resumed.app.state.session_service.get_session_view(
                sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
            ).model_dump_json()
            player_recap = resumed.get(f"/app/sessions/{sid}/investigator/{actor}/recap").text
            assert "调查员核对了本桌可以公开的经过。" in player_recap
            for output in (public, player_recap):
                assert all(marker not in output for marker in (
                    "排除此结局", "渡口的约定", "不向玩家公布理由", choice_id,
                    "confirmed_excluded_outcome", "excluded_keeper_outcome_ids", PLAYER_DECLARATION_ROLE_PROOF,
                ))


def test_keeper_assisted_action_and_generic_api_cannot_supply_player_identity(client: TestClient) -> None:
    sid = start(client, data=tide_payload(), count=2)
    initial = state(client, sid)
    choice_id, = initial.scenario.conclusions[0].excluded_keeper_outcome_ids
    options = {"confirmed_beat_id": choice_id, "visibility_scope": "investigator_private",
               "recipient_actor_ids": [], "recipient_actor_id": "investigator-2"}
    assert "等待在场玩家本人提交声明" in client.get(f"/app/sessions/{sid}/keeper").text
    assert record(client, initial, **options).status_code == 400
    forged = client.post(f"/sessions/{sid}/player-action", json={
        "actor_id": "investigator-2", "action_text": CHOICE_TEXT, "expected_state_version": initial.state_version,
        "structured_action": {"type": "free_text_action", PLAYER_DECLARATION_ROLE_PROOF: True},
    })
    assert forged.status_code == 400 and state(client, sid) == initial

    _submit(client, sid, "investigator-2", CHOICE_TEXT)
    pending = state(client, sid)
    source = _source(client, sid, "investigator-2")
    rejected = record(client, pending, source_player_action_ids=[source], **options)
    assert rejected.status_code == 400 and "须关联一条在场真人调查员" in rejected.text
    assert state(client, sid) == pending
    assert "等待在场玩家本人提交声明" in client.get(f"/app/sessions/{sid}/keeper").text


def test_player_choice_from_a_different_location_cannot_exclude_ending(client: TestClient) -> None:
    sid = start(client, data=tide_payload(), count=2)
    initial = state(client, sid)
    move(client, initial, "investigator-2", 1)
    source = submit_choice(client, sid, "investigator-2", CHOICE_TEXT)
    pending = state(client, sid)
    rejected = record(
        client, pending, confirmed_beat_id=pending.scenario.conclusions[0].excluded_keeper_outcome_ids[0],
        visibility_scope="investigator_private", recipient_actor_ids=[], recipient_actor_id="investigator-2",
        source_player_action_ids=[source],
    )
    assert rejected.status_code == 400 and "只能关联指定场景" in rejected.text
    assert state(client, sid) == pending


def test_player_can_withdraw_the_choice_before_keeper_confirmation(client: TestClient) -> None:
    sid = start(client, data=tide_payload(), count=2)
    discover_clue(client, sid)
    for key in (3, 12):
        confirm(client, state(client, sid), key)
    source = submit_choice(client, sid, "investigator-2", CHOICE_TEXT)
    pending = state(client, sid)
    join = f"/app/sessions/{sid}/join"
    with _network_client(client.app) as player:
        headers = {"origin": LOCAL_ORIGIN}
        assert player.get(join).status_code == 200
        code = client.app.state.session_role_access.code_for(sid, "investigator-2")
        assert player.post(join, data={"code": code}, headers=headers, follow_redirects=False).status_code == 303
        withdrawn = player.post(f"/app/sessions/{sid}/investigator/investigator-2/action/withdraw", data={
            "expected_state_version": pending.state_version, "source_player_action_id": source,
            "reason": "我重新考虑后决定留下。", "withdrawal_confirmed": "true",
        }, headers=headers, follow_redirects=False)
        assert withdrawn.status_code == 303
    ready = state(client, sid)
    stay, follow = ready.scenario.conclusions
    rejected = record(client, ready, confirmed_beat_id=stay.excluded_keeper_outcome_ids[0],
                      visibility_scope="investigator_private", recipient_actor_ids=[], recipient_actor_id="investigator-2",
                      source_player_action_ids=[source])
    assert rejected.status_code == 400 and state(client, sid) == ready
    assert assess_scenario_conclusion(ready, stay).eligible
    assert not assess_scenario_conclusion(ready, follow).eligible
    assert conclude(client, ready).status_code == 201


def test_split_party_resolves_different_choices_without_sharing_private_declarations(client: TestClient) -> None:
    data = tide_payload()
    data["keeper_outcomes"][-1]["scene"] = 2
    sid = start(client, data=data, count=4)
    discover_clue(client, sid)
    for key in (3, 12):
        confirm(client, state(client, sid), key)
    for actor in ("investigator-3", "investigator-4"):
        move(client, state(client, sid), actor, 1)
    staying_text = "我不跟你走。我会回岸上接应大家。"
    dock_text = "我们在码头接应，不会离开这里。"
    follow_source = submit_choice(client, sid, "investigator-3", CHOICE_TEXT)
    stay_source = submit_choice(client, sid, "investigator-4", staying_text)
    dock_source = submit_choice(client, sid, "investigator-2", dock_text)

    def narrate(actor: str, source_id: str, beat_id: str | None = None) -> int:
        return record(
            client, state(client, sid), narration_text="Keeper 核对了你的决定。",
            confirmed_beat_id=beat_id, beat_outcome_confirmed=beat_id is not None,
            visibility_scope="investigator_private", recipient_actor_ids=[], recipient_actor_id=actor,
            source_player_action_ids=[source_id],
        ).status_code

    pending = state(client, sid)
    stay, follow = pending.scenario.conclusions
    choice, = stay.excluded_keeper_outcome_ids
    assert narrate("investigator-3", follow_source, choice) == 201
    first = state(client, sid)
    assert inspect_player_turn(first).source_action_ids == (stay_source, dock_source)
    assert conclude(client, first, 1).status_code == 409
    assert state(client, sid) == first
    assert narrate("investigator-4", stay_source) == 201
    decided = state(client, sid)
    assert inspect_player_turn(decided).source_action_ids == (dock_source,)
    assert assess_scenario_conclusion(decided, stay).confirmed_excluded_outcome_ids == (choice,)
    assert assess_scenario_conclusion(decided, follow).eligible
    assert conclude(client, decided, 1).status_code == 409
    assert narrate("investigator-2", dock_source) == 201
    ready = state(client, sid)
    assert ready.investigator_scenes == pending.investigator_scenes
    assert ready.character_states == pending.character_states
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert state(resumed, sid) == ready
        assert conclude(resumed, ready, 0).status_code == 400
        assert conclude(resumed, ready, 1).status_code == 201
        for number in range(1, 5):
            public = resumed.app.state.session_service.get_session_view(
                sid, viewer_id=f"investigator-{number}", viewer_role=ViewerRole.INVESTIGATOR,
            ).model_dump_json()
            for text, owner in ((CHOICE_TEXT, 3), (staying_text, 4), (dock_text, 2)):
                assert (text in public) == (number == owner)
            assert choice not in public and PLAYER_DECLARATION_ROLE_PROOF not in public


def test_two_keeper_contexts_cannot_confirm_the_same_branch_twice(client: TestClient) -> None:
    sid = start(client, data=tide_payload(), count=2)
    source = submit_choice(client, sid, "investigator-2", CHOICE_TEXT)
    pending = state(client, sid)
    choice, = pending.scenario.conclusions[0].excluded_keeper_outcome_ids
    assert record(
        client, pending, confirmed_beat_id=choice, source_player_action_ids=[source],
        visibility_scope="investigator_private", recipient_actor_ids=[], recipient_actor_id="investigator-2",
    ).status_code == 201
    decided = state(client, sid)
    wait = Barrier(2, timeout=15)
    join = f"/app/sessions/{sid}/join"
    code = client.app.state.session_role_access.code_for(sid, "keeper")
    headers = {"origin": LOCAL_ORIGIN}

    def submit(_: int) -> int:
        with _network_client(client.app) as keeper:
            assert keeper.get(join).status_code == 200
            assert keeper.post(join, data={"code": code}, headers=headers, follow_redirects=False).status_code == 303
            wait.wait()
            return keeper.post(f"/sessions/{sid}/keeper/scenario-resolution",
                               headers=headers, json=end_payload(decided, 1)).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(submit, (0, 1))) == [201, 409]
    final = state(client, sid)
    assert final.state_version == decided.state_version + 1
    assert final.scenario_resolution is not None
    assert final.scenario_resolution.conclusion_id == decided.scenario.conclusions[1].conclusion_id
