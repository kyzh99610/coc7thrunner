from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.check_prompt_workflow import pending_check_prompts
from coc_runner.application.luck_spend_workflow import luck_spend_opportunities
from coc_runner.application.push_check_workflow import pushable_rule_check_receipts
from coc_runner.config import Settings
from coc_runner.domain.check_difficulty import CheckDifficulty
from coc_runner.domain.companion_check import CompanionOffer, companion_candidates, companion_result
from coc_runner.domain.dice import InvestigationRule, roll_d100
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    CompanionCheckSpec, InvestigatorLuckSpendRequest, InvestigatorPushCheckRequest,
    InvestigatorPushedCheckExecutionRequest, InvestigatorSkillCheckRequest,
    KeeperClueDiscoveryResolutionRequest, KeeperPushCheckDecisionRequest,
)
from coc_runner.main import create_app
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_keeper_npc_investigation import _introduce, _start, clock, setup, state
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_keeper_supervised_opposed_check import _declare_action
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client

ACTOR = "investigator-1"


def _table(client: TestClient, *, private: bool = False, count: int = 2) -> tuple[str, str, dict[str, Any]]:
    sid = setup(client, count)
    _introduce(client, sid, only_first=private)
    source = (submit_choice(client, sid, ACTOR, "我私下检查收件簿。") if private else
              _declare_action(client, sid, text="我核对投递时间和笔迹。"))
    current = state(client, sid)
    return sid, source, {
        "operator_id": current.keeper_id, "target_actor_id": ACTOR, "source_player_action_id": source,
        "expected_state_version": current.state_version, "check_selection": "skill:侦查", "difficulty": "hard",
        "companion_npc_id": current.scenario.npcs[0].npc_id, "companion_confirmed": "true",
        "companion_value": "60", "companion_modifier": "-1",
    }


def _offer(client: TestClient, *, delegate: bool = False, count: int = 2) -> tuple[str, InvestigatorSkillCheckRequest]:
    sid, source, form = _table(client, count=count)
    if delegate:
        form["allow_delegation"] = "true"
    response = client.post(f"/app/sessions/{sid}/keeper/check-prompts", data=form, follow_redirects=False)
    assert response.status_code == 303
    current = state(client, sid)
    prompt, = pending_check_prompts(current)
    return sid, InvestigatorSkillCheckRequest(
        actor_id=ACTOR, skill_name="侦查", source_player_action_id=source,
        check_prompt_action_id=prompt.action_id, expected_state_version=current.state_version,
    )


@pytest.mark.parametrize("mode,totals,targets,success,mark,best", [
    ("solo", [10], [70], True, True, None),
    ("together", [81, 19], [70, 60], True, False, "companion"),
    ("together", [33, 31], [70, 60], True, True, "investigator"),
    ("together", [100, 1], [70, 60], True, False, "companion"),
    ("together", [1, 100], [70, 60], True, True, "investigator"),
    ("together", [36, 31], [70, 60], False, False, "tie"),
    ("delegate", [10], [60], True, False, "companion"),
    ("delegate", [33], [60], False, False, "companion"),
])
def test_one_choice_one_receipt(
    client: TestClient, mode: str, totals: list[int], targets: list[int],
    success: bool, mark: bool, best: str | None,
) -> None:
    sid, request = _offer(client, delegate=True)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(*totals)
    service.dice_execution_backend = backend
    before = state(client, sid)
    request.companion_choice = mode
    result = service.perform_investigator_skill_check(sid, request)
    after = state(client, sid)
    assert result.success is success and result.development_mark_added is mark
    assert result.roll.total == totals[0] and result.skill_value == targets[0]
    assert len(after.authoritative_actions) == len(before.authoritative_actions) + 1
    assert after.state_version == before.state_version + 1 and not pending_check_prompts(after)
    assert [r.target_value for r in backend.requests] == targets
    assert [r.penalty_dice for r in backend.requests] == [int(t == 60) for t in targets]
    payload = after.authoritative_actions[-1].structured_action
    assert payload["companion_choice"] == mode and payload["fail_forward_required"] is not success
    assert not payload["narrative_consequence_applied"]
    if mode == "solo":
        assert "companion_result" not in payload
    else:
        partner = payload["companion_result"]
        assert backend.requests[-1].actor_id == before.scenario.npcs[0].npc_id
        assert partner["best"] == best and partner["required_target"] == 30
        assert partner["roll"]["total"] == totals[-1]
        assert partner["investigator_met"] is (None if mode == "delegate" else mark)
        assert partner["companion_met"] is (totals[-1] <= 30)
        if 100 in totals:
            assert "大失败" in after.authoritative_actions[-1].text
    if success or mode == "delegate":
        assert not luck_spend_opportunities(after.authoritative_actions)
        assert not pushable_rule_check_receipts(after.authoritative_actions)
    with pytest.raises((ConflictError, ValueError)):
        service.perform_investigator_skill_check(sid, request.model_copy(update={"expected_state_version": after.state_version}))
    assert len(backend.requests) == len(totals)


def test_wide_criticals_keep_both_natural_grades_and_01_priority() -> None:
    offer = CompanionOffer(npc_id="postman", npc_name="老陈", scene_id="port", skill_value=60, confirmed=True)
    rule = InvestigationRule.WIDE
    first = roll_d100(70, seed=51).model_copy(update={"total": 5}).for_investigation(rule, 70)
    second = roll_d100(60, seed=32).model_copy(update={"total": 1}).for_investigation(rule, 60)
    result = companion_result(offer, second, first, difficulty=CheckDifficulty.EXTREME, rule=rule)
    assert result.best == "companion" and result.investigator_met and result.companion_met
    fumble = second.model_copy(update={"total": 96}).for_investigation(rule, 60)
    result = companion_result(offer, fumble, first, difficulty=CheckDifficulty.EXTREME, rule=rule)
    assert result.best == "investigator" and result.succeeded and result.roll.outcome == "fumble"


def test_luck_or_push_only_affects_personal_roll(client: TestClient) -> None:
    for push in (False, True):
        sid, request = _offer(client, count=1)
        service = client.app.state.session_service
        service.dice_execution_backend = backend = RecordingDiceBackend(41, 31, 30)
        request.companion_choice = "together"
        first = service.perform_investigator_skill_check(sid, request)
        args = dict(actor_id=ACTOR, rule_check_receipt_action_id=first.authoritative_action.action_id,
                    expected_state_version=first.state_version)
        if not push:
            luck = service.spend_investigator_luck(sid, InvestigatorLuckSpendRequest(**args))
            assert luck.authoritative_action.structured_action["luck_spent"] == 6
            assert len(backend.requests) == 2
        else:
            pending = service.request_investigator_pushed_check(sid, InvestigatorPushCheckRequest(
                **args, justification="我独自翻到纸背，用侧光再找一次。"))
            current = state(client, sid)
            approval = service.decide_investigator_pushed_check(sid, KeeperPushCheckDecisionRequest(
                operator_id=current.keeper_id, decision="approve", failure_consequence="值班员要求解释。",
                expected_state_version=current.state_version), push_request_action_id=pending.push_request_action_id)
            result = service.perform_investigator_pushed_check(sid, InvestigatorPushedCheckExecutionRequest(
                actor_id=ACTOR, push_authorization_action_id=approval.authoritative_action.action_id,
                expected_state_version=state(client, sid).state_version))
            assert result.authoritative_action.structured_action["required_target"] == 35
            assert "companion_result" not in result.authoritative_action.structured_action
            assert [r.target_value for r in backend.requests] == [70, 60, 70]


def test_consent_presence_and_scope_checked_before_either_roll(client: TestClient) -> None:
    sid, source, form = _table(client)
    service = client.app.state.session_service
    service.dice_execution_backend = backend = RecordingDiceBackend(22)
    url = f"/app/sessions/{sid}/keeper/check-prompts"
    for change in ({"check_selection": "attribute:power"}, {"companion_value": "100"},
                   {"companion_confirmed": "false"}, {"companion_npc_id": "not-present"},
                   {"companion_modifier": "3"}, {"companion_confirmed": ["true", "true"]}):
        assert client.post(url, data=form | change, follow_redirects=False).status_code in {400, 409, 422}
    assert state(client, sid).state_version == form["expected_state_version"]
    with pytest.raises(ValidationError):
        CompanionCheckSpec(npc_id="npc", skill_value=70, confirmed=1)
    with pytest.raises(ValueError):
        service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
            actor_id=ACTOR, skill_name="侦查", source_player_action_id=source, companion_choice="together",
            expected_state_version=form["expected_state_version"]))
    assert client.post(url, data=form, follow_redirects=False).status_code == 303
    current = state(client, sid)
    prompt, = pending_check_prompts(current)
    request = InvestigatorSkillCheckRequest(
        actor_id=ACTOR, skill_name="侦查", source_player_action_id=source,
        check_prompt_action_id=prompt.action_id, expected_state_version=current.state_version)
    for changes in ({}, {"companion_choice": "delegate"}, {"actor_id": "investigator-2", "companion_choice": "together"}):
        with pytest.raises((ValueError, ConflictError)):
            service.perform_investigator_skill_check(sid, request.model_copy(update=changes))
    assert client.post(f"/sessions/{sid}/keeper/npcs/{form['companion_npc_id']}/location", json={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version,
        "target_scene_id": current.scenario.scenes[2].scene_id, "reason": "老陈去码头取信。",
        "relocation_confirmed": True,
    }).status_code == 201
    request.expected_state_version = state(client, sid).state_version
    request.companion_choice = "together"
    with pytest.raises(ValueError):
        service.perform_investigator_skill_check(sid, request)
    assert not backend.requests
    request.companion_choice = "solo"
    assert service.perform_investigator_skill_check(sid, request).success


def test_off_duty_or_privately_known_companion_not_offered_publicly(client: TestClient) -> None:
    sid = setup(client, 3)
    _introduce(client, sid, only_first=True)
    _declare_action(client, sid)
    current = state(client, sid)
    assert not companion_candidates(current, current.authoritative_actions[-1])
    sid = setup(client, 4)
    _introduce(client, sid)
    assert clock(client, sid).status_code == 201
    assert _start(client, state(client, sid)).status_code == 303
    _declare_action(client, sid)
    current = state(client, sid)
    assert not companion_candidates(current, current.authoritative_actions[-1])


def test_keeper_adjudicates_winning_die_not_failed_personal_roll(client: TestClient) -> None:
    sid, request = _offer(client)
    service = client.app.state.session_service
    service.dice_execution_backend = RecordingDiceBackend(81, 19)
    request.companion_choice = "together"
    outcome = service.perform_investigator_skill_check(sid, request)
    current = state(client, sid)
    receipt = outcome.authoritative_action
    result = service.resolve_keeper_clue_discovery(
        sid, current.scenario.clues[0].clue_id,
        KeeperClueDiscoveryResolutionRequest(
            operator_id=current.keeper_id, expected_state_version=current.state_version,
            source_player_action_id=request.source_player_action_id, rule_check_receipt_action_id=receipt.action_id,
            outcome="shared_with_party", result_narration="老陈指出墨迹覆盖了投递时间。", resolution_confirmed=True,
        ),
    )
    assert result.effective_roll_total == 19 and result.effective_outcome == "hard_success"
    saved = next(a for a in state(client, sid).authoritative_actions if a.action_id == receipt.action_id)
    assert saved.structured_action["roll"]["total"] == 81


def test_private_prompt_survives_reopen_only_investigator_can_choose(tmp_path: Path) -> None:
    settings = Settings(db_url=f"sqlite:///{(tmp_path / 'table.sqlite').as_posix()}", local_llm_enabled=False)
    with TestClient(create_app(settings)) as keeper:
        sid, _, form = _table(keeper, private=True)
        base = f"/app/sessions/{sid}"
        assert 'name="companion_npc_id"' in keeper.get(base + "/keeper").text
        response = keeper.post(base + "/keeper/check-prompts", data=form, follow_redirects=False)
        assert response.status_code == 303
        current = state(keeper, sid)
        prompt, = pending_check_prompts(current)
        path = base + "/investigator/" + ACTOR
        args = {"expected_state_version": current.state_version, "check_prompt_action_id": prompt.action_id,
                "companion_choice": "together"}
        assert keeper.post(path + "/requested-check", data=args).status_code == 403
    with TestClient(create_app(settings)) as reopened:
        for actor in (ACTOR, "investigator-2"):
            with _network_client(reopened.app) as player:
                player.headers.update({"origin": LOCAL_ORIGIN})
                player.get(base + "/join")
                joined = player.post(base + "/join", data={
                    "code": reopened.app.state.session_role_access.code_for(sid, actor),
                }, follow_redirects=False)
                assert joined.status_code == 303
                page = player.get(base + "/investigator/" + actor)
                assert page.status_code == 200
                if actor != ACTOR:
                    assert all(marker not in page.text for marker in (
                        "同伴较好", "私下检查收件簿", "老陈 19/60", prompt.action_id, "companion_choice",
                    ))
                    continue
                assert "这次怎么查" in page.text and 'value="delegate"' not in page.text
                reopened.app.state.session_service.dice_execution_backend = backend = RecordingDiceBackend(81, 19)
                for change in ({"companion_choice": ["solo", "together"]}, {"companion_choice": "delegate"},
                               {"companion_value": "98"}, {"companion_choice": ""}):
                    invalid = player.post(path + "/requested-check", data=args | change, follow_redirects=False)
                    assert invalid.status_code in {400, 409, 422}
                assert not backend.requests and state(reopened, sid).state_version == current.state_version
                result = player.post(path + "/requested-check", data=args)
                assert result.status_code == 200 and "同伴较好" in result.text
                assert "老陈 19/60" in player.get(str(result.url)).text
                assert player.post(path + "/requested-check", data=args).status_code == 409
                assert len(backend.requests) == 2
        assert "同伴较好" in reopened.get(base + "/keeper").text


def test_race_does_not_reroll_or_apply_two_decisions(client: TestClient) -> None:
    sid, request = _offer(client, delegate=True)
    service = client.app.state.session_service
    service.dice_execution_backend = backend = RecordingDiceBackend(82, 13)

    def choose(choice: str) -> bool:
        try:
            service.perform_investigator_skill_check(sid, request.model_copy(update={"companion_choice": choice}))
        except (ConflictError, ValueError):
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        winners = list(pool.map(choose, ["delegate", "together"]))
    assert sum(winners) == 1
    assert len(backend.requests) == (1 if winners[0] else 2)
    assert state(client, sid).state_version == request.expected_state_version + 1


def test_interrupted_second_die_does_not_consume_prompt_or_mark_growth(client: TestClient) -> None:
    sid, request = _offer(client)
    service = client.app.state.session_service
    before = state(client, sid)
    request.companion_choice = "together"
    service.dice_execution_backend = RecordingDiceBackend(12)
    with pytest.raises(AssertionError, match="unexpected reroll"):
        service.perform_investigator_skill_check(sid, request)
    assert state(client, sid) == before
    service.dice_execution_backend = RecordingDiceBackend(78, 11)
    result = service.perform_investigator_skill_check(sid, request)
    assert result.success and not result.development_mark_added
