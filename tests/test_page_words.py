"""What people read when something is refused, saved or shown: plain words, no codes, no lost results."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError, field_validator

from coc_runner.api.web_app_assets import asset_href
from coc_runner.api.web_app_layout import render_message_page
from coc_runner.api.web_keeper_results import _RENDERERS, render_keeper_result
from coc_runner.api.web_problems import CHECK_FIELDS, DAMAGED, STALE, UNFINISHED, explain, explain_code
from coc_runner.domain.npc_attitude import npc_attitude_text, same_attitude
from coc_runner.domain.world_time import format_world_time, shown_stamp, sighting_stamp


class _Form(BaseModel):
    text: str

    @field_validator("text")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("请写上内容。")
        return value


def _invalid(**values: object) -> ValidationError:
    with pytest.raises(ValidationError) as caught:
        _Form(**values)
    return caught.value


@pytest.mark.parametrize("problem,words", [
    (ValueError("这位调查员不在这里。"), "这位调查员不在这里。"),
    (ValueError("boom"), UNFINISHED),
    (ValueError(), UNFINISHED),
    (ValueError("some_new_state_conflict"), STALE),
    (ValueError("附页交付与主持人私档记录不符。"), DAMAGED),
    (ValueError("个人查阅凭据缺少来源。"), DAMAGED),
])
def test_a_refusal_never_shows_a_code_or_an_internal_clash(problem: Exception, words: str) -> None:
    assert explain(problem) == words


def test_field_problems_use_the_written_reason_or_one_plain_sentence() -> None:
    assert explain(_invalid(text=" ")) == "请写上内容。"
    assert explain(_invalid()) == CHECK_FIELDS


def test_a_structured_refusal_keeps_its_facts_and_loses_its_code() -> None:
    answer = explain(ValueError({"code": "x", "message": "state_conflict", "session_id": "s"}))
    assert isinstance(answer, dict) and answer["session_id"] == "s"
    assert answer["message"] == explain_code("state_conflict") and "_" not in answer["message"]


def test_a_refusal_page_is_escaped_never_cached_and_leads_somewhere() -> None:
    page = render_message_page("<b>没有这个团</b>", status_code=404)
    html = page.body.decode("utf-8")
    assert page.status_code == 404 and page.headers["cache-control"] == "no-store"
    assert "&lt;b&gt;没有这个团&lt;/b&gt;" in html and "<b>没有这个团" not in html
    assert 'href="/app/sessions"' in html and 'role="alert"' in html


def test_app_files_are_kept_for_good_only_under_their_own_version(client: TestClient) -> None:
    for name, kind in (("app.css", "text/css"), ("app.js", "text/javascript"), ("icon.ico", "image/x-icon")):
        current = client.get(asset_href(name))
        assert current.status_code == 200 and current.headers["content-type"].startswith(kind) and current.content
        assert "immutable" in current.headers["cache-control"]
        assert client.get(f"/app/assets/older/{name}").headers["cache-control"] == "no-store"
    assert client.get("/app/assets/older/secrets.txt").status_code == 404
    home = client.get("/app/sessions").text
    assert all(asset_href(name) in home for name in ("app.css", "app.js", "icon.ico"))


def test_saved_times_keep_their_letters_and_are_shown_like_every_other_time() -> None:
    saved = sighting_stamp(game_day=3, minute_of_day=65)
    assert saved == "第 3 日 01:05"
    assert shown_stamp(saved) == format_world_time(game_day=3, minute_of_day=65) == "第 3 天 01:05"
    dated = sighting_stamp(game_day=3, minute_of_day=65, calendar_date="1986 年 5 月 3 日")
    assert shown_stamp(dated) == "1986 年 5 月 3 日 · 第 3 天 01:05"


def test_an_attitude_is_the_same_in_either_wording() -> None:
    assert npc_attitude_text("guarded") == "戒备" and npc_attitude_text("只信她姐姐") == "只信她姐姐"
    assert same_attitude("guarded", "戒备") and same_attitude("只信她姐姐", "只信她姐姐")
    assert not same_attitude("guarded", "友善") and not same_attitude(None, "戒备") and same_attitude(None, None)


@pytest.mark.parametrize("kind", sorted(_RENDERERS))
def test_every_keeper_result_survives_missing_details_and_escapes_what_it_shows(kind: str) -> None:
    render_keeper_result({"kind": kind, "payload": {}})
    hostile = "<script>x</script>"
    payload = {
        "message": f"{hostile}。{hostile}。", "title": hostile, "lines": [hostile], "public_text": hostile,
        "attacker_actor_name": hostile, "target_npc_name": hostile, "weapon_name": hostile, "actor_name": hostile,
        "npc_name": hostile, "item_name": hostile, "target_actor_name": hostile, "attack_resolution": "hit",
        "final_damage": 3, "damage_target_name": hostile, "target_condition_label": hostile,
    }
    html = render_keeper_result({"kind": kind, "payload": payload})
    assert hostile not in html


def test_a_melee_result_says_who_hit_whom_and_how_hard() -> None:
    html = render_keeper_result({"kind": "npc_melee_defense", "payload": {
        "attacker_actor_name": "林舟", "target_npc_name": "守夜人", "attack_resolution": "hit", "final_damage": 4,
        "damage_target_name": "守夜人", "target_condition_label": "重伤", "weapon_name": "手杖",
        "attack_target_value": 50, "roll": {"total": 12, "outcome": "hard_success"},
    }})
    assert "林舟攻击守夜人：打中了" in html and "守夜人受到 4 点伤害 · 重伤" in html and "手杖" in html


def test_nothing_to_report_shows_nothing() -> None:
    assert render_keeper_result(None) == render_keeper_result({"kind": "unknown", "payload": {"message": "x"}}) == ""
