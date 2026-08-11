from __future__ import annotations

from dataclasses import dataclass


MAGIC_POINT_RECOVERY_RULE_REFERENCE = (
    "COC7 核心规则书 v1.2.1 · p146（魔法值自然恢复）"
)
MAGIC_POINT_RECOVERY_SHEET_REFERENCE = (
    "COC 七版规则空白卡 · 人物卡 T10–T12（魔法值 / 剩余魔法）"
)


@dataclass(frozen=True, slots=True)
class MagicPointRecoveryResolution:
    elapsed_hours: int
    power: int
    recovery_rate_per_hour: int
    mp_before: int
    mp_recovered: int
    mp_after: int
    natural_max_magic_points: int

    @property
    def surplus_preserved(self) -> bool:
        return self.mp_before > self.natural_max_magic_points


def natural_magic_point_recovery_rate(power: int) -> int:
    """Return the deterministic hourly MP recovery rate for a POW score."""

    if power <= 0:
        raise ValueError("power must be positive")
    return power // 100 + 1


def resolve_magic_point_recovery(
    *,
    power: int,
    current_magic_points: int,
    elapsed_hours: int,
) -> MagicPointRecoveryResolution:
    """Resolve natural MP recovery without reading clocks or mutating session state."""

    if power <= 0:
        raise ValueError("power must be positive")
    if current_magic_points < 0:
        raise ValueError("current_magic_points must not be negative")
    if not 1 <= elapsed_hours <= 168:
        raise ValueError("elapsed_hours must be between 1 and 168")

    natural_max_magic_points = max(1, power // 5)
    recovery_rate_per_hour = natural_magic_point_recovery_rate(power)
    if current_magic_points >= natural_max_magic_points:
        mp_after = current_magic_points
    else:
        mp_after = min(
            natural_max_magic_points,
            current_magic_points + elapsed_hours * recovery_rate_per_hour,
        )
    return MagicPointRecoveryResolution(
        elapsed_hours=elapsed_hours,
        power=power,
        recovery_rate_per_hour=recovery_rate_per_hour,
        mp_before=current_magic_points,
        mp_recovered=mp_after - current_magic_points,
        mp_after=mp_after,
        natural_max_magic_points=natural_max_magic_points,
    )
