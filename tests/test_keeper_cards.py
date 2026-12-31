"""The one-card-per-person forms on the Keeper's page: people in the story, and investigators."""
from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.domain.models import KeeperInvestigatorSceneRequest

from tests.helpers import make_participant
from tests.test_keeper_npc_scene_travel import _setup, _state
from tests.test_keeper_supervised_scene_transition import KEEPER_ID, PUBLIC_ARCHIVE_ID, _scenario

GUIDE = "npc.guide"
A, B = "investigator-1", "investigator-2"


def _table(client: TestClient, count: int = 2) -> str:
    """A running game in which nobody has met the guide yet."""
    scenario = _scenario()
    scenario["npcs"] = [{"npc_id": GUIDE, "name": "带路人", "role": "档案员", "keeper_notes": ["<b>他烧了账本</b>"]}]
    sid = client.post("/sessions/start", json={
        "keeper_name": "主持人", "keeper_id": KEEPER_ID, "scenario": scenario,
        "participants": [make_participant(f"investigator-{i}", f"调查员{i}") for i in range(1, count + 1)],
    }).json()["session_id"]
    assert client.post(f"/app/sessions/{sid}/keeper/lifecycle",
                       data={"operator_id": KEEPER_ID, "target_status": "active"}).status_code == 200
    return sid


def _send(client: TestClient, sid: str, path: str, **fields: Any) -> Response:
    version = _state(client, sid).state_version
    return client.post(f"/app/sessions/{sid}/keeper/{path}", data={
        "operator_id": KEEPER_ID, "expected_state_version": str(version), **fields}, follow_redirects=False)


def _card(client: TestClient, sid: str, anchor: str, following: str) -> str:
    page = client.get(f"/app/sessions/{sid}/keeper").text
    return page.split(f'id="{anchor}"', 1)[1].split(f'id="{following}', 1)[0]


def test_introducing_someone_says_whether_they_are_here_or_only_heard_of(client: TestClient) -> None:
    for here in ("true", ""):
        sid = _table(client)
        card = _card(client, sid, f"keeper-npc-card-{GUIDE}", "keeper-npc-card-")
        assert "介绍给玩家" in card and "保存态度" not in card
        assert "&lt;b&gt;他烧了账本&lt;/b&gt;" in card and "<b>他烧了账本" not in card
        fields = {"known_to_investigators": "true", "update_confirmed": "true", "stance": "谨慎配合",
                  "present_in_current_scene": here, "public_note": "门口的人摘下帽子。"}
        assert _send(client, sid, f"npcs/{GUIDE}/state", **fields | {"public_note": " "}).status_code == 400
        assert _send(client, sid, f"npcs/{GUIDE}/state", **fields).status_code == 303
        npc = _state(client, sid).canonical_state.npc_runtime[GUIDE]
        assert npc.known_to_investigators and npc.present_in_scene is (here == "true")
        for actor in (A, B):
            page = client.get(f"/app/sessions/{sid}/investigator/{actor}").text
            assert "门口的人摘下帽子。" in page and "烧了账本" not in page
        assert "保存态度" in _card(client, sid, f"keeper-npc-card-{GUIDE}", "keeper-npc-card-")


def test_attitude_can_change_without_saying_what_happened(client: TestClient) -> None:
    sid = _setup(client, 2)
    before = _state(client, sid)
    assert _send(client, sid, f"npcs/{GUIDE}/attitude", adjustment_confirmed="true", stance="开始提防").status_code == 303
    after = _state(client, sid)
    assert after.canonical_state.npc_runtime[GUIDE].stance == "开始提防"
    assert after.state_version == before.state_version + 1
    assert "开始提防" in after.timeline[-1].text
    for actor in (A, B):
        assert "态度：开始提防" in client.get(f"/app/sessions/{sid}/investigator/{actor}").text


def test_states_are_added_and_removed_one_at_a_time_and_keep_the_others(client: TestClient) -> None:
    sid = _table(client)

    def change(**extra: str) -> Response:
        state = _state(client, sid).character_states[A]
        return _send(client, sid, f"investigators/{A}/character-state", adjustment_confirmed="true",
                     target_hit_points=str(state.current_hit_points), target_magic_points=str(state.current_magic_points),
                     target_sanity=str(state.current_sanity), target_luck=str(state.current_luck), **extra)

    assert change(add_state="脚踝扭伤", add_state_kind="passing").status_code == 303
    assert change(add_state="左眼失明", add_state_kind="lasting").status_code == 303
    state = _state(client, sid).character_states[A]
    assert state.temporary_conditions == ["脚踝扭伤"] and state.status_effects == ["左眼失明"]
    assert change(remove_state="passing:脚踝扭伤").status_code == 303
    state = _state(client, sid).character_states[A]
    assert state.temporary_conditions == [] and state.status_effects == ["左眼失明"]
    assert change(remove_state="passing:没有这个").status_code == 400


def test_belongings_change_hands_only_between_people_in_the_same_place(client: TestClient) -> None:
    sid = _table(client)
    path = f"investigators/{A}/inventory"
    assert _send(client, sid, path, adjustment_confirmed="true", operation="add", item_name="旧怀表").status_code == 200
    card = _card(client, sid, f"keeper-person-{A}", "keeper-person-")
    assert "交给身边的人" in card and f'<option value="{B}">' in card
    service = client.app.state.session_service
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=KEEPER_ID, expected_state_version=_state(client, sid).state_version, actor_ids=[B],
        target_scene_id=PUBLIC_ARCHIVE_ID, reason="分头去查。", transition_confirmed=True))
    card = _card(client, sid, f"keeper-person-{A}", "keeper-person-")
    assert "交给身边的人" not in card and "调查员2不在这里，碰面后才能交东西" in card
    give = {"adjustment_confirmed": "true", "operation": "transfer", "item_name": "旧怀表", "destination_actor_id": B}
    before = _state(client, sid)
    assert _send(client, sid, path, **give).status_code == 400 and _state(client, sid) == before
    assert _send(client, sid, path, adjustment_confirmed="true", operation="remove", item_name="旧怀表").status_code == 200
    assert _state(client, sid).character_states[A].inventory == []


def test_one_unreadable_person_does_not_take_the_keeper_page_down(client: TestClient) -> None:
    sid = _setup(client, 1)
    from coc_runner.api.web_keeper_npcs import render_keeper_npcs
    snapshot = _state(client, sid).model_dump(mode="json")
    snapshot["scenario"]["npcs"][0]["combat_profile"] = {"broken": True}
    snapshot["canonical_state"]["npc_runtime"][GUIDE]["current_hit_points"] = "没有数字"
    html = render_keeper_npcs(snapshot)
    assert "他的生命值读不出来了。" in html and "留守人" in html
