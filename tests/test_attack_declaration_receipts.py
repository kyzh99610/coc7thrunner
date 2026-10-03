from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.routes.web_app import _saved_attack_declaration_receipt
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.chase import ChaseActionType, ChaseFirearmMode, ChaseRulesProfile
from coc_runner.domain.dice import AttackDefenseMode, D100Roll, evaluate_d100_roll
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    InvestigatorChaseActionRequest, KeeperChaseNpcFirearmResolutionRequest,
    KeeperChaseNpcMeleeDefenseRequest, KeeperNpcFightingManeuverDefenseRequest,
    KeeperNpcMeleeDefenseRequest, StartChaseRequest,
)
from tests.helpers import make_participant
from tests.test_gameplay_submission_navigation import _snapshot
from tests.test_high_risk_gameplay_receipts import _assert_reads_only, _result, _result_html
from tests.test_keeper_supervised_npc_combat import KEEPER_ID, NPC_ID, NPC_SECRET, _reveal_npc, _scenario, _start_combat
from tests.test_positioned_chase_firearm_conflict import WEAPON_ID, _weapon


KINDS = ("melee", "maneuver", "chase-melee", "chase-firearm", "chase-moving-firearm")


def _setup(client: TestClient, count: int, kind: str) -> tuple[str, list[int]]:
    participants = []
    for index in range(1, count + 1):
        participant = make_participant(f"investigator-{index}", f"合成调查员{index}")
        participant["character"]["attributes"].update(
            strength=70, size=55, constitution=70, dexterity=85 - index,
        )
        participant["character"]["skills"]["格斗（斗殴）"] = 65
        participant["character"]["skills"]["跳跃"] = 65
        participant["character"]["weapons"] = [_weapon()]
        participants.append(participant)
    scenario = _scenario()
    scenario["npcs"][0]["name"] = '<img src="https://invalid.test/npc"> 合成看守'
    started = client.post("/sessions/start", json={
        "keeper_name": "合成战斗 Keeper", "keeper_id": KEEPER_ID,
        "scenario": scenario, "participants": participants,
    })
    assert started.status_code == 201, started.text
    sid = started.json()["session_id"]
    assert client.post(f"/playtest/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": KEEPER_ID, "target_status": "active",
    }).status_code == 200
    _reveal_npc(client, sid)
    calls: list[int] = []

    def roll(target: int, *, seed: int | None = None, bonus_dice: int = 0, penalty_dice: int = 0) -> D100Roll:
        setup_rolls = count + int(kind == "chase-melee") if kind.startswith("chase-") else 0
        total = (10 if not calls else 40) if len(calls) < setup_rolls else 80
        calls.append(total)
        return D100Roll(
            target=target, total=total, selected_tens=total // 10, unit_die=total % 10,
            tens_dice=[total // 10], outcome=evaluate_d100_roll(total, target), seed=seed,
            bonus_dice=bonus_dice, penalty_dice=penalty_dice,
        )

    service = client.app.state.session_service
    service.dice_execution_backend = LocalDiceExecutionBackend(roller=roll)
    if not kind.startswith("chase-"):
        _start_combat(client, sid, starting_actor_id="investigator-1")
    else:
        service.start_chase_context(sid, StartChaseRequest(
            operator_id=KEEPER_ID, quarry_id=NPC_ID, quarry_movement_rate=7, quarry_dexterity=55,
            pursuer_actor_ids=[item["actor_id"] for item in participants], starting_lead=2,
            escape_threshold=8, obstacle_label="合成码头", rules_profile=ChaseRulesProfile.POSITIONED_COC7,
            max_rounds=4, expected_state_version=_snapshot(client, sid)["state_version"],
        ))
        for participant in participants:
            service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(
                actor_id=participant["actor_id"], action_type=ChaseActionType.SPEED_CHECK,
                expected_state_version=_snapshot(client, sid)["state_version"],
            ))
        if kind == "chase-melee":
            service.perform_investigator_chase_action(sid, InvestigatorChaseActionRequest(
                actor_id="investigator-1", action_type=ChaseActionType.MOVE, positions_to_move=2,
                skill_name="跳跃",
                expected_state_version=_snapshot(client, sid)["state_version"],
            ))
    return sid, calls


def _submit(client: TestClient, sid: str, kind: str) -> tuple[str, dict[str, Any], Any]:
    path = {"melee": "npc-melee-attack", "maneuver": "npc-fighting-maneuver",
            "chase-melee": "chase/melee-attack"}.get(kind, "chase/firearm-attack")
    data: dict[str, Any] = {"expected_state_version": _snapshot(client, sid)["state_version"]}
    if not kind.startswith("chase-"):
        data["target_npc_id"] = NPC_ID
    if kind == "maneuver":
        data.update(effect="disarm", subject_label='<img src="https://invalid.test/subject"> 合成钥匙')
    elif "firearm" in kind:
        data.update(weapon_id=WEAPON_ID, shot_count="1", firing_mode=(
            ChaseFirearmMode.SHOOT_WHILE_MOVING.value if "moving" in kind else ChaseFirearmMode.STOP_AND_SHOOT.value
        ))
    url = f"/app/sessions/{sid}/investigator/investigator-1/{path}"
    return url, data, client.post(url, data=data, follow_redirects=False)


def _resolve(client: TestClient, sid: str, kind: str) -> None:
    service = client.app.state.session_service
    common = {"operator_id": KEEPER_ID, "npc_id": NPC_ID,
              "expected_state_version": _snapshot(client, sid)["state_version"]}
    if "firearm" in kind:
        service.resolve_keeper_chase_npc_firearm_attack(sid, KeeperChaseNpcFirearmResolutionRequest(
            **common, distance_feet=40, range_confirmed=True,
        ))
    else:
        common.update(defense_mode=AttackDefenseMode.DODGE, response_confirmed=True)
        method, schema = {
            "melee": (service.resolve_keeper_npc_melee_defense, KeeperNpcMeleeDefenseRequest),
            "maneuver": (service.resolve_keeper_npc_fighting_maneuver_defense, KeeperNpcFightingManeuverDefenseRequest),
            "chase-melee": (service.resolve_keeper_chase_npc_melee_defense, KeeperChaseNpcMeleeDefenseRequest),
        }[kind]
        method(sid, schema(**common))


@pytest.mark.parametrize("count", [1, 2, 3, 4])
@pytest.mark.parametrize("kind", KINDS)
def test_declaration_is_saved_once_and_reads_do_not_repeat_gameplay(
    client: TestClient, count: int, kind: str,
) -> None:
    sid, calls = _setup(client, count, kind)
    before = _snapshot(client, sid)
    calls_before = len(calls)
    url, data, response = _submit(client, sid, kind)
    assert response.status_code == 303, response.text
    location = response.headers["location"]
    assert "demo_result=attack-declared" in location and "receipt_event_id=" in location
    assert "invalid.test" not in location and NPC_ID not in location
    saved = _snapshot(client, sid)
    assert saved["state_version"] == before["state_version"] + 1
    assert len(saved["timeline"]) == len(before["timeline"]) + 1
    assert saved["character_states"] == before["character_states"]
    assert saved["scenario"] == before["scenario"]
    assert len(calls) == calls_before
    _assert_reads_only(client, sid, location, "这是已保存的行动声明回执")
    receipt = _result(client.get(location))
    assert "合成看守" in receipt and "不表示当前仍待处理" in receipt
    assert NPC_SECRET not in client.get(location).text
    assert '<img src="https://invalid.test/npc">' not in client.get(location).text
    assert '<img src="https://invalid.test/subject">' not in client.get(location).text
    if kind.startswith("chase-"):
        spent = int(kind != "chase-moving-firearm")
        original_ap = before["chase_context"]["pursuers"][0]["movement_actions_remaining"]
        assert f"追逐 AP：已消耗 {spent} / 剩余 {original_ap - spent}" in receipt
    assert client.post(url, data=data, follow_redirects=False).status_code in {400, 409}
    assert _snapshot(client, sid) == saved and len(calls) == calls_before
    selected = urlsplit(location)
    query = parse_qs(selected.query)
    for participant in saved["participants"][1:]:
        peer_path = selected.path.replace("/investigator/investigator-1", f"/investigator/{participant['actor_id']}")
        assert not _result(client.get(peer_path, params=query))
        assert not _result_html(client.get(peer_path + "/live", params=query).json()["html"])
    for forged in (query | {"receipt_event_id": "missing"}, query | {"demo_result": "conflict-control-recorded"}):
        assert not _result(client.get(selected.path, params=forged))
        assert not _result_html(client.get(selected.path + "/live", params=forged).json()["html"])
    _resolve(client, sid, kind)
    resolved = _snapshot(client, sid)
    calls_after = len(calls)
    _assert_reads_only(client, sid, location, "这是已保存的行动声明回执")
    assert _result(client.get(location)) == receipt
    assert len(calls) == calls_after
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": before["state_version"]}).status_code == 200
    assert not _result(client.get(location))
    assert not _result_html(client.get(selected.path + "/live", params=query | {"since": resolved["state_version"]}).json()["html"])
    assert len(calls) == calls_after


@pytest.mark.parametrize("kind", KINDS)
def test_declaration_save_failure_does_not_expose_a_receipt_or_consume_resources(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, kind: str,
) -> None:
    sid, calls = _setup(client, 4, kind)
    saved = _snapshot(client, sid)
    calls_before = len(calls)

    def fail(*args: Any, **kwargs: Any) -> None:
        raise ConflictError("synthetic concurrent declaration save")

    monkeypatch.setattr(client.app.state.session_service.repository, "save", fail)
    _, _, response = _submit(client, sid, kind)
    assert response.status_code == 409 and "location" not in response.headers
    assert not _result(response)
    assert _snapshot(client, sid) == saved and len(calls) == calls_before


def test_receipt_projection_uses_only_original_public_fields_and_allowed_event_type() -> None:
    event: dict[str, Any] = {
        "event_id": "saved-event", "event_type": "manual_action", "actor_type": "investigator",
        "actor_id": "investigator-1", "is_authoritative": True, "text": "合成公开声明",
        "structured_payload": {
            "control_type": "investigator_npc_melee_attack_declaration", "weapon_name": "当时的手杖",
            "target_npc_display_name": "当时的看守", "attack_target_value": 65,
            "npc_current_hp": "PRIVATE_NPC_HP", "combat_profile": {"dodge": "PRIVATE_NPC_DODGE"},
            "keeper_notes": "PRIVATE_TRUTH", "round_number": 1,
        },
    }
    receipt = _saved_attack_declaration_receipt([event], event_id="saved-event", actor_id="investigator-1")
    assert receipt is not None
    assert receipt["payload"]["pending_attack"]["weapon_name"] == "当时的手杖"
    assert receipt["payload"]["pending_attack"]["target_npc_display_name"] == "当时的看守"
    assert "PRIVATE_" not in repr(receipt)
    assert _saved_attack_declaration_receipt([event], event_id="missing", actor_id="investigator-1") is None
    assert _saved_attack_declaration_receipt([event], event_id="saved-event", actor_id="investigator-2") is None
    for invalid in (event | {"actor_type": "keeper"}, event | {"is_authoritative": False},
                    event | {"structured_payload": {"control_type": "keeper_npc_attack_declaration"}}):
        assert _saved_attack_declaration_receipt([invalid], event_id="saved-event", actor_id="investigator-1") is None
