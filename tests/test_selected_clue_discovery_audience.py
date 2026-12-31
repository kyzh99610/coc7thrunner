from __future__ import annotations

from html import escape
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.investigation_memory import archive_investigation_findings
from coc_runner.domain.models import InvestigatorSkillCheckRequest
from coc_runner.main import create_app
from tests import test_keeper_supervised_clue_discovery_resolution as clues
from tests.test_private_investigator_declarations import _declare, _visible
from tests.test_split_party_action_audience import _move


OUTCOME = "shared_with_selected_investigators"
LABEL = "完整发现，只给选中的人"
SIDE = "scene.selected-discovery-side"
RESULT = "留室的两位调查员共同核清了代号栏，离开的同伴尚未看到副联。"


def _setup(client: TestClient, *, private: bool = False) -> tuple[str, dict, dict]:
    scenario = clues._scenario()
    scenario["scenes"].append({"scene_id": SIDE, "title": "室外量测台", "summary": "独立的安全步道。",
                               "revealed": True, "phase": "investigation"})
    sid = clues._start_session(client, participant_count=4, scenario=scenario)
    if private:
        assert _declare(client, sid, "investigator-1", private_action="true", action_text="我私下查阅登记簿。").status_code == 303
        service = client.app.state.session_service
        source = service.repository.get(sid).authoritative_actions[-1].model_dump(mode="json")
        clues._use_rolls(client, [20])
        checked = service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
            actor_id="investigator-1", skill_name="侦查", source_player_action_id=source["action_id"],
            expected_state_version=service.repository.get(sid).state_version,
        ))
        receipt = checked.authoritative_action.model_dump(mode="json")
    else:
        source, receipt = clues._declare_and_check(client, sid)
    _move(client, sid, ["investigator-3", "investigator-4"], SIDE, operator_id=clues.KEEPER_ID)
    return sid, source, receipt


def _payload(client: TestClient, sid: str, source: dict, receipt: dict, **changes: Any) -> dict:
    return {
        "operator_id": clues.KEEPER_ID, "expected_state_version": clues._snapshot(client, sid)["state_version"],
        "source_player_action_id": source["action_id"], "rule_check_receipt_action_id": receipt["action_id"],
        "outcome": OUTCOME, "recipient_actor_ids": ["investigator-1", "investigator-2"],
        "result_narration": RESULT, "resolution_confirmed": True, **changes,
    }


def _resolve(client: TestClient, sid: str, payload: dict) -> Any:
    return client.post(f"/sessions/{sid}/keeper/clues/{clues.CORE_CLUE_ID}/discovery-resolution", json=payload)


def _assert_visible_only_to_selected(client: TestClient, sid: str, text: str = RESULT) -> None:
    json_text = json.dumps(text, ensure_ascii=False)[1:-1]
    for i in range(1, 5):
        actor = f"investigator-{i}"
        view = _visible(client, sid, actor)
        assert (json_text in view) == (i in {1, 2})
        for suffix in ("", "/recap"):
            page = client.get(f"/app/sessions/{sid}/investigator/{actor}{suffix}")
            assert page.status_code == 200
            assert (escape(text) in page.text) == (i in {1, 2})
            assert (escape(clues.CORE_CLUE_TEXT) in page.text) == (i in {1, 2})
    assert text not in client.get(f"/app/sessions/{sid}").text


def test_public_declaration_can_finish_with_explicit_recipients_after_party_splits(client: TestClient) -> None:
    sid, source, receipt = _setup(client)
    before = clues._snapshot(client, sid)
    response = _resolve(client, sid, _payload(client, sid, source, receipt))
    assert response.status_code == 201, response.text
    event = response.json()["authoritative_event"]
    assert event["visibility_scope"] == "shared_subset"
    assert event["visible_to"] == ["investigator-1", "investigator-2"]
    assert event["structured_payload"]["recipient_actor_ids"] == event["visible_to"]
    after = clues._snapshot(client, sid)
    clue = clues._clue(after, clues.CORE_CLUE_ID)
    assert clue["status"] == "private_to_actor" and clue["visible_to"] == event["visible_to"]
    assert source["action_id"] not in clues._pending_action_ids(client, sid)
    for field in ("current_scene", "investigator_scenes", "draft_actions", "reviewed_actions"):
        assert after[field] == before[field]
    assert after["canonical_state"]["world_time_state"] == before["canonical_state"]["world_time_state"]
    for actor, sheet in after["character_states"].items():
        for field in ("current_hit_points", "current_sanity", "current_magic_points", "current_luck"):
            assert sheet[field] == before["character_states"][actor][field]
    _assert_visible_only_to_selected(client, sid)
    _move(client, sid, ["investigator-1"], SIDE, operator_id=clues.KEEPER_ID)
    _move(client, sid, ["investigator-3"], clues.SCENE_ID, operator_id=clues.KEEPER_ID)
    _assert_visible_only_to_selected(client, sid)
    state = client.app.state.session_service.repository.get(sid)
    for i in range(1, 5):
        findings = archive_investigation_findings(state, actor_id=f"investigator-{i}")
        assert [f.summary for f in findings] == ([RESULT] if i in {1, 2} else [])
        if i == 1:
            from coc_runner.api.web_case_memory import render_case_memory_cards
            html = render_case_memory_cards(
                [{"investigation_findings": [f.model_dump(mode="json") for f in findings]}],
                limit=8, include_source_recap_link=False,
            )
            assert RESULT in html


@pytest.mark.parametrize("recipients", [[], ["investigator-1"], ["investigator-1", "investigator-1"],
    ["investigator-2", "investigator-3"], ["investigator-1", "missing"],
    ["investigator-1", clues.KEEPER_ID], ["investigator-1", " investigator-2"],
    ["investigator-1", ""], ["investigator-1", "investigator-2", "investigator-3", "investigator-4", "extra"]])
def test_invalid_recipients_do_not_consume_the_action_or_change_state(client: TestClient, recipients: list[str]) -> None:
    sid, source, receipt = _setup(client)
    before = clues._snapshot(client, sid)
    response = _resolve(client, sid, _payload(client, sid, source, receipt, recipient_actor_ids=recipients))
    assert response.status_code in {400, 422}, response.text
    assert clues._snapshot(client, sid) == before


def test_narrowing_does_not_silently_expand_a_private_declaration(client: TestClient) -> None:
    sid, source, receipt = _setup(client, private=True)
    before = clues._snapshot(client, sid)
    response = _resolve(client, sid, _payload(client, sid, source, receipt))
    assert response.status_code == 400
    assert clues._snapshot(client, sid) == before
    response = _resolve(client, sid, _payload(client, sid, source, receipt, audience_expansion_confirmed=True))
    assert response.status_code == 201, response.text
    _assert_visible_only_to_selected(client, sid)


def test_selected_recipients_outside_original_group_need_explicit_expansion_without_exposing_source(client: TestClient) -> None:
    scenario = clues._scenario()
    scenario["scenes"].append({"scene_id": SIDE, "title": "室外量测台", "summary": "安全步道。", "revealed": True})
    sid = clues._start_session(client, participant_count=4, scenario=scenario)
    _move(client, sid, ["investigator-3", "investigator-4"], SIDE, operator_id=clues.KEEPER_ID)
    assert _declare(client, sid, "investigator-1", private_action="false", action_text="我和留室队友核对登记页。").status_code == 303
    service = client.app.state.session_service
    source = service.repository.get(sid).authoritative_actions[-1].model_dump(mode="json")
    assert source["visibility_scope"] == "shared_subset"
    clues._use_rolls(client, [20])
    checked = service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id="investigator-1", skill_name="侦查", source_player_action_id=source["action_id"],
        expected_state_version=service.repository.get(sid).state_version,
    ))
    receipt = checked.authoritative_action.model_dump(mode="json")
    before = clues._snapshot(client, sid)
    recipients = ["investigator-1", "investigator-3"]
    assert _resolve(client, sid, _payload(client, sid, source, receipt, recipient_actor_ids=recipients)).status_code == 400
    assert clues._snapshot(client, sid) == before
    accepted = _resolve(client, sid, _payload(client, sid, source, receipt,
        recipient_actor_ids=recipients, audience_expansion_confirmed=True))
    assert accepted.status_code == 201
    for i in range(1, 5):
        view = _visible(client, sid, f"investigator-{i}")
        assert (RESULT in view) == (i in {1, 3})
        if i == 3:
            assert source["text"] not in view
    event = accepted.json()["authoritative_event"]
    assert event["visible_to"] == recipients


@pytest.mark.parametrize("change", [{"resolution_confirmed": False}, {"operator_id": "investigator-2"},
                                    {"expected_state_version": 1}, {"rule_check_receipt_action_id": "missing"}])
def test_existing_confirmation_role_version_and_evidence_guards_still_apply(client: TestClient, change: dict) -> None:
    sid, source, receipt = _setup(client)
    before = clues._snapshot(client, sid)
    response = _resolve(client, sid, _payload(client, sid, source, receipt, **change))
    assert response.status_code in {400, 403, 409}
    assert clues._snapshot(client, sid) == before


@pytest.mark.parametrize("outcome", ["shared_with_party", "private_to_investigator", "partial_fail_forward"])
def test_recipient_selection_cannot_be_silently_ignored_by_other_outcomes(client: TestClient, outcome: str) -> None:
    sid, source, receipt = _setup(client)
    before = clues._snapshot(client, sid)
    response = _resolve(client, sid, _payload(client, sid, source, receipt, outcome=outcome))
    assert response.status_code == 422
    assert clues._snapshot(client, sid) == before


def test_independent_selected_discovery_preserves_earlier_knowledge_without_sharing_its_history(client: TestClient) -> None:
    sid = clues._start_session(client, participant_count=4)
    old_source, old_receipt = clues._declare_and_check(client, sid, actor_id="investigator-3")
    assert clues._resolve(client, sid, source_action_id=old_source["action_id"],
        receipt_action_id=old_receipt["action_id"], outcome="private_to_investigator",
        narration="先前仅调查员3核对的个人发现。").status_code == 201
    source, receipt = clues._declare_and_check(client, sid)
    response = _resolve(client, sid, _payload(client, sid, source, receipt))
    assert response.status_code == 201, response.text
    clue = clues._clue(clues._snapshot(client, sid), clues.CORE_CLUE_ID)
    assert set(clue["visible_to"]) == {"investigator-1", "investigator-2", "investigator-3"}
    assert RESULT not in _visible(client, sid, "investigator-3")
    assert "先前仅调查员3核对" not in _visible(client, sid, "investigator-1")
    assert clues.CORE_CLUE_TEXT not in _visible(client, sid, "investigator-4")


def test_no_roll_web_ruling_refresh_restart_and_rollback_keep_explicit_scope(client: TestClient) -> None:
    scenario = clues._scenario()
    scenario["scenes"].append({"scene_id": SIDE, "title": "室外量测台", "summary": "安全步道。", "revealed": True})
    sid = clues._start_session(client, participant_count=4, scenario=scenario)
    assert _declare(client, sid, "investigator-1", private_action="false",
                    action_text="等副联调到后，我和调查员2现场核对栏目。").status_code == 303
    service = client.app.state.session_service
    source = service.repository.get(sid).authoritative_actions[-1]
    _move(client, sid, ["investigator-3", "investigator-4"], SIDE, operator_id=clues.KEEPER_ID)
    before = clues._snapshot(client, sid)
    text = '当面核对的结果 <img src=x onerror="bad()">，不是脚本。'
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert LABEL in page.text and "discovery_recipient__investigator-1" in page.text
    data = {"operator_id": clues.KEEPER_ID, "expected_state_version": before["state_version"],
        "source_player_action_id": source.action_id, "no_check_required_confirmed": "true",
        "no_check_reason": "已明确付出等候副联的时间，此次仅当面核对，无须重复掷骰。",
        "outcome": OUTCOME, "result_narration": text, "resolution_confirmed": "true",
        "discovery_recipient__investigator-1": "true", "discovery_recipient__investigator-2": "true"}
    url = f"/app/sessions/{sid}/keeper/clues/{clues.CORE_CLUE_ID}/discovery-resolution"
    response = client.post(url, data=data, follow_redirects=False)
    marker = response.text.find("没有成功")
    assert response.status_code == 303, response.text[max(0, marker - 100):marker + 700]
    after = clues._snapshot(client, sid)
    for _ in range(2):
        receipt_page = client.get(response.headers["location"])
        assert receipt_page.status_code == 200 and escape(text) in receipt_page.text
        assert text not in receipt_page.text
        assert clues._snapshot(client, sid) == after
    _assert_visible_only_to_selected(client, sid, text)
    assert client.post(url, data=data).status_code == 409
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        resumed.cookies.update(client.cookies)
        assert clues._snapshot(resumed, sid) == after
        _assert_visible_only_to_selected(resumed, sid, text)
        rolled = resumed.post(f"/sessions/{sid}/rollback", json={"target_version": before["state_version"]})
        assert rolled.status_code == 200
        assert clues._clue(clues._snapshot(resumed, sid), clues.CORE_CLUE_ID)["status"] == "undiscovered"
        assert archive_investigation_findings(resumed.app.state.session_service.repository.get(sid), actor_id="investigator-1") == []


def test_a_refused_web_selection_says_why_and_shares_nothing(client: TestClient) -> None:
    sid, source, receipt = _setup(client)
    before = clues._snapshot(client, sid)
    response = client.post(f"/app/sessions/{sid}/keeper/clues/{clues.CORE_CLUE_ID}/discovery-resolution", data={
        "operator_id": clues.KEEPER_ID, "expected_state_version": before["state_version"],
        "source_player_action_id": source["action_id"], "rule_check_receipt_action_id": receipt["action_id"],
        "outcome": OUTCOME, "result_narration": RESULT, "resolution_confirmed": "true",
        "discovery_recipient__investigator-2": "true", "discovery_recipient__investigator-3": "true",
    })
    assert response.status_code == 400
    assert 'class="detail-error"' in response.text and RESULT not in response.text
    assert clues._snapshot(client, sid) == before


@pytest.mark.parametrize("tampered", [["investigator-1", ["investigator-2"]],
    {"investigator-1": True, "investigator-2": True}, ["investigator-1", "missing"]])
def test_archived_findings_fail_closed_on_tampered_recipient_proof(client: TestClient, tampered: Any) -> None:
    sid, source, receipt = _setup(client)
    assert _resolve(client, sid, _payload(client, sid, source, receipt)).status_code == 201
    state = client.app.state.session_service.repository.get(sid).model_copy(deep=True)
    action = state.authoritative_actions[-1]
    event = next(e for e in state.timeline if e.event_id == action.canonical_event_id)
    action.structured_action["recipient_actor_ids"] = tampered
    event.structured_payload["recipient_actor_ids"] = tampered
    assert archive_investigation_findings(state, actor_id="investigator-1") == []


@pytest.mark.parametrize("count", [3, 4])
def test_larger_explicit_audiences_remain_frozen_subsets_not_public(client: TestClient, count: int) -> None:
    sid, source, receipt = _setup(client)
    recipients = [f"investigator-{i}" for i in range(1, count + 1)]
    response = _resolve(client, sid, _payload(client, sid, source, receipt, recipient_actor_ids=recipients))
    assert response.status_code == 201
    event = response.json()["authoritative_event"]
    assert event["visible_to"] == recipients and event["visibility_scope"] == "shared_subset"
    state = client.app.state.session_service.repository.get(sid)
    assert clues._clue(clues._snapshot(client, sid), clues.CORE_CLUE_ID)["status"] == "private_to_actor"
    assert archive_investigation_findings(state, actor_id="investigator-1")[0].shared_with_party is False


def test_racing_recipient_choices_deliver_only_the_winning_confirmation(client: TestClient) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    sid, source, receipt = _setup(client)
    requests = [_payload(client, sid, source, receipt, recipient_actor_ids=["investigator-1", actor])
                for actor in ("investigator-2", "investigator-3")]
    gate = Barrier(2)

    def submit(payload: dict) -> Any:
        gate.wait(timeout=5)
        return _resolve(client, sid, payload)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(submit, requests))
    assert sorted(response.status_code for response in responses) == [201, 409]
    winner = next(response.json() for response in responses if response.status_code == 201)
    recipients = winner["authoritative_event"]["visible_to"]
    clue = clues._clue(clues._snapshot(client, sid), clues.CORE_CLUE_ID)
    assert clue["visible_to"] == recipients
    for i in range(1, 5):
        actor = f"investigator-{i}"
        assert (RESULT in _visible(client, sid, actor)) == (actor in recipients)


def test_keeper_may_leave_the_words_out_when_the_whole_clue_is_given(client: TestClient) -> None:
    sid = clues._start_session(client)
    source, receipt = clues._declare_and_check(client, sid, roll_total=20)
    form = {
        "operator_id": clues.KEEPER_ID, "expected_state_version": str(clues._snapshot(client, sid)["state_version"]),
        "source_player_action_id": source["action_id"], "rule_check_receipt_action_id": receipt["action_id"], "result_narration": "",
        "resolution_confirmed": "true", "audience_expansion_confirmed": "true",
    }
    url = f"/app/sessions/{sid}/keeper/clues/{clues.CORE_CLUE_ID}/discovery-resolution"
    assert client.post(url, data=form).status_code == 400
    partial = client.post(url, data=form | {"outcome": "partial_fail_forward"})
    assert partial.status_code == 400 and "请写下他们看到了什么" in partial.text
    given = client.post(url, data=form | {"outcome": "shared_with_party", "discovery_recipient__investigator-1": "true"},
                        follow_redirects=False)
    assert given.status_code == 303
    assert f"找到了线索“{clues.CORE_CLUE_TITLE}”" in client.get(f"/app/sessions/{sid}/investigator/investigator-2").text
