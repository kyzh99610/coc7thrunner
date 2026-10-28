from __future__ import annotations

from typing import TYPE_CHECKING

from coc_runner.domain.dice import WoundAftermath, evaluate_wound_aftermath

if TYPE_CHECKING:
    from coc_runner.domain.models import SessionCharacterState


def injury_after_damage(
    state: SessionCharacterState, *, final_damage: int, max_hit_points: int,
) -> tuple[int, WoundAftermath]:
    """A new hit cannot heal an old major wound or wake an unconscious actor."""
    hp_after = max(0, state.current_hit_points - final_damage)
    hit = evaluate_wound_aftermath(final_damage=final_damage, hp_after=hp_after, max_hit_points=max_hit_points)
    if final_damage == 0:
        return state.current_hit_points, WoundAftermath(
            heavy_wound=state.heavy_wound_active, unconscious=state.is_unconscious,
            dying=state.is_dying, stable=state.is_stable, rescue_window_open=state.rescue_window_open,
            fatal_risk=state.is_dying,
        )
    heavy = state.heavy_wound_active or hit.heavy_wound
    dying = state.is_dying or (hp_after == 0 and heavy)
    return hp_after, WoundAftermath(heavy_wound=heavy, unconscious=state.is_unconscious or hp_after == 0,
        dying=dying, stable=(state.is_stable or hp_after == 0) and not dying,
        rescue_window_open=state.rescue_window_open or dying, fatal_risk=dying,
        kp_follow_up_required=final_damage > 0 and (hit.heavy_wound or dying))
