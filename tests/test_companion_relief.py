from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.check_prompt_workflow import pending_check_prompts, relief_options
from coc_runner.application.luck_spend_workflow import luck_spend_opportunities
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.push_check_workflow import pushable_rule_check_receipts
from coc_runner.config import Settings
from coc_runner.domain.companion_check import spent_relief
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    COMPANION_RELIEF_RECEIPT, InvestigatorCompanionReliefRequest, InvestigatorLuckSpendRequest,
    InvestigatorPushCheckRequest, InvestigatorSkillCheckRequest, KeeperClueDiscoveryResolutionRequest,
)
from coc_runner.main import create_app
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_authored_npc_continuity import follow_up, recall
from tests.test_keeper_npc_investigation import _advance, _introduce, _start, clock, setup, state
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_keeper_supervised_npc_registration import _register
from tests.test_keeper_supervised_opposed_check import _declare_action
from tests.test_pending_source_check_resolution import _draft
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client

ACTOR = "investigator-1"
OTHER = "investigator-2"


def _form(c: TestClient, sid: str, source: str, actor: str = ACTOR) -> dict[str, Any]:
    current = state(c, sid)
    return dict(
        operator_id=current.keeper_id, target_actor_id=actor, source_player_action_id=source,
        check_selection="skill:侦查", difficulty="hard", expected_state_version=current.state_version,
        relief_npc_id=current.scenario.npcs[0].npc_id, relief_value="60", relief_confirmed="true",
        relief_modifier="-1",
    )


def _first(
    c: TestClient, *rolls: int, private: bool = False, count: int = 2,
) -> tuple[str, InvestigatorCompanionReliefRequest]:
    sid = setup(c, count)
    _introduce(c, sid, only_first=private)
    assert clock(c, sid).status_code == 201
    source = (submit_choice(c, sid, ACTOR, "私下辨认信封上的邮戳。") if private else
              _declare_action(c, sid, text="仔细检查信封上的寄件时间。"))
    url = f"/app/sessions/{sid}/keeper/check-prompts"
    assert c.post(url, data=_form(c, sid, source), follow_redirects=False).status_code == 303
    current = state(c, sid)
    prompt, = pending_check_prompts(current)
    service = c.app.state.session_service
    service.dice_execution_backend = RecordingDiceBackend(*rolls)
    first = service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id=ACTOR, skill_name="侦查", expected_state_version=current.state_version,
        source_player_action_id=source, check_prompt_action_id=prompt.action_id,
    ))
    return sid, InvestigatorCompanionReliefRequest(
        actor_id=ACTOR, rule_check_receipt_action_id=first.authoritative_action.action_id,
        expected_state_version=first.state_version, confirmed=True,
    )


@pytest.mark.parametrize("total", [19, 31, 100])
def test_relief_is_once_per_npc_not_per_player_and_preserves_initial_evidence(client: TestClient, total: int) -> None:
    sid, req = _first(client, 42, total)
    svc = client.app.state.session_service
    before = state(client, sid)
    original = before.authoritative_actions[-1]
    npc = before.scenario.npcs[0].npc_id
    assert original.structured_action["roll"]["total"] == 42
    assert not spent_relief(before)
    action = svc.perform_companion_relief(sid, req)
    after = state(client, sid)
    payload = action.structured_action
    assert payload["type"] == COMPANION_RELIEF_RECEIPT and payload["relief_day"] == 5
    assert payload["rule_check_receipt_action_id"] == original.action_id
    assert payload["success"] is (total <= 30) and payload["fail_forward_required"] is (total > 30)
    assert payload["roll"]["total"] == total and payload["required_target"] == 30
    assert not payload["development_mark_added"] and not payload["narrative_consequence_applied"]
    assert after.character_states == before.character_states
    assert after.authoritative_actions[:-1] == before.authoritative_actions
    assert inspect_player_turn(after).rule_check_receipts == (action,)
    assert spent_relief(after) == {npc}
    assert not luck_spend_opportunities(after.authoritative_actions)
    assert not pushable_rule_check_receipts(after.authoritative_actions)
    args = dict(actor_id=ACTOR, expected_state_version=after.state_version, rule_check_receipt_action_id=original.action_id)
    with pytest.raises((ValueError, ConflictError)):
        svc.spend_investigator_luck(sid, InvestigatorLuckSpendRequest(**args))
    with pytest.raises((ValueError, ConflictError)):
        svc.request_investigator_pushed_check(sid, InvestigatorPushCheckRequest(**args, justification="我再核对一次。"))
    for rid in (original.action_id, action.action_id):
        with pytest.raises(ConflictError):
            svc.perform_companion_relief(sid, req.model_copy(update={
                "rule_check_receipt_action_id": rid, "expected_state_version": after.state_version,
            }))
    assert [(r.target_value, r.penalty_dice) for r in svc.dice_execution_backend.requests] == [(70, 0), (60, 1)]
    assert svc.dice_execution_backend.requests[-1].actor_id == npc

    source = _declare_action(client, sid, actor_id=OTHER, text="我去看看收件簿里有没有记录。")
    keeper = f"/app/sessions/{sid}/keeper"
    assert "在场候补均已补位" in client.get(keeper).text
    assert client.post(keeper + "/check-prompts", data=_form(client, sid, source, OTHER),
                       follow_redirects=False).status_code in {400, 409, 422}
    _advance(client, sid, minutes=30)
    assert not spent_relief(state(client, sid))
    assert client.post(keeper + "/check-prompts", data=_form(client, sid, source, OTHER),
                       follow_redirects=False).status_code == 303


@pytest.mark.parametrize("same_name", [False, True])
def test_keeper_uses_relief_result_and_returning_npc_keeps_the_day_charge(
    client: TestClient, same_name: bool,
) -> None:
    sid, req = _first(client, 42, 19)
    svc = client.app.state.session_service
    receipt = svc.perform_companion_relief(sid, req)
    current = state(client, sid)
    result = svc.resolve_keeper_clue_discovery(
        sid, current.scenario.clues[0].clue_id,
        KeeperClueDiscoveryResolutionRequest(
            operator_id=current.keeper_id, expected_state_version=current.state_version,
            source_player_action_id=receipt.structured_action["source_player_action_id"],
            rule_check_receipt_action_id=receipt.action_id, outcome="shared_with_party",
            result_narration="老陈认出了邮戳上模糊的日期。", resolution_confirmed=True,
        ),
    )
    assert result.effective_roll_total == 19 and result.effective_outcome == "hard_success"
    npc = current.scenario.npcs[0]
    assert client.post(f"/sessions/{sid}/keeper/scenario-resolution", json={
        "operator_id": current.keeper_id, "expected_state_version": state(client, sid).state_version,
        "conclusion_id": current.scenario.conclusions[0].conclusion_id,
        "public_epilogue": "查清寄件时间后，调查员继续追查去向。", "resolution_confirmed": True,
    }).status_code == 201
    child = follow_up(client, sid, npc_1_name=npc.name if same_name else "新案接待员")
    assert recall(client, child, npc.npc_id, sid).status_code == (400 if same_name else 200)
    continued = state(client, child)
    person, = [n for n in continued.scenario.npcs if n.name == npc.name]
    assert (person.npc_id in spent_relief(continued)) is not same_name
    assert spent_relief(continued) == {npc.npc_id}
    _advance(client, child, minutes=30)
    assert not spent_relief(state(client, child))


@pytest.mark.parametrize("block", ["success", "fumble", "midnight", "busy", "luck", "push", "draft"])
def test_rechecks_before_spending_or_rolling(client: TestClient, block: str) -> None:
    sid, req = _first(client, {"success": 35, "fumble": 100}.get(block, 42))
    svc = client.app.state.session_service
    args = req.model_dump(exclude={"confirmed"})
    if block == "midnight":
        _advance(client, sid, minutes=30)
    elif block == "busy":
        assert _start(client, state(client, sid)).status_code == 303
    elif block == "luck":
        svc.spend_investigator_luck(sid, InvestigatorLuckSpendRequest(**args))
    elif block == "push":
        svc.request_investigator_pushed_check(sid, InvestigatorPushCheckRequest(**args, justification="我冒险刮开封蜡。"))
    elif block == "draft":
        _draft(client, sid, list(inspect_player_turn(state(client, sid)).source_action_ids))
    current = state(client, sid)
    assert not relief_options(current, inspect_player_turn(current), actor_id=ACTOR)
    with pytest.raises(ConflictError):
        svc.perform_companion_relief(sid, req.model_copy(update={"expected_state_version": current.state_version}))
    assert state(client, sid) == current and not spent_relief(current)
    assert len(svc.dice_execution_backend.requests) == 1


def test_keeper_must_authorize_distinct_backup_for_an_ordinary_skill_on_a_known_day(client: TestClient) -> None:
    sid = setup(client, 2)
    _introduce(client, sid)
    source = _declare_action(client, sid)
    keeper = f"/app/sessions/{sid}/keeper"
    assert 'name="relief_npc_id"' not in client.get(keeper).text
    assert client.post(keeper + "/check-prompts", data=_form(client, sid, source),
                       follow_redirects=False).status_code in {400, 409, 422}
    assert clock(client, sid).status_code == 201
    form = _form(client, sid, source)
    assert 'name="relief_npc_id"' in client.get(keeper).text
    for changes in ({"relief_confirmed": "false"}, {"relief_value": 100}, {"relief_modifier": 3},
                    {"relief_npc_id": "other"}, {"check_selection": "attribute:power"},
                    {"companion_npc_id": form["relief_npc_id"], "companion_value": 60, "companion_confirmed": "true"}):
        assert client.post(keeper + "/check-prompts", data=form | changes,
                           follow_redirects=False).status_code in {400, 409, 422}
    assert state(client, sid).state_version == form["expected_state_version"]


@pytest.mark.parametrize("first_partner", [70, 100])
def test_joint_failure_needs_a_different_companion_and_no_fumble(client: TestClient, first_partner: int) -> None:
    sid = setup(client, 1)
    _introduce(client, sid)
    assert clock(client, sid).status_code == 201
    current = state(client, sid)
    _register(client, sid, expected_state_version=current.state_version, operator_id=current.keeper_id,
              introduce_now=True, introduction_confirmed=True)
    helper = next(n for n in state(client, sid).scenario.npcs if n.name == "旧电台值班员")
    source = _declare_action(client, sid, text="我和值班员一起核对邮戳。")
    form = _form(client, sid, source) | dict(
        companion_npc_id=helper.npc_id, companion_value=55, companion_confirmed="true",
    )
    assert client.post(f"/app/sessions/{sid}/keeper/check-prompts", data=form, follow_redirects=False).status_code == 303
    svc = client.app.state.session_service
    svc.dice_execution_backend = backend = RecordingDiceBackend(50, first_partner, 20)
    current = state(client, sid)
    prompt, = pending_check_prompts(current)
    result = svc.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id=ACTOR, skill_name="侦查", source_player_action_id=source, companion_choice="together",
        check_prompt_action_id=prompt.action_id, expected_state_version=current.state_version,
    ))
    request = InvestigatorCompanionReliefRequest(
        actor_id=ACTOR, rule_check_receipt_action_id=result.authoritative_action.action_id,
        expected_state_version=result.state_version, confirmed=True,
    )
    if first_partner == 100:
        with pytest.raises(ConflictError):
            svc.perform_companion_relief(sid, request)
        assert len(backend.requests) == 2 and not spent_relief(state(client, sid))
    else:
        final = svc.perform_companion_relief(sid, request)
        assert final.structured_action["initial_companion_id"] == helper.npc_id
        assert final.structured_action["success"] and spent_relief(state(client, sid)) == {form["relief_npc_id"]}
        assert [r.actor_id for r in backend.requests] == [ACTOR, helper.npc_id, form["relief_npc_id"]]


def test_one_click_wins_duplicate_companion_race(client: TestClient) -> None:
    sid, req = _first(client, 42, 12)
    svc = client.app.state.session_service
    with pytest.raises(ValidationError):
        InvestigatorCompanionReliefRequest.model_validate(req.model_dump() | {"confirmed": 1})

    def click(_: int) -> bool:
        try:
            svc.perform_companion_relief(sid, req)
            return True
        except ConflictError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(click, range(2))) == [False, True]
    assert len(svc.dice_execution_backend.requests) == 2


def test_reopen_private_relief_requires_owner_and_keeps_result_private(tmp_path: Path) -> None:
    settings = Settings(db_url=f"sqlite:///{(tmp_path / 'table.sqlite').as_posix()}", local_llm_enabled=False)
    with TestClient(create_app(settings)) as keeper:
        sid, req = _first(keeper, 42, private=True)
        base = f"/app/sessions/{sid}"
        path = base + "/investigator/" + ACTOR
        endpoint = path + "/companion-relief"
        form = req.model_dump(exclude={"actor_id"}) | {"confirmed": "true"}
        assert keeper.post(endpoint, data=form).status_code == 403
    for completed in (False, True):
        with TestClient(create_app(settings)) as reopened:
            for actor in (OTHER, ACTOR):
                with _network_client(reopened.app) as player:
                    player.headers.update({"origin": LOCAL_ORIGIN})
                    player.get(base + "/join")
                    assert player.post(base + "/join", data={
                        "code": reopened.app.state.session_role_access.code_for(sid, actor),
                    }, follow_redirects=False).status_code == 303
                    page = player.get(base + "/investigator/" + actor)
                    assert page.status_code == 200
                    if actor == OTHER:
                        assert all(marker not in page.text for marker in (
                            "老陈补位", "私下辨认", "老陈 19/60", req.rule_check_receipt_action_id,
                        ))
                        assert player.post(endpoint, data=form, follow_redirects=False).status_code == 403
                        continue
                    if completed:
                        assert "老陈 19/60" in page.text and endpoint not in page.text
                        assert spent_relief(state(reopened, sid))
                        continue
                    assert endpoint in page.text and "请老陈补位一次" in page.text
                    svc = reopened.app.state.session_service
                    svc.dice_execution_backend = backend = RecordingDiceBackend(19)
                    for changes in ({"confirmed": "false"}, {"relief_value": "98"}, {"confirmed": ["true", "true"]},
                                    {"expected_state_version": 1}, {"rule_check_receipt_action_id": "forged"}):
                        invalid = player.post(endpoint, data=form | changes, follow_redirects=False)
                        assert invalid.status_code in {400, 409, 422}
                    assert not backend.requests
                    result = player.post(endpoint, data=form)
                    assert result.status_code == 200 and "老陈 19/60" in result.text
                    assert "今日补位已用" in player.get(str(result.url)).text
                    assert player.post(endpoint, data=form).status_code == 409
                    assert len(backend.requests) == 1
