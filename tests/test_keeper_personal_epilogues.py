from __future__ import annotations

from html import escape
import re
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.main import create_app
from tests.test_authored_alternative_outcome_routes import confirm, start
from tests.test_authored_ending_exclusions import CHOICE_TEXT, submit_choice, tide_payload
from tests.test_authored_keeper_outcome import record
from tests.test_authored_npc_schedule import state
from tests.test_authored_timed_plot_ending import conclude, discover_clue
from tests.test_keeper_ending_working_copy import _copy
from tests.test_original_scenario_follow_up import _create_follow_up, _form
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


PUBLIC = "众人在黎明前获救；有人作出了不同的告别。"
PERSONAL = {
    "investigator-1": "你替码头的孩子留下了一盏灯。",
    "investigator-2": "你牵着旧友走进雾里。\n<script>不能执行</script>",
    "investigator-3": "你没有把遗失的那封信交出去。",
}


def key(actor: str) -> str:
    return "personal_epilogue__" + actor.encode("utf-8").hex()


def ending_session(client: TestClient, count: int = 4) -> tuple[str, str]:
    sid = start(client, data=tide_payload(), count=count)
    discover_clue(client, sid)
    for item in (3, 12):
        confirm(client, state(client, sid), item)
    current = state(client, sid)
    return sid, current.scenario.conclusions[0].conclusion_id


def test_four_player_branch_keeps_personal_prose_in_its_own_audience(client: TestClient) -> None:
    sid, _ = ending_session(client)
    source = submit_choice(client, sid, "investigator-2", CHOICE_TEXT)
    pending = state(client, sid)
    assert record(
        client, pending, confirmed_beat_id=pending.scenario.conclusions[0].excluded_keeper_outcome_ids[0],
        visibility_scope="investigator_private", recipient_actor_ids=[], recipient_actor_id="investigator-2",
        source_player_action_ids=[source],
    ).status_code == 201
    ready = state(client, sid)
    base = f"/app/sessions/{sid}"
    fields = {
        "operator_id": ready.keeper_id, "expected_state_version": str(ready.state_version),
        "conclusion_id": ready.scenario.conclusions[1].conclusion_id, "public_epilogue": PUBLIC,
        "resolution_confirmed": "true",
        **{key(actor): "  " + text + "  " for actor, text in PERSONAL.items()},
        key("investigator-4"): " ",
    }
    page = client.get(base + "/keeper")
    assert page.status_code == 200
    assert "个人尾声（可选，仅对应调查员和 Keeper 可见）" in page.text
    assert all(f'name="{key(actor)}"' in page.text for actor in PERSONAL)
    assert client.post(base + "/keeper/scenario-resolution", data=fields, follow_redirects=False).status_code == 303
    saved = state(client, sid)
    assert saved.scenario_resolution.personal_epilogues == PERSONAL
    assert saved.character_states == ready.character_states
    assert len(saved.authoritative_actions) == len(ready.authoritative_actions) + 1
    assert not any(value in saved.timeline[-1].model_dump_json() for value in ("走进雾里", "一盏灯", "那封信"))
    assert "personal_epilogues" not in saved.audit_log[-1].model_dump_json()
    assert client.post(base + "/keeper/scenario-resolution", data=fields, follow_redirects=False).status_code == 409
    assert state(client, sid) == saved

    restarted = create_app(client.app.state.settings.model_copy(deep=True))
    for number in range(1, 5):
        actor = f"investigator-{number}"
        with _network_client(restarted) as player:
            join = base + "/join"
            assert player.get(join).status_code == 200
            headers = {"origin": LOCAL_ORIGIN}
            code = restarted.state.session_role_access.code_for(sid, actor)
            assert player.post(join, data={"code": code}, headers=headers, follow_redirects=False).status_code == 303
            path = base + f"/investigator/{actor}"
            for suffix in ("", "/recap", "/recap/export?format=html", "/recap/export?format=txt"):
                page = player.get(path + suffix)
                assert page.status_code == 200 and page.headers["cache-control"] == "no-store"
                assert PUBLIC in page.text
                for other, text in PERSONAL.items():
                    assert ((text in page.text) or (escape(text) in page.text)) == (other == actor)
                if actor == "investigator-2" and not suffix.endswith("txt"):
                    assert "<script>不能执行</script>" not in page.text
            assert player.get(path + "/recap/export?format=json").json()["ending"].get("own_personal_epilogue") == PERSONAL.get(actor)
            for fmt in ("html", "txt", "json"):
                public = player.get(path + f"/recap/export?scope=public&format={fmt}")
                assert public.status_code == 200 and PUBLIC in public.text
                assert "个人尾声" not in public.text and "own_personal_epilogue" not in public.text
                assert not any(marker in public.text for marker in ("走进雾里", "一盏灯", "那封信"))
            assert player.get(base + "/keeper").status_code == 403
            peer = "investigator-3" if actor == "investigator-2" else "investigator-2"
            assert player.get(base + f"/investigator/{peer}/recap").status_code == 403
            assert player.post(base + "/keeper/scenario-resolution", data=fields, headers=headers).status_code == 403
            projected = restarted.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
            assert projected.scenario_resolution.own_personal_epilogue == PERSONAL.get(actor)
    keeper_page = client.get(base + "/keeper")
    assert "已保存的个人尾声（非公开）" in keeper_page.text and escape(PERSONAL["investigator-2"]) in keeper_page.text
    public = client.get(base + "/recap/export?format=json").json()
    assert public["ending"]["epilogue"] == PUBLIC and "own_personal_epilogue" not in public["ending"]
    child = _create_follow_up(client, sid, _form(client, sid))
    child_state = state(client, child)
    assert child_state.scenario_resolution is None
    assert child_state.continuity.previous_public_epilogue == PUBLIC
    assert not any(marker in child_state.model_dump_json() for marker in ("走进雾里", "一盏灯", "那封信"))


@pytest.mark.parametrize("invalid", [
    {"keeper": "不会写入"}, {"someone-else": "不会写入"}, {"investigator-1": " "},
    {"investigator-1": "字" * 1201}, {f"investigator-{i}": "不会写入" for i in range(1, 6)},
])
def test_invalid_recipients_or_text_do_not_change_the_ending(client: TestClient, invalid: dict[str, str]) -> None:
    sid, _ = ending_session(client, count=1)
    before = state(client, sid)
    assert conclude(client, before, personal_epilogues=invalid).status_code in (400, 422)
    assert state(client, sid) == before


def test_failed_form_retains_only_valid_recipients_and_requires_fresh_confirmation(client: TestClient) -> None:
    sid, ending = ending_session(client, count=2)
    before = state(client, sid)
    assert record(client, before, confirmed_beat_id=None, beat_outcome_confirmed=False,
                  visibility_scope="public", recipient_actor_ids=[]).status_code == 201
    newer = state(client, sid)
    form = {
        "operator_id": before.keeper_id, "expected_state_version": str(before.state_version),
        "conclusion_id": ending, "public_epilogue": PUBLIC, "resolution_confirmed": "true",
        key("investigator-1"): "\n 私密尾声 <仅本人>\n", key("outsider"): "错误接收人不得回显",
    }
    url = f"/app/sessions/{sid}/keeper/scenario-resolution"
    response = client.post(url, data=form, follow_redirects=False)
    assert response.status_code == 409 and response.headers["cache-control"] == "no-store"
    copy = _copy(response.text)
    assert f'data-ending-copy-field="{key("investigator-1")}">\n' in copy
    assert escape(form[key("investigator-1")]) in copy and "错误接收人不得回显" not in copy
    assert 'data-ending-copy-restore' in copy and 'name="' not in copy
    assert not re.search(r'name="resolution_confirmed"[^>]*checked', response.text)
    assert state(client, sid) == newer
    duplicate = urlencode(form) + "&" + urlencode({key("investigator-1"): "重复字段"})
    invalid = client.post(url, content=duplicate,
                          headers={"content-type": "application/x-www-form-urlencoded"}, follow_redirects=False)
    assert invalid.status_code == 400 and "id=\"keeper-ending-working-copy\"" not in invalid.text
    assert state(client, sid) == newer
    form.pop(key("outsider"))
    form["expected_state_version"] = str(newer.state_version)
    assert client.post(url, data=form, follow_redirects=False).status_code == 303
    saved = state(client, sid)
    assert saved.scenario_resolution.personal_epilogues == {"investigator-1": "私密尾声 <仅本人>"}
    damaged = saved.model_dump(mode="json")
    damaged["scenario_resolution"]["personal_epilogues"]["outsider"] = "不能接收"
    with pytest.raises(ValidationError, match="本场的真人调查员"):
        SessionState.model_validate(damaged)
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": newer.state_version}).status_code == 200
    assert state(client, sid).scenario_resolution is None
    assert "私密尾声 &lt;仅本人&gt;" not in client.get(f"/app/sessions/{sid}/investigator/investigator-1/recap").text


def test_unprotected_legacy_table_can_only_save_public_ending(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, ending = ending_session(client, count=1)
    service = client.app.state.session_service
    monkeypatch.setattr(service, "_session_role_protected", None)
    before = state(client, sid)
    path = f"/app/sessions/{sid}/keeper"
    page = client.get(path)
    assert "创建启用角色隔离的副本" in page.text
    assert f'name="{key("investigator-1")}"' not in page.text
    result = conclude(client, before, personal_epilogues={"investigator-1": "未受保护的尾声"})
    assert result.status_code == 400 and "旧团未启用角色隔离" in result.text
    result = client.post(path + "/scenario-resolution", data={
        "operator_id": before.keeper_id, "expected_state_version": before.state_version,
        "conclusion_id": ending, "public_epilogue": PUBLIC, "resolution_confirmed": "true",
        key("investigator-1"): "未受保护的尾声",
    }, follow_redirects=False)
    assert result.status_code == 400 and "未受保护的尾声" not in result.text
    assert state(client, sid) == before
    assert conclude(client, before).status_code == 201
    assert not state(client, sid).scenario_resolution.personal_epilogues


def test_investigator_projection_and_download_fail_closed_without_role_isolation(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid, _ = ending_session(client, count=1)
    before = state(client, sid)
    actor = "investigator-1"
    assert conclude(client, before, personal_epilogues={actor: PERSONAL[actor]}).status_code == 201
    monkeypatch.setattr(client.app.state.session_service, "_session_role_protected", None)
    base = f"/app/sessions/{sid}/investigator/{actor}"
    for suffix in ("", "/recap", "/recap/export?format=json"):
        response = client.get(base + suffix)
        assert response.status_code == 200 and PERSONAL[actor] not in response.text


def test_complete_backup_restores_personal_tail_only_under_new_role_boundary(client: TestClient) -> None:
    sid, _ = ending_session(client, count=1)
    before = state(client, sid)
    actor = "investigator-1"
    assert conclude(client, before, personal_epilogues={actor: PERSONAL[actor]}).status_code == 201
    service = client.app.state.session_service
    backup = service.snapshot_session(sid)
    with pytest.raises(ValueError, match="只能恢复到已启用角色隔离的副本"):
        service.import_session(backup)
    client.get("/app/setup")
    restored = client.post("/sessions/import", json=backup)
    assert restored.status_code in (200, 201), restored.text[:300]
    target = restored.json()["new_session_id"]
    assert target != sid and client.app.state.session_role_access.is_protected(target)
    assert state(client, target).scenario_resolution.personal_epilogues == {actor: PERSONAL[actor]}
    with _network_client(client.app) as stranger:
        page = stranger.get(f"/app/sessions/{target}/investigator/{actor}/recap")
        assert page.status_code == 403 and PERSONAL[actor] not in page.text
