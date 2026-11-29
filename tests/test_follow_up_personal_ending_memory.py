from __future__ import annotations

from html import escape

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.models import ViewerRole
from coc_runner.main import create_app
from tests.test_authored_alternative_outcome_routes import confirm, start
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_authored_keeper_outcome import record
from tests.test_authored_npc_schedule import state
from tests.test_authored_personal_endings import GROUP, personal_ending_payload
from tests.test_authored_timed_plot_ending import conclude, discover_clue
from tests.test_original_scenario_follow_up import _create_follow_up, _form, _prefix
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


CONTINUING = "唯我听见檐下那声道别 <只给旧调查员>。"
ANOTHER = "你把拾得的灯递给岸上的人。"
MANUAL_EPILOGUE = "台阶上的那封短笺只给第二席。"
RETIRING = "已经留在对岸，不会把这段决定送给替补。"
RETIREMENT_REASON = "Keeper 与当事人确认了换角，原因不对外公开。"
UNDONE = "被回滚撤销的选择不得进入往期案件。"


def test_follow_up_keeps_approved_personal_endings_for_retained_owners_only(client: TestClient) -> None:
    sid = start(client, data=personal_ending_payload(), count=4)
    discover_clue(client, sid)
    for key in (3, 12):
        confirm(client, state(client, sid), key)
    before_choice = state(client, sid)
    source = submit_choice(client, sid, "investigator-1", "这是我后来会撤销的测试选择。")
    assert record(client, state(client, sid), source_player_action_ids=[source], recipient_actor_ids=[],
                  visibility_scope="investigator_private", recipient_actor_id="investigator-1",
                  confirmed_beat_id=f"{before_choice.scenario.scenario_id}.outcome.16", narration_text=UNDONE).status_code == 201
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": before_choice.state_version}).status_code == 200
    for actor, key, narration in (
        ("investigator-1", 15, CONTINUING),
        ("investigator-2", 15, ANOTHER),
        ("investigator-3", 16, RETIRING),
    ):
        source = submit_choice(client, sid, actor, "我在此正式作出自己的决定。")
        current = state(client, sid)
        saved = record(client, current, confirmed_beat_id=f"{current.scenario.scenario_id}.outcome.{key}",
                       source_player_action_ids=[source], visibility_scope="investigator_private",
                       recipient_actor_ids=[], recipient_actor_id=actor, narration_text=narration)
        assert saved.status_code == 201, saved.text
    ended = conclude(client, state(client, sid), personal_epilogues={"investigator-2": MANUAL_EPILOGUE})
    assert ended.status_code == 201, ended.text
    original = state(client, sid)
    form = _form(client, sid) | {
        "roster_investigator-3": "retire", "retirement_reason_investigator-3": RETIREMENT_REASON,
        "replacement_1_name": "新到的渡船记录员", "replacement_1_luck": "31", "roster_change_confirmed": "true",
    }
    child_id = _create_follow_up(client, sid, form)
    assert _create_follow_up(client, sid, form) == child_id
    child = state(client, child_id)
    newcomer, = child.continuity.new_actor_ids
    assert child.continuity.retired_actor_ids == ["investigator-3"]
    assert child.character_states[newcomer].case_memory_history == []
    assert child.scenario_resolution is None and child.character_states["investigator-1"].clue_ids == []
    assert state(client, sid) == original

    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as reopened:
        service = reopened.app.state.session_service
        private_copy = {"investigator-1": CONTINUING, "investigator-2": ANOTHER}
        all_private = {*private_copy.values(), RETIRING, RETIREMENT_REASON, GROUP, MANUAL_EPILOGUE, UNDONE}
        for actor in ("investigator-1", "investigator-2", "investigator-4", newcomer):
            scoped = service.get_session_view(child_id, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
            for marker in all_private:
                assert (marker in scoped) is (marker == private_copy.get(actor)), actor
            with _network_client(reopened.app) as player:
                join = f"/app/sessions/{child_id}/join"
                code = reopened.app.state.session_role_access.code_for(child_id, actor)
                assert player.get(join).status_code == 200
                assert player.post(join, data={"code": code}, headers={"origin": LOCAL_ORIGIN},
                                   follow_redirects=False).status_code == 303
                base = f"/app/sessions/{child_id}/investigator/{actor}"
                archive = player.get(base + "/case-history")
                assert archive.status_code == 200
                for marker in all_private:
                    assert (escape(marker) in archive.text) is (marker == private_copy.get(actor))
                assert ("当时的个人结局" in archive.text) is (actor in private_copy)
                search = player.get(base + "/case-history", params={"q": "檐下那声道别"})
                assert ("没有找到匹配的往期案件" in search.text) is (actor != "investigator-1")
                other = newcomer if actor == "investigator-1" else "investigator-1"
                assert player.get(base.replace(actor, other) + "/case-history").status_code == 403
        common = service.export_readable_session_record(child_id).model_dump_json()
        assert all(marker not in common for marker in all_private)
        backup = state(reopened, child_id).model_dump(mode="json")
        with pytest.raises(ValueError, match="个人结局，只能恢复到已启用角色隔离"):
            service.import_session(backup)
        assert reopened.post("/sessions/import", json=backup).status_code == 201

    keeper_form = client.get(_prefix(sid))
    assert keeper_form.status_code == 200 and "个人结局仅供决定下场安排" in keeper_form.text
    assert all(escape(marker) in keeper_form.text for marker in (CONTINUING, ANOTHER, RETIRING))
    assert GROUP not in keeper_form.text and RETIREMENT_REASON not in keeper_form.text
