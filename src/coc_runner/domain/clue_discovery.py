from __future__ import annotations

from collections.abc import Iterable

from coc_runner.compat import StrEnum


COC7_CLUE_DISCOVERY_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1.pdf · 技能检定、推动检定与调查"
)
COC7_CLUE_DISCOVERY_SHEET_REFERENCE = "COC七版规则空白卡.xlsx · 属性与技能字段"
CLUE_DISCOVERY_HOUSE_RULE_REFERENCE = "house_rules.md 4.2, 6.1-6.5, 9.1-9.3"
KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE = (
    "keeper_supervised_clue_discovery_resolution"
)


class ClueDiscoveryOutcomeKind(StrEnum):
    SHARED_WITH_PARTY = "shared_with_party"
    SHARED_WITH_ORIGINAL_GROUP = "shared_with_original_group"
    PRIVATE_TO_INVESTIGATOR = "private_to_investigator"
    PARTIAL_FAIL_FORWARD = "partial_fail_forward"
    NO_NEW_INFORMATION = "no_new_information"


def clue_discovery_available(
    status: str,
    *,
    actor_id: str | None = None,
    visibility_scope: str | None = None,
    visible_to: Iterable[str] = (),
) -> bool:
    """Private discovery by one group does not close another's investigation."""
    if status in {"undiscovered", "partially_understood"}:
        return True
    return (
        status == "private_to_actor"
        and visibility_scope in {"investigator_private", "shared_subset"}
        and bool(actor_id)
        and actor_id not in visible_to
    )


def clue_discovery_outcome_allowed(
    *,
    outcome: ClueDiscoveryOutcomeKind,
    core_clue: bool,
    check_succeeded: bool,
    fail_forward_supported: bool,
) -> bool:
    if outcome == ClueDiscoveryOutcomeKind.PARTIAL_FAIL_FORWARD:
        return fail_forward_supported
    if (
        outcome == ClueDiscoveryOutcomeKind.NO_NEW_INFORMATION
        and core_clue
        and not check_succeeded
    ):
        return False
    return True
