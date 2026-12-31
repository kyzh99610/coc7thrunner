"""The running form asks for a roll only when something is in the way."""
from __future__ import annotations

from typing import Any

from coc_runner.api.web_chase import obstacle_skill_options, render_move_fields

CHECK = '<select name="skill_name" required></select>'


def _obstacle(position: int, **extra: Any) -> dict[str, Any]:
    return {"position": position, "label": f"<路障{position}>", "kind": "hazard", "difficulty": "regular", **extra}


def _fields(*obstacles: dict[str, Any], position: int = 0, remaining: int = 3) -> str:
    return render_move_fields({"obstacles": list(obstacles)}, actor_id="me", position=position, remaining=remaining, check_fields=CHECK)


def test_an_open_road_only_asks_how_far() -> None:
    for road in (_fields(), _fields(_obstacle(9)), _fields(_obstacle(2, removed=True)),
                 _fields(_obstacle(2, cleared_by_actor_ids=["me"])), _fields(_obstacle(2), position=2)):
        assert road.count("<option") == 3 and CHECK not in road and "cautious_action_points" not in road


def test_only_steps_that_reach_the_obstacle_ask_for_a_roll() -> None:
    html = _fields(_obstacle(2))
    assert 'data-when="positions_to_move=2|3"' in html and CHECK in html
    assert '<option value="1">1 格</option>' in html and "2 格，要过「&lt;路障2&gt;」" in html
    # Two steps to get there and three points to spend leave one for being careful.
    assert "加 1 个奖励骰" in html and "加 2 个奖励骰" not in html


def test_one_move_never_reaches_a_second_obstacle_and_a_wall_cannot_be_taken_slowly() -> None:
    html = _fields(_obstacle(1, kind="barrier"), _obstacle(3))
    assert '<option value="2">' in html and '<option value="3">' not in html
    assert "cautious_action_points" not in html


def test_likely_skills_come_first() -> None:
    html = obstacle_skill_options([("母语", "母语", 80), ("攀爬", "攀爬", 20), ("闪避", "闪避", 45)])
    assert html.index("闪避") < html.index("攀爬") < html.index("母语")
