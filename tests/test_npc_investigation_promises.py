from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.session_autosaves import SessionAutosaveService
from coc_runner.domain.models import ParticipantAttendanceState, PlayerActionRequest, SessionState, ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.main import create_app
from tests.restore_helpers import restore_form
from tests.test_authored_npc_continuity import finish
from tests.test_authored_npc_investigation import PRIVATE, TITLE, arrive, payload, prepared_path, start
from tests.test_authored_npc_schedule import clock, state
from tests.test_keeper_npc_investigation import _fix_roll, _introduce, _post
from tests.test_keeper_npc_relocation import _save
from tests.test_keeper_npc_schedule import _advance
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, form_payload
from tests.test_original_scenario_follow_up import _create_follow_up, _form


ANSWER = "我只查旧收据，不会把寄件人的地址交给你。"
REPORT = "老陈捎来一张凭条。"


def authored() -> ScenarioAuthoringDraft:
    data = payload()
    for plan in data["npc_investigation_plans"]:
        plan["requires_witnessed_promise"] = True
    data["npcs"].append(dict(data["npcs"][0], key=2, name="码头值班员"))
    return ScenarioAuthoringDraft.model_validate(data)


def setup(client: TestClient, count: int = 2) -> str:
    sid = create(client, form_payload(count=count) | draft_form_values(authored()))
    initial = state(client, sid)
    assert client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": initial.keeper_id, "expected_state_version": initial.state_version, "target_status": "active",
    }, follow_redirects=False).status_code == 303
    _introduce(client, sid)
    assert clock(client, sid).status_code == 201
    return sid


def promise(client: TestClient, current: SessionState, index: int = 0, **changes: Any) -> Response:
    plan = current.scenario.npc_investigation_plans[index]
    return client.post(f"/app/sessions/{current.session_id}/keeper/npc-conversations", data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version, "kind": "promise",
        "publish_to_witnesses": "true", "record_confirmed": "true", "text": ANSWER,
        "npc_id": plan.npc_id, "investigation_plan_id": plan.plan_id, **changes,
    }, follow_redirects=False)


def follow(client: TestClient, current: SessionState, status: str, text: str) -> Response:
    key = current.npc_conversations[-1].record_id
    return client.post(f"/app/sessions/{current.session_id}/keeper/npc-conversations/{key}/follow-up", data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version,
        "status": status, "note": text, "follow_up_confirmed": "true",
    }, follow_redirects=False)


def test_author_can_choose_between_independent_and_promised_searches(client: TestClient) -> None:
    data = authored().model_dump(mode="json")
    del data["npc_investigation_plans"][1]["requires_witnessed_promise"]
    draft = ScenarioAuthoringDraft.model_validate(data)
    response = client.post("/app/scenarios/import", files={"scenario_file": ("draft.json", draft.portable_json(), "application/json")})
    assert response.status_code == 200 and "须当面约定" in response.text
    fields = EditorForm(response.text).values
    assert fields["search_4_requires_witnessed_promise"] == "true"
    assert "search_8_requires_witnessed_promise" not in fields
    assert parse_draft(fields).model_dump(mode="json") == data
    with pytest.raises(ValueError, match="当面约定"):
        parse_draft(fields | {"search_4_requires_witnessed_promise": "yes"})
    data["npc_investigation_plans"][0]["requires_witnessed_promise"] = "true"
    with pytest.raises(ValidationError):
        ScenarioAuthoringDraft.model_validate(data)


def test_attitude_unrelated_promises_and_keeper_only_records_do_not_start_a_search(client: TestClient) -> None:
    sid = setup(client)
    current = state(client, sid)
    path = prepared_path(current, 1)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "等待 NPC 当面答应这项查访" in page and path not in page
    assert start(client, current, index=1).status_code == 400
    assert start(client, current, index=1, investigation_plan_id="fake").status_code == 400
    for changes in ({"publish_to_witnesses": "false"}, {"kind": "statement"}, {"investigation_plan_id": "wrong"},
                    {"record_confirmed": "false"}, {"npc_id": current.scenario.npcs[1].npc_id}):
        assert promise(client, current, **changes).status_code == 400
    assert state(client, sid) == current
    assert promise(client, current, investigation_plan_id="", text="我答应你保守秘密。").status_code == 303
    assert promise(client, state(client, sid)).status_code == 303
    recorded = state(client, sid)
    assert promise(client, recorded).status_code == 400
    assert start(client, recorded, index=1).status_code == 400
    assert start(client, recorded).status_code == 400  # Agreed, but not at the warehouse yet.
    assert state(client, sid) == recorded
    assert start(client, arrive(client, sid)).status_code == 303


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_private_answer_enables_only_that_plan_without_exposing_keeper_material(
    client: TestClient, count: int,
) -> None:
    sid = setup(client, count)
    service = client.app.state.session_service
    source = service.submit_player_action(sid, PlayerActionRequest(
        actor_id="investigator-1", action_text="您能去仓库查一查吗？", visibility_scope="investigator_private",
        expected_state_version=state(client, sid).state_version,
    )).authoritative_action
    current = state(client, sid)
    plan = current.scenario.npc_investigation_plans[0]
    path = f"/app/sessions/{sid}/keeper/npc-dialogue-resolution"
    data = {"operator_id": current.keeper_id, "expected_state_version": current.state_version,
            "source_player_action_id": source.action_id, "kind": "promise", "npc_id": plan.npc_id,
            "investigation_plan_id": plan.plan_id, "text": ANSWER, "dialogue_confirmed": "true"}
    assert client.post(path, data=data | {"kind": "statement"}).status_code == 400
    assert state(client, sid) == current
    assert client.post(path, data=data, follow_redirects=False).status_code == 303
    promised = state(client, sid)
    assert not inspect_player_turn(promised).source_actions
    assert promised.npc_conversations[-1].heard_by_actor_ids == ["investigator-1"]
    assert not promised.npc_investigations
    assert start(client, arrive(client, sid)).status_code == 303
    for participant in current.participants:
        actor = participant.actor_id
        view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        assert (ANSWER in view.model_dump_json()) == (actor == "investigator-1")
        for output in (view.model_dump_json(), client.get(f"/app/sessions/{sid}/investigator/{actor}").text,
                       client.get(f"/app/sessions/{sid}/investigator/{actor}/recap").text):
            assert not any(token in output for token in (PRIVATE, TITLE, plan.plan_id, "investigation_plan_id",
                                                        "requires_witnessed_promise", "不供出家人住址"))
            if actor != "investigator-1":
                assert ANSWER not in output


def test_absent_investigator_cannot_be_the_witness(client: TestClient) -> None:
    sid = setup(client)
    current = state(client, sid)
    current.participant_attendance["investigator-1"] = ParticipantAttendanceState(
        actor_id="investigator-1", status="absent", updated_by_operator_id=current.keeper_id, absence_reason="暂离",
    )
    _save(client, sid, current)
    assert promise(client, state(client, sid)).status_code == 303
    assert state(client, sid).npc_conversations[0].heard_by_actor_ids == ["investigator-2"]


def test_improvised_task_cannot_replace_reserved_clue_or_assignment(client: TestClient) -> None:
    sid = setup(client)
    current = arrive(client, sid)
    plan = current.scenario.npc_investigation_plans[0]
    independent = {"npc_id": plan.npc_id, "assignment": "核对送达路线。", "skill": "侦查", "skill_value": "40",
                   "difficulty": "regular", "dice_modifier": "0", "duration_minutes": "12"}
    for change in ({"clue_id": plan.clue_id}, {"assignment": PRIVATE.replace("查访", "查 访")}):
        result = _post(client, current, "start", **(independent | change))
        assert result.status_code == 400 and "请按原方案登记" in result.text
        assert state(client, sid) == current
    assert _post(client, current, "start", **independent).status_code == 303


def test_withdrawal_stops_roll_and_later_report_without_consuming_another_roll(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _fix_roll(monkeypatch, total_at_most=30)
    sid = setup(client)
    assert promise(client, state(client, sid)).status_code == 303
    assert start(client, arrive(client, sid)).status_code == 303
    _advance(client, sid, minutes=40)
    due = state(client, sid)
    assert follow(client, due, "closed", "他不愿冒险，先暂停。").status_code == 303
    stopped = state(client, sid)
    assert _post(client, due, "roll").status_code == 409
    assert _post(client, stopped, "roll").status_code == 400
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "约定暂停" in page and "结算 NPC 调查检定" not in page and "确认取消 NPC 调查" in page
    assert calls == [] and state(client, sid) == stopped
    assert follow(client, stopped, "open", "人已离开，他同意继续。").status_code == 303
    assert _post(client, state(client, sid), "roll").status_code == 303
    rolled = state(client, sid)
    assert follow(client, rolled, "closed", "他改口，暂不外传。").status_code == 303
    withdrawn = state(client, sid)
    report = {"delivery": "remote", "recipient__investigator-1": "true", "share_linked_clue": "true", "narration": REPORT}
    assert _post(client, withdrawn, "report", **report).status_code == 400
    assert state(client, sid) == withdrawn
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "确认发送 NPC 回报" not in page and "确认仅留私档" in page
    assert follow(client, withdrawn, "open", "可以单独交给来问的人。").status_code == 303
    assert _post(client, state(client, sid), "report", **report).status_code == 303
    final = state(client, sid)
    assert calls == [65] and final.npc_investigations[0].roll == rolled.npc_investigations[0].roll
    assert final.npc_conversations[0].status == "open"
    assert final.scenario.clues[0].visible_to == ["investigator-1"]
    assert REPORT not in client.get(f"/app/sessions/{sid}/investigator/investigator-2").text
    assert follow(client, final, "fulfilled", "他按约送来了凭条。").status_code == 303


def test_promise_survives_restart_and_restoration_but_not_new_case_permission(client: TestClient) -> None:
    sid = setup(client)
    current = state(client, sid)
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: promise(client, current, index=1).status_code, range(2))) == [303, 409]
    promised = state(client, sid)
    assert len(promised.npc_conversations) == 1
    assert start(client, promised, index=1).status_code == 303
    pending = state(client, sid)
    for field, value in (("source_session_id", "forged"), ("source_event_id", "forged"),
                         ("npc_id", pending.scenario.npcs[1].npc_id), ("investigation_plan_id", None),
                         ("heard_by_actor_ids", ["investigator-2"])):
        forged = pending.model_dump(mode="json")
        forged["npc_conversations"][0][field] = value
        with pytest.raises(ValidationError):
            SessionState.model_validate(forged)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert state(resumed, sid) == pending
        saved = SessionAutosaveService(resumed.app.state.session_service).list_page(sid).items[0]
        path, fields = restore_form(resumed, sid, "autosave", saved.snapshot_id)
        result = resumed.post(path, data=fields | {"expected_snapshot_version": str(saved.version)}, follow_redirects=False)
        assert result.status_code == 303
        copy = result.headers["location"].split("/")[3]
        assert copy != sid and state(resumed, copy).npc_conversations == pending.npc_conversations
        _advance(resumed, copy, minutes=10)
        assert _post(resumed, state(resumed, copy), "roll").status_code == 303
    assert state(client, sid) == pending
    assert follow(client, pending, "closed", "查访已取消。").status_code == 303
    assert _post(client, state(client, sid), "cancel", reason="任务结束").status_code == 303
    finish(client, sid)
    child = _create_follow_up(client, sid, _form(client, sid) | draft_form_values(authored()))
    inherited = state(client, child).npc_conversations[0]
    assert inherited.text == ANSWER and inherited.investigation_plan_id is None
    assert state(client, sid).npc_conversations[0].investigation_plan_id
