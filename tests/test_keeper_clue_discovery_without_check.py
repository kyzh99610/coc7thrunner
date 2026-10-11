from __future__ import annotations

import json
from html import escape
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.clue_discovery_without_check import (
    clue_discovery_without_check_block_reason,
)
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.clue_discovery import (
    ClueDiscoveryOutcomeKind, clue_discovery_outcome_allowed,
    no_check_discovery_block_reason,
)
from coc_runner.domain.models import (
    KeeperCheckPromptCancelRequest, KeeperCheckPromptRequest,
    KeeperCombinedSkillCheckPromptCancelRequest, KeeperCombinedSkillCheckPromptRequest,
    KeeperOpposedCheckPromptCancelRequest, KeeperOpposedCheckPromptRequest,
    KeeperSanCheckPromptCancelRequest, KeeperSanCheckPromptRequest,
    KPDraftRequest, PlayerActionRequest, ReviewDraftRequest,
)
from coc_runner.main import create_app
from tests import test_keeper_supervised_clue_discovery_resolution as clues
from tests.test_investigation_findings_continuity import _finish, _follow_up, _source
from tests.test_original_group_clue_discovery import SIDE_SCENE, _split_session
from tests.test_private_investigator_declarations import _declare as web_declare, _visible
from tests.test_split_party_action_audience import _move


REASON = "Keeper 私下核对：这些字迹清楚可读，日常查阅不需要冒险或技能挑战。"
RESULT = "你按页码核对，找到了午夜后的第三次巡查记录。"


def _declare(client: TestClient, sid: str, actor: str = "investigator-1") -> str:
    service = client.app.state.session_service
    response = service.submit_player_action(sid, PlayerActionRequest(
        actor_id=actor, action_text="我逐页查阅放在桌面的夜班登记簿。",
        expected_state_version=clues._snapshot(client, sid)["state_version"],
    ))
    return response.authoritative_action.action_id


def _resolve(client: TestClient, sid: str, source: str, **overrides: Any) -> Any:
    body = {
        "operator_id": clues.KEEPER_ID,
        "expected_state_version": clues._snapshot(client, sid)["state_version"],
        "source_player_action_id": source,
        "no_check_required_confirmed": True, "no_check_reason": REASON,
        "outcome": "shared_with_party", "result_narration": RESULT,
        "resolution_confirmed": True,
    }
    clue_id = overrides.pop("clue_id", clues.CORE_CLUE_ID)
    body.update(overrides)
    return client.post(f"/sessions/{sid}/keeper/clues/{clue_id}/discovery-resolution", json=body)


def _no_roll_form(client: TestClient, sid: str) -> str:
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert page.status_code == 200, page.text
    return page.text


@pytest.mark.parametrize("evidence,requested,reviewing", [
    (True, False, False), (False, True, False), (False, False, True),
    (True, True, True),
])
def test_domain_no_roll_gate_fails_closed(evidence: bool, requested: bool, reviewing: bool) -> None:
    assert no_check_discovery_block_reason(
        has_rule_evidence=evidence, check_requested=requested, under_review=reviewing,
    )
    assert no_check_discovery_block_reason(
        has_rule_evidence=False, check_requested=False, under_review=False,
    ) is None


def test_no_roll_is_not_a_failed_core_clue_check() -> None:
    assert clue_discovery_outcome_allowed(
        outcome=ClueDiscoveryOutcomeKind.NO_NEW_INFORMATION, core_clue=True,
        check_succeeded=None, fail_forward_supported=True,
    )
    assert not clue_discovery_outcome_allowed(
        outcome=ClueDiscoveryOutcomeKind.NO_NEW_INFORMATION, core_clue=True,
        check_succeeded=False, fail_forward_supported=True,
    )


@pytest.mark.parametrize("players", [1, 2, 3, 4])
def test_keeper_can_resolve_ordinary_investigation_without_dice_or_growth(
    client: TestClient, players: int,
) -> None:
    sid = clues._start_session(client, participant_count=players)
    source = _declare(client, sid)
    before = clues._snapshot(client, sid)
    clues._use_rolls(client, [])  # Any dice execution would fail this test.
    resolved = _resolve(client, sid, source)
    assert resolved.status_code == 201, resolved.text
    result = resolved.json()
    assert result["check_kind"] == "no_check"
    assert result["effective_outcome"] == "not_rolled"
    assert result["effective_roll_total"] is result["success"] is None
    event = result["authoritative_event"]
    payload = event["structured_payload"]
    assert payload["no_check_required_confirmed"] is True
    for key in ("roll", "target_value", "effective_roll_total", "success", "rule_check_receipt_action_id", "no_check_reason"):
        assert key not in payload
    after = clues._snapshot(client, sid)
    assert after["state_version"] == before["state_version"] + 1
    assert source not in clues._pending_action_ids(client, sid)
    assert len(after["authoritative_actions"]) == len(before["authoritative_actions"]) + 1
    assert after["authoritative_actions"][-1]["structured_action"]["no_check_reason"] == REASON
    for key in ("draft_actions", "reviewed_actions", "current_scene"):
        assert after[key] == before[key]
    assert after.get("investigator_scenes") == before.get("investigator_scenes")
    assert after["canonical_state"]["world_time_state"] == before["canonical_state"]["world_time_state"]
    assert after["character_states"] == before["character_states"]
    for actor, state in after["character_states"].items():
        view = _visible(client, sid, actor)
        assert RESULT in view and clues.CORE_CLUE_TEXT in view
        assert REASON not in view and "no_check_reason" not in view
        assert "no_check_discovery_source_ids" not in view
    finished = json.dumps(after, ensure_ascii=False)
    assert _resolve(client, sid, source).status_code == 409
    assert json.dumps(clues._snapshot(client, sid), ensure_ascii=False) == finished


@pytest.mark.parametrize("change", [
    {"no_check_required_confirmed": False}, {"no_check_required_confirmed": "true"},
    {"no_check_reason": None}, {"no_check_reason": "   "},
    {"no_check_reason": "x" * 301}, {"rule_check_receipt_action_id": "action-forged"},
    {"no_check_required_confirmed": False, "no_check_reason": None},
    {"no_check_required_confirmed": False, "rule_check_receipt_action_id": "action-forged"},
    {"operator_id": "investigator-1"}, {"resolution_confirmed": False},
    {"expected_state_version": 1}, {"source_player_action_id": "action-missing"},
    {"clue_id": clues.FUTURE_CLUE_ID},
])
def test_invalid_or_unauthorized_no_roll_requests_do_not_mutate(
    client: TestClient, change: dict[str, Any],
) -> None:
    sid = clues._start_session(client)
    source = _declare(client, sid)
    before = clues._snapshot(client, sid)
    response = _resolve(client, sid, source, **change)
    assert response.status_code in {400, 403, 409, 422}, response.text
    assert clues._snapshot(client, sid) == before


@pytest.mark.parametrize("roll", [20, 90])
def test_no_roll_cannot_override_existing_success_or_failure(client: TestClient, roll: int) -> None:
    sid = clues._start_session(client)
    source, receipt = clues._declare_and_check(client, sid, roll_total=roll)
    before = clues._snapshot(client, sid)
    response = _resolve(client, sid, source["action_id"])
    assert response.status_code == 409, response.text
    assert "已经检定" in response.text
    assert clues._snapshot(client, sid) == before
    assert 'name="no_check_required_confirmed"' not in _no_roll_form(client, sid)
    assert receipt["action_id"] in json.dumps(before)


@pytest.mark.parametrize("kind", ["ordinary", "combined", "opposed", "san"])
def test_requested_checks_block_no_roll_until_keeper_explicitly_cancels(
    client: TestClient, kind: str,
) -> None:
    sid = clues._start_session(client)
    source = _declare(client, sid)
    service = client.app.state.session_service
    common = {"operator_id": clues.KEEPER_ID, "target_actor_id": "investigator-1",
              "expected_state_version": clues._snapshot(client, sid)["state_version"]}
    if kind == "ordinary":
        prompt = service.request_investigator_check(sid, KeeperCheckPromptRequest(
            **common, source_player_action_id=source, check_kind="skill", check_name="侦查",
        ))
        prompt_id, cancel, cancel_type = prompt.action_id, service.cancel_investigator_check, KeeperCheckPromptCancelRequest
    elif kind == "combined":
        prompt = service.request_investigator_combined_skill_check(sid, KeeperCombinedSkillCheckPromptRequest(
            **common, source_player_action_id=source, skill_names=["侦查", "聆听"], resolution_mode="all_succeed",
        ))
        prompt_id = prompt.combined_skill_prompt_action_id
        cancel, cancel_type = service.cancel_investigator_combined_skill_check, KeeperCombinedSkillCheckPromptCancelRequest
    elif kind == "opposed":
        prompt = service.request_investigator_opposed_check_prompt(sid, KeeperOpposedCheckPromptRequest(
            **common, source_player_action_id=source, actor_check_kind="skill", actor_check_name="聆听",
            opponent_label="噪声中的目击者", opponent_goal="避免被听清", opponent_target_value=40,
        ))
        prompt_id = prompt.opposed_check_prompt_action_id
        cancel, cancel_type = service.cancel_investigator_opposed_check_prompt, KeeperOpposedCheckPromptCancelRequest
    else:
        prompt = service.request_investigator_san_check(sid, KeeperSanCheckPromptRequest(
            **common, source_label="尚待判定的异常证据", success_loss="0", failure_loss="1",
        ))
        prompt_id = prompt.san_check_prompt_action_id
        cancel, cancel_type = service.cancel_investigator_san_check, KeeperSanCheckPromptCancelRequest
    before = clues._snapshot(client, sid)
    assert _resolve(client, sid, source).status_code == 409
    assert clues._snapshot(client, sid) == before
    assert 'name="no_check_required_confirmed"' not in _no_roll_form(client, sid)
    cancel(sid, prompt_id, cancel_type(
        operator_id=clues.KEEPER_ID, expected_state_version=before["state_version"],
    ))
    assert 'name="no_check_required_confirmed"' in _no_roll_form(client, sid)
    assert _resolve(client, sid, source).status_code == 201


def test_pending_ai_review_cannot_be_bypassed(client: TestClient) -> None:
    sid = clues._start_session(client)
    source = _declare(client, sid)
    service = client.app.state.session_service
    service.submit_kp_draft(sid, KPDraftRequest(
        draft_text="尚未审阅的调查结果。",
        expected_state_version=clues._snapshot(client, sid)["state_version"],
        structured_action={"type": "generic_supervised_outcome", "source_player_action_ids": [source]},
    ))
    before = clues._snapshot(client, sid)
    assert _resolve(client, sid, source).status_code == 409
    assert clues._snapshot(client, sid) == before
    assert 'name="no_check_required_confirmed"' not in _no_roll_form(client, sid)
    draft_id = before["draft_actions"][-1]["draft_id"]
    service.review_draft_action(sid, draft_id, ReviewDraftRequest(reviewer_id=clues.KEEPER_ID, decision="reject"))
    assert _resolve(client, sid, source).status_code == 201


def test_no_roll_original_group_is_frozen_and_restart_rollback_safe(client: TestClient) -> None:
    sid = _split_session(client)
    assert web_declare(client, sid, "investigator-1", private_action="false").status_code == 303
    source = inspect_player_turn(client.app.state.session_service.repository.get(sid)).source_actions[0].action_id
    _move(client, sid, ["investigator-3"], SIDE_SCENE, operator_id=clues.KEEPER_ID)
    _move(client, sid, ["investigator-2"], clues.SCENE_ID, operator_id=clues.KEEPER_ID)
    before = clues._snapshot(client, sid)
    response = _resolve(client, sid, source, outcome="shared_with_original_group")
    assert response.status_code == 201, response.text
    assert response.json()["authoritative_event"]["visible_to"] == ["investigator-1", "investigator-3"]
    after = clues._snapshot(client, sid)
    for actor in ("investigator-1", "investigator-2", "investigator-3", "investigator-4"):
        assert (clues.CORE_CLUE_TEXT in _visible(client, sid, actor)) == (actor in {"investigator-1", "investigator-3"})
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert clues._snapshot(resumed, sid) == after
        assert resumed.post(f"/sessions/{sid}/rollback", json={"target_version": before["state_version"]}).status_code == 200
        assert source in clues._pending_action_ids(resumed, sid)
        assert clues._clue(clues._snapshot(resumed, sid), clues.CORE_CLUE_ID)["status"] == "undiscovered"


@pytest.mark.parametrize("outcome", ["private_to_investigator", "partial_fail_forward", "no_new_information"])
def test_private_no_roll_findings_do_not_publish_reason_or_hidden_clue(client: TestClient, outcome: str) -> None:
    sid = clues._start_session(client, participant_count=4)
    assert web_declare(client, sid, "investigator-1").status_code == 303
    source = inspect_player_turn(client.app.state.session_service.repository.get(sid)).source_actions[0].action_id
    before = clues._snapshot(client, sid)
    response = _resolve(client, sid, source, outcome=outcome)
    assert response.status_code == 201, response.text
    own = _visible(client, sid, "investigator-1")
    assert RESULT in own and REASON not in own
    if outcome != "private_to_investigator":
        assert clues.CORE_CLUE_ID not in own and clues.CORE_CLUE_TEXT not in own
        assert clues.CORE_CLUE_TITLE not in own
    for actor in ("investigator-2", "investigator-3", "investigator-4"):
        view = _visible(client, sid, actor)
        assert RESULT not in view and REASON not in view and clues.CORE_CLUE_TEXT not in view
    if outcome == "no_new_information":
        assert clues._clue(clues._snapshot(client, sid), clues.CORE_CLUE_ID) == clues._clue(before, clues.CORE_CLUE_ID)
        next_source = _declare(client, sid)
        assert _resolve(client, sid, next_source, outcome="private_to_investigator").status_code == 201


def test_private_no_roll_cannot_publish_without_separate_expansion_confirmation(client: TestClient) -> None:
    sid = clues._start_session(client)
    assert web_declare(client, sid, "investigator-1").status_code == 303
    source = inspect_player_turn(client.app.state.session_service.repository.get(sid)).source_actions[0].action_id
    before = clues._snapshot(client, sid)
    assert _resolve(client, sid, source).status_code == 400
    assert clues._snapshot(client, sid) == before
    assert _resolve(client, sid, source, audience_expansion_confirmed=True).status_code == 201


def test_later_no_roll_discovery_preserves_first_owner_and_provenance(client: TestClient) -> None:
    sid = clues._start_session(client, participant_count=3)
    source = _declare(client, sid)
    assert _resolve(client, sid, source, outcome="private_to_investigator").status_code == 201
    first = clues._clue(clues._snapshot(client, sid), clues.CORE_CLUE_ID)
    second_source = _declare(client, sid, "investigator-2")
    response = _resolve(client, sid, second_source, outcome="private_to_investigator")
    assert response.status_code == 201, response.text
    second = clues._clue(clues._snapshot(client, sid), clues.CORE_CLUE_ID)
    assert second["discovered_via"] == first["discovered_via"]
    assert second["owner_actor_ids"] == ["investigator-1", "investigator-2"]
    assert clues.CORE_CLUE_TEXT not in _visible(client, sid, "investigator-3")


def test_web_no_roll_requires_confirmation_preserves_text_and_escapes_it(client: TestClient) -> None:
    sid = clues._start_session(client)
    source = _declare(client, sid)
    reason = '<script>alert("keeper-only")</script>'
    narration = '<img src=x onerror="alert(1)">'
    before = clues._snapshot(client, sid)
    form = _no_roll_form(client, sid)
    assert "暂无新信息（线索仍保留）" in form and "无需掷骰" in form
    assert 'name="no_check_required_confirmed"' in form and 'name="no_check_reason"' in form
    body = {
        "operator_id": clues.KEEPER_ID, "expected_state_version": str(before["state_version"]),
        "source_player_action_id": source, "rule_check_receipt_action_id": "",
        "no_check_reason": reason, "outcome": "private_to_investigator",
        "result_narration": narration, "resolution_confirmed": "true",
    }
    url = f"/app/sessions/{sid}/keeper/clues/{clues.CORE_CLUE_ID}/discovery-resolution"
    rejected = client.post(url, data=body, follow_redirects=False)
    assert rejected.status_code == 400, rejected.text
    assert clues._snapshot(client, sid) == before
    assert escape(reason) in rejected.text and escape(narration) in rejected.text
    assert reason not in rejected.text and narration not in rejected.text
    assert 'name="no_check_required_confirmed" value="true" checked' not in rejected.text
    body["no_check_required_confirmed"] = "true"
    accepted = client.post(url, data=body, follow_redirects=False)
    assert accepted.status_code == 303, accepted.text
    keeper = client.get(accepted.headers["location"])
    assert "没有骰点或检定成功记录" in keeper.text
    own = client.get(f"/app/sessions/{sid}/investigator/investigator-1").text
    assert escape(narration) in own and narration not in own and "keeper-only" not in own
    assert "keeper-only" not in client.get(f"/app/sessions/{sid}/investigator/investigator-2").text


def test_save_failure_does_not_partially_close_action_or_grant_clue(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = clues._start_session(client)
    source = _declare(client, sid)
    before = clues._snapshot(client, sid)

    def fail_save(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("simulated write failure")

    monkeypatch.setattr(client.app.state.session_service, "_save_session", fail_save)
    with pytest.raises(RuntimeError, match="simulated write failure"):
        _resolve(client, sid, source)
    assert clues._snapshot(client, sid) == before
    assert source in clues._pending_action_ids(client, sid)


def test_no_roll_partial_finding_survives_next_case_without_keeper_reason(client: TestClient) -> None:
    sid = _source(client)
    source = _declare(client, sid)
    response = _resolve(client, sid, source, clue_id="clue.fog_harbor_footprints",
                        outcome="partial_fail_forward", result_narration="脚印方向尚待核实，可向夜班柜员追问。")
    assert response.status_code == 201, response.text
    next_sid = _follow_up(client, sid, _finish(client, sid))
    memory = clues._snapshot(client, next_sid)["character_states"]["investigator-1"]["case_memory_history"][0]
    assert memory["known_clues"] == []
    assert memory["investigation_findings"][0]["summary"] == "脚印方向尚待核实，可向夜班柜员追问。"
    assert REASON not in _visible(client, next_sid, "investigator-1")
    assert REASON not in _visible(client, next_sid, "investigator-2")


def test_resolved_source_is_not_offered_again(client: TestClient) -> None:
    sid = clues._start_session(client)
    source_id = _declare(client, sid)
    service = client.app.state.session_service
    source = inspect_player_turn(service.repository.get(sid)).source_actions[0]
    assert _resolve(client, sid, source_id).status_code == 201
    assert clue_discovery_without_check_block_reason(service.repository.get(sid), source)
    assert 'name="no_check_required_confirmed"' not in _no_roll_form(client, sid)
