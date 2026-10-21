from __future__ import annotations

from copy import deepcopy
from html import unescape
import re

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.web_keeper_conflict_guidance import keeper_conflict_guidance, render_keeper_conflict_guidance
from tests.test_attack_declaration_receipts import _setup, _submit, _resolve
from tests.test_combat_exchange_receipts import _prepare
from tests.test_chase_quarry_course import _human_target
from tests.test_keeper_supervised_npc_combat import NPC_ID, NPC_SECRET, _use_rolls
from tests.test_positioned_chase_workflow import _start_active_session, _start_positioned_chase


def _card(html: str) -> str:
    match = re.search(r'<article id="keeper-demo-turn"[^>]*>(.*?)</article>', html, re.S)
    assert match
    return unescape(match.group(1))


def _guidance(snapshot: dict):
    result = keeper_conflict_guidance(snapshot)
    assert result is not None
    return result


def test_keeper_focuses_on_pending_defense_then_turn_advancement_without_dice_or_mutation(client: TestClient) -> None:
    sid, calls = _setup(client, 4, "melee")
    service = client.app.state.session_service
    initial = service.snapshot_session(sid)
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert "等待当前调查员选择战斗行动" in _card(page.text)
    assert f"/investigator/investigator-1#investigator-combat-controls" in _card(page.text)
    assert 'id="keeper-combat-control"' in page.text
    assert service.snapshot_session(sid) == initial and not calls
    assert _submit(client, sid, "melee")[2].status_code == 303
    pending = service.snapshot_session(sid)
    for _ in range(2):
        page = client.get(f"/app/sessions/{sid}/keeper")
        card = _card(page.text)
        assert "先由 Keeper 回应调查员的攻击" in card
        assert "汇总本轮调查员行动" not in card
        assert 'href="#keeper-combat-control"' in card
        assert "<form" not in card and "<button" not in card
        assert "demo-turn-draft" not in card
        assert service.snapshot_session(sid) == pending and not calls
    _use_rolls(client, 20, 80)
    _resolve(client, sid, "melee")
    after = service.snapshot_session(sid)
    assert "本行动位已完成，核对后推进顺序" in _card(client.get(f"/app/sessions/{sid}/keeper").text)
    assert service.snapshot_session(sid) == after
    own = client.get(f"/app/sessions/{sid}/investigator/investigator-4")
    assert "keeper-demo-turn" not in own.text and NPC_SECRET not in own.text


def test_keeper_guidance_links_to_the_saved_target_not_the_npc_or_first_available_player(client: TestClient) -> None:
    sid, _, _, _ = _prepare(client, 4, "investigator-defense", "dodge")
    before = client.app.state.session_service.snapshot_session(sid)
    guidance = _guidance(before)
    assert guidance.heading == "先处理 NPC 攻击的防御回应"
    assert guidance.actor_name == before["participants"][0]["display_name"]
    assert guidance.focus_label == "待回应调查员"
    card = _card(client.get(f"/app/sessions/{sid}/keeper").text)
    assert f"/investigator/investigator-1#investigator-combat-controls" in card
    assert NPC_ID not in card
    assert client.app.state.session_service.snapshot_session(sid) == before


def test_chase_setup_and_human_quarry_have_their_own_next_action(client: TestClient) -> None:
    sid, version = _start_active_session(client, player_count=4)
    _start_positioned_chase(client, sid, version, player_count=4)
    before = client.app.state.session_service.snapshot_session(sid)
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert "先完成追逐准备检定" in _card(page.text)
    assert 'href="#keeper-chase-control"' in _card(page.text)
    assert client.app.state.session_service.snapshot_session(sid) == before
    human_sid = _human_target(client)
    state = client.app.state.session_service.snapshot_session(human_sid)
    guidance = _guidance(state)
    assert guidance.heading == "等待目标调查员决定脱身行动"
    assert guidance.actor_name == "周岚"
    assert f"/investigator/investigator-2#investigator-chase-control" in _card(client.get(f"/app/sessions/{human_sid}/keeper").text)


def _snapshot() -> dict:
    return {"session_id": "session-navigation", "status": "active",
            "participants": [{"actor_id": "investigator-1", "display_name": "林舟"},
                             {"actor_id": "investigator-2", "display_name": "周岚"}],
            "combat_context": {"status": "active", "round_number": 3,
                "current_actor_id": "investigator-1", "turn_order": [
                    {"actor_id": "investigator-1", "display_name": "林舟", "actor_kind": "investigator"},
                    {"actor_id": "npc.guard", "display_name": "门房", "actor_kind": "npc"}]}}


@pytest.mark.parametrize("status", ["planned", "paused", "completed"])
def test_lifecycle_takes_priority_over_saved_conflict(status: str) -> None:
    snapshot = _snapshot()
    snapshot["status"] = status
    assert keeper_conflict_guidance(snapshot) is None


def test_paused_conflict_can_be_described_for_read_only_historical_preview_only() -> None:
    snapshot = _snapshot()
    snapshot["status"] = "paused"
    before = deepcopy(snapshot)
    assert keeper_conflict_guidance(snapshot) is None
    assert keeper_conflict_guidance(snapshot, include_paused=True).actor_name == "林舟"
    assert snapshot == before


def test_history_preview_distinguishes_pending_vs_resolved_combat_without_live_action_links(client: TestClient) -> None:
    from coc_runner.application.session_autosaves import SessionAutosaveService

    sid, _ = _setup(client, 4, "melee")
    assert _submit(client, sid, "melee")[2].status_code == 303
    service = client.app.state.session_service
    pending_save = SessionAutosaveService(service).list_page(sid).items[0]
    _use_rolls(client, 20, 80)
    _resolve(client, sid, "melee")
    done_save = SessionAutosaveService(service).list_page(sid).items[0]
    before = service.snapshot_session(sid)
    for save, expected in ((pending_save, "先由 Keeper 回应调查员的攻击"),
                           (done_save, "本行动位已完成，核对后推进顺序")):
        page = client.get(f"/app/sessions/{sid}/keeper/autosaves", params={"selected": save.snapshot_id})
        assert page.status_code == 200
        section = re.search(r'<div class="feedback-panel" id="autosave-conflict-preview">(.*?)</div>', page.text, re.S)
        assert section and expected in section.group(1)
        assert '<a ' not in section.group(1) and '<form' not in section.group(1)
        assert service.snapshot_session(sid) == before


@pytest.mark.parametrize("field", ["pending_investigator_npc_melee_attack", "pending_investigator_npc_fighting_maneuver"])
def test_both_investigator_attack_intents_precede_recorded_turn(field: str) -> None:
    snapshot = _snapshot()
    snapshot["combat_context"].update({field: {"actor_display_name": "周岚"}, "current_turn_action_recorded": True})
    result = _guidance(snapshot)
    assert result.heading == "先由 Keeper 回应调查员的攻击" and result.actor_name == "周岚"


def test_sweep_guidance_targets_the_first_unanswered_investigator() -> None:
    snapshot = _snapshot()
    snapshot["combat_context"]["pending_npc_attack"] = {"target_actor_id": "investigator-1", "sweep_targets": [
        {"target_actor_id": "investigator-1", "response_mode": "stand_ground"},
        {"target_actor_id": "investigator-2"}]}
    result = _guidance(snapshot)
    assert result.actor_name == "周岚"
    assert result.links[-1][1].endswith("/investigator/investigator-2#investigator-combat-controls")


def test_pending_damage_and_investigation_are_not_mistaken_for_empty_turns() -> None:
    snapshot = _snapshot()
    snapshot["character_states"] = {"investigator-2": {"pending_damage_context": {"target_actor_id": "investigator-1"}}}
    assert "待结算伤害" in _guidance(snapshot).heading
    assert _guidance(snapshot).links[0][1].endswith("/investigator/investigator-2")
    snapshot["character_states"] = {}
    snapshot["player_turn_status"] = {"combat_investigation_pending": True}
    assert _guidance(snapshot).heading == "先裁定战斗中其他行动的后果"


def test_current_npc_is_not_replaced_with_the_first_investigator() -> None:
    snapshot = _snapshot()
    snapshot["combat_context"]["current_actor_id"] = "npc.guard"
    guidance = _guidance(snapshot)
    assert guidance.actor_name == "门房" and guidance.focus_label == "NPC 行动位"


@pytest.mark.parametrize("field", ["pending_investigator_npc_melee_attack", "pending_investigator_npc_firearm_attack"])
def test_chase_conflict_is_resolved_before_any_further_movement(field: str) -> None:
    snapshot = _snapshot()
    snapshot["combat_context"]["status"] = "resolved"
    snapshot["chase_context"] = {"status": "active", "round_number": 2, field: {"actor_id": "investigator-1"}}
    assert _guidance(snapshot).heading == "先处理追逐中的待裁定攻击"


@pytest.mark.parametrize("kind,expected", [("npc", "由 Keeper 处理目标的追逐行动"),
                                           ("investigator", "等待目标调查员决定脱身行动")])
def test_target_turn_preserves_keeper_vs_player_responsibility(kind: str, expected: str) -> None:
    snapshot = _snapshot()
    snapshot["combat_context"]["status"] = "resolved"
    snapshot["chase_context"] = {"status": "active", "quarry_id": "investigator-2" if kind == "investigator" else "npc.runner",
                                "quarry_name": "周岚" if kind == "investigator" else "逃客", "quarry_kind": kind}
    snapshot["chase_context"]["current_turn_actor_id"] = snapshot["chase_context"]["quarry_id"]
    assert _guidance(snapshot).heading == expected


def test_awaiting_chase_decision_is_not_reported_as_automatic_capture() -> None:
    snapshot = _snapshot()
    snapshot["combat_context"] = None
    snapshot["chase_context"] = {"status": "awaiting_keeper_resolution", "outcome_candidate": "caught"}
    result = _guidance(snapshot)
    assert result.heading == "由 Keeper 确认追逐结果"
    assert "不等于目标已经被抓住" in result.description


def test_house_rule_chase_lists_remaining_people_without_inventing_a_turn_order() -> None:
    snapshot = _snapshot()
    snapshot["combat_context"]["status"] = "resolved"
    snapshot["chase_context"] = {"status": "active", "rules_profile": "legacy_gap", "acted_actor_ids": ["investigator-1"],
        "pursuers": [{"actor_id": "investigator-1", "display_name": "林舟"},
                     {"actor_id": "investigator-2", "display_name": "周岚"},
                     {"actor_id": "investigator-3", "display_name": "缺席者"}], "withdrawn_actor_ids": ["investigator-3"]}
    guidance = _guidance(snapshot)
    assert guidance.heading == "等待本段调查员执行关键检定"
    assert guidance.actor_name == "周岚"
    assert "不使用 DEX 顺序或行动点" in guidance.description
    assert "缺席者" not in guidance.description and "林舟" not in guidance.description


@pytest.mark.parametrize("status", ["caught", "escaped", "aborted"])
def test_resolved_conflicts_leave_normal_investigation_guidance_available(status: str) -> None:
    snapshot = _snapshot()
    snapshot["combat_context"]["status"] = "resolved"
    snapshot["chase_context"] = {"status": status}
    assert keeper_conflict_guidance(snapshot) is None


def test_guidance_is_read_only_and_escapes_dynamic_names() -> None:
    snapshot = _snapshot()
    snapshot["combat_context"]["turn_order"][0]["display_name"] = '<img src="https://invalid.test/name">'
    before = deepcopy(snapshot)
    html = render_keeper_conflict_guidance(_guidance(snapshot))
    assert '<img src=' not in html and '&lt;img' in html
    assert '<form' not in html and '<button' not in html and '<script' not in html
    assert snapshot == before
