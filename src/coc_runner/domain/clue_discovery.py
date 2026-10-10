from __future__ import annotations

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


def clue_discovery_available(status: str) -> bool:
    """Incomplete evidence remains investigable through a new reviewed action."""
    return status in {"undiscovered", "partially_understood"}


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
