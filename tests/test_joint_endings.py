from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion
from coc_runner.config import Settings
from coc_runner.infrastructure.local_campaign_archive import export_campaign_bundle, prepare_campaign_restore
from coc_runner.main import create_app
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_authored_npc_placement import focus, move, update
from tests.test_authored_npc_schedule import clock, state
from tests.test_authored_split_group_decisions import send
from tests.test_authored_timed_plot_ending import conclude, ending_card
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_clock_plan import plan
from tests.test_keeper_npc_investigation import _fields
from tests.test_keeper_npc_schedule import _advance
from tests.test_long_scenario_authoring import EditorForm
from tests.test_npc_dispatch import dispatch
from tests.test_npc_investigation_routes import fixed_total
from tests.test_original_scenario_authoring import create
from tests.test_web_session_role_access import _network_client


def opening(client: TestClient, count: int = 1) -> str:
    fields = EditorForm(client.get("/app/scenarios/examples/three-minute-tide").text).values
    sid = create(client, fields | {
        "keeper_name": "守秘人", "financial_reference": "modern",
        "campaign_era_review_confirmed": "true", "authoring_confirmed": "true",
        **{f"investigator_{i}_name": f"接船人{i}" for i in range(1, count + 1)},
    })
    current = state(client, sid)
    response = client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version, "target_status": "active",
    }, follow_redirects=False)
    assert response.status_code == 303
    assert clock(client, sid, 1).status_code == 201
    return sid


def assign(client: TestClient, sid: str) -> None:
    current = state(client, sid)
    result = dispatch(client, current, *(p.plan_id for p in current.scenario.npc_investigation_plans))
    assert result.status_code == 303, result.text[:400]


def meet(client: TestClient, sid: str) -> None:
    actor = "investigator-1"
    move(client, sid, [actor], 2)
    here = state(client, sid)
    if here.current_scene.scene_id != here.scenario.scenes[1].scene_id:
        focus(client, sid, actor)
    response = update(client, sid, state(client, sid).scenario.npcs[0].npc_id,
                      stance="同意协助", public_note="许弦当面约好用电话联系。")
    assert response.status_code == 201, response.text[:400]
    move(client, sid, [actor], 1)


def rule(client: TestClient, sid: str, count: int = 1, *, retreat: bool = False) -> None:
    actors = [f"investigator-{i+1}" for i in range(count)]
    text = "我改用手势疏散。" if retreat else "我在总台协助切断广播。"
    ids = [submit_choice(client, sid, actor, text) for actor in actors]
    current = state(client, sid)
    beat = current.scenario.conclusions[-1 if retreat else 0].required_completed_beat_ids[0]
    if count > 1:
        assert send(client, current, 0, ids[:-1], actors[:-1]).status_code == 400
    result = send(client, current, 0, ids, actors, confirmed_beat_id=beat,
                  narration_text="队尾开始疏散。" if retreat else "广播已停。")
    assert result.status_code == 201, result.text[:400]


def step(client: TestClient, sid: str, index: int, name: str, **changes: str) -> Response:
    current = state(client, sid)
    task = current.npc_investigations[index]
    return client.post(f"/app/sessions/{sid}/keeper/npc-investigation/{task.task_id}/{name}",
                       data=_fields(current, **changes), follow_redirects=False)


def available(snapshot: SessionState) -> list[int]:
    return [i for i, ending in enumerate(snapshot.scenario.conclusions)
            if assess_scenario_conclusion(snapshot, ending).eligible]


def settle(client: TestClient, sid: str, rolls: tuple[int, int], monkeypatch: pytest.MonkeyPatch) -> None:
    for index, total in enumerate(rolls):
        calls = fixed_total(monkeypatch, total)
        result = step(client, sid, index, "roll")
        assert result.status_code == 303 and calls == [65], result.text[:400]
    assert not available(state(client, sid))
    assert step(client, sid, 1, "withhold", reason="岸上暂不公开").status_code == 303
    assert "等待回信" in ending_card(client, state(client, sid))
    _advance(client, sid, minutes=1)
    assert not available(state(client, sid))
    assert step(client, sid, 0, "report", delivery="remote", narration="船侧的单独回信。",
                **{"recipient__investigator-1": "true"}).status_code == 303


@pytest.mark.parametrize(("count", "rolls", "expected"), [
    (1, (32, 65), 0), (2, (32, 66), 1), (3, (33, 65), 2), (4, (33, 66), 3),
])
def test_group_and_remote_results_require_both_private_rolls_and_reply(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, count: int, rolls: tuple[int, int], expected: int,
) -> None:
    sid = opening(client, count)
    meet(client, sid)
    assign(client, sid)
    assert "在岗，可核对现场声明" in client.get(f"/app/sessions/{sid}/keeper").text
    rule(client, sid, count)
    current = state(client, sid)
    assert not available(current)
    assert "待核对多线结局" in ending_card(client, current)
    assert 'name="override_confirmed"' not in ending_card(client, current)
    _advance(client, sid, minutes=3)
    settle(client, sid, rolls, monkeypatch)
    final = state(client, sid)
    assert available(final) == [expected]
    wrong = conclude(client, final, (expected + 1) % 4, override_confirmed=True, override_reason="想换个结局")
    assert wrong.status_code == 400 and state(client, sid) == final
    result = conclude(client, final, expected)
    assert result.status_code == 201, result.text[:400]


@pytest.mark.parametrize("case", ["after", "interrupted", "cancelled", "expired", "rolled"])
def test_a_missed_rendezvous_is_not_a_failed_roll_or_an_automatic_loss(
    client: TestClient, case: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid = opening(client)
    if case != "after":
        assign(client, sid)
    if case == "interrupted":
        assert step(client, sid, 0, "suspend", reason="暂时离岗").status_code == 303
    if case == "cancelled":
        assert step(client, sid, 0, "cancel", reason="放弃听音").status_code == 303
    if case == "expired":
        _advance(client, sid, 4)
    if case == "rolled":
        _advance(client, sid, 3)
        fixed_total(monkeypatch, 15)
        assert step(client, sid, 0, "roll").status_code == 303
    rule(client, sid)
    if case == "after":
        assert "不能事后补派" in ending_card(client, state(client, sid))
        assign(client, sid)
    if case == "interrupted":
        assert step(client, sid, 0, "resume").status_code == 303
    if case in {"after", "interrupted"}:
        _advance(client, sid, 3)
        for i in (0, 1):
            fixed_total(monkeypatch, 15)
            assert step(client, sid, i, "roll").status_code == 303
        _advance(client, sid, 1)
        for i in (0, 1):
            assert step(client, sid, i, "withhold", reason="仅留私档").status_code == 303
    current = state(client, sid)
    assert not available(current)
    assert ("已取消，不计作检定未达标" if case == "cancelled" else "不在岗") in ending_card(client, current)
    if case == "interrupted":
        rule(client, sid, retreat=True)
        rescued = state(client, sid)
        assert available(rescued) == [4]
        assert conclude(client, rescued, 4).status_code == 201


def test_restored_case_keeps_witnesses_and_only_the_actual_report_recipient(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "original"
    db = home / "local-data" / "campaigns.sqlite"
    db.parent.mkdir(parents=True)
    settings = Settings(db_url=f"sqlite:///{db.as_posix()}", local_llm_enabled=False)
    with TestClient(create_app(settings)) as client:
        sid = opening(client, count=2)
        meet(client, sid)
        assign(client, sid)
        _advance(client, sid, 3)
        rule(client, sid, count=2)
        settle(client, sid, (15, 15), monkeypatch)
        saved = state(client, sid)
    bundle = export_campaign_bundle(home, tmp_path / "tide.cocsave")
    target = tmp_path / "restored"
    target.mkdir()
    with prepare_campaign_restore(target, bundle) as review:
        restored = review.restore().restored_path
    with TestClient(create_app(settings.model_copy(update={"db_url": f"sqlite:///{restored.as_posix()}"}))) as client:
        current = state(client, sid)
        assert current == saved and available(current) == [0]
        for index in (1, 2):
            actor = f"investigator-{index}"
            with _network_client(client.app) as player:
                _join(player, actor, sid)
                url = f"/app/sessions/{sid}/investigator/{actor}"
                pages = player.get(url).text + player.get(url + "/recap").text
                assert ("船侧的单独回信" in pages) == (index == 1)
                for secret in ("岸上暂不公开", "多线结局", "船岸同时向前", "joint_fronts", "辨出船侧倒放的声轨"):
                    assert secret not in pages
        for attribute in ("resolution_event_id", "withheld_event_id"):
            bad = saved.model_copy(deep=True)
            left, right = bad.npc_investigations
            setattr(right, attribute, left.resolution_event_id if attribute == "resolution_event_id" else left.report_event_id)
            assert not available(bad)
        forgery = saved.model_copy(deep=True)
        event_id = forgery.npc_investigations[0].report_event_id
        receipt = next(a for a in forgery.audit_log if a.details.get("event_id") == event_id)
        receipt.details["npc_id"] = forgery.npc_investigations[1].npc_id
        assert not available(forgery)
        assert conclude(client, current).status_code == 201


def test_clock_plan_stops_for_joint_decision_then_late_reply_without_playing_for_anyone(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid = opening(client)
    assign(client, sid)
    url = f"/app/sessions/{sid}/keeper"
    assert "按计划推进会在多线协同时刻停下" in client.get(url).text
    calls = fixed_total(monkeypatch, 20)
    assert plan(client, sid, "start", hours=0, minutes=10, label="等两站回信").status_code == 303
    paused = state(client, sid)
    assert paused.pending_clock_plan.remaining_minutes == 7 and not calls
    assert "多线协同已到点" in client.get(url).text
    assert not available(paused)
    rule(client, sid)
    for index in (0, 1):
        assert step(client, sid, index, "roll").status_code == 303
    assert plan(client, sid, "resume").status_code == 303
    before = state(client, sid)
    assert before.pending_clock_plan.remaining_minutes == 6
    assert calls == [65, 65] and not available(before)
    assert step(client, sid, 0, "report", delivery="remote", narration="尚未介绍，不应发出。",
                **{"recipient__investigator-1": "true"}).status_code == 400
    assert state(client, sid) == before
    for index in (0, 1):
        assert step(client, sid, index, "withhold", reason="暂不告知").status_code == 303
    assert plan(client, sid, "resume").status_code == 303
    final = state(client, sid)
    assert not final.pending_clock_plan and available(final) == [0]
    assert final.canonical_state.world_time_state.elapsed_minutes_total == 10
