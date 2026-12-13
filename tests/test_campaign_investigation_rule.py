from __future__ import annotations

import re
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.web_app import _push_check_workflow_payloads
from coc_runner.application import npc_investigation
from coc_runner.application.luck_spend_workflow import luck_spend_opportunities
from coc_runner.application.push_check_workflow import pushable_rule_check_receipts
from coc_runner.domain.check_difficulty import meets_difficulty
from coc_runner.domain.combined_skill_check import CombinedSkillCheckResolutionMode
from coc_runner.domain.dice import InvestigationRule, RollOutcome, evaluate_d100_roll, roll_d100
from coc_runner.domain.models import (
    InvestigatorAttributeCheckRequest, InvestigatorLuckSpendRequest, InvestigatorOpposedCheckRequest,
    InvestigatorPromptedOpposedCheckRequest, InvestigatorPushCheckRequest, InvestigatorPushedCheckExecutionRequest,
    InvestigatorSkillCheckRequest, KeeperCheckPromptRequest, KeeperPushCheckDecisionRequest, SessionState,
)
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_workcopy import ScenarioWorkCopy
from tests.helpers import make_participant
from tests.test_authored_npc_schedule import clock, state
from tests.test_campaign_settings import _form, _settings
from tests.test_investigator_luck_spend_workflow import _use_rolls
from tests.test_keeper_npc_investigation import SECRET, _advance, _introduce, _post, _start
from tests.test_keeper_supervised_combined_skill_check import _perform, _scenario
from tests.test_keeper_supervised_opposed_check import RecordingOpposedDiceBackend, _declare_action, _request_prompt
from tests.test_original_scenario_authoring import create, draft_payload, form_payload
from tests.test_session_import import KEEPER_ID


WIDE = InvestigationRule.WIDE
CONFIRMED = {"confirmed_investigation_rule": WIDE.value}
SUGGESTED = {"suggested_investigation_rule": WIDE.value}
ACTOR = "investigator-1"


def _authored() -> dict[str, str]:
    form = _form()
    del form["scenario_template"]
    return form | form_payload()


def _active(client: TestClient, *, score: int = 60, wide: bool = True) -> str:
    person = make_participant(ACTOR, "宋遥")
    person["character"]["skills"].update({"侦查": score, "信用评级": 20})
    response = client.post("/sessions/start", json={
        "keeper_name": "主持人", "keeper_id": KEEPER_ID, "scenario": _scenario(),
        "campaign_settings": _settings() | (CONFIRMED if wide else {}), "participants": [person],
    })
    assert response.status_code == 201, response.text
    sid = response.json()["session_id"]
    assert client.post(f"/playtest/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": KEEPER_ID, "target_status": "active",
    }).status_code == 200
    return sid


def test_only_natural_extremes_change_across_all_scores_and_difficulties() -> None:
    for score in range(1, 101):
        for total in range(1, 101):
            grade = evaluate_d100_roll(total, score, rule=WIDE)
            if total <= 5:
                assert grade == RollOutcome.CRITICAL_SUCCESS and meets_difficulty(grade, "extreme")
            elif total >= 96:
                assert grade == RollOutcome.FUMBLE and not meets_difficulty(grade, "regular")
            else:
                assert grade == evaluate_d100_roll(total, score)
    assert evaluate_d100_roll(5, 1) == RollOutcome.FAILURE
    assert evaluate_d100_roll(96, 99) == RollOutcome.SUCCESS


def test_import_recommends_but_cannot_opt_in_or_export_consent(client: TestClient) -> None:
    form = _authored() | SUGGESTED
    first = create(client, form)
    assert state(client, first).investigation_rule == InvestigationRule.STANDARD
    conflict = client.post("/app/scenarios/create", data=form | CONFIRMED, follow_redirects=False)
    assert conflict.status_code == 409
    assert state(client, first).investigation_rule == InvestigationRule.STANDARD
    second = create(client, form | form_payload() | CONFIRMED)
    assert state(client, second).investigation_rule == WIDE
    export = client.get(f"/app/sessions/{second}/keeper/module/export")
    assert export.json()["suggested_investigation_rule"] == WIDE
    assert "confirmed_investigation_rule" not in export.json()
    imported = client.post("/app/scenarios/import", files={"scenario_file": ("case.json", export.content, "application/json")})
    assert imported.status_code == 200
    assert 'value="wide_criticals" selected' in imported.text
    check = re.search(r'<input[^>]+name="confirmed_investigation_rule"[^>]*>', imported.text)
    assert check and "checked" not in check[0]
    for suffix in ("", "/keeper", f"/investigator/{ACTOR}"):
        assert "自然 01–05 大成功" in client.get(f"/app/sessions/{second}{suffix}").text
    assert ScenarioWorkCopy(fields=SUGGESTED).fields == SUGGESTED
    for forbidden in (CONFIRMED, {"suggested_investigation_rule": "custom"}):
        with pytest.raises(ValidationError):
            ScenarioWorkCopy(fields=forbidden)
        with pytest.raises(ValidationError):
            ScenarioAuthoringDraft.model_validate(draft_payload() | forbidden)


def test_setup_rejects_ambiguous_or_unconfirmed_ruling(client: TestClient) -> None:
    for data in (_form() | {"confirmed_investigation_rule": "bad"}, _form() | CONFIRMED | {"campaign_era_review_confirmed": ""}):
        assert client.post("/app/setup", data=data).status_code == 400
    repeated = urlencode(_form() | CONFIRMED) + "&" + urlencode(CONFIRMED)
    assert client.post("/app/setup", content=repeated,
                       headers={"Content-Type": "application/x-www-form-urlencoded"}).status_code == 400
    assert not client.app.state.session_service.list_sessions()
    result = client.post("/app/setup", data=_form() | CONFIRMED, follow_redirects=False)
    assert result.status_code == 303 and state(client, result.headers["location"].split("/")[-1]).investigation_rule == WIDE


def test_two_tables_same_roll_different_rulings_and_player_cannot_change_them(client: TestClient) -> None:
    service = client.app.state.session_service
    normal, wide = _active(client, wide=False), _active(client)
    _use_rolls(client, [96, 96, 5, 5])
    for sid, expected in ((wide, "fumble"), (normal, "failure"), (normal, "extreme_success"), (wide, "critical_success")):
        response = service.perform_investigator_attribute_check(sid, InvestigatorAttributeCheckRequest.model_validate({
            "actor_id": ACTOR, "attribute_name": "strength", "expected_state_version": state(client, sid).state_version,
            "investigation_rule": "standard" if sid == wide else WIDE,
        }))
        assert response.roll.outcome == expected
        receipt = response.authoritative_action.structured_action
        assert receipt.get("investigation_rule") == (WIDE if sid == wide else None)
        assert not receipt["narrative_consequence_applied"]


def test_fumble_cannot_be_pushed_or_bought_even_by_direct_request(client: TestClient) -> None:
    sid = _active(client, score=99)
    service = client.app.state.session_service
    _use_rolls(client, [96])
    response = service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id=ACTOR, skill_name="侦查", expected_state_version=state(client, sid).state_version,
    ))
    assert response.roll.outcome == "fumble" and not response.success
    current = state(client, sid)
    assert not pushable_rule_check_receipts(current.authoritative_actions)
    assert not luck_spend_opportunities(current.authoritative_actions)
    assert not _push_check_workflow_payloads(current.model_dump(mode="json")["authoritative_actions"])["eligible_receipts"]
    params = dict(actor_id=ACTOR, rule_check_receipt_action_id=response.authoritative_action.action_id,
                  expected_state_version=current.state_version)
    with pytest.raises(ValueError, match="not_eligible"):
        service.request_investigator_pushed_check(sid, InvestigatorPushCheckRequest(**params, justification="我换个角度检查。"))
    with pytest.raises(ValueError, match="not_eligible"):
        service.spend_investigator_luck(sid, InvestigatorLuckSpendRequest(**params))
    assert state(client, sid) == current


@pytest.mark.parametrize("way", ["natural", "push", "luck"])
def test_only_natural_critical_beats_an_extreme_threshold_of_one(client: TestClient, way: str) -> None:
    sid = _active(client, score=1)
    service = client.app.state.session_service
    _use_rolls(client, [5] if way == "natural" else [6, 5] if way == "push" else [6])
    source = _declare_action(client, sid)
    prompt = service.request_investigator_check(sid, KeeperCheckPromptRequest(
        operator_id=KEEPER_ID, target_actor_id=ACTOR, source_player_action_id=source,
        check_kind="skill", check_name="侦查", difficulty="extreme", expected_state_version=state(client, sid).state_version,
    ))
    assert "优先于阈值" in prompt.text
    result = service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id=ACTOR, skill_name="侦查", source_player_action_id=source, check_prompt_action_id=prompt.action_id,
        expected_state_version=state(client, sid).state_version,
    ))
    params = dict(actor_id=ACTOR, rule_check_receipt_action_id=result.authoritative_action.action_id,
                  expected_state_version=state(client, sid).state_version)
    if way == "luck":
        luck = service.spend_investigator_luck(sid, InvestigatorLuckSpendRequest(**params))
        assert luck.authoritative_action.structured_action["effective_outcome"] == "extreme_success"
        return
    if way == "push":
        request = service.request_investigator_pushed_check(sid, InvestigatorPushCheckRequest(
            **params, justification="逐页透光检查纸背。"))
        approval = service.decide_investigator_pushed_check(sid, KeeperPushCheckDecisionRequest(
            operator_id=KEEPER_ID, decision="approve", failure_consequence="错过末班车。",
            expected_state_version=state(client, sid).state_version), push_request_action_id=request.push_request_action_id)
        result = service.perform_investigator_pushed_check(sid, InvestigatorPushedCheckExecutionRequest(
            actor_id=ACTOR, push_authorization_action_id=approval.authoritative_action.action_id,
            expected_state_version=state(client, sid).state_version))
    receipt = result.authoritative_action.structured_action
    assert receipt["required_target"] == 1 and receipt["roll"]["total"] == 5
    assert receipt["roll"]["outcome"] == "critical_success" and receipt["success"]
    assert receipt["investigation_rule"] == WIDE


def test_combination_uses_the_same_natural_critical_for_every_skill(client: TestClient) -> None:
    sid = _active(client, score=1)
    _use_rolls(client, [5])
    result = _perform(client, sid, mode=CombinedSkillCheckResolutionMode.ALL_SUCCEED)
    receipt = result.authoritative_action.structured_action
    assert receipt["success"] and receipt["roll"]["outcome"] == "critical_success"
    assert [row["outcome"] for row in receipt["skill_results"]] == ["critical_success"] * 2


@pytest.mark.parametrize("pair,resolution,tie", [((1, 2), "actor_win", False), ((5, 2), "opponent_win", True),
                                               ((96, 100), "double_failure", False)])
def test_opposed_ranks_before_skill_values(client: TestClient, pair: tuple[int, int], resolution: str, tie: bool) -> None:
    sid = _active(client)
    service = client.app.state.session_service
    service.dice_execution_backend = RecordingOpposedDiceBackend(pair, pair)
    direct = service.perform_investigator_opposed_check(sid, InvestigatorOpposedCheckRequest(
        actor_id=ACTOR, actor_label="心理学", actor_target_value=50, opponent_label="意志", opponent_target_value=80,
    ))
    assert direct.resolution == resolution
    prompt = _request_prompt(client, sid, _declare_action(client, sid))
    result = service.perform_investigator_prompted_opposed_check(sid, InvestigatorPromptedOpposedCheckRequest(
        actor_id=ACTOR, opposed_check_prompt_action_id=prompt.opposed_check_prompt_action_id,
        expected_state_version=prompt.state_version,
    ))
    assert result.resolution == resolution
    assert result.authoritative_action.structured_action["target_value_tie_break_used"] is tie
    assert ("核对额外收获" in result.authoritative_action.text) == (1 in pair)
    assert ("核对额外代价" in result.authoritative_action.text) == (100 in pair)


def test_npc_private_check_is_restorable_but_not_regradable(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = create(client, _authored() | CONFIRMED)
    initial = state(client, sid)
    assert client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": initial.keeper_id, "expected_state_version": initial.state_version, "target_status": "active",
    }, follow_redirects=False).status_code == 303
    _introduce(client, sid)
    assert clock(client, sid).status_code == 201
    assert _start(client, state(client, sid), skill_value="1", difficulty="extreme", clue_id="").status_code == 303
    _advance(client, sid, minutes=30)
    five = next(roll for seed in range(1000) if (roll := roll_d100(1, seed=seed, bonus_dice=1)).total == 5)
    monkeypatch.setattr(npc_investigation, "roll_d100", lambda *args, **kwargs: five)
    assert _post(client, state(client, sid), "roll").status_code == 303
    current = state(client, sid)
    task = current.npc_investigations[0]
    assert task.succeeded and task.roll.outcome == "critical_success"
    assert task.roll.tens_dice == five.tens_dice and five.outcome == "failure"
    assert SECRET not in client.get(f"/app/sessions/{sid}/investigator/{ACTOR}").text
    assert SessionState.model_validate_json(current.model_dump_json()) == current
    corrupted = current.model_dump(mode="json")
    corrupted["campaign_settings"].pop("confirmed_investigation_rule")
    with pytest.raises(ValidationError, match="约定不一致"):
        SessionState.model_validate(corrupted)
