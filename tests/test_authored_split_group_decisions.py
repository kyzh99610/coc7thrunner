from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.config import Settings
from coc_runner.domain.models import ScenarioScaffold, SessionState
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.domain.scenario_beat_outcome import PLAYER_DECLARATION_ROLE_PROOF, keeper_confirmed_beat_ids
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion
from coc_runner.infrastructure.local_campaign_archive import export_campaign_bundle, prepare_campaign_restore
from coc_runner.main import create_app
from tests.test_authored_alternative_outcome_routes import start
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_authored_keeper_outcome import record
from tests.test_authored_npc_schedule import state
from tests.test_authored_timed_plot_ending import conclude, ending_card
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_npc_schedule import _advance
from tests.test_keeper_timed_plot import draft_data, event_path, move, request_data
from tests.test_long_scenario_authoring import EditorForm
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


SEATS = [f"investigator-{index}" for index in range(1, 5)]
RESULTS = ("值班组保住了岸边的信号灯。", "仓库组找到了安全通道。")
NOTES = ("主持人专用：红玻璃暗号", "主持人专用：潮痕暗号")


def payload() -> dict[str, Any]:
    result = draft_data()
    result.update(suggested_opening_time="20:00")
    result["timed_plot"] = [
        {"key": 1, "scene": None, "game_day": 1, "hour": 20, "minute": 15, "title": "两组同时行动的信号",
         "keeper_note": "只宣布可以分头行动。", "clock_checkpoint": True},
    ]
    result["keeper_outcomes"] = [
        {"key": key, "scene": key, "title": title, "keeper_note": note, "requires_scene_player_declarations": True}
        for key, (title, note) in enumerate(zip(("守住灯位", "核对通道"), NOTES, strict=True), 1)
    ]
    result["endings"][0].update(required_clues=[], required_outcomes=[1, 2], required_timed_events=[1])
    return result


def send(client: TestClient, snapshot: SessionState, front: int, sources: list[str], seats: list[str], **changes: Any) -> Response:
    audience = ({"visibility_scope": "investigator_private", "recipient_actor_id": seats[0], "recipient_actor_ids": []}
                if len(seats) == 1 else {"visibility_scope": "shared_subset", "recipient_actor_ids": seats})
    return record(client, snapshot, index=front, **(
        {"source_player_action_ids": sources, "narration_text": RESULTS[front], "audience_expansion_confirmed": True}
        | audience | changes
    ))


def assert_only_front_advanced(before: SessionState, after: SessionState) -> None:
    assert after.current_scene == before.current_scene
    assert after.investigator_scenes == before.investigator_scenes
    assert after.character_states == before.character_states
    assert after.canonical_state is not None and before.canonical_state is not None
    assert after.canonical_state.world_time_state == before.canonical_state.world_time_state
    assert after.canonical_state.npc_runtime == before.canonical_state.npc_runtime
    assert after.timed_plot == before.timed_plot


@pytest.mark.parametrize("changes", [
    {"requires_player_declaration": True}, {"requires_all_player_declarations": True},
    {"personal_ending_group": "私下去留"}, {"reporter_npc": 1}, {"requires_scene_player_declarations": "true"},
])
def test_scene_decision_rejects_incompatible_authoring(changes: dict[str, object]) -> None:
    data = payload()
    data["keeper_outcomes"][0].update(changes)
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(data)


def test_scene_mode_round_trips_through_editor_workcopy_and_compiled_scenario(client: TestClient) -> None:
    draft = ScenarioAuthoringDraft.model_validate(payload())
    field = "result_1_requires_scene_player_declarations"
    values = draft_form_values(draft)
    assert values[field] == "true"
    with pytest.raises(ValueError, match="玩家声明选项无效"):
        parse_draft(values | {field: "yes"})
    compiled = draft.compile("a" * 32)
    assert export_authored_draft(ScenarioScaffold.model_validate_json(compiled.model_dump_json())) == draft
    imported = client.post("/app/scenarios/import", files={"scenario_file": ("split.json", draft.portable_json(), "application/json")})
    assert imported.status_code == 200 and "这个结果须现场小组逐人声明" in imported.text
    assert "本地点在场的每名真人调查员须亲自声明" in imported.text
    saved = client.post("/app/scenarios/workcopies/save", data=EditorForm(imported.text).values)
    assert saved.status_code == 200 and parse_draft(EditorForm(saved.text).values) == draft
    assert client.app.state.session_service.repository.list_sessions() == []


def test_split_groups_keep_their_own_declarations_and_resolve_one_ending_after_restore(tmp_path: Path) -> None:
    original = tmp_path / "original"
    source_db = original / "local-data" / "campaigns.sqlite"
    source_db.parent.mkdir(parents=True)
    settings = Settings(db_url=f"sqlite:///{source_db.as_posix()}", local_llm_enabled=False)
    with TestClient(create_app(settings)) as keeper:
        sid = start(keeper, data=payload(), count=4)
        opening = state(keeper, sid)
        initialized = keeper.post(f"/sessions/{sid}/keeper/world-time/initialize", json={
            "operator_id": opening.keeper_id, "expected_state_version": opening.state_version,
            "game_day": 1, "hour": 20, "minute": 0, "reason": "确认双线收束的共用开场时刻。",
            "time_position_confirmed": True,
        })
        assert initialized.status_code == 201, initialized.text
        _advance(keeper, sid, minutes=15)
        due = state(keeper, sid)
        assert keeper.post(event_path(due, 0), json=request_data(due, text="信号响起，两组可以开始。")).status_code == 201
        for actor in SEATS[2:]:
            move(keeper, state(keeper, sid), actor, 1)
        sources = [submit_choice(keeper, sid, actor, f"第 {i} 席亲自声明：我开始执行本组计划。")
                   for i, actor in enumerate(SEATS[:3], 1)]
        waiting = state(keeper, sid)
        assert "等待现场小组声明（1/2）" in keeper.get(f"/app/sessions/{sid}/keeper").text
        assert send(keeper, waiting, 1, sources[2:], SEATS[2:]).status_code == 400
        assert send(keeper, waiting, 0, [sources[0], sources[2]], [SEATS[0], SEATS[2]]).status_code == 400
        assert state(keeper, sid) == waiting

        sources.append(submit_choice(keeper, sid, SEATS[3], "我先确认出口没有被锁住，再开始本组行动。"))
        ready = state(keeper, sid)
        assert "现场小组已逐人提交，请核对并勾选" in keeper.get(f"/app/sessions/{sid}/keeper").text
        assert send(keeper, ready, 0, [sources[0], sources[0]], SEATS[:2]).status_code == 422
        assert send(keeper, ready, 0, sources[:2], SEATS[:3]).status_code == 400
        assert send(keeper, ready, 0, sources[:2], [], visibility_scope="public").status_code == 400
        with _network_client(keeper.app) as player:
            _join(player, SEATS[0], sid)
            assert send(player, ready, 0, sources[:2], SEATS[:2]).status_code == 403
        assert state(keeper, sid) == ready

        first = keeper.post(f"/app/sessions/{sid}/keeper/narration", data={
            "operator_id": ready.keeper_id, "expected_state_version": ready.state_version,
            "narration_text": RESULTS[0], "narration_confirmed": "true", "visibility_scope": "shared_subset",
            "audience_expansion_confirmed": "true", "beat_outcome_confirmed": "true",
            "confirmed_beat_id": ready.scenario.conclusions[0].required_completed_beat_ids[0],
            **{f"narration_recipient__{actor}": "true" for actor in SEATS[:2]},
            **{f"resolve_player_action__{source}": "true" for source in sources[:2]},
        }, follow_redirects=False)
        assert first.status_code == 303 and "keeper-narration-recorded" in first.headers["location"], first.text
        after_first = state(keeper, sid)
        assert set(inspect_player_turn(after_first).source_action_ids) == set(sources[2:])
        assert_only_front_advanced(ready, after_first)
        assert send(keeper, ready, 0, sources[:2], SEATS[:2]).status_code == 409
        spare = submit_choice(keeper, sid, SEATS[0], "另外我准备检查值班表，先不裁定这一条。")
        before_save = state(keeper, sid)
        assert "缺少现场小组声明" in ending_card(keeper, before_save)

    bundle = export_campaign_bundle(original, tmp_path / "split.cocsave")
    restored = tmp_path / "restored"
    restored.mkdir()
    with prepare_campaign_restore(restored, bundle) as review:
        restored_db = review.restore().restored_path
    with TestClient(create_app(settings.model_copy(update={"db_url": f"sqlite:///{restored_db.as_posix()}"}))) as keeper:
        assert state(keeper, sid) == before_save
        for n, actor in enumerate(SEATS):
            with _network_client(keeper.app) as player:
                _join(player, actor, sid)
                page = player.get(f"/app/sessions/{sid}/investigator/{actor}/recap").text
                assert (RESULTS[0] in page) is (n < 2)
                assert all(note not in page for note in NOTES)
                assert all(f"第 {i} 席亲自声明" not in page for i in (1, 2, 3) if i != n + 1)

        assert send(keeper, before_save, 1, sources[2:], SEATS[2:]).status_code == 201
        after = state(keeper, sid)
        assert inspect_player_turn(after).source_action_ids == (spare,)
        assert_only_front_advanced(before_save, after)
        assert conclude(keeper, after).status_code == 409
        spare_result = send(keeper, after, 0, [spare], SEATS[:1], confirmed_beat_id=None, beat_outcome_confirmed=False,
                            narration_text="你看过了值班表，发现它没有遗漏。")
        assert spare_result.status_code == 201

        for actor in SEATS[2:]:
            move(keeper, state(keeper, sid), actor, 0)
        reunited = state(keeper, sid)
        ending = reunited.scenario.conclusions[0]
        assert assess_scenario_conclusion(reunited, ending).eligible
        assert set(ending.required_completed_beat_ids) <= keeper_confirmed_beat_ids(reunited)
        for removed in ("role_proof", "audience", "rollback"):
            altered = reunited.model_copy(deep=True)
            if removed == "role_proof":
                original_action = next(action for action in altered.authoritative_actions if action.action_id == sources[2])
                original_action.structured_action.pop(PLAYER_DECLARATION_ROLE_PROOF)
            else:
                result = next(action for action in altered.authoritative_actions if action.text == RESULTS[1])
                if removed == "audience":
                    result.visible_to = SEATS[:2]
                else:
                    result.invalidated_by_rollback_version = altered.state_version + 1
            assert assess_scenario_conclusion(altered, ending).missing_scene_player_consensus
        conclusion = conclude(keeper, reunited)
        assert conclusion.status_code == 201, conclusion.text
        final = state(keeper, sid)
        assert final.scenario_resolution is not None and final.scenario_resolution.eligibility_met
        assert final.canonical_state.world_time_state == ready.canonical_state.world_time_state
        public = keeper.app.state.session_service.export_readable_session_record(sid).model_dump_json()
        assert not any(text in public for text in (*NOTES, *RESULTS, "requires_scene_player_declarations"))


def test_single_present_seat_can_confirm_locally_but_override_cannot_replace_the_other_front(client: TestClient) -> None:
    sid = start(client, data=payload(), count=2)
    move(client, state(client, sid), SEATS[1], 1)
    first = submit_choice(client, sid, SEATS[0], "我一个人看守信号灯。")
    before = state(client, sid)
    refused = conclude(client, before, override_confirmed=True, override_reason="我准备替另一组勾选。")
    # Resolve the pending action before the post can reach the ending-eligibility gate.
    assert refused.status_code == 409 and state(client, sid) == before
    assert send(client, before, 0, [first], SEATS[:1]).status_code == 201
    after = state(client, sid)
    assert 'name="override_confirmed"' not in ending_card(client, after)
    refused = conclude(client, after, override_confirmed=True, override_reason="我准备替另一组勾选。")
    assert refused.status_code == 400 and "不能用 Keeper override 代签" in refused.text
    assert state(client, sid) == after
