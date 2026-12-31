"""A private library check belongs to one reader and one document, never to an entire party."""
from __future__ import annotations

from dataclasses import dataclass

from coc_runner.domain.check_difficulty import difficulty_target, meets_difficulty, outcomes_against
from coc_runner.domain.dice import evaluate_luck_adjustment
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_travel_request import TRAVEL_REQUEST_KEY
from coc_runner.domain.models import (
    ActorType, AuthoritativeAction, AuthoritativeActionSource, DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE,
    DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE, SessionState, VisibilityScope,
)
from coc_runner.domain.scenario_authoring import HandoutReading
from coc_runner.domain.scenario_beat_outcome import PLAYER_DECLARATION_ROLE_PROOF
from coc_runner.domain.turn_evidence import (
    CHECK_CANCEL, CHECK_PROMPT, PLAYER_DECLARATION_ACTION_TYPE, effective_rule_check_receipt, resolved_player_action_ids,
)


STUDY_SKILL = "图书馆使用"


@dataclass(frozen=True)
class StudyCheck:
    prompt_id: str
    threshold: int
    receipt_id: str | None = None
    total: int | None = None
    passed: bool = False
    finalized: bool = False


@dataclass(frozen=True)
class StudyProgress:
    spent: int = 0
    check: StudyCheck | None = None

    def required_minutes(self, rule: HandoutReading) -> int:
        if self.check and self.check.finalized and not self.check.passed:
            return (rule.study_minutes or 0) + (rule.study_extra_minutes or 0)
        return rule.study_minutes or 0

    def completed(self, rule: HandoutReading) -> bool:
        return bool(rule.study_minutes and self.spent == self.required_minutes(rule)
                    and (not rule.study_difficulty or self.check and self.check.finalized))


def private_declaration(action: AuthoritativeAction, actor: str) -> bool:
    return (action.source_type == AuthoritativeActionSource.HUMAN_PLAYER and action.actor_id == actor
            and action.actor_type == ActorType.INVESTIGATOR and action.visibility_scope == VisibilityScope.INVESTIGATOR_PRIVATE
            and action.structured_action.get(PLAYER_DECLARATION_ROLE_PROOF) is True
            and TRAVEL_REQUEST_KEY not in action.structured_action
            and action.structured_action.get("type") == PLAYER_DECLARATION_ACTION_TYPE)


def _check_result(
    action: AuthoritativeAction, prompt: AuthoritativeAction, session: SessionState,
) -> tuple[int, bool]:
    request, result = prompt.structured_action, action.structured_action
    luck = result.get("type") == DETERMINISTIC_LUCK_SPEND_RECEIPT_ACTION_TYPE
    roll = result.get("roll") or {}
    total = result.get("effective_roll_total") if luck else roll.get("total")
    target = request["target_value"]
    if (action.actor_id != request["target_actor_id"] or action.visibility_scope != VisibilityScope.INVESTIGATOR_PRIVATE
            or result.get("source_player_action_id") != request["source_player_action_id"]
            or result.get("check_label") != STUDY_SKILL or result.get("target_value") != target
            or result.get("difficulty") != request["difficulty"] or result.get("required_target") != request["required_target"]
            or type(total) is not int or (not luck and roll.get("target") != target)):
        raise ValueError("查阅检定与原定读者、行动或难度不一致。")
    outcomes = ({evaluate_luck_adjustment(total, target, rule=session.investigation_rule)} if luck
                else outcomes_against(total, target, request["difficulty"], rule=session.investigation_rule))
    outcome = result.get("effective_outcome") if luck else roll.get("outcome")
    passed = outcome in outcomes and meets_difficulty(outcome, request["difficulty"])
    if outcome not in outcomes or result.get("success") is not passed:
        raise ValueError("查阅检定结果与实际骰点不符。")
    return total, passed


def verified_study(
    session: SessionState, key: tuple[str, str], rule: HandoutReading, ticks: list[tuple[int, int]],
    delivered_at: int | None,
) -> StudyProgress:
    """Count the initial work before the prompt and any extra work only after a failed check."""
    spent = sum(minutes for _, minutes in ticks)
    clue_id, actor = key
    actions = session.authoritative_actions
    prompts = [a for a in actions if a.structured_action.get("type") == CHECK_PROMPT
               and a.structured_action.get("study_clue_id") == clue_id
               and a.structured_action.get("target_actor_id") == actor]
    progress = StudyProgress(spent)
    if prompts:
        closed = resolved_player_action_ids(session)
        positions = {e.event_id: i for i, e in enumerate(session.timeline)}
        for prompt in prompts:
            request = prompt.structured_action
            source_id = request.get("source_player_action_id")
            linked = [a for a in actions if a.structured_action.get("check_prompt_action_id") == prompt.action_id]
            receipts = [a for a in linked if a.structured_action.get("type") == DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE]
            cancelled = any(a.structured_action.get("type") == CHECK_CANCEL for a in linked)
            if not receipts and (cancelled or source_id in closed):
                continue
            value = request.get("target_value")
            if (progress.check or cancelled or len(receipts) > 1 or not rule.study_difficulty
                    or prompt.actor_id != session.keeper_id or prompt.actor_type != ActorType.KEEPER
                    or prompt.source_type != AuthoritativeActionSource.MANUAL_OPERATOR
                    or prompt.visibility_scope != VisibilityScope.INVESTIGATOR_PRIVATE or prompt.visible_to != [actor]
                    or request.get("check_kind") != "skill" or request.get("check_name") != STUDY_SKILL
                    or request.get("difficulty") != rule.study_difficulty or type(value) is not int
                    or request.get("required_target") != difficulty_target(value, rule.study_difficulty)
                    or not any(a.action_id == source_id and private_declaration(a, actor) for a in actions)):
                raise ValueError("这次查阅已经处理过了。")
            before = positions.get(prompt.canonical_event_id, -1)
            if sum(n for i, n in ticks if i < before) != rule.study_minutes:
                raise ValueError("看的时间还不够，不能检定。")
            if not receipts:
                progress = StudyProgress(spent, StudyCheck(prompt.action_id, request["required_target"]))
                continue
            initial = receipts[0]
            try:
                receipt = effective_rule_check_receipt(actions, initial)
            except ConflictError as exc:
                raise ValueError("同一次查阅检定处理了两次。") from exc
            result_at = positions.get(receipt.canonical_event_id, -1)
            if (not before < positions.get(initial.canonical_event_id, -1) <= result_at
                    or any(before < i <= result_at for i, _ in ticks)
                    or delivered_at is not None and delivered_at <= result_at):
                raise ValueError("查阅检定、补查或交付顺序有误。")
            total, passed = _check_result(receipt, prompt, session)
            progress = StudyProgress(spent, StudyCheck(
                prompt.action_id, request["required_target"], receipt.action_id, total, passed, source_id in closed,
            ))
    if spent > progress.required_minutes(rule):
        raise ValueError("同一份资料的查阅时间算了两次。")
    return progress
