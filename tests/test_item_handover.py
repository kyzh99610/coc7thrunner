"""Players pass things around without writing to the Keeper first."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.item_handover import SPENT
from coc_runner.config import Settings
from coc_runner.domain.models import ActionEffects, InventoryEffect, KeeperInvestigatorSceneRequest, ManualActionRequest
from tests.test_full_campaign import Campaign
from tests.test_keeper_nudges import Table


def carry(table: Table, who: int, *items: str) -> None:
    table.client.app.state.session_service.submit_manual_action(table.sid, ManualActionRequest(
        operator_id=table.keeper, expected_state_version=table.session.state_version, action_text="收拾行李。",
        effects=ActionEffects(inventory_effects=[InventoryEffect(actor_id=table.actors[who], add_items=list(items))])))


def hand(table: Table, item: str, to: str, who: int = 0):
    return table.client.post(f"/app/sessions/{table.sid}/investigator/{table.actors[who]}/items",
                             data={"item": item, "to": to}, follow_redirects=False)


def bag(table: Table, who: int) -> list[str]:
    return table.session.character_states[table.actors[who]].inventory


def test_a_player_hands_something_to_the_person_beside_them(client: TestClient) -> None:
    table = Table(client, "林舟", "周岚", "许宁")
    carry(table, 0, "旧怀表")
    before = table.session.state_version
    assert hand(table, "旧怀表", table.actors[1]).status_code == 303
    assert "旧怀表" not in bag(table, 0) and "旧怀表" in bag(table, 1)
    assert table.session.state_version == before + 1
    told = "林舟把“旧怀表”交给了周岚。"
    assert told in table.page()
    event = table.session.timeline[-1]
    assert event.text == told and set(event.visible_to) == set(table.actors[:2])
    assert told not in table.page(2)
    again = hand(table, "旧怀表", table.actors[1])
    assert again.status_code == 409 and bag(table, 1).count("旧怀表") == 1


def test_a_second_one_of_the_same_thing_stays_apart(client: TestClient) -> None:
    table = Table(client)
    carry(table, 0, "手电")
    carry(table, 1, "手电")
    assert hand(table, "手电", table.actors[1]).status_code == 303
    assert [item for item in bag(table, 1) if "手电" in item] == ["手电", "手电（林舟给的）"]


def test_used_up_things_are_gone_and_only_the_owner_is_told(client: TestClient) -> None:
    table = Table(client)
    carry(table, 0, "半包火柴")
    assert hand(table, "半包火柴", SPENT).status_code == 303
    assert "半包火柴" not in bag(table, 0) and table.session.timeline[-1].visible_to == [table.actors[0]]
    assert "用完或丢掉了“半包火柴”" in table.page() and "半包火柴" not in table.page(1)


def test_nothing_changes_hands_across_town_or_from_someone_out_cold(client: TestClient) -> None:
    table = Table(client)
    carry(table, 0, "旧怀表")
    service = client.app.state.session_service
    service.move_keeper_investigators(table.sid, KeeperInvestigatorSceneRequest(
        operator_id=table.keeper, expected_state_version=table.session.state_version, actor_ids=[table.actors[1]],
        target_scene_id="scene.fog_harbor_inn", reason="先去旅店", transition_confirmed=True))
    assert "交给周岚" not in table.page(0)
    assert hand(table, "旧怀表", table.actors[1]).status_code == 409
    session = table.session
    session.character_states[table.actors[0]].is_unconscious = True
    session.state_version += 1
    service._save_session(session, expected_version=session.state_version - 1, reason="test", language=session.language_preference)
    assert hand(table, "旧怀表", SPENT).status_code == 409 and "旧怀表" in bag(table, 0)


@pytest.mark.parametrize("to", ["", "nobody", "keeper"])
def test_unknown_people_get_nothing(client: TestClient, to: str) -> None:
    table = Table(client)
    carry(table, 0, "旧怀表")
    assert hand(table, "旧怀表", to).status_code == 409 and "旧怀表" in bag(table, 0)


def test_the_whole_thing_from_the_players_own_pages(tmp_path: Path) -> None:
    table = Campaign(Settings(db_url=f"sqlite:///{(tmp_path / 'items.db').as_posix()}", local_llm_enabled=False), "fog_harbor_bells", 2)
    try:
        giver, taker = table.seats
        assert not table.own_page(giver).has("/items")  # Nothing changes hands before the first scene.
        table.desk()
        table.keeper.press("/keeper/lifecycle")
        form = table.own_page(giver).form("/items")
        thing = table.state().character_states[giver].inventory[0]
        assert "记下了" in table.seats[giver].send(form, item=thing, to=taker).text
        state = table.state()
        assert thing not in state.character_states[giver].inventory and thing in "".join(state.character_states[taker].inventory)
        assert f"把“{thing}”交给了" in table.desk().text and f"把“{thing}”交给了" in table.own_page(taker).text
        table.keeper.open(f"{table.base}/investigator/{giver}")
        assert not table.keeper.open(f"{table.base}/investigator/{giver}").has("/items")  # The Keeper has a desk for this.
    finally:
        table.leave()
