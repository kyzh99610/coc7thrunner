"""Ganging up, blows nobody saw coming, shooting into a brawl, guns already up, and creatures that hit more than once."""
from __future__ import annotations

import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

import coc_runner.application.session_service as session_service_module
from coc_runner.api.web_combat_start import (
    COMBAT_SELECTION_FORMAT, NPC_FIELD_PREFIX, READY_GUN_FIELD_PREFIX, combat_distance_field,
)
from coc_runner.domain.dice import RollOutcome
from coc_runner.domain.melee_pressure import net_dice
from coc_runner.domain.models import CombatContext, KeeperNpcStateRequest
from tests.helpers import make_participant, make_scenario
from tests.test_keeper_supervised_firearm_combat import WEAPON_ID, _use_rolls, _weapon
from tests.test_session_import import KEEPER_ID

ANN, BOB, CID = "investigator-1", "investigator-2", "investigator-3"
OGRE, THUG = "npc.ogre", "npc.thug"
CLOSE = 5


class Fight:
    """Three investigators against two opponents, played through the pages people really use."""

    def __init__(self, client: TestClient, *, ogre: dict[str, Any] | None = None, guns_up: tuple[str, ...] = (),
                 distances: dict[tuple[str, str], int] | None = None) -> None:
        self.client, self.service = client, client.app.state.session_service
        people = [make_participant(actor, name) for actor, name in ((ANN, "安"), (BOB, "鲍勃"), (CID, "希德"))]
        for person, dexterity in zip(people, (70, 60, 50), strict=True):
            person["character"]["attributes"]["dexterity"] = dexterity
            person["character"]["skills"] |= {"格斗（斗殴）": 60, "闪避": 50, "射击（手枪）": 70}
        for person in people[:2]:
            person["character"]["weapons"] = [_weapon()]
        body = {"strength": 60, "constitution": 70, "size": 70, "fighting_brawl": 45, "dodge": 40,
                "attack_label": "拳头", "damage_expression": "1d4"}
        gun = {"weapon_id": "thug.gun", "name": "旧手枪", "skill_name": "射击（手枪）", "skill_value": 40, "damage_expression": "1d8",
               "base_range_yards": 15, "magazine_capacity": 6, "starting_loaded_ammo": 6, "malfunction_threshold": 100}
        scene = {"scene_id": "scene.yard", "title": "后院", "summary": "很挤。", "phase": "confrontation", "revealed": True}
        npcs = [
            {"npc_id": OGRE, "name": "大个子", "role": "打手", "combat_profile": body | {"dexterity": 40} | (ogre or {})},
            {"npc_id": THUG, "name": "瘦子", "role": "打手", "combat_profile": body | {"dexterity": 30, "firearm_profile": gun}},
        ]
        started = client.post("/sessions/start", json={
            "keeper_name": "主持人", "keeper_id": KEEPER_ID, "participants": people,
            "scenario": make_scenario(start_scene_id="scene.yard", scenes=[scene], npcs=npcs)})
        assert started.status_code == 201, started.text
        self.sid = started.json()["session_id"]
        self.keeper("lifecycle", target_status="active")
        for npc in (OGRE, THUG):
            self.service.update_keeper_npc_state(self.sid, npc, KeeperNpcStateRequest(
                operator_id=KEEPER_ID, expected_state_version=self.state.state_version, stance="敌对", public_note="他站在那里。",
                known_to_investigators=True, present_in_current_scene=True, update_confirmed=True))
        apart = distances or {}
        self.keeper("combat/start", combat_selection_format=COMBAT_SELECTION_FORMAT, starting_actor_id="",
                    **{NPC_FIELD_PREFIX + npc: "true" for npc in (OGRE, THUG)},
                    **{READY_GUN_FIELD_PREFIX + actor: "true" for actor in guns_up},
                    **{combat_distance_field(actor, npc): apart.get((actor, npc), CLOSE) for actor in (ANN, BOB, CID) for npc in (OGRE, THUG)})

    @property
    def state(self) -> Any:
        return self.service.repository.get(self.sid)

    @property
    def combat(self) -> CombatContext:
        return self.state.combat_context

    @property
    def last(self) -> Any:
        return self.state.timeline[-1]

    def _send(self, path: str, status: tuple[int, ...], **form: Any) -> str:
        answer = self.client.post(f"/app/sessions/{self.sid}/{path}", data={"expected_state_version": self.state.state_version, **form})
        assert answer.status_code in status, re.sub(r"<[^>]+>|\s+", " ", answer.text.partition('id="main-content"')[2])[:900]
        return answer.text

    def keeper(self, path: str, *, status: tuple[int, ...] = (200,), **form: Any) -> str:
        return self._send(f"keeper/{path}", status, operator_id=KEEPER_ID, **form)

    def player(self, actor: str, path: str, *, status: tuple[int, ...] = (200,), **form: Any) -> str:
        return self._send(f"investigator/{actor}/{path}", status, **form)

    def page(self, actor: str | None = None) -> str:
        return self.client.get(f"/app/sessions/{self.sid}/" + (f"investigator/{actor}" if actor else "keeper")).text

    def turn(self, actor: str) -> None:
        while self.combat.current_actor_id != actor:
            self.keeper("combat/advance")

    def punch(self, actor: str, *rolls: int, defense: str = "dodge", npc: str = OGRE) -> dict[str, Any]:
        self.turn(actor)
        _use_rolls(self.client, *rolls)
        self.player(actor, "npc-melee-attack", target_npc_id=npc)
        self.keeper("combat/npc-melee-defense", npc_id=npc, defense_mode=defense, response_confirmed="true")
        return self.last.structured_payload

    def strike(self, target: str, *rolls: int, npc: str = OGRE, defense: str = "dodge") -> dict[str, Any]:
        self.turn(npc)
        _use_rolls(self.client, *rolls)
        self.keeper("combat/npc-attack/declare", npc_id=npc, target_actor_id=target, attack_mode="melee", declaration_confirmed="true")
        self.player(target, "npc-defense", defense_mode=defense)
        return self.last.structured_payload

    def luck(self, actor: str, value: int) -> None:
        saved = self.state
        saved.character_states[actor].current_luck = value
        saved.state_version += 1
        self.service.repository.save(saved, expected_version=saved.state_version - 1, reason="test_luck")

    def hp(self, actor: str) -> int:
        return self.state.character_states[actor].current_hit_points


def _dice(client: TestClient) -> list[tuple[int, int]]:
    """Record (bonus, penalty) of every check from here on."""
    seen: list[tuple[int, int]] = []
    service = client.app.state.session_service
    original = service._execute_dice_check

    def spy(**kwargs: Any) -> Any:
        seen.append((kwargs.get("bonus_dice", 0), kwargs.get("penalty_dice", 0)))
        return original(**kwargs)

    service._execute_dice_check = spy
    return seen


@pytest.mark.parametrize("bonus,penalty,result", [
    (0, 0, (0, 0)), (1, 0, (1, 0)), (1, 1, (0, 0)), (1, 2, (0, 1)), (2, 1, (1, 0)), (3, 0, (2, 0)), (0, 3, (0, 2)),
])
def test_bonus_and_penalty_dice_cancel(bonus: int, penalty: int, result: tuple[int, int]) -> None:
    assert tuple(net_dice(bonus, penalty).values()) == result


def test_everyone_after_the_first_has_an_easier_time_until_the_round_is_over(client: TestClient) -> None:
    fight = Fight(client)
    dice = _dice(client)
    assert "outnumbered_bonus" not in fight.punch(ANN, 99, 99)
    assert fight.punch(BOB, 99, 99)["outnumbered_bonus"] is True
    fight.turn(CID)
    fight.player(CID, "npc-melee-attack", target_npc_id=OGRE)
    assert "这一轮已经防过了，玩家有 1 个奖励骰" in fight.page()
    _use_rolls(client, 99, 99)
    fight.keeper("combat/npc-melee-defense", npc_id=OGRE, defense_mode="dodge", response_confirmed="true")
    assert dice == [(0, 0), (1, 0), (1, 0)]
    fight.turn(ANN)
    assert fight.combat.round_number == 2 and not fight.combat.melee_reactions
    fight.punch(ANN, 99, 99)
    assert dice[-1] == (0, 0)


def test_an_investigator_set_upon_twice_is_told_and_the_second_attacker_gets_the_die(client: TestClient) -> None:
    fight = Fight(client)
    dice = _dice(client)
    assert "outnumbered_bonus" not in fight.strike(ANN, 99, 99)
    fight.turn(THUG)
    _use_rolls(client, 99, 99)
    fight.keeper("combat/npc-attack/declare", npc_id=THUG, target_actor_id=ANN, attack_mode="melee", declaration_confirmed="true")
    assert "你这一轮已经防过一次，他有 1 个奖励骰" in fight.page(ANN)
    fight.player(ANN, "npc-defense", defense_mode="dodge")
    assert dice == [(0, 0), (1, 0)] and fight.last.structured_payload["outnumbered_bonus"] is True


@pytest.mark.parametrize("roll,resolution", [(60, "hit"), (99, "hit"), (100, "miss")])
def test_a_blow_nobody_saw_coming_lands_unless_it_is_a_fumble(client: TestClient, roll: int, resolution: str) -> None:
    fight = Fight(client)
    result = fight.punch(ANN, roll, defense="caught")
    assert (result["attack_resolution"], result["defender_roll"], result["defense_target_value"]) == (resolution, None, None)
    assert "没反应过来" in fight.last.text and "没反应过来" in fight.page()
    assert not fight.combat.melee_reactions  # They had no chance to defend, so nothing is used up.
    assert (fight.state.canonical_state.npc_runtime[OGRE].current_hit_points < 14) == (resolution == "hit")


def test_only_the_keeper_can_call_someone_caught_off_guard(client: TestClient) -> None:
    fight = Fight(client)
    fight.turn(OGRE)
    fight.keeper("combat/npc-attack/declare", npc_id=OGRE, target_actor_id=ANN, attack_mode="melee", declaration_confirmed="true")
    before = fight.state
    assert "请选闪避或反击" in fight.player(ANN, "npc-defense", status=(400, 422), defense_mode="caught")
    assert fight.state == before


@pytest.mark.parametrize("roll,resolution", [(60, "maneuver_success"), (61, "maneuver_failed")])
def test_a_hold_from_behind_still_has_to_be_landed(client: TestClient, roll: int, resolution: str) -> None:
    fight = Fight(client, ogre={"size": 60})
    dice = _dice(client)
    fight.turn(ANN)
    _use_rolls(client, roll)
    fight.player(ANN, "npc-fighting-maneuver", target_npc_id=OGRE, effect="restrain")
    page = fight.keeper("combat/npc-fighting-maneuver-defense", npc_id=OGRE, defense_mode="caught", response_confirmed="true")
    assert fight.last.structured_payload["maneuver_resolution"] == resolution and "没反应过来" in page
    assert dice == [(1, 0)]


def _shoot(fight: Fight, actor: str, *rolls: int, npc: str = OGRE) -> dict[str, Any]:
    fight.turn(actor)
    _use_rolls(fight.client, *rolls)
    fight.player(actor, "npc-firearm-attack", target_npc_id=npc, weapon_id=WEAPON_ID, shot_count=1)
    return fight.last.structured_payload


FAR = {(ANN, OGRE): 30, (ANN, THUG): 30, (BOB, OGRE): 30, (BOB, THUG): 30}


def test_a_shot_into_a_brawl_is_harder_while_the_brawl_lasts(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(session_service_module, "roll_damage_expression", lambda *a, **k: 4)
    fight = Fight(client, distances=FAR | {(BOB, OGRE): CLOSE})
    dice = _dice(client)
    _shoot(fight, ANN, 80)
    fight.punch(BOB, 99, 99)
    fight.punch(CID, 99, 99)
    fight.luck(BOB, 40)
    fight.luck(CID, 55)
    fight.turn(ANN)
    assert "队友和他缠斗着：开枪有惩罚骰，大失败会打中队友" in fight.page(ANN)
    before = (fight.hp(BOB), fight.hp(CID))
    _shoot(fight, ANN, 80)
    assert (fight.hp(BOB), fight.hp(CID)) == before  # A plain miss hits nobody.
    assert dice[0] == (0, 0) and dice[-1] == (0, 1)
    # Nobody has traded blows with him since round 1, so in round 3 the line of fire is clear again.
    fight.turn(OGRE)
    _shoot(fight, ANN, 80)
    assert fight.combat.round_number == 3 and dice[-1] == (0, 0)


def test_a_fumbled_shot_into_a_brawl_finds_the_unluckiest_friend(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(session_service_module, "roll_damage_expression", lambda *a, **k: 7)
    fight = Fight(client, distances=FAR | {(BOB, OGRE): CLOSE, (ANN, OGRE): 60})  # Long range: 35 to roll under, so 96 fumbles.
    fight.punch(BOB, 99, 99)
    fight.punch(CID, 99, 99)
    fight.luck(BOB, 40)
    fight.luck(CID, 55)
    bob, cid = fight.hp(BOB), fight.hp(CID)
    result = _shoot(fight, ANN, 96)
    assert not result["success"] and result["malfunctioned"] is False
    assert (fight.hp(BOB), fight.hp(CID)) == (bob - 7, cid)
    assert "子弹偏了，打中了鲍勃，7 点伤害" in fight.last.text
    # Seven is a major wound for him, so the Keeper is asked about it like after any other hit.
    prompt = fight.state.progress_state.queued_kp_prompts[-1]
    assert prompt.combat_actor_id == BOB and ".32 左轮手枪" in prompt.trigger_reason


def test_a_jammed_gun_hits_nobody(client: TestClient) -> None:
    fight = Fight(client, distances=FAR | {(BOB, OGRE): CLOSE})
    fight.punch(BOB, 99, 99)
    before = fight.hp(BOB)
    assert _shoot(fight, ANN, 100)["malfunctioned"] is True and fight.hp(BOB) == before


def test_their_gunman_has_the_same_trouble(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(session_service_module, "roll_damage_expression", lambda *a, **k: 3)
    fight = Fight(client, distances=FAR | {(CID, THUG): 30})
    dice = _dice(client)
    fight.punch(CID, 99, 99)
    fight.turn(THUG)
    assert "和自己人缠斗着" in fight.page()
    _use_rolls(client, 97)
    fight.keeper("combat/npc-attack/declare", npc_id=THUG, target_actor_id=CID, attack_mode="firearm", firing_mode="discrete",
                 shot_count=1, declaration_confirmed="true")
    before, cid = fight.state.canonical_state.npc_runtime[OGRE].current_hit_points, fight.hp(CID)
    fight.player(CID, "npc-firearm-response", response_mode="do_not_dive")
    assert dice[-1] == (0, 1)
    assert fight.state.canonical_state.npc_runtime[OGRE].current_hit_points == before - 3 and fight.hp(CID) == cid
    assert "子弹偏了，打中了旁边的大个子，3 点伤害" in fight.last.text


def test_stepping_away_clears_the_line_of_fire(client: TestClient) -> None:
    fight = Fight(client, distances=FAR | {(BOB, OGRE): CLOSE})
    dice = _dice(client)
    fight.punch(BOB, 99, 99)
    fight.keeper("combat/npc-distance", participant_actor_id=BOB, npc_id=OGRE, distance_feet=25, distance_confirmed="true")
    _shoot(fight, ANN, 80)
    assert dice[-1] == (0, 0)


def test_a_gun_already_up_goes_before_faster_people(client: TestClient) -> None:
    fight = Fight(client, guns_up=(BOB, THUG))
    assert [entry.actor_id for entry in fight.combat.turn_order] == [BOB, THUG, ANN, CID, OGRE]
    assert "敏捷 60，举着枪 +50" in fight.page() and "敏捷 60，举着枪 +50" in fight.page(ANN)
    fight.turn(ANN)
    assert fight.combat.round_number == 1


def test_nobody_can_hold_up_a_gun_they_do_not_have(client: TestClient) -> None:
    with pytest.raises(AssertionError, match="希德没有枪，不能先举着"):
        Fight(client, guns_up=(CID,))


def test_a_creature_with_three_attacks_uses_them_and_dodges_as_often(client: TestClient) -> None:
    fight = Fight(client, ogre={"blows_per_round": 3, "strength": 180, "size": 210})
    dice = _dice(client)
    for actor in (ANN, BOB, CID):
        fight.punch(actor, 99, 99)
    assert dice == [(0, 0)] * 3  # It can answer three people before the crowd starts to tell.
    fight.strike(ANN, 99, 99)
    assert "大个子还能再打 2 下" in fight.page()
    fight.strike(ANN, 99, 99)
    fight.strike(BOB, 99, 99)
    assert dice[3:] == [(0, 0), (1, 0), (0, 0)]
    assert "还能再打" not in fight.page()
    before = fight.state
    fight.keeper("combat/npc-attack/declare", status=(409,), npc_id=OGRE, target_actor_id=ANN, attack_mode="melee", declaration_confirmed="true")
    assert fight.state == before
    fight.turn(THUG)
    fight.turn(OGRE)
    assert fight.combat.npc_blows_struck == 0
    fight.strike(ANN, 99, 99)


def test_a_blow_past_every_hit_point_tells_the_keeper_what_the_rules_say(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(session_service_module, "roll_damage_expression", lambda *a, **k: 20)
    fight = Fight(client)
    fight.strike(ANN, 40, 99)
    state = fight.state
    prompt = state.progress_state.queued_kp_prompts[-1]
    assert "照规则当场死亡；你也可以让他付出代价，留住一口气" in prompt.trigger_reason
    assert state.character_states[ANN].is_dying and not state.character_states[ANN].death_confirmed


def _dying(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> Fight:
    monkeypatch.setattr(session_service_module, "roll_damage_expression", lambda *a, **k: 11)
    fight = Fight(client)
    fight.strike(ANN, 40, 99)
    assert fight.state.character_states[ANN].is_dying
    return fight


def test_a_dying_investigator_hangs_on_round_by_round(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    fight = _dying(client, monkeypatch)
    assert "濒死的人" in fight.page() and "替他掷体质，看撑不撑得住" in fight.page()
    _use_rolls(client, 55, 56)
    assert "安濒死时掷体质：55/55，又撑过了一轮" in fight.keeper(f"wounds/{ANN}/dying")
    assert "又撑过了一轮" in fight.page(ANN) and "又撑过了一轮" not in fight.page(BOB)
    before = fight.state
    assert "这一轮撑住了，下一轮再掷" in fight.page()
    assert "这一轮已经掷过了，下一轮再掷" in fight.keeper(f"wounds/{ANN}/dying", status=(400,))
    assert fight.state == before
    fight.turn(THUG)
    fight.turn(BOB)
    assert "没撑住" in fight.keeper(f"wounds/{ANN}/dying")
    state = fight.state.character_states[ANN]
    assert state.is_dying and not state.death_confirmed  # The Keeper has the last word on a death.
    page = fight.page()
    assert "付出代价，留一口气" in page and "确认死亡" in page and "替他掷体质" not in page
    for path, form in ((f"wounds/{ANN}/dying", {}), (f"wounds/{ANN}/treat", {
            "method": "first_aid", "caregiver_actor_id": BOB, "injury_age_minutes": 1, "treatment_minutes": 1, "dice_source": "server",
            "timing_confirmed": "true", "treatment_confirmed": "true"})):
        assert "他没撑住。先决定是留一口气，还是确认死亡" in fight.keeper(path, status=(400,), **form)


@pytest.mark.parametrize("choice,alive,dying", [
    ("stabilize_unconscious", True, False), ("keep_rescue_window_open", True, True), ("confirm_death", False, False),
])
def test_the_keeper_decides_what_a_failed_roll_means(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, choice: str, alive: bool, dying: bool,
) -> None:
    fight = _dying(client, monkeypatch)
    _use_rolls(client, 99, 1)
    fight.keeper(f"wounds/{ANN}/dying")
    answer = client.post(f"/app/sessions/{fight.sid}/keeper/wounds/{ANN}/resolve", data={"operator_id": KEEPER_ID, "resolution": choice})
    assert answer.status_code == 200, answer.text[:500]
    state = fight.state.character_states[ANN]
    assert (not state.death_confirmed, state.is_dying) == (alive, dying)
    if not dying:
        assert state.dying_roll is None and "dying_roll" not in state.model_dump(mode="json")
        assert "不用掷" in fight.keeper(f"wounds/{ANN}/dying", status=(400,))
    else:
        assert "这一轮已经掷过了" in fight.keeper(f"wounds/{ANN}/dying", status=(400,))
        fight.keeper("combat/advance")
        fight.turn(BOB)
        assert "又撑过了一轮" in fight.keeper(f"wounds/{ANN}/dying")


def test_a_fight_saved_before_any_of_this_still_opens(client: TestClient) -> None:
    fight = Fight(client)
    plain = fight.combat.model_dump(mode="json")
    assert not {"melee_reactions", "melee_contacts", "npc_blows_struck"} & set(plain)
    assert all("gun_ready" not in entry for entry in plain["turn_order"])
    assert CombatContext.model_validate(plain) == fight.combat
    fight.punch(ANN, 1, 99)
    assert CombatContext.model_validate(fight.combat.model_dump(mode="json")) == fight.combat
    assert fight.last.structured_payload["roll"]["outcome"] == RollOutcome.CRITICAL_SUCCESS
