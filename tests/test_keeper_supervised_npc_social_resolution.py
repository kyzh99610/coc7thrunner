from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.application.player_turn_resolution import (
    KEEPER_NPC_SOCIAL_RESOLUTION_ACTION_TYPE,
    inspect_player_turn,
)
from coc_runner.config import Settings
from coc_runner.domain.dice import D100Roll, evaluate_d100_roll
from coc_runner.domain.models import (
    ActionEffects,
    InvestigatorLuckSpendRequest,
    InvestigatorPushedCheckExecutionRequest,
    InvestigatorPushCheckRequest,
    InvestigatorSkillCheckRequest,
    KPDraftRequest,
    KeeperPushCheckDecisionRequest,
    NpcStateEffect,
    PlayerActionRequest,
)
from coc_runner.domain.npc_social import (
    COC7_NPC_SOCIAL_RULE_REFERENCE,
    COC7_NPC_SOCIAL_SHEET_REFERENCE,
    NPC_SOCIAL_HOUSE_RULE_REFERENCE,
    NpcSocialCheckMode,
    NpcSocialOutcomeKind,
    classify_npc_social_skill,
    npc_social_outcome_allowed,
)
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario


KEEPER_ID = "keeper-npc-social"
NPC_ID = "npc.night-inspector"
NPC_NAME = "林巡官"
NPC_ROLE = "夜班港务巡官"
NPC_KEEPER_NOTE = "他隐瞒了自己在禁航时段登船的真正动机。"
SCENE_ID = "scene.fog-pier"


def _snapshot(client: TestClient, session_id: str) -> dict[str, Any]:
    return client.app.state.session_service.snapshot_session(session_id)


def _pending_action_ids(client: TestClient, session_id: str) -> set[str]:
    session = client.app.state.session_service.repository.get(session_id)
    assert session is not None
    return set(inspect_player_turn(session).source_action_ids)


def _scenario() -> dict[str, Any]:
    return make_scenario(
        start_scene_id=SCENE_ID,
        scenes=[
            {
                "scene_id": SCENE_ID,
                "title": "雾港码头",
                "summary": "湿冷海雾压在值夜岗亭外。",
                "phase": "investigation",
                "revealed": True,
            }
        ],
        clues=[
            {
                "clue_id": "clue.damp-ledger",
                "title": "潮湿登记簿",
                "text": "登记簿边缘留有潮湿指印。",
                "is_core": True,
                "revealed": False,
            }
        ],
        npcs=[
            {
                "npc_id": NPC_ID,
                "name": NPC_NAME,
                "role": NPC_ROLE,
                "initial_attitude": "戒备",
                "keeper_notes": [NPC_KEEPER_NOTE],
            }
        ],
    )


def _participant(index: int) -> dict[str, Any]:
    participant = make_participant(f"investigator-{index}", f"调查员{index}")
    participant["character"]["skills"].update(
        {
            "取悦": 55,
            "话术": 55,
            "恐吓": 50,
            "说服": 60,
            "心理学": 50,
        }
    )
    participant["character"]["starting_luck"] = 20
    return participant


def _start_session(
    client: TestClient,
    *,
    participant_count: int = 2,
    known: bool = True,
    present: bool = True,
) -> str:
    created = client.post(
        "/sessions/start",
        json={
            "keeper_name": "NPC 社交 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": _scenario(),
            "participants": [
                _participant(index) for index in range(1, participant_count + 1)
            ],
        },
    )
    assert created.status_code == 201, created.text
    session_id = str(created.json()["session_id"])
    activated = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activated.status_code == 200, activated.text
    if known:
        before = _snapshot(client, session_id)
        published = client.post(
            f"/sessions/{session_id}/keeper/npcs/{NPC_ID}/state",
            json={
                "operator_id": KEEPER_ID,
                "expected_state_version": before["state_version"],
                "stance": "戒备",
                "known_to_investigators": True,
                "present_in_current_scene": present,
                "public_note": "林巡官站在岗亭门边，公开表示愿意听完问题。",
                "update_confirmed": True,
            },
        )
        assert published.status_code == 201, published.text
    return session_id


def _use_rolls(client: TestClient, totals: Iterable[int]) -> None:
    remaining = list(totals)

    def roller(
        target: int,
        *,
        seed: int | None = None,
        bonus_dice: int = 0,
        penalty_dice: int = 0,
    ) -> D100Roll:
        if not remaining:
            raise AssertionError("unexpected extra d100 roll")
        total = remaining.pop(0)
        selected_tens, unit_die = divmod(total if total < 100 else 0, 10)
        return D100Roll(
            seed=seed,
            unit_die=unit_die,
            tens_dice=[selected_tens],
            selected_tens=selected_tens,
            total=total,
            target=target,
            bonus_dice=bonus_dice,
            penalty_dice=penalty_dice,
            outcome=evaluate_d100_roll(total, target),
        )

    client.app.state.session_service.dice_execution_backend = (
        LocalDiceExecutionBackend(roller=roller)
    )


def _declare_and_check(
    client: TestClient,
    session_id: str,
    *,
    actor_id: str = "investigator-1",
    skill_name: str = "说服",
    action_text: str = "我请林巡官说明午夜后谁进入过封锁区。",
    roll_total: int = 20,
) -> tuple[dict[str, Any], dict[str, Any]]:
    service = client.app.state.session_service
    before = service.repository.get(session_id)
    assert before is not None
    declaration = service.submit_player_action(
        session_id,
        PlayerActionRequest(
            actor_id=actor_id,
            action_text=action_text,
            expected_state_version=before.state_version,
        ),
    )
    assert declaration.authoritative_action is not None
    source = declaration.authoritative_action.model_dump(mode="json")
    _use_rolls(client, [roll_total])
    current = service.repository.get(session_id)
    assert current is not None
    check = service.perform_investigator_skill_check(
        session_id,
        InvestigatorSkillCheckRequest(
            actor_id=actor_id,
            skill_name=skill_name,
            expected_state_version=current.state_version,
            source_player_action_id=source["action_id"],
        ),
    )
    return source, check.authoritative_action.model_dump(mode="json")


def _resolve(
    client: TestClient,
    session_id: str,
    *,
    source_action_id: str,
    receipt_action_id: str,
    expected_state_version: int | None = None,
    outcome: str = "limited_cooperation",
    stance: str = "谨慎合作",
    public_response: str = "林巡官仍显戒备，但同意核对午夜后的访客记录。",
    operator_id: str = KEEPER_ID,
    confirmed: bool = True,
    npc_id: str = NPC_ID,
) -> Any:
    version = expected_state_version or int(_snapshot(client, session_id)["state_version"])
    return client.post(
        f"/sessions/{session_id}/keeper/npcs/{npc_id}/social-resolution",
        json={
            "operator_id": operator_id,
            "expected_state_version": version,
            "source_player_action_id": source_action_id,
            "rule_check_receipt_action_id": receipt_action_id,
            "outcome": outcome,
            "stance": stance,
            "public_response": public_response,
            "resolution_confirmed": confirmed,
        },
    )


def _unchanged_game_state(snapshot: dict[str, Any]) -> dict[str, Any]:
    canonical = snapshot["canonical_state"]
    return {
        "status": snapshot["status"],
        "current_scene": snapshot["current_scene"],
        "scenario": snapshot["scenario"],
        "character_states": snapshot["character_states"],
        "combat_context": snapshot["combat_context"],
        "chase_context": snapshot["chase_context"],
        "active_development_phase": snapshot["active_development_phase"],
        "active_scene_id": canonical["active_scene_id"],
        "active_beat_id": canonical["active_beat_id"],
        "clue_runtime": canonical["clue_runtime"],
        "world_time_state": canonical["world_time_state"],
        "threat_clock_state": canonical["threat_clock_state"],
        "draft_actions": snapshot["draft_actions"],
        "reviewed_actions": snapshot["reviewed_actions"],
    }


def test_social_skill_contract_uses_local_rule_and_character_sheet_anchors() -> None:
    for name in ("取悦", "取悦（陌生人）", "魅惑", "话术", "恐吓", "说服"):
        assert classify_npc_social_skill(name) == NpcSocialCheckMode.INFLUENCE
    assert classify_npc_social_skill("心理学") == NpcSocialCheckMode.INSIGHT
    assert classify_npc_social_skill("侦查") is None
    assert npc_social_outcome_allowed(
        mode=NpcSocialCheckMode.INSIGHT,
        outcome=NpcSocialOutcomeKind.INSIGHT_OBTAINED,
    )
    assert not npc_social_outcome_allowed(
        mode=NpcSocialCheckMode.INSIGHT,
        outcome=NpcSocialOutcomeKind.LIMITED_COOPERATION,
    )
    assert "COC7th核心规则书v1.2.1.pdf" in COC7_NPC_SOCIAL_RULE_REFERENCE
    assert "COC七版规则空白卡.xlsx" in COC7_NPC_SOCIAL_SHEET_REFERENCE
    assert NPC_SOCIAL_HOUSE_RULE_REFERENCE == "house_rules.md 10.1-10.3"


@pytest.mark.parametrize("participant_count", [1, 2, 3, 4])
def test_keeper_may_rule_successful_influence_as_refusal_without_automatic_effects(
    client: TestClient,
    participant_count: int,
) -> None:
    session_id = _start_session(client, participant_count=participant_count)
    source, receipt = _declare_and_check(client, session_id, roll_total=20)
    before = _snapshot(client, session_id)
    before_game_state = _unchanged_game_state(before)
    assert before["canonical_state"]["npc_runtime"][NPC_ID]["stance"] == "戒备"
    assert source["action_id"] in _pending_action_ids(client, session_id)

    public_response = "林巡官听完请求，但拒绝交出登记簿，只允许调查员站在柜台外提问。"
    response = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        outcome="refused",
        stance="戒备",
        public_response=public_response,
    )

    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["success"] is True
    assert payload["outcome"] == "refused"
    assert payload["effective_roll_total"] == 20
    assert payload["npc_state"]["stance"] == "戒备"
    event = payload["authoritative_event"]
    assert event["visibility_scope"] == "public"
    assert event["structured_payload"]["type"] == KEEPER_NPC_SOCIAL_RESOLUTION_ACTION_TYPE
    assert event["structured_payload"]["resolves_player_actions"] is True
    assert event["structured_payload"]["source_player_action_ids"] == [
        source["action_id"]
    ]
    assert event["structured_payload"]["automatic_social_outcome_applied"] is False
    assert event["structured_payload"]["public_response"] == public_response

    after = _snapshot(client, session_id)
    assert _unchanged_game_state(after) == before_game_state
    assert source["action_id"] not in _pending_action_ids(client, session_id)
    keeper_action = next(
        action
        for action in after["authoritative_actions"]
        if action["structured_action"].get("type")
        == KEEPER_NPC_SOCIAL_RESOLUTION_ACTION_TYPE
    )
    assert keeper_action["source_type"] == "manual_operator"
    assert keeper_action["visibility_scope"] == "kp_only"
    assert keeper_action["structured_action"]["keeper_decided"] is True
    assert keeper_action["structured_action"]["clue_visibility_changed"] is False
    assert keeper_action["structured_action"]["scene_transitioned"] is False
    assert keeper_action["structured_action"]["world_time_advanced"] is False
    assert keeper_action["effects"]["npc_state_effects"] == [
        {
            "npc_id": NPC_ID,
            "stance": "戒备",
            "known_to_investigators": True,
            "present_in_current_scene": True,
        }
    ]

    for index in range(1, participant_count + 1):
        actor_id = f"investigator-{index}"
        state = client.get(
            f"/sessions/{session_id}/state",
            params={"viewer_role": "investigator", "viewer_id": actor_id},
        ).json()
        serialized = json.dumps(state, ensure_ascii=False)
        assert public_response in serialized
        assert NPC_KEEPER_NOTE not in serialized
        assert KEEPER_NPC_SOCIAL_RESOLUTION_ACTION_TYPE not in {
            action["structured_action"].get("type")
            for action in state["visible_authoritative_actions"]
        }
    actor_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "Keeper 已确认你的行动结果" in actor_page.text
    assert public_response in actor_page.text


def test_keeper_workspace_renders_final_receipt_and_web_form_closes_turn(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    source, receipt = _declare_and_check(client, session_id, roll_total=30)
    before = _snapshot(client, session_id)
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")

    assert keeper_page.status_code == 200
    for expected in (
        "NPC 社交裁定",
        "最终有效回执",
        "说服 30/60 · 困难成功",
        "取悦（魅惑）、话术、恐吓和说服",
        "心理学只提供洞察",
        "COC7th核心规则书v1.2.1.pdf",
        "COC七版规则空白卡.xlsx",
        "house_rules.md 10.1-10.3",
        "确认 NPC 社交裁定",
    ):
        assert expected in keeper_page.text
    assert NPC_KEEPER_NOTE not in keeper_page.text
    assert f'value="{receipt["action_id"]}"' in keeper_page.text

    web_response = client.post(
        f"/app/sessions/{session_id}/keeper/npcs/{NPC_ID}/social-resolution",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": before["state_version"],
            "source_player_action_id": source["action_id"],
            "rule_check_receipt_action_id": receipt["action_id"],
            "outcome": "limited_cooperation",
            "stance": "谨慎合作",
            "public_response": "林巡官同意逐项核对访客记录，但不允许带走原件。",
            "resolution_confirmed": "true",
        },
    )

    assert web_response.status_code == 200, web_response.text
    assert "NPC 社交互动已由 Keeper 裁定" in web_response.text
    assert "当前态度：谨慎合作" in web_response.text
    assert source["action_id"] not in _pending_action_ids(client, session_id)
    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "林巡官同意逐项核对访客记录" in player_page.text
    assert NPC_KEEPER_NOTE not in player_page.text
    assert "/keeper/npcs/" not in player_page.text


def test_psychology_records_insight_but_cannot_change_stance(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    source, receipt = _declare_and_check(
        client,
        session_id,
        skill_name="心理学",
        action_text="我观察林巡官提到午夜钟声时的迟疑。",
        roll_total=25,
    )
    before = _snapshot(client, session_id)
    version = int(before["state_version"])

    wrong_outcome = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        expected_state_version=version,
        outcome="limited_cooperation",
        stance="戒备",
    )
    changed_stance = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        expected_state_version=version,
        outcome="insight_obtained",
        stance="动摇",
    )
    assert wrong_outcome.status_code == 400
    assert changed_stance.status_code == 400
    assert "心理学" in wrong_outcome.text
    assert _snapshot(client, session_id) == before

    accepted = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        expected_state_version=version,
        outcome="insight_obtained",
        stance="戒备",
        public_response="调查员注意到林巡官提起钟声时避开了码头方向。",
    )
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["check_mode"] == "insight"
    assert accepted.json()["npc_state"]["stance"] == "戒备"


@pytest.mark.parametrize(
    ("skill_name", "known", "present", "expected_copy"),
    [
        ("侦查", True, True, "不是受支持的社交影响或心理学检定"),
        ("说服", False, True, "请先由 Keeper 公开该 NPC"),
        ("说服", True, False, "当前不在本场景"),
    ],
)
def test_non_social_hidden_and_absent_targets_fail_atomically(
    client: TestClient,
    skill_name: str,
    known: bool,
    present: bool,
    expected_copy: str,
) -> None:
    session_id = _start_session(client, known=known, present=present)
    source, receipt = _declare_and_check(
        client,
        session_id,
        skill_name=skill_name,
        roll_total=20,
    )
    before = _snapshot(client, session_id)
    response = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        expected_state_version=before["state_version"],
    )
    assert response.status_code == 400
    assert expected_copy in response.text
    assert _snapshot(client, session_id) == before


def test_unconfirmed_wrong_operator_stale_receipt_and_duplicate_are_atomic(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    source, receipt = _declare_and_check(client, session_id)
    before = _snapshot(client, session_id)
    version = int(before["state_version"])

    attempts = [
        _resolve(
            client,
            session_id,
            source_action_id=source["action_id"],
            receipt_action_id=receipt["action_id"],
            expected_state_version=version,
            confirmed=False,
        ),
        _resolve(
            client,
            session_id,
            source_action_id=source["action_id"],
            receipt_action_id=receipt["action_id"],
            expected_state_version=version,
            operator_id="investigator-1",
        ),
        _resolve(
            client,
            session_id,
            source_action_id=source["action_id"],
            receipt_action_id="receipt.missing",
            expected_state_version=version,
        ),
        _resolve(
            client,
            session_id,
            source_action_id="action.missing",
            receipt_action_id=receipt["action_id"],
            expected_state_version=version,
        ),
        _resolve(
            client,
            session_id,
            source_action_id=source["action_id"],
            receipt_action_id=receipt["action_id"],
            expected_state_version=version - 1,
        ),
        _resolve(
            client,
            session_id,
            source_action_id=source["action_id"],
            receipt_action_id=receipt["action_id"],
            expected_state_version=version,
            outcome="no_change",
            stance="突然信任",
        ),
    ]
    assert [item.status_code for item in attempts] == [400, 403, 400, 400, 409, 400]
    assert "必须保持原值" in attempts[-1].text
    assert _snapshot(client, session_id) == before

    accepted = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        expected_state_version=version,
    )
    assert accepted.status_code == 201
    after = _snapshot(client, session_id)
    duplicate = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        expected_state_version=after["state_version"],
    )
    assert duplicate.status_code == 409
    assert _snapshot(client, session_id) == after


def test_pending_draft_and_open_push_workflow_block_resolution(
    client: TestClient,
) -> None:
    draft_session_id = _start_session(client)
    draft_source, draft_receipt = _declare_and_check(client, draft_session_id)
    service = client.app.state.session_service
    current = service.repository.get(draft_session_id)
    assert current is not None
    service.submit_kp_draft(
        draft_session_id,
        KPDraftRequest(
            draft_text="待审 NPC 回应草稿。",
            expected_state_version=current.state_version,
            structured_action={
                "type": "generic_supervised_outcome",
                "source_player_action_ids": [draft_source["action_id"]],
            },
        ),
    )
    before_draft_attempt = _snapshot(client, draft_session_id)
    blocked_draft = _resolve(
        client,
        draft_session_id,
        source_action_id=draft_source["action_id"],
        receipt_action_id=draft_receipt["action_id"],
        expected_state_version=before_draft_attempt["state_version"],
    )
    assert blocked_draft.status_code == 409
    assert _snapshot(client, draft_session_id) == before_draft_attempt

    push_session_id = _start_session(client)
    push_source, push_receipt = _declare_and_check(
        client,
        push_session_id,
        roll_total=90,
    )
    current = service.repository.get(push_session_id)
    assert current is not None
    service.request_investigator_pushed_check(
        push_session_id,
        InvestigatorPushCheckRequest(
            actor_id="investigator-1",
            rule_check_receipt_action_id=push_receipt["action_id"],
            justification="我改问巡逻路线，并指出登记时间的矛盾。",
            expected_state_version=current.state_version,
        ),
    )
    before_push_attempt = _snapshot(client, push_session_id)
    blocked_push = _resolve(
        client,
        push_session_id,
        source_action_id=push_source["action_id"],
        receipt_action_id=push_receipt["action_id"],
        expected_state_version=before_push_attempt["state_version"],
        outcome="refused",
        stance="戒备",
    )
    assert blocked_push.status_code == 409
    assert "孤注一掷" in blocked_push.text
    assert _snapshot(client, push_session_id) == before_push_attempt
    keeper_page = client.get(f"/app/sessions/{push_session_id}/keeper")
    assert "孤注一掷待处理" in keeper_page.text
    assert "最终规则结果确定前不能裁定 NPC 反应" in keeper_page.text


def test_luck_receipt_replaces_initial_failure_for_ui_and_resolution(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    source, failed_receipt = _declare_and_check(client, session_id, roll_total=65)
    service = client.app.state.session_service
    current = service.repository.get(session_id)
    assert current is not None
    luck = service.spend_investigator_luck(
        session_id,
        InvestigatorLuckSpendRequest(
            actor_id="investigator-1",
            rule_check_receipt_action_id=failed_receipt["action_id"],
            expected_state_version=current.state_version,
        ),
    )
    luck_receipt = luck.authoritative_action.model_dump(mode="json")
    session = service.repository.get(session_id)
    assert session is not None
    turn = inspect_player_turn(session)
    assert [item.action_id for item in turn.rule_check_receipts] == [
        luck_receipt["action_id"]
    ]
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    investigator_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "说服 60/60 · 成功" in keeper_page.text
    assert f'value="{luck_receipt["action_id"]}"' in keeper_page.text
    assert "说服 60/60 · 成功" in investigator_page.text

    before_wrong = _snapshot(client, session_id)
    wrong_receipt = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=failed_receipt["action_id"],
        expected_state_version=before_wrong["state_version"],
    )
    assert wrong_receipt.status_code == 400
    assert _snapshot(client, session_id) == before_wrong

    accepted = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=luck_receipt["action_id"],
        expected_state_version=before_wrong["state_version"],
    )
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["effective_roll_total"] == 60
    assert accepted.json()["effective_outcome"] == "success"
    assert _snapshot(client, session_id)["character_states"]["investigator-1"][
        "current_luck"
    ] == 15


def test_completed_pushed_check_becomes_the_only_social_resolution_receipt(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    source, failed_receipt = _declare_and_check(client, session_id, roll_total=90)
    service = client.app.state.session_service
    current = service.repository.get(session_id)
    assert current is not None
    push_request = service.request_investigator_pushed_check(
        session_id,
        InvestigatorPushCheckRequest(
            actor_id="investigator-1",
            rule_check_receipt_action_id=failed_receipt["action_id"],
            justification="我指出值班表上的矛盾，换一种问法追问巡逻路线。",
            expected_state_version=current.state_version,
        ),
    )
    current = service.repository.get(session_id)
    assert current is not None
    authorization = service.decide_investigator_pushed_check(
        session_id,
        KeeperPushCheckDecisionRequest(
            operator_id=KEEPER_ID,
            decision="approve",
            failure_consequence="林巡官结束谈话，并要求调查员离开岗亭。",
            expected_state_version=current.state_version,
        ),
        push_request_action_id=push_request.push_request_action_id,
    )
    _use_rolls(client, [40])
    current = service.repository.get(session_id)
    assert current is not None
    pushed = service.perform_investigator_pushed_check(
        session_id,
        InvestigatorPushedCheckExecutionRequest(
            actor_id="investigator-1",
            push_authorization_action_id=authorization.authoritative_action.action_id,
            expected_state_version=current.state_version,
        ),
    )
    pushed_receipt = pushed.authoritative_action.model_dump(mode="json")
    current = service.repository.get(session_id)
    assert current is not None
    assert [item.action_id for item in inspect_player_turn(current).rule_check_receipts] == [
        pushed_receipt["action_id"]
    ]
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert "说服 40/60 · 成功" in keeper_page.text
    assert f'value="{pushed_receipt["action_id"]}"' in keeper_page.text
    assert "孤注一掷待处理" not in keeper_page.text

    before_resolution = _snapshot(client, session_id)
    rejected_base = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=failed_receipt["action_id"],
        expected_state_version=before_resolution["state_version"],
    )
    assert rejected_base.status_code == 400
    accepted = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=pushed_receipt["action_id"],
        expected_state_version=before_resolution["state_version"],
    )
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["effective_roll_total"] == 40
    assert accepted.json()["success"] is True


def test_resolution_rollback_restart_and_hostile_public_text_stay_safe(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    source, receipt = _declare_and_check(client, session_id)
    before = _snapshot(client, session_id)
    rollback_version = int(before["state_version"])
    hostile = '<script>alert("public")</script>林巡官后退一步。'
    accepted = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        expected_state_version=rollback_version,
        stance="明显警惕",
        public_response=hostile,
    )
    assert accepted.status_code == 201
    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    )
    assert hostile not in player_page.text
    assert "&lt;script&gt;" in player_page.text
    assert NPC_KEEPER_NOTE not in player_page.text

    rolled_back = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": rollback_version},
    )
    assert rolled_back.status_code == 200, rolled_back.text
    restored = _snapshot(client, session_id)
    assert restored["canonical_state"]["npc_runtime"][NPC_ID]["stance"] == "戒备"
    assert source["action_id"] in _pending_action_ids(client, session_id)

    accepted_again = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        expected_state_version=restored["state_version"],
        stance="谨慎合作",
    )
    assert accepted_again.status_code == 201
    db_url = str(client.app.state.settings.db_url)
    restarted_app = create_app(Settings(db_url=db_url))
    with TestClient(restarted_app) as restarted:
        restarted_snapshot = _snapshot(restarted, session_id)
        assert restarted_snapshot["canonical_state"]["npc_runtime"][NPC_ID][
            "stance"
        ] == "谨慎合作"
        assert source["action_id"] not in _pending_action_ids(restarted, session_id)
        serialized = json.dumps(
            restarted.get(
                f"/sessions/{session_id}/state",
                params={
                    "viewer_role": "investigator",
                    "viewer_id": "investigator-1",
                },
            ).json(),
            ensure_ascii=False,
        )
        assert NPC_KEEPER_NOTE not in serialized


def test_player_cannot_forge_keeper_social_resolution_effect(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=1)
    before = _snapshot(client, session_id)
    with pytest.raises(
        ValueError,
        match="npc_state_mutation_requires_keeper_supervised_control",
    ):
        client.app.state.session_service.submit_player_action(
            session_id,
            PlayerActionRequest(
                actor_id="investigator-1",
                action_text="玩家试图伪造 Keeper 社交裁定。",
                expected_state_version=before["state_version"],
                structured_action={
                    "type": KEEPER_NPC_SOCIAL_RESOLUTION_ACTION_TYPE,
                    "resolves_player_actions": True,
                },
                effects=ActionEffects(
                    npc_state_effects=[
                        NpcStateEffect(
                            npc_id=NPC_ID,
                            stance="无条件服从",
                            known_to_investigators=True,
                            present_in_current_scene=True,
                        )
                    ]
                ),
            ),
        )
    assert _snapshot(client, session_id) == before
