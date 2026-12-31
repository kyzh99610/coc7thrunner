"""Small promises that every page keeps."""
from __future__ import annotations

import pytest

from coc_runner.api.web_app_layout import local_time
from coc_runner.api.web_session_home import render_keeper_case_card


@pytest.mark.parametrize("saved", ["2026-12-31T03:36:46.947939", "2026-12-31T03:36:46+00:00", "2026-12-31T03:36:46Z"])
def test_a_saved_time_always_says_that_it_is_utc(saved: str) -> None:
    html = local_time(saved)
    assert ('Z"' in html or '+00:00"' in html) and ">2026-12-31 03:36<" in html


def test_a_time_that_is_not_one_is_shown_safely() -> None:
    assert "<b>" not in local_time("<b>T1") and 'datetime=""' in local_time("")


def test_a_table_opened_from_a_save_can_be_told_from_the_first_one() -> None:
    campaign = {"session_id": "s1", "status": "active", "scenario": {"title": "雾港钟声"}, "timeline": [{"event_type": "action"}]}
    assert "从存档另开的" not in render_keeper_case_card(campaign)
    assert "从存档另开的" in render_keeper_case_card(campaign | {"timeline": [{"event_type": "import"}, {"event_type": "action"}]})
