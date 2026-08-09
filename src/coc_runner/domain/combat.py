from __future__ import annotations

from coc_runner.compat import StrEnum


class CombatStatus(StrEnum):
    ACTIVE = "active"
    RESOLVED = "resolved"


class CombatEndReason(StrEnum):
    THREAT_NEUTRALIZED = "threat_neutralized"
    OPPONENTS_WITHDREW = "opponents_withdrew"
    INVESTIGATORS_WITHDREW = "investigators_withdrew"
    DEESCALATED = "deescalated"
