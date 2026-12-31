from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application import npc_investigation
from coc_runner.config import Settings
from coc_runner.domain.dice import D100Roll, roll_d100
from coc_runner.domain.models import ClueProgressState, ParticipantAttendanceState, SessionState, ViewerRole, VisibilityScope
from coc_runner.main import create_app
from tests.test_authored_npc_schedule import clock, state
from tests.test_keeper_npc_schedule import _advance
from tests.test_keeper_npc_relocation import _save
from tests.test_keeper_timed_plot import move, setup


SECRET = "查访私密标记：老陈认出只有邮局才用的暗记。"
REPORT = "他查到两张凭条，请你核对收件人。"
FALLBACK = "这一趟没拿到原件，但值班员愿意稍后复查；另一份收据还在仓库。"


def _introduce(client: TestClient, sid: str, *, only_first: bool = False) -> None:
    current = state(client, sid)
    scope = {"visibility_scope": "investigator_private", "recipient_actor_id": "investigator-1"} if only_first else {}
    result = client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version,
        "narration_text": "退休邮差老陈介绍自己，愿意核对收件记录。", "narration_confirmed": True,
        "npc_outcome": {"npc_id": current.scenario.npcs[0].npc_id, "stance": "愿意帮忙",
                        "present_in_current_scene": True, "update_confirmed": True}, **scope,
    })
    assert result.status_code == 201, result.text


def _fields(current: SessionState, **changes: Any) -> dict[str, Any]:
    return {"operator_id": current.keeper_id, "expected_state_version": current.state_version, "confirmed": "true", **changes}


def _post(client: TestClient, current: SessionState, step: str, **values: Any):
    route = f"/app/sessions/{current.session_id}/keeper/npc-investigation"
    suffix = "start" if step == "start" else f"{current.npc_investigations[0].task_id}/{step}"
    return client.post(f"{route}/{suffix}", data=_fields(current, **values), follow_redirects=False)


def _start(client: TestClient, current: SessionState, **changes: Any):
    args = {"npc_id": current.scenario.npcs[0].npc_id, "assignment": SECRET, "skill": "图书馆使用", "skill_value": "60",
            "difficulty": "hard", "dice_modifier": "1", "duration_minutes": "30", "clue_id": current.scenario.clues[0].clue_id}
    return _post(client, current, "start", **(args | changes))


def _fix_roll(monkeypatch: pytest.MonkeyPatch, *, total_at_most: int | None = None) -> list[int]:
    calls: list[int] = []

    def roll(target: int, *, bonus_dice: int, penalty_dice: int) -> D100Roll:
        calls.append(target)
        for seed in range(1000):
            result = roll_d100(target, seed=seed, bonus_dice=bonus_dice, penalty_dice=penalty_dice)
            acceptable = result.total > 60 if total_at_most is None else result.total <= total_at_most
            if acceptable:
                return result
        raise AssertionError("No seeded test roll")

    monkeypatch.setattr(npc_investigation, "roll_d100", roll)
    return calls


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_npc_cross_day_check_and_report_are_separate_and_scoped(client: TestClient, count: int, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fix_roll(monkeypatch, total_at_most=30)
    sid = setup(client, count)
    _introduce(client, sid)
    assert _start(client, state(client, sid)).status_code == 400
    assert clock(client, sid).status_code == 201
    before = state(client, sid)
    assert _start(client, before, clue_id="not-a-clue").status_code == 400
    assert _start(client, before, confirmed="false").status_code == 400
    assert state(client, sid) == before
    assert _start(client, before).status_code == 303
    started = state(client, sid)
    task = started.npc_investigations[0]
    assert (task.due_day, task.due_minute, task.start_elapsed, task.status) == (6, 0, 0, "pending")
    assert _start(client, started).status_code == 400
    assert _post(client, started, "roll").status_code == 400
    assert calls == [] and state(client, sid) == started
    assert started.canonical_state == before.canonical_state
    move(client, started, "investigator-1", 1)
    _advance(client, sid, minutes=30)
    due = state(client, sid)
    assert due.npc_investigations[0].roll is None
    assert "到时间了，等你处理" in client.get(f"/app/sessions/{sid}/keeper").text
    assert _post(client, due, "roll").status_code == 303
    rolled = state(client, sid)
    assert calls == [60] and rolled.npc_investigations[0].succeeded
    assert rolled.canonical_state == due.canonical_state and rolled.scenario == due.scenario
    assert rolled.authoritative_actions == due.authoritative_actions and rolled.progress_state == due.progress_state
    assert _post(client, rolled, "roll").status_code == 400 and calls == [60]
    request = {"narration": REPORT, "recipient__investigator-1": "true", "share_linked_clue": "true"}
    assert _post(client, rolled, "report", delivery="in_person", **request).status_code == 400
    stale = _post(client, rolled, "report", delivery="remote", expected_state_version=due.state_version, **request)
    assert stale.status_code == 409 and REPORT in stale.text and stale.headers["cache-control"] == "no-store"
    assert state(client, sid) == rolled
    posted = _post(client, rolled, "report", delivery="remote", **request)
    assert posted.status_code == 303, posted.text[:2000]
    final = state(client, sid)
    assert final.npc_investigations[0].status == "reported"
    assert final.npc_investigations[0].report_event_id == final.timeline[-1].event_id
    assert final.timeline[-1].visible_to == ["investigator-1"]
    assert final.scenario.clues[0].status == ClueProgressState.PRIVATE_TO_ACTOR
    assert final.scenario.clues[0].owner_actor_ids == ["investigator-1"]
    assert final.scenario.clues[0].discovered_by == []
    assert final.canonical_state.npc_runtime == before.canonical_state.npc_runtime
    assert final.canonical_state.world_time_state == due.canonical_state.world_time_state
    assert final.investigator_scenes == due.investigator_scenes
    assert _post(client, final, "report", delivery="remote", **request).status_code == 400
    for index in range(1, count + 1):
        actor = f"investigator-{index}"
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        for output in (view.model_dump_json(), client.get(f"/app/sessions/{sid}/investigator/{actor}/recap").text):
            assert (REPORT in output) is (index == 1)
            assert (final.scenario.clues[0].text in output) is (index == 1)
            assert all(secret not in output for secret in (SECRET, task.task_id, "npc_investigations", "骰点只有主持人看得到"))
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert state(restarted, sid) == final
        exported = restarted.get(f"/app/sessions/{sid}/keeper/module/export")
        assert exported.status_code == 200 and SECRET not in exported.text and task.task_id not in exported.text


def test_failure_reports_a_direction_without_revealing_or_removing_clue(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _fix_roll(monkeypatch)
    sid = setup(client, 2)
    _introduce(client, sid, only_first=True)
    assert clock(client, sid).status_code == 201
    assert _start(client, state(client, sid), dice_modifier="-1").status_code == 303
    _advance(client, sid, minutes=30)
    assert _post(client, state(client, sid), "roll").status_code == 303
    before = state(client, sid)
    assert before.npc_investigations[0].roll.penalty_dice == 1 and not before.npc_investigations[0].succeeded
    req = {"delivery": "in_person", "narration": FALLBACK, "recipient__investigator-1": "true"}
    assert _post(client, before, "report", **req, share_linked_clue="true").status_code == 400
    assert _post(client, before, "report", **req, **{"recipient__investigator-2": "true"}).status_code == 400
    assert state(client, sid) == before
    assert _post(client, before, "report", **req).status_code == 303
    after = state(client, sid)
    assert after.scenario == before.scenario and after.progress_state == before.progress_state
    assert FALLBACK in after.timeline[-1].text and after.timeline[-1].visible_to == ["investigator-1"]


def test_changed_npc_location_blocks_roll_and_cancel_does_not_roll(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fix_roll(monkeypatch)
    sid = setup(client, 1)
    _introduce(client, sid)
    assert clock(client, sid).status_code == 201
    assert _start(client, state(client, sid)).status_code == 303
    current = state(client, sid)
    result = client.post(f"/sessions/{sid}/keeper/npcs/{current.scenario.npcs[0].npc_id}/location", json={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version,
        "target_scene_id": current.scenario.scenes[2].scene_id, "reason": "NPC 改变了计划。", "relocation_confirmed": True,
    })
    assert result.status_code == 201, result.text
    _advance(client, sid, minutes=30)
    due = state(client, sid)
    rejected = _post(client, due, "roll")
    assert rejected.status_code == 400 and "这次查访暂停了，请先继续" in rejected.text
    assert state(client, sid) == due and calls == []
    assert _post(client, due, "cancel", reason="临时改去灯塔").status_code == 303
    cancelled = state(client, sid)
    assert cancelled.npc_investigations[0].status == "cancelled"
    assert _start(client, cancelled).status_code == 400
    assert calls == [] and state(client, sid) == cancelled


def test_report_preserves_earlier_clue_owner_and_rejects_absent_actor(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _fix_roll(monkeypatch, total_at_most=30)
    sid = setup(client, 3)
    _introduce(client, sid)
    assert clock(client, sid).status_code == 201
    current = state(client, sid)
    original = current.scenario.clues[0]
    original.status = ClueProgressState.PRIVATE_TO_ACTOR
    original.visibility_scope = VisibilityScope.INVESTIGATOR_PRIVATE
    original.visible_to = original.discovered_by = original.owner_actor_ids = ["investigator-2"]
    original.discovered_via = "earlier_reviewed_discovery"
    current.participant_attendance["investigator-3"] = ParticipantAttendanceState(
        actor_id="investigator-3", status="absent", absence_reason="本回合离桌", updated_by_operator_id=current.keeper_id,
    )
    _save(client, sid, current)
    assert _start(client, state(client, sid)).status_code == 303
    _advance(client, sid, minutes=30)
    assert _post(client, state(client, sid), "roll").status_code == 303
    rolled = state(client, sid)
    kwargs = {"delivery": "remote", "narration": REPORT, "share_linked_clue": "true"}
    assert _post(client, rolled, "report", **kwargs, **{"recipient__investigator-3": "true"}).status_code == 400
    assert state(client, sid) == rolled
    assert _post(client, rolled, "report", **kwargs, **{"recipient__investigator-1": "true"}).status_code == 303
    after = state(client, sid)
    clue = after.scenario.clues[0]
    assert clue.visible_to == ["investigator-2", "investigator-1"]
    assert clue.owner_actor_ids == ["investigator-2", "investigator-1"] and clue.discovered_by == ["investigator-2"]
    assert clue.discovered_via == "earlier_reviewed_discovery"
    assert after.timeline[-1].visible_to == ["investigator-1"]


def test_concurrent_confirmation_and_failed_save_leave_no_duplicate_receipt(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _fix_roll(monkeypatch, total_at_most=30)
    sid = setup(client, 1)
    _introduce(client, sid)
    assert clock(client, sid).status_code == 201
    assert _start(client, state(client, sid)).status_code == 303
    _advance(client, sid, minutes=30)
    due = state(client, sid)
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(lambda _: _post(client, due, "roll").status_code, range(2)))
    assert statuses == [303, 409]
    rolled = state(client, sid)
    assert len([e for e in rolled.timeline if e.structured_payload.get("type") == "keeper_npc_investigation_rolled"]) == 1

    def fail(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("simulated report save failure")

    monkeypatch.setattr(client.app.state.session_service.repository, "save", fail)
    with pytest.raises(RuntimeError, match="simulated report save failure"):
        _post(client, rolled, "report", delivery="in_person", narration=REPORT, share_linked_clue="true",
              **{"recipient__investigator-1": "true"})
    assert state(client, sid) == rolled


def test_network_role_and_origin_must_be_keeper(tmp_path: Path) -> None:
    origin = "http://127.0.0.1:8891"
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'npc-investigation.sqlite').as_posix()}", local_llm_enabled=False))

    def network() -> TestClient:
        return TestClient(app, base_url=origin, client=("127.0.0.1", 43000), headers={"origin": origin})

    with network() as keeper, network() as player:
        sid = setup(keeper, 2)
        _introduce(keeper, sid)
        assert clock(keeper, sid).status_code == 201
        assert _start(keeper, state(keeper, sid)).status_code == 303
        current = state(keeper, sid)
        player.get(f"/app/sessions/{sid}/join")
        player.post(f"/app/sessions/{sid}/join", data={"code": app.state.session_role_access.code_for(sid, "investigator-1")})
        assert player.get(f"/app/sessions/{sid}/investigator/investigator-1").status_code == 200
        denied = _post(player, current, "cancel", reason=SECRET)
        assert denied.status_code == 403 and SECRET not in denied.text
        route = f"/app/sessions/{sid}/keeper/npc-investigation/{current.npc_investigations[0].task_id}/roll"
        assert keeper.post(route, data=_fields(current), headers={"origin": "http://foreign.test"}).status_code == 403
        assert state(keeper, sid) == current
