from __future__ import annotations

from typing import Literal

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.models import ClueProgressState, SessionStatus, ViewerRole
from coc_runner.domain.scene_knowledge import is_scene_known_to_investigator
from coc_runner.main import create_app
from tests.test_authored_npc_investigation import start as start_prepared
from tests.test_authored_npc_schedule import state
from tests.test_fog_harbor_multi_investigator_round import _create_session, _start, _submit
from tests.test_fog_harbor_opening_routes import CAVE, INN, MECHANISM, MESSAGE, _resolve as _discover, _source
from tests.test_fog_harbor_safe_return_resolution import FULL, _resolve as _conclude, _return as _move_party
from tests.test_keeper_npc_investigation import _fields, _fix_roll, _post
from tests.test_keeper_npc_schedule import _advance
from tests.test_keeper_supervised_clue_discovery_resolution import _declare_and_check, _resolve as _resolve_check
from tests.test_keeper_supervised_scenario_resolution import _confirm_fog_harbor_rescue


PLAN = "fog_harbor.search.shen_ledger"
SHEN = "npc.fog_harbor.shen"
LEDGER = "clue.fog_harbor_missing_ledger_page"
CONTRADICTION = "beat.fog_harbor_contradiction"
REPORT = "沈青比对自己的便笺与柜台复写纸，确认第三夜午夜以后还有来客。"
FALLBACK = "沈青辨不出压痕，只能请你去找阿岚核对柜台里的原册。"


def _read_evidence(client: TestClient, sid: str, keeper: str, actor: str, clue: str, action: str) -> None:
    _submit(client, sid, actor, action)
    response = _discover(client, sid, keeper, _source(client, sid, actor), clue)
    assert response.status_code == 303, response.text


def _register_and_roll(client: TestClient, sid: str, keeper: str, *, success: bool, calls: list[int]) -> None:
    before = state(client, sid)
    assert client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": keeper, "expected_state_version": before.state_version,
        "narration_text": "邮差沈青愿意留在柜台，用自己的便笺核对旅店交接记录。",
        "visibility_scope": "investigator_private", "recipient_actor_id": "investigator-1",
        "narration_confirmed": True,
        "npc_outcome": {"npc_id": SHEN, "stance": "自愿核对记录", "present_in_current_scene": True,
                        "update_confirmed": True},
    }).status_code == 201
    assert client.post(f"/sessions/{sid}/keeper/world-time/initialize", json={
        "operator_id": keeper, "expected_state_version": state(client, sid).state_version,
        "game_day": 1, "hour": 18, "minute": 0, "reason": "确认从旅店傍晚的调查开始。",
        "time_position_confirmed": True,
    }).status_code == 201
    current = state(client, sid)
    start = f"/app/sessions/{sid}/keeper/npc-investigation/{PLAN}/prepared"
    response = client.post(start, data=_fields(current), follow_redirects=False)
    assert response.status_code == 303, response.text
    registered = state(client, sid)
    task, = registered.npc_investigations
    assert (task.source_plan_id, task.duration_minutes, task.due_minute) == (PLAN, 25, 18 * 60 + 25)
    assert registered.canonical_state == current.canonical_state
    assert registered.progress_state == current.progress_state
    assert _post(client, registered, "roll").status_code == 400
    _advance(client, sid, minutes=24)
    assert _post(client, state(client, sid), "roll").status_code == 400 and calls == []
    _advance(client, sid, minutes=1)
    due = state(client, sid)
    assert _post(client, due, "roll").status_code == 303
    rolled = state(client, sid)
    assert rolled.progress_state == due.progress_state and rolled.scenario == due.scenario
    assert rolled.npc_investigations[0].succeeded == success and calls == [65]
    assert _post(client, rolled, "roll").status_code == 400 and calls == [65]


def _share_with_party(client: TestClient, sid: str, keeper: str, actors: list[str]) -> None:
    route = f"/sessions/{sid}/investigator/clue-share-requests"
    scoped = state(client, sid)
    service = client.app.state.session_service
    for actor in actors:
        view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        assert (LEDGER in view.model_dump_json()) == (actor == actors[0])
        projection = view.canonical_projection
        assert projection and not any(r.flags for r in [*projection.scenes, *projection.beats])
    full = service.get_session_view(sid, viewer_id=keeper, viewer_role=ViewerRole.KEEPER)
    assert any(LEDGER in flag for beat in full.canonical_projection.beats for flag in beat.flags)
    denied = client.post(route, json={
        "actor_id": actors[1], "target_actor_ids": [actors[0]], "clue_id": LEDGER,
        "expected_state_version": scoped.state_version,
    })
    assert denied.status_code in {400, 403}, denied.text
    assert state(client, sid) == scoped
    unconfirmed = client.post(f"/sessions/{sid}/keeper/scene-transition", json={
        "operator_id": keeper, "expected_state_version": scoped.state_version,
        "target_scene_id": MECHANISM, "transition_confirmed": False, "reason": "还未决定是否移动全队。",
    })
    assert unconfirmed.status_code == 400
    assert state(client, sid) == scoped
    request = client.post(route, json={
        "actor_id": actors[0], "target_actor_ids": actors[1:], "clue_id": LEDGER,
        "expected_state_version": scoped.state_version, "share_note": "请同伴一起核对来客时间和钟声。",
    })
    assert request.status_code == 201, request.text
    action_id = request.json()["clue_share_request_action_id"]
    response = client.post(f"/sessions/{sid}/keeper/clue-share-requests/{action_id}/decision", json={
        "operator_id": keeper, "decision": "approve", "expected_state_version": state(client, sid).state_version,
        "scene_introduction_ids": [MECHANISM], "scene_introductions_confirmed": True,
    })
    assert response.status_code == 201, response.text
    shared = state(client, sid)
    inner = next(scene for scene in shared.scenario.scenes if scene.scene_id == MECHANISM)
    assert all(is_scene_known_to_investigator(inner, actor) for actor in actors)
    for actor in actors:
        view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        assert LEDGER in {clue.clue_id for clue in view.scenario.clues}
    assert shared.investigator_scenes == scoped.investigator_scenes


def test_night_mail_responds_after_the_shift_and_only_to_chosen_investigator(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _fix_roll(monkeypatch, total_at_most=30)
    sid, keeper, actors = _create_session(client, "林澈", "顾闻")
    _start(client, sid, keeper)
    assert client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": keeper, "expected_state_version": state(client, sid).state_version,
        "narration_text": "邮差沈青正在码头收班，愿意打听退件。", "narration_confirmed": True,
        "npc_outcome": {"npc_id": SHEN, "stance": "只查退件", "present_in_current_scene": True,
                        "update_confirmed": True},
    }).status_code == 201
    assert client.post(f"/sessions/{sid}/keeper/world-time/initialize", json={
        "operator_id": keeper, "expected_state_version": state(client, sid).state_version,
        "game_day": 3, "hour": 19, "minute": 0, "reason": "交班前最后一分钟。", "time_position_confirmed": True,
    }).status_code == 201
    assert start_prepared(client, state(client, sid), 3).status_code == 303
    _advance(client, sid, minutes=10)
    assert _post(client, state(client, sid), "roll").status_code == 303
    _advance(client, sid, minutes=59)
    waiting = state(client, sid)
    fields = {"delivery": "in_person", "recipient__investigator-2": "true",
              "narration": "沈青凭退件编号翻出了那条短信。", "share_linked_clue": "true"}
    assert _post(client, waiting, "report", **fields).status_code == 400
    assert state(client, sid) == waiting
    _advance(client, sid, minutes=1)
    ready = state(client, sid)
    assert next(c for c in ready.scenario.clues if c.clue_id == MESSAGE).status == ClueProgressState.UNDISCOVERED
    assert _post(client, ready, "report", **fields).status_code == 303
    reported = state(client, sid)
    assert next(c for c in reported.scenario.clues if c.clue_id == MESSAGE).owner_actor_ids == [actors[1]]
    assert calls == [65]
    for actor in actors:
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        assert (fields["narration"] in view.model_dump_json()) == (actor == actors[1])
        assert "沈青向对岸查夜邮退件" not in view.model_dump_json()


@pytest.mark.parametrize("found", [True, False])
def test_shen_can_follow_the_mail_route_or_salvage_the_ledger(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, found: bool,
) -> None:
    calls = _fix_roll(monkeypatch, total_at_most=32 if found else None)
    sid, keeper, actors = _create_session(client, "林澈", "顾闻")
    _start(client, sid, keeper)
    _move_party(client, sid, keeper, INN)
    _register_and_roll(client, sid, keeper, success=found, calls=calls)
    rolled = state(client, sid)
    allowed, blocked = (1, 2) if found else (2, 1)
    plan = rolled.scenario.npc_investigation_plans[allowed]
    assert start_prepared(client, rolled, blocked).status_code == 400
    if found:
        assert start_prepared(client, rolled, allowed).status_code == 400
        assert client.post(f"/sessions/{sid}/keeper/npcs/{SHEN}/location", json={
            "operator_id": keeper, "expected_state_version": rolled.state_version,
            "target_scene_id": plan.scene_id, "reason": "沈青抵达钟楼广场。", "relocation_confirmed": True,
        }).status_code == 201
    else:
        assert plan.partner_id == "npc.fog_harbor.alan"
        blocked_start = start_prepared(client, rolled, allowed)
        assert blocked_start.status_code == 400 and "协作人阿岚不在查访地点" in blocked_start.text
        assert state(client, sid) == rolled
        assert client.post(f"/sessions/{sid}/keeper/npcs/{plan.partner_id}/location", json={
            "operator_id": keeper, "expected_state_version": rolled.state_version,
            "target_scene_id": INN, "reason": "阿岚回来交班，愿意帮忙核对。", "relocation_confirmed": True,
        }).status_code == 201
    assert start_prepared(client, state(client, sid), allowed).status_code == 303
    follow_up = state(client, sid)
    assert follow_up.investigator_scenes == rolled.investigator_scenes
    assert follow_up.npc_investigations[0].status == "rolled"
    second = follow_up.npc_investigations[1]
    assert (second.skill, second.duration_minutes) == (("侦查", 15) if found else ("说服", 20))
    path = f"/app/sessions/{sid}/keeper/npc-investigation/{second.task_id}"
    assert client.post(path + "/roll", data=_fields(follow_up)).status_code == 400
    new_calls = _fix_roll(monkeypatch, total_at_most=20)
    _advance(client, sid, minutes=second.duration_minutes)
    assert client.post(path + "/roll", data=_fields(state(client, sid)), follow_redirects=False).status_code == 303
    done = state(client, sid)
    assert new_calls == [second.skill_value] and done.npc_investigations[1].succeeded
    assert done.progress_state == rolled.progress_state
    text = "沈青比对鞋印后，请你留意后门的湿痕。" if found else "阿岚指出原册上有一页被撕掉。"
    assert client.post(path + "/report", data=_fields(
        done, delivery="remote" if found else "in_person", narration=text,
        share_linked_clue="true", **{"recipient__investigator-1": "true"},
    ), follow_redirects=False).status_code == 303
    reported = state(client, sid)
    clue = next(item for item in reported.scenario.clues if item.clue_id == plan.clue_id)
    assert clue.owner_actor_ids == clue.visible_to == [actors[0]]
    for actor in actors:
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        assert (text in view.model_dump_json()) == (actor == actors[0])
        assert plan.assignment not in view.model_dump_json()


@pytest.mark.parametrize("branch", ["found", "failed", "skipped"])
def test_fog_harbor_npc_assist_is_optional_and_scoped_through_the_ending(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, branch: Literal["found", "failed", "skipped"],
) -> None:
    calls = _fix_roll(monkeypatch, total_at_most=32 if branch == "found" else None)
    sid, keeper, actors = _create_session(client, "林澈", "顾闻", "许霁", "陆旻")
    _start(client, sid, keeper)
    opening = state(client, sid)
    plan, steps, counter, mail, dial, shift = opening.scenario.npc_investigation_plans
    assert dial.clue_id == "clue.fog_harbor_tide_mechanism" and dial.requires_witnessed_promise
    assert shift.required_briefing_clue_id == MESSAGE and shift.requires_witnessed_promise
    assert mail.clue_id == MESSAGE and mail.reply_delay_minutes == 60
    assert steps.previous_plan_id == counter.previous_plan_id == PLAN
    assert (steps.after_result, counter.after_result) == ("met", "missed")
    assert plan.plan_id == PLAN and opening.npc_investigations == []
    shen = opening.canonical_state.npc_runtime[SHEN]
    assert shen.active_scene_id is None and not shen.known_to_investigators
    handbook = client.get(f"/app/sessions/{sid}/keeper/module")
    assert handbook.status_code == 200 and plan.title in handbook.text
    _move_party(client, sid, keeper, INN)
    _read_evidence(client, sid, keeper, actors[0], MESSAGE, "我请阿岚把林守潮留下的留言摊在柜台上，大家一起核对。")

    if branch != "skipped":
        _register_and_roll(client, sid, keeper, success=branch == "found", calls=calls)
        rolled = state(client, sid)
        fields = {"delivery": "in_person", "recipient__investigator-1": "true"}
        if branch == "failed":
            invalid = _post(client, rolled, "report", **fields, narration=FALLBACK, share_linked_clue="true")
            assert invalid.status_code == 400 and state(client, sid) == rolled
        response = _post(client, rolled, "report", **fields, narration=REPORT if branch == "found" else FALLBACK,
                         share_linked_clue="true" if branch == "found" else "false")
        assert response.status_code == 303, response.text
        reported = state(client, sid)
        assert reported.npc_investigations[0].status == "reported"
        assert reported.investigator_scenes == rolled.investigator_scenes
        assert reported.canonical_state.world_time_state == rolled.canonical_state.world_time_state
        clue = next(item for item in reported.scenario.clues if item.clue_id == LEDGER)
        inner = next(item for item in reported.scenario.scenes if item.scene_id == MECHANISM)
        assert (CONTRADICTION in reported.progress_state.completed_beats) == (branch == "found")
        assert clue.status == (ClueProgressState.PRIVATE_TO_ACTOR if branch == "found" else ClueProgressState.UNDISCOVERED)
        with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
            assert state(restarted, sid) == reported
            for index, actor in enumerate(actors):
                service = restarted.app.state.session_service
                view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
                known = branch == "found" and index == 0
                assert is_scene_known_to_investigator(inner, actor) == known
                for output in (view.model_dump_json(), restarted.get(f"/app/sessions/{sid}/investigator/{actor}/recap").text):
                    assert (clue.text in output) == known
                    assert ((REPORT if branch == "found" else FALLBACK) in output) == (index == 0)
                    assert all(value not in output for value in (plan.assignment, plan.title, PLAN,
                                                                  reported.npc_investigations[0].task_id))
                assert (MECHANISM in view.model_dump_json()) == known
        if branch == "found":
            _share_with_party(client, sid, keeper, actors)

    if branch == "failed":
        declaration, receipt = _declare_and_check(client, sid, actor_id=actors[1], roll_total=90,
                                                  action_text="我试着读出柜台上潮湿复写纸的压痕。")
        partial = _resolve_check(client, sid, source_action_id=declaration["action_id"],
                                 receipt_action_id=receipt["action_id"], operator_id=keeper,
                                 clue_id=LEDGER, outcome="partial_fail_forward",
                                 narration="压痕读不全，但阿岚承认原册就在柜台，请她取出来核对。")
        assert partial.status_code == 201, partial.text
        assert CONTRADICTION not in state(client, sid).progress_state.completed_beats
    if branch != "found":
        _read_evidence(client, sid, keeper, actors[1], LEDGER, "我请阿岚自愿出示原册，大家核对缺页与来客时间。")
    assert CONTRADICTION in state(client, sid).progress_state.completed_beats
    _move_party(client, sid, keeper, MECHANISM)
    _read_evidence(client, sid, keeper, actors[3], "clue.fog_harbor_tide_mechanism", "我在停机时读出维护刻度并比对钢索。")
    _move_party(client, sid, keeper, CAVE)
    _read_evidence(client, sid, keeper, actors[0], "clue.fog_harbor_cave_signal", "我在洞口高台倾听并核对短信上的信号。")
    assert _conclude(client, sid, keeper, FULL).status_code == 400
    _confirm_fog_harbor_rescue(client, session_id=sid, keeper_id=keeper)
    _read_evidence(client, sid, keeper, actors[2], "clue.fog_harbor_smuggling_manifest", "我请脱险的林守潮指认货签并当场核对原件。")
    _move_party(client, sid, keeper, INN)
    result = _conclude(client, sid, keeper, FULL)
    assert result.status_code == 201, result.text
    final = state(client, sid)
    assert final.status == SessionStatus.COMPLETED and final.scenario_resolution.eligibility_met
    assert final.scenario_resolution.override_reason is None
    assert len(final.npc_investigations) == (0 if branch == "skipped" else 1)
    if branch == "skipped":
        assert final.canonical_state.npc_runtime[SHEN] == shen
    assert calls == ([] if branch == "skipped" else [65])
