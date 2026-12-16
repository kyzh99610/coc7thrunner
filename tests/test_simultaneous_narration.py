from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.config import Settings
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.domain.scenario_beat_outcome import PLAYER_DECLARATION_ROLE_PROOF, keeper_confirmed_beat_ids
from coc_runner.domain.simultaneous_narration import narration_groups
from coc_runner.infrastructure.local_campaign_archive import export_campaign_bundle, prepare_campaign_restore
from coc_runner.main import create_app
from tests.test_authored_alternative_outcome_routes import start
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_authored_npc_schedule import state
from tests.test_authored_split_group_decisions import NOTES, RESULTS, SEATS, assert_only_front_advanced, payload, send
from tests.test_authored_timed_plot_ending import conclude
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_timed_plot import event_path, move, request_data
from tests.test_split_conflict_private_check_outcomes import open_check, split
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


class HiddenFields(HTMLParser):
    def __init__(self, html: str) -> None:
        super().__init__()
        self.values: dict[str, str] = {}
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = dict(attrs)
        if tag == "input" and data.get("type") == "hidden" and (name := data.get("name")):
            self.values[name] = data.get("value") or ""


def path(sid: str) -> str:
    return f"/app/sessions/{sid}/keeper/simultaneous-narration"


def ready(client: TestClient) -> str:
    sid, _ = split(client)
    for actor in SEATS[:2]:
        submit_choice(client, sid, actor, f"私下核对灯号：{actor}")
    return sid


def editor(client: TestClient, sid: str) -> dict[str, str]:
    response = client.get(path(sid))
    assert response.status_code == 200 and "预览各组结果" in response.text
    assert "no-store" in response.headers["cache-control"]
    fields = HiddenFields(response.text).values
    beats = state(client, sid).scenario.conclusions[0].required_completed_beat_ids
    return fields | {
        "text_0": RESULTS[0], "text_1": RESULTS[1], "intent": "preview",
        "beat_0": beats[0], "beat_1": beats[1],
        **{f"share_{i}": "yes" for i in range(2) if f'name="share_{i}"' in response.text},
    }


def preview(client: TestClient, sid: str, draft: dict[str, str]) -> dict[str, str]:
    before = state(client, sid)
    response = client.post(path(sid), data=draft)
    assert response.status_code == 200 and "确认同时揭晓" in response.text
    assert "no-store" in response.headers["cache-control"]
    assert state(client, sid) == before
    return HiddenFields(response.text).values | {"confirmed": "yes", "intent": "publish"}


def test_private_rulings_are_one_save_and_survive_restore_through_the_ending(tmp_path: Path) -> None:
    original = tmp_path / "table"
    db = original / "local-data" / "campaigns.sqlite"
    db.parent.mkdir(parents=True)
    settings = Settings(db_url=f"sqlite:///{db.as_posix()}", local_llm_enabled=False)
    with TestClient(create_app(settings)) as keeper:
        sid = start(keeper, data=payload(), count=4)
        opening = state(keeper, sid)
        assert keeper.post(f"/sessions/{sid}/keeper/world-time/initialize", json={
            "operator_id": opening.keeper_id, "expected_state_version": opening.state_version,
            "game_day": 1, "hour": 20, "minute": 15, "reason": "两边对表。", "time_position_confirmed": True,
        }).status_code == 201
        due = state(keeper, sid)
        assert keeper.post(event_path(due, 0), json=request_data(due, text="开始行动。")).status_code == 201
        for actor in SEATS[2:]:
            move(keeper, state(keeper, sid), actor, 1)
        for i, actor in enumerate(SEATS):
            submit_choice(keeper, sid, actor, f"第{i}席的秘密计划")
        before = state(keeper, sid)
        assert path(sid) in keeper.get(f"/app/sessions/{sid}/keeper").text
        confirm = preview(keeper, sid, editor(keeper, sid))
        result = keeper.post(path(sid), data=confirm, follow_redirects=False)
        assert result.status_code == 303 and "split-results-recorded" in result.headers["location"]
        after = state(keeper, sid)
        assert after.state_version == before.state_version + 1
        assert_only_front_advanced(before, after)
        actions = after.authoritative_actions[len(before.authoritative_actions):]
        assert [a.text for a in actions] == list(RESULTS)
        assert actions[0].created_at == actions[1].created_at
        assert [a.visible_to for a in actions] == [SEATS[:2], SEATS[2:]]
        assert not inspect_player_turn(after).source_action_ids
        assert set(before.scenario.conclusions[0].required_completed_beat_ids) <= keeper_confirmed_beat_ids(after)
        stale = keeper.post(path(sid), data=confirm)
        assert stale.status_code == 409 and "仅供复制" in stale.text and 'value="publish"' not in stale.text
        assert state(keeper, sid) == after

    bundle = export_campaign_bundle(original, tmp_path / "parallel.cocsave")
    restored = tmp_path / "restored"
    restored.mkdir()
    with prepare_campaign_restore(restored, bundle) as review:
        copy = review.restore().restored_path
    with TestClient(create_app(settings.model_copy(update={"db_url": f"sqlite:///{copy.as_posix()}"}))) as keeper:
        assert state(keeper, sid) == after
        service = keeper.app.state.session_service
        for i, actor in enumerate(SEATS):
            view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
            with _network_client(keeper.app) as player:
                _join(player, actor, sid)
                recap = player.get(f"/app/sessions/{sid}/investigator/{actor}/recap")
                assert recap.status_code == 200
                for visible in (view.model_dump_json(), recap.text):
                    assert RESULTS[i // 2] in visible and RESULTS[1 - i // 2] not in visible
                    assert not any(f"第{j}席的秘密计划" in visible for j in range(4) if i != j)
                    assert all(note not in visible for note in NOTES)
        for actor in SEATS[2:]:
            move(keeper, state(keeper, sid), actor, 0)
        assert conclude(keeper, state(keeper, sid)).status_code == 201
        public = service.export_readable_session_record(sid).model_dump_json()
        assert all(text not in public for text in (*NOTES, *RESULTS, "秘密计划"))


def test_incomplete_or_unproven_group_and_unfinished_checks_cannot_publish(client: TestClient) -> None:
    sid, second = split(client)
    waiting = client.get(path(sid)).text
    assert "等待本人声明" in waiting and 'value="preview"' not in waiting
    for actor in SEATS[:2]:
        submit_choice(client, sid, actor, "我核对信号。")
    draft = editor(client, sid)
    old = state(client, sid)
    pending = inspect_player_turn(old).source_actions
    pending[-1].structured_action.pop(PLAYER_DECLARATION_ROLE_PROOF)
    assert not all(group.ready for group in narration_groups(old, pending))
    open_check(client, sid, SEATS[3], second[1], "ordinary")
    current = state(client, sid)
    assert "有声明仍待检定" in client.get(path(sid)).text
    response = client.post(path(sid), data=draft | {"expected_state_version": str(current.state_version)})
    assert response.status_code == 409 and state(client, sid) == current


def test_two_solo_investigators_can_revise_and_publish_without_marking_beat(client: TestClient) -> None:
    sid = start(client, data=payload(), count=2)
    assert path(sid) not in client.get(f"/app/sessions/{sid}/keeper").text
    move(client, state(client, sid), SEATS[1], 1)
    for actor in SEATS[:2]:
        submit_choice(client, sid, actor, "我检查窗户。")
    draft = editor(client, sid)
    assert "share_0" not in draft and "share_1" not in draft
    confirm = preview(client, sid, draft | {"text_0": "旧稿</textarea><script>bad()</script>"})
    editing = client.post(path(sid), data=confirm | {"intent": "edit"})
    assert "旧稿&lt;/textarea&gt;" in editing.text and "<script>bad()" not in editing.text
    assert 'value="publish"' not in editing.text
    revised = preview(client, sid, draft | {"beat_0": "", "beat_1": "", "text_0": "已核实。\r\n窗户没锁。"})
    assert client.post(path(sid), data=revised, follow_redirects=False).status_code == 303
    after = state(client, sid)
    assert not keeper_confirmed_beat_ids(after)
    assert after.authoritative_actions[-2].text == "已核实。\n窗户没锁。"
    assert [a.visible_to for a in after.authoritative_actions[-2:]] == [[SEATS[0]], [SEATS[1]]]
    submit_choice(client, sid, SEATS[0], "我从窗边离开。")


@pytest.mark.parametrize("count", [3, 4])
def test_every_location_must_be_included_even_with_three_or_four_solo_parties(
    client: TestClient, count: int,
) -> None:
    data = payload()
    data["scenes"][2]["entry_policy"] = "open"
    if count == 4:
        data["scenes"].append(data["scenes"][2] | {"key": 4, "title": "邮局前台"})
    sid = start(client, data=data, count=count)
    for i in range(1, count):
        move(client, state(client, sid), SEATS[i], i)
    for i in range(count):
        submit_choice(client, sid, SEATS[i], f"第{i}席核对出入记录。")
    form = HiddenFields(client.get(path(sid)).text).values | {"intent": "preview"}
    for i in range(count - 1):
        form[f"text_{i}"] = f"本站回执{i}号"
    before = state(client, sid)
    assert client.post(path(sid), data=form).status_code == 400
    assert state(client, sid) == before
    form[f"text_{count - 1}"] = "末站回执"
    confirm = preview(client, sid, form)
    assert client.post(path(sid), data=confirm, follow_redirects=False).status_code == 303
    after = state(client, sid)
    assert after.state_version == before.state_version + 1
    assert [a.visible_to for a in after.authoritative_actions[-count:]] == [[seat] for seat in SEATS[:count]]


def test_rejects_forgery_cross_group_sharing_wrong_role_and_stale_preview(client: TestClient) -> None:
    sid = ready(client)
    before = state(client, sid)
    draft = editor(client, sid)
    confirm = preview(client, sid, draft)
    for changes in (
        {"share_1": ""}, {"beat_1": draft["beat_0"]}, {"text_1": "  "}, {"recipient_actor_id": SEATS[3]},
        {"intent": "publish", "confirmed": "yes"}, {"source_0_0": draft["source_1_1"]},
        {"operator_id": SEATS[0]}, {"scene_0": draft["scene_1"]},
    ):
        assert client.post(path(sid), data=draft | changes).status_code in (400, 409)
    for changes in ({"text_1": "替换结果"}, {"beat_1": ""}, {"confirmed": ""}, {"proof": "无效"}):
        assert client.post(path(sid), data=confirm | changes).status_code == 400
    assert client.post(path(sid), content=urlencode(confirm) + "&confirmed=yes").status_code == 400
    with _network_client(client.app) as player:
        _join(player, SEATS[0], sid)
        for response in (player.get(path(sid)), player.post(path(sid), data=confirm, headers={"origin": LOCAL_ORIGIN})):
            assert response.status_code == 403 and RESULTS[1] not in response.text
    assert state(client, sid) == before
    assert send(client, before, 0, [draft["source_0_0"], draft["source_0_1"]], SEATS[:2]).status_code == 201
    assert client.post(path(sid), data=confirm).status_code == 409
    assert len(inspect_player_turn(state(client, sid)).source_actions) == 2


def test_second_group_failure_discards_first_and_racing_confirmation_only_saves_once(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid = ready(client)
    before = state(client, sid)
    confirm = preview(client, sid, editor(client, sid))
    service = client.app.state.session_service
    apply = service._apply_authoritative_action
    seen = []

    def interrupt(**kwargs: Any) -> Any:
        outcome = apply(**kwargs)
        seen.append(outcome.text)
        if len(seen) == 2:
            raise ConflictError("中断模拟")
        return outcome

    with monkeypatch.context() as patch:
        patch.setattr(service, "_apply_authoritative_action", interrupt)
        assert client.post(path(sid), data=confirm).status_code == 409
    assert seen == list(RESULTS) and state(client, sid) == before
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(pool.map(lambda _: client.post(path(sid), data=confirm, follow_redirects=False).status_code, range(2)))
    assert sorted(codes) == [303, 409]
    saved = state(client, sid)
    assert saved.state_version == before.state_version + 1
    assert [a.text for a in saved.authoritative_actions[-2:]] == list(RESULTS)
