from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.routes.web_app import _saved_combat_receipt
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.dice import D100Roll, evaluate_d100_roll
from tests.helpers import shown_result
from tests.test_attack_declaration_receipts import _setup, _submit
from tests.test_gameplay_submission_navigation import _snapshot
from tests.test_high_risk_gameplay_receipts import _assert_reads_only, _post_keeper
from tests.test_keeper_supervised_npc_combat import KEEPER_ID, NPC_ID, NPC_SECRET
from tests.test_keeper_world_control_refresh import _database_rows


def _prepare(
    client: TestClient, count: int, kind: str, defense: str,
) -> tuple[str, str, dict[str, Any], list[int]]:
    sid, calls = _setup(client, count, "melee")

    def roll(target: int, *, seed: int | None = None, bonus_dice: int = 0, penalty_dice: int = 0) -> D100Roll:
        total = 20 if not calls else 80
        calls.append(total)
        return D100Roll(
            target=target, total=total, selected_tens=total // 10, unit_die=total % 10,
            tens_dice=[total // 10], outcome=evaluate_d100_roll(total, target), seed=seed,
            bonus_dice=bonus_dice, penalty_dice=penalty_dice,
        )

    client.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(roller=roll)
    if kind == "keeper-defense":
        assert _submit(client, sid, "melee")[2].status_code == 303
        path = f"/app/sessions/{sid}/keeper/combat/npc-melee-defense"
        fields: dict[str, Any] = {
            "operator_id": KEEPER_ID, "npc_id": NPC_ID, "response_confirmed": "true", "defense_mode": defense,
        }
    else:
        for _ in range(count + 1):
            if _snapshot(client, sid)["combat_context"]["current_actor_id"] == NPC_ID:
                break
            assert _post_keeper(client, sid, "combat/advance").status_code == 303
        fields = {"operator_id": KEEPER_ID, "npc_id": NPC_ID,
                  "target_actor_id": "investigator-1", "declaration_confirmed": "true"}
        path = f"/app/sessions/{sid}/keeper/combat/npc-attack/declare"
        if kind == "investigator-defense":
            assert _post_keeper(client, sid, "combat/npc-attack/declare", **fields).status_code == 303
            path = f"/app/sessions/{sid}/investigator/investigator-1/npc-defense"
            fields = {"defense_mode": defense}
    fields["expected_state_version"] = _snapshot(client, sid)["state_version"]
    return sid, path, fields, calls


@pytest.mark.parametrize("count", [1, 2, 3, 4])
@pytest.mark.parametrize("kind,defense", [
    ("declaration", "dodge"), ("keeper-defense", "dodge"), ("keeper-defense", "counterattack"),
    ("investigator-defense", "dodge"), ("investigator-defense", "counterattack"),
])
def test_combat_exchange_refresh_restart_duplicate_and_historical_rolls(
    client: TestClient, count: int, kind: str, defense: str,
) -> None:
    sid, path, fields, calls = _prepare(client, count, kind, defense)
    before = _snapshot(client, sid)
    response = client.post(path, data=fields, follow_redirects=False)
    assert response.status_code == 303, response.text
    location = response.headers["location"]
    parsed = urlsplit(location)
    query = parse_qs(parsed.query)
    assert set(query) == {"done", "receipt_event_id"}
    assert parsed.path.endswith("/keeper" if kind != "investigator-defense" else "/investigator/investigator-1")
    assert "invalid.test" not in location and NPC_ID not in location
    saved = _snapshot(client, sid)
    assert saved["state_version"] == before["state_version"] + 1
    assert len(saved["timeline"]) == len(before["timeline"]) + 1
    assert len(calls) == (0 if kind == "declaration" else 2)
    expected = "当时的攻击声明" if kind == "declaration" else "已保存的近战结算记录"
    rows = _database_rows(client)
    _assert_reads_only(client, sid, location, expected)
    assert _database_rows(client) == rows
    receipt = shown_result(client.get(location))
    if kind != "declaration":
        event = saved["timeline"][-1]["structured_payload"]
        assert event["roll"]["total"] == 20 and event["defender_roll"]["total"] == 80
        assert set(event["roll"]) == {"total", "outcome"}
        assert "20" in receipt and "80" in receipt
        assert f"{event['final_damage']} 点伤害" in receipt
    assert NPC_SECRET not in client.get(location).text
    assert '<img src="https://invalid.test/npc">' not in client.get(location).text
    wrong_kind = "npc-attack-declared" if kind != "declaration" else "npc-melee-defense-resolved"
    assert not shown_result(client.get(parsed.path, params={**query, "done": wrong_kind}))
    assert not shown_result(client.get(parsed.path, params={**query, "receipt_event_id": "missing"}))
    assert _database_rows(client) == rows
    duplicate = client.post(path, data=fields, follow_redirects=False)
    assert duplicate.status_code == 409 and "location" not in duplicate.headers
    assert _snapshot(client, sid) == saved and _database_rows(client) == rows
    assert len(calls) == (0 if kind == "declaration" else 2)
    # Later actions and combat closure must not rewrite the old receipt.
    if kind != "declaration":
        assert _post_keeper(client, sid, "combat/end", end_reason="deescalated").status_code == 303
    else:
        assert client.post(f"/app/sessions/{sid}/investigator/investigator-1/npc-defense", data={
            "expected_state_version": saved["state_version"], "defense_mode": "dodge",
        }, follow_redirects=False).status_code == 303
    later_rows = _database_rows(client)
    assert shown_result(client.get(location)) == receipt
    assert _database_rows(client) == later_rows
    other, _ = _setup(client, 1, "melee")
    cross_session_rows = _database_rows(client)
    assert not shown_result(client.get(location.replace(sid, other)))
    if kind == "investigator-defense":
        for actor_index in range(2, count + 1):
            peer = parsed.path.replace("investigator-1", f"investigator-{actor_index}")
            assert not shown_result(client.get(peer, params=query))
            assert not shown_result(client.get(peer, params=query).text)
    assert _database_rows(client) == cross_session_rows


@pytest.mark.parametrize("kind", ["declaration", "keeper-defense", "investigator-defense"])
def test_invalid_combat_exchange_is_not_retried_or_redirected(client: TestClient, kind: str) -> None:
    sid, path, fields, calls = _prepare(client, 2, kind, "dodge")
    rows = _database_rows(client)
    saved = _snapshot(client, sid)
    invalid = [{"expected_state_version": "bad"}, {"expected_state_version": saved["state_version"] - 1}]
    if kind != "investigator-defense":
        invalid.append({"operator_id": "investigator-2"})
        invalid.append({"declaration_confirmed" if kind == "declaration" else "response_confirmed": "false"})
    else:
        invalid.append({"defense_mode": "invented"})
    for values in invalid:
        result = client.post(path, data={**fields, **values}, follow_redirects=False)
        assert result.status_code in {400, 403, 409, 422} and "location" not in result.headers
        assert _snapshot(client, sid) == saved and _database_rows(client) == rows
        assert not calls


@pytest.mark.parametrize("mutation", ["wrong-kind", "missing", "non-authoritative", "wrong-actor-type", "wrong-owner", "invalid-roll"])
def test_combat_receipt_fails_closed_and_ignores_unallowlisted_payload(mutation: str) -> None:
    event: dict[str, Any] = {
        "event_id": "receipt", "event_type": "manual_action", "actor_type": "investigator",
        "actor_id": "investigator-1", "is_authoritative": True, "text": "公开结果",
        "structured_payload": {"control_type": "investigator_npc_defense", "npc_name": "公开 NPC",
                               "roll": {"total": 20, "outcome": "hard_success", "private": "hidden"},
                               "private_notes": "hidden", "raw_provider_body": "hidden"},
    }
    valid = _saved_combat_receipt([event], event_id="receipt", result="npc-defense-resolved", actor_id="investigator-1")
    assert valid is not None and "hidden" not in str(valid)
    if mutation == "wrong-kind":
        event["structured_payload"]["control_type"] = "keeper_npc_melee_defense"
    elif mutation == "missing":
        event["event_id"] = "another"
    elif mutation == "non-authoritative":
        event["is_authoritative"] = False
    elif mutation == "wrong-actor-type":
        event["actor_type"] = "keeper"
    elif mutation == "invalid-roll":
        event["structured_payload"]["roll"] = "not-a-roll"
    else:
        event["actor_id"] = "investigator-2"
    assert _saved_combat_receipt([event], event_id="receipt", result="npc-defense-resolved", actor_id="investigator-1") is None
