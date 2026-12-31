"""Being given a weapon, running out of ammunition and clearing a jam."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

import coc_runner.application.session_service as session_module
from coc_runner.domain.common_weapons import COMMON_WEAPONS
from coc_runner.domain.models import SessionState, ViewerRole
from tests.test_keeper_supervised_firearm_combat import (
    KEEPER_ID, NPC_ID, WEAPON_ID, _advance_back_to_investigator, _start_session, _use_rolls,
)


def _session(client: TestClient, session_id: str) -> SessionState:
    return client.app.state.session_service.repository.get(session_id)


def _change(client: TestClient, session_id: str, operation: str, *, status: int = 200, actor: str = "investigator-1", **fields: str) -> str:
    answer = client.post(f"/app/sessions/{session_id}/keeper/investigators/{actor}/weapons", data={
        "operator_id": KEEPER_ID, "expected_state_version": str(_session(client, session_id).state_version),
        "operation": operation, **fields})
    assert answer.status_code == status, answer.text
    return answer.text


def _known(name: str) -> str:
    return str(next(index for index, weapon in enumerate(COMMON_WEAPONS) if weapon.name == name))


def _repair(client: TestClient, session_id: str, *, status: int = 200) -> str:
    answer = client.post(f"/app/sessions/{session_id}/investigator/investigator-1/firearm-repair", data={
        "weapon_id": WEAPON_ID, "expected_state_version": str(_session(client, session_id).state_version)})
    assert answer.status_code == status, answer.text
    return answer.text


def _jam(client: TestClient) -> str:
    session_id, version = _start_session(client, malfunction=96)
    _use_rolls(client, 96)
    fired = client.post(f"/app/sessions/{session_id}/investigator/investigator-1/npc-firearm-attack", data={
        "weapon_id": WEAPON_ID, "target_npc_id": NPC_ID, "shot_count": "1", "expected_state_version": str(version)})
    assert fired.status_code == 200, fired.text
    assert _session(client, session_id).character_states["investigator-1"].weapon_states[WEAPON_ID].malfunctioned
    _advance_back_to_investigator(client, session_id)
    return session_id


def test_the_keeper_hands_over_a_gun_that_can_be_fired(client: TestClient) -> None:
    session_id, _ = _start_session(client)
    page = _change(client, session_id, "gain", known=_known("双管霰弹枪"), reserve_ammo="8", reason="从店里借的")
    assert "拿到了双管霰弹枪，枪里 2 发，备用 8 发" in page
    session = _session(client, session_id)
    gun = session.participants[0].character.weapons[-1]
    assert (gun.name, gun.card_skill_value, len(gun.range_damage_bands)) == ("双管霰弹枪", 25, 3)
    assert session.character_states["investigator-1"].weapon_states[gun.weapon_id].reserve_ammo == 8
    _use_rolls(client, 5)
    fired = client.post(f"/app/sessions/{session_id}/investigator/investigator-1/npc-firearm-attack", data={
        "weapon_id": gun.weapon_id, "target_npc_id": NPC_ID, "shot_count": "1", "expected_state_version": str(session.state_version)})
    assert fired.status_code == 200, fired.text
    assert _session(client, session_id).character_states["investigator-1"].weapon_states[gun.weapon_id].loaded_ammo == 1


def test_only_the_person_who_got_it_reads_about_it(client: TestClient) -> None:
    session_id, _ = _start_session(client, participant_count=2)
    _change(client, session_id, "gain", known=_known("小刀"), reason="藏在靴子里")
    service = client.app.state.session_service
    mine, theirs = (service.get_session_view(
        session_id, viewer_role=ViewerRole.INVESTIGATOR, viewer_id=f"investigator-{seat}").model_dump_json() for seat in (1, 2))
    assert "藏在靴子里" in mine and "藏在靴子里" not in theirs


def test_a_weapon_of_their_own_making(client: TestClient) -> None:
    session_id, _ = _start_session(client)
    own = {"known": "melee", "weapon_name": "开了刃的船桨", "weapon_skill": "船桨术", "damage": "1d6+1+DB", "impaling": "true"}
    assert "船桨术这项技能，请写上成功率" in _change(client, session_id, "gain", status=400, **own)
    _change(client, session_id, "gain", weapon_skill_value="35", **own)
    blade = _session(client, session_id).participants[0].character.melee_weapons[-1]
    assert (blade.name, blade.card_skill_value, blade.damage_expression, blade.impaling) == ("开了刃的船桨", 35, "1d6+1", True)
    assert "这件武器还缺：伤害、射程" in _change(
        client, session_id, "gain", status=400, known="gun", weapon_name="怪枪", weapon_skill="射击（手枪）")
    assert "伤害写成" in _change(client, session_id, "gain", status=400, **{**own, "damage": "很疼"})


def test_ammunition_is_counted_by_the_keeper(client: TestClient) -> None:
    session_id, _ = _start_session(client, reserve=0)
    page = _change(client, session_id, "ammo", weapon_id=WEAPON_ID, loaded_ammo="3", reserve_ammo="24")
    assert "枪里 3 发，备用 24 发" in page
    assert "最多装 6 发" in _change(client, session_id, "ammo", status=400, weapon_id=WEAPON_ID, loaded_ammo="7", reserve_ammo="0")
    state = _session(client, session_id).character_states["investigator-1"].weapon_states[WEAPON_ID]
    assert (state.loaded_ammo, state.reserve_ammo) == (3, 24)


def test_a_weapon_can_be_taken_away(client: TestClient) -> None:
    session_id, _ = _start_session(client)
    _change(client, session_id, "drop", weapon_id=WEAPON_ID)
    session = _session(client, session_id)
    assert session.participants[0].character.weapons == []
    assert session.character_states["investigator-1"].weapon_states == {}
    assert "已经没有这件武器了" in _change(client, session_id, "drop", status=404, weapon_id=WEAPON_ID)


def test_a_player_clears_a_jam_over_several_turns(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    session_id = _jam(client)
    monkeypatch.setattr(session_module, "roll_damage_expression", lambda *_, **__: 2)
    assert "试着修" in client.get(f"/app/sessions/{session_id}/investigator/investigator-1").text
    _use_rolls(client, 95, 30)
    assert "这一轮没有进展" in _repair(client, session_id)
    assert "已经行动过了" in _repair(client, session_id, status=409)
    _advance_back_to_investigator(client, session_id)
    assert "还要修 1 轮" in _repair(client, session_id)
    _advance_back_to_investigator(client, session_id)
    page = client.get(f"/app/sessions/{session_id}/investigator/investigator-1").text
    assert "还要修 1 轮" in page and "接着修" in page
    assert "修好了" in _repair(client, session_id)
    state = _session(client, session_id).character_states["investigator-1"].weapon_states[WEAPON_ID]
    assert state.malfunctioned is False and state.repair_actions_remaining is None
    _advance_back_to_investigator(client, session_id)
    assert "没有卡壳" in _repair(client, session_id, status=409)


def test_the_keeper_may_simply_say_it_is_mended(client: TestClient) -> None:
    session_id = _jam(client)
    page = client.get(f"/app/sessions/{session_id}/keeper").text
    assert "修好了</button>" in page
    assert "修好了" in _change(client, session_id, "repair", weapon_id=WEAPON_ID)
    assert not _session(client, session_id).character_states["investigator-1"].weapon_states[WEAPON_ID].malfunctioned
    assert "没有坏" in _change(client, session_id, "repair", status=409, weapon_id=WEAPON_ID)


def test_every_common_weapon_is_a_whole_weapon() -> None:
    names = [weapon.name for weapon in COMMON_WEAPONS]
    assert len(set(names)) == len(names)
    for weapon in COMMON_WEAPONS:
        made = weapon.profile(weapon_id="one", skill_value=40, reserve_ammo=3)
        assert made.name == weapon.name and made.card_skill_value == 40
        assert len(weapon.line().split(" | ")) == (10 if weapon.is_gun else 5)
