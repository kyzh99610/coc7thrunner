from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.models import KeeperInvestigatorSceneRequest
from coc_runner.domain.inventory_adjustment import (
    COC7_INVENTORY_SHEET_REFERENCE,
    INVENTORY_ADJUSTMENT_HOUSE_RULE_REFERENCE,
    KEEPER_INVENTORY_ADJUSTMENT_ACTION_TYPE,
    MAX_RUNTIME_INVENTORY_ITEMS,
    InventoryAdjustmentOperation,
    InventoryAdjustmentValidationError,
    plan_inventory_adjustment,
)
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot


SOURCE_ID = "investigator-1"
DESTINATION_ID = "investigator-2"
PEER_ID = "investigator-3"


def _start_session(
    client: TestClient,
    *,
    participant_count: int = 3,
    activate: bool = True,
    include_ai: bool = False,
    scenes: list[dict] | None = None,
) -> str:
    participants = [
        make_participant(f"investigator-{index}", f"调查员{index}")
        for index in range(1, participant_count + 1)
    ]
    if include_ai:
        participants.append(make_participant("ai-investigator", "AI 调查员", kind="ai"))
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "物品保管 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": make_scenario(scenes=scenes),
            "participants": participants,
        },
    )
    assert response.status_code == 201, response.text
    session_id = response.json()["session_id"]
    if activate:
        activated = client.post(
            f"/playtest/sessions/{session_id}/keeper/lifecycle",
            data={"operator_id": KEEPER_ID, "target_status": "active"},
        )
        assert activated.status_code == 200, activated.text
    return session_id


def _payload(
    snapshot: dict,
    *,
    operation: str = "add",
    item_name: str = "便携相机",
    destination_actor_id: str | None = None,
    operator_id: str = KEEPER_ID,
    confirmed: bool = True,
    reason: str = "按桌面行动声明记录这次随身物品保管变化。",
) -> dict:
    return {
        "operator_id": operator_id,
        "expected_state_version": snapshot["state_version"],
        "operation": operation,
        "item_name": item_name,
        "destination_actor_id": destination_actor_id,
        "reason": reason,
        "adjustment_confirmed": confirmed,
    }


def _adjust(
    client: TestClient,
    session_id: str,
    payload: dict,
    *,
    actor_id: str = SOURCE_ID,
):
    return client.post(
        f"/sessions/{session_id}/keeper/investigators/{actor_id}/inventory",
        json=payload,
    )


def _investigator_state(client: TestClient, session_id: str, actor_id: str) -> dict:
    response = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": actor_id},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _error_code(callable_plan) -> str:
    with pytest.raises(InventoryAdjustmentValidationError) as exc_info:
        callable_plan()
    return exc_info.value.code


def test_inventory_planner_preserves_canonical_item_names_for_remove_and_transfer() -> None:
    remove = plan_inventory_adjustment(
        operation=InventoryAdjustmentOperation.REMOVE,
        item_name="  FIELD CAMERA  ",
        primary_actor_id=SOURCE_ID,
        primary_inventory=["Field Camera"],
        destination_actor_id=None,
        destination_inventory=None,
    )
    assert remove.item_name == "Field Camera"
    assert remove.primary_remove_items == ("Field Camera",)

    transfer = plan_inventory_adjustment(
        operation=InventoryAdjustmentOperation.TRANSFER,
        item_name="field camera",
        primary_actor_id=SOURCE_ID,
        primary_inventory=["Field Camera"],
        destination_actor_id=DESTINATION_ID,
        destination_inventory=["手电筒"],
    )
    assert transfer.primary_remove_items == ("Field Camera",)
    assert transfer.destination_add_items == ("Field Camera",)

    legacy_transfer = plan_inventory_adjustment(
        operation=InventoryAdjustmentOperation.TRANSFER,
        item_name="field camera",
        primary_actor_id=SOURCE_ID,
        primary_inventory=[" Field Camera "],
        destination_actor_id=DESTINATION_ID,
        destination_inventory=[],
    )
    assert legacy_transfer.item_name == "Field Camera"
    assert legacy_transfer.primary_remove_items == (" Field Camera ",)
    assert legacy_transfer.destination_add_items == ("Field Camera",)


def test_inventory_planner_rejects_duplicates_missing_items_and_unsafe_transfers() -> None:
    common = {
        "primary_actor_id": SOURCE_ID,
        "primary_inventory": ["相机"],
    }
    assert _error_code(
        lambda: plan_inventory_adjustment(
            operation=InventoryAdjustmentOperation.ADD,
            item_name="相机",
            destination_actor_id=None,
            destination_inventory=None,
            **common,
        )
    ) == "item_exists"
    assert _error_code(
        lambda: plan_inventory_adjustment(
            operation=InventoryAdjustmentOperation.REMOVE,
            item_name="不存在的物品",
            destination_actor_id=None,
            destination_inventory=None,
            **common,
        )
    ) == "item_missing"
    assert _error_code(
        lambda: plan_inventory_adjustment(
            operation=InventoryAdjustmentOperation.TRANSFER,
            item_name="相机",
            destination_actor_id=None,
            destination_inventory=None,
            **common,
        )
    ) == "destination_required"
    assert _error_code(
        lambda: plan_inventory_adjustment(
            operation=InventoryAdjustmentOperation.TRANSFER,
            item_name="相机",
            destination_actor_id=SOURCE_ID,
            destination_inventory=[],
            **common,
        )
    ) == "same_actor_transfer"
    assert _error_code(
        lambda: plan_inventory_adjustment(
            operation=InventoryAdjustmentOperation.TRANSFER,
            item_name="相机",
            destination_actor_id=DESTINATION_ID,
            destination_inventory=["相机"],
            **common,
        )
    ) == "destination_item_exists"
    assert _error_code(
        lambda: plan_inventory_adjustment(
            operation=InventoryAdjustmentOperation.REMOVE,
            item_name="field camera",
            primary_actor_id=SOURCE_ID,
            primary_inventory=["Field Camera", "field camera"],
            destination_actor_id=None,
            destination_inventory=None,
        )
    ) == "item_ambiguous"


def test_inventory_planner_enforces_bounded_runtime_inventory() -> None:
    full_inventory = [f"item-{index}" for index in range(MAX_RUNTIME_INVENTORY_ITEMS)]
    assert _error_code(
        lambda: plan_inventory_adjustment(
            operation=InventoryAdjustmentOperation.ADD,
            item_name="overflow",
            primary_actor_id=SOURCE_ID,
            primary_inventory=full_inventory,
            destination_actor_id=None,
            destination_inventory=None,
        )
    ) == "inventory_full"
    assert _error_code(
        lambda: plan_inventory_adjustment(
            operation=InventoryAdjustmentOperation.TRANSFER,
            item_name="source-item",
            primary_actor_id=SOURCE_ID,
            primary_inventory=["source-item"],
            destination_actor_id=DESTINATION_ID,
            destination_inventory=full_inventory,
        )
    ) == "destination_inventory_full"


def test_keeper_add_remove_and_transfer_are_private_auditable_and_atomic(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=4)
    before = _get_snapshot(client, session_id)
    added = _adjust(
        client,
        session_id,
        _payload(before, item_name="码头储物柜钥匙"),
    )
    assert added.status_code == 201, added.text
    add_payload = added.json()
    assert add_payload["operation"] == "add"
    assert add_payload["primary_before"]["inventory"] == []
    assert add_payload["primary_after"]["inventory"] == ["码头储物柜钥匙"]
    assert add_payload["affected_actor_ids"] == [SOURCE_ID]

    after_add = _get_snapshot(client, session_id)
    transfer_reason = "调查员1 当面把钥匙交给调查员2，由后者保管。"
    transferred = _adjust(
        client,
        session_id,
        _payload(
            after_add,
            operation="transfer",
            item_name="码头储物柜钥匙",
            destination_actor_id=DESTINATION_ID,
            reason=transfer_reason,
        ),
    )
    assert transferred.status_code == 201, transferred.text
    transfer_payload = transferred.json()
    assert transfer_payload["affected_actor_ids"] == [SOURCE_ID, DESTINATION_ID]
    assert transfer_payload["primary_after"]["inventory"] == []
    assert transfer_payload["destination_before"]["inventory"] == []
    assert transfer_payload["destination_after"]["inventory"] == ["码头储物柜钥匙"]
    event = transfer_payload["authoritative_event"]
    assert event["visibility_scope"] == "shared_subset"
    assert event["visible_to"] == [SOURCE_ID, DESTINATION_ID]
    structured = event["structured_payload"]
    assert structured["type"] == KEEPER_INVENTORY_ADJUSTMENT_ACTION_TYPE
    assert structured["manual_operator_confirmed"] is True
    assert structured["character_sheet_reference"] == COC7_INVENTORY_SHEET_REFERENCE
    assert (
        structured["house_rule_reference"]
        == INVENTORY_ADJUSTMENT_HOUSE_RULE_REFERENCE
    )
    assert "primary_before" not in structured
    assert "destination_before" not in structured
    assert event["structured_payload"]["effects"]["inventory_effects"] == [
        {
            "actor_id": SOURCE_ID,
            "add_items": [],
            "remove_items": ["码头储物柜钥匙"],
        },
        {
            "actor_id": DESTINATION_ID,
            "add_items": ["码头储物柜钥匙"],
            "remove_items": [],
        },
    ]

    source_view = _investigator_state(client, session_id, SOURCE_ID)
    destination_view = _investigator_state(client, session_id, DESTINATION_ID)
    assert transfer_reason in json.dumps(source_view, ensure_ascii=False)
    assert transfer_reason in json.dumps(destination_view, ensure_ascii=False)
    for actor_id in (PEER_ID, "investigator-4"):
        serialized = json.dumps(
            _investigator_state(client, session_id, actor_id),
            ensure_ascii=False,
        )
        assert transfer_reason not in serialized
        assert "码头储物柜钥匙" not in serialized

    after_transfer = _get_snapshot(client, session_id)
    removed = _adjust(
        client,
        session_id,
        _payload(
            after_transfer,
            operation="remove",
            item_name="码头储物柜钥匙",
            reason="调查员2 已用钥匙打开储物柜，Keeper 确认归还现场管理员。",
        ),
        actor_id=DESTINATION_ID,
    )
    assert removed.status_code == 201, removed.text
    assert removed.json()["primary_after"]["inventory"] == []
    final_snapshot = _get_snapshot(client, session_id)
    assert final_snapshot["audit_log"][-1]["action"] == "keeper_live_control"
    assert final_snapshot["audit_log"][-1]["details"]["control_type"] == "adjust_inventory"


@pytest.mark.parametrize("participant_count", [1, 2, 3, 4])
def test_inventory_adjustment_supports_one_to_four_human_investigators(
    client: TestClient,
    participant_count: int,
) -> None:
    session_id = _start_session(client, participant_count=participant_count)
    actor_id = f"investigator-{participant_count}"
    before = _get_snapshot(client, session_id)
    response = _adjust(
        client,
        session_id,
        _payload(before, item_name=f"调查员{participant_count}的笔记本"),
        actor_id=actor_id,
    )
    assert response.status_code == 201, response.text
    assert response.json()["primary_after"]["inventory"] == [
        f"调查员{participant_count}的笔记本"
    ]


def test_invalid_permissions_targets_operations_and_stale_requests_are_atomic(
    client: TestClient,
) -> None:
    session_id = _start_session(client, include_ai=True)
    before = _get_snapshot(client, session_id)
    attempts = [
        _adjust(client, session_id, _payload(before, confirmed=False)),
        _adjust(
            client,
            session_id,
            _payload(before, operator_id=SOURCE_ID),
        ),
        _adjust(
            client,
            session_id,
            _payload(before),
            actor_id="missing-investigator",
        ),
        _adjust(
            client,
            session_id,
            _payload(before),
            actor_id="ai-investigator",
        ),
        _adjust(
            client,
            session_id,
            _payload(before, operation="remove"),
        ),
        _adjust(
            client,
            session_id,
            _payload(before, destination_actor_id=DESTINATION_ID),
        ),
        _adjust(
            client,
            session_id,
            _payload(
                before,
                operation="transfer",
                destination_actor_id=SOURCE_ID,
            ),
        ),
        _adjust(
            client,
            session_id,
            _payload(
                before,
                operation="transfer",
                destination_actor_id="missing-investigator",
            ),
        ),
        _adjust(
            client,
            session_id,
            _payload(
                before,
                operation="transfer",
                destination_actor_id="ai-investigator",
            ),
        ),
    ]
    assert [item.status_code for item in attempts] == [
        400,
        403,
        404,
        400,
        400,
        400,
        400,
        404,
        400,
    ]
    assert _get_snapshot(client, session_id) == before

    first = _adjust(client, session_id, _payload(before))
    assert first.status_code == 201, first.text
    after = _get_snapshot(client, session_id)
    stale = _adjust(
        client,
        session_id,
        _payload(before, item_name="过期请求物品"),
    )
    assert stale.status_code == 409
    assert _get_snapshot(client, session_id) == after


def test_transfer_does_not_expose_source_inventory_to_destination_or_peer(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    before = _get_snapshot(client, session_id)
    first_add = _adjust(
        client,
        session_id,
        _payload(before, item_name="仅来源知道的备用钥匙"),
    )
    assert first_add.status_code == 201
    after_first = _get_snapshot(client, session_id)
    second_add = _adjust(
        client,
        session_id,
        _payload(after_first, item_name="公用手电筒"),
    )
    assert second_add.status_code == 201
    after_second = _get_snapshot(client, session_id)
    transferred = _adjust(
        client,
        session_id,
        _payload(
            after_second,
            operation="transfer",
            item_name="公用手电筒",
            destination_actor_id=DESTINATION_ID,
            reason="双方确认只转交公用手电筒。",
        ),
    )
    assert transferred.status_code == 201, transferred.text

    destination_serialized = json.dumps(
        _investigator_state(client, session_id, DESTINATION_ID),
        ensure_ascii=False,
    )
    peer_serialized = json.dumps(
        _investigator_state(client, session_id, PEER_ID),
        ensure_ascii=False,
    )
    assert "公用手电筒" in destination_serialized
    assert "仅来源知道的备用钥匙" not in destination_serialized
    assert "公用手电筒" not in peer_serialized
    assert "仅来源知道的备用钥匙" not in peer_serialized


def test_planned_and_paused_sessions_allow_inventory_setup_but_completed_is_read_only(
    client: TestClient,
) -> None:
    planned_id = _start_session(client, participant_count=1, activate=False)
    planned = _get_snapshot(client, planned_id)
    planned_add = _adjust(
        client,
        planned_id,
        _payload(planned, item_name="开场装备袋"),
    )
    assert planned_add.status_code == 201, planned_add.text

    session_id = _start_session(client, participant_count=1)
    paused = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "paused"},
    )
    assert paused.status_code == 200
    paused_snapshot = _get_snapshot(client, session_id)
    paused_add = _adjust(
        client,
        session_id,
        _payload(paused_snapshot, item_name="暂停期间核对的装备"),
    )
    assert paused_add.status_code == 201, paused_add.text
    completed = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "completed"},
    )
    assert completed.status_code == 200
    completed_snapshot = _get_snapshot(client, session_id)
    rejected = _adjust(
        client,
        session_id,
        _payload(completed_snapshot, item_name="结束后不应加入"),
    )
    assert rejected.status_code == 400
    assert _get_snapshot(client, session_id) == completed_snapshot


def test_keeper_and_investigator_web_surfaces_are_target_bound_and_escape_items(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    before = _get_snapshot(client, session_id)
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    for expected in (
        "调查员随身物品保管",
        "加入 / 拾取",
        "移除 / 消耗 / 丢弃",
        "转交给另一位调查员",
        "确认随身物品变更",
        COC7_INVENTORY_SHEET_REFERENCE,
        INVENTORY_ADJUSTMENT_HOUSE_RULE_REFERENCE,
    ):
        assert expected in keeper_page.text
    assert 'class="list-card keeper-inventory-control"' in keeper_page.text
    assert 'class="card-list keeper-inventory-grid"' in keeper_page.text
    assert f"/keeper/investigators/{SOURCE_ID}/inventory" in keeper_page.text

    hostile_item = '<img src=x onerror="alert(1)">证物袋'
    hostile_reason = '<script>alert("inventory")</script> 玩家明确拾取'
    web_response = client.post(
        f"/app/sessions/{session_id}/keeper/investigators/{SOURCE_ID}/inventory",
        data={
            "operator_id": KEEPER_ID,
            "actor_id": DESTINATION_ID,
            "expected_state_version": str(before["state_version"]),
            "operation": "add",
            "item_name": hostile_item,
            "destination_actor_id": "",
            "reason": hostile_reason,
            "adjustment_confirmed": "true",
        },
    )
    assert web_response.status_code == 200, web_response.text
    assert "随身物品变更已由 Keeper 记录" in web_response.text
    assert hostile_item not in web_response.text
    assert "&lt;img src=x" in web_response.text
    after = _get_snapshot(client, session_id)
    assert hostile_item in after["character_states"][SOURCE_ID]["inventory"]
    assert after["character_states"][DESTINATION_ID]["inventory"] == []

    source_page = client.get(f"/app/sessions/{session_id}/investigator/{SOURCE_ID}")
    destination_page = client.get(
        f"/app/sessions/{session_id}/investigator/{DESTINATION_ID}"
    )
    assert source_page.status_code == 200
    assert destination_page.status_code == 200
    assert "investigator-inventory-summary" in source_page.text
    assert "随身物品" in source_page.text
    assert "&lt;img src=x" in source_page.text
    assert "<img src=x" not in source_page.text
    assert "inventory&quot;" in source_page.text
    assert "inventory&quot;" not in destination_page.text
    assert "证物袋" not in destination_page.text


def test_inventory_transfer_rolls_back_both_investigators_and_history(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    before_add = _get_snapshot(client, session_id)
    added = _adjust(
        client,
        session_id,
        _payload(before_add, item_name="可回滚的手电筒"),
    )
    assert added.status_code == 201
    before_transfer = _get_snapshot(client, session_id)
    transferred = _adjust(
        client,
        session_id,
        _payload(
            before_transfer,
            operation="transfer",
            item_name="可回滚的手电筒",
            destination_actor_id=DESTINATION_ID,
        ),
    )
    assert transferred.status_code == 201, transferred.text

    rollback = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": before_transfer["state_version"]},
    )
    assert rollback.status_code == 200, rollback.text
    restored = _get_snapshot(client, session_id)
    assert restored["character_states"][SOURCE_ID]["inventory"] == [
        "可回滚的手电筒"
    ]
    assert restored["character_states"][DESTINATION_ID]["inventory"] == []
    transfer_actions = [
        item
        for item in restored["authoritative_actions"]
        if item["structured_action"].get("type")
        == KEEPER_INVENTORY_ADJUSTMENT_ACTION_TYPE
        and item["structured_action"].get("operation") == "transfer"
    ]
    assert transfer_actions == []


def test_split_party_inventory_transfer_requires_same_scene_and_preserves_state(
    client: TestClient,
) -> None:
    archive_id = "scene.inventory.archive"
    session_id = _start_session(
        client,
        scenes=[
            {"scene_id": "scene.inventory.start", "title": "码头", "summary": "码头入口。", "phase": "investigation", "revealed": True},
            {"scene_id": archive_id, "title": "档案室", "summary": "柜中有记录。", "phase": "investigation", "revealed": True},
        ],
    )
    service = client.app.state.session_service
    before_add = _get_snapshot(client, session_id)
    assert _adjust(client, session_id, _payload(before_add, item_name="档案钥匙")).status_code == 201
    after_add = service.repository.get(session_id)
    service.move_keeper_investigators(session_id, KeeperInvestigatorSceneRequest(
        operator_id=KEEPER_ID,
        expected_state_version=after_add.state_version,
        actor_ids=[SOURCE_ID],
        target_scene_id=archive_id,
        reason="调查员1 独自查阅档案。",
        transition_confirmed=True,
    ))
    separated = service.repository.get(session_id).model_copy(deep=True)

    attempted = _adjust(client, session_id, _payload(
        _get_snapshot(client, session_id),
        operation="transfer",
        item_name="档案钥匙",
        destination_actor_id=DESTINATION_ID,
        reason="隔着不同地点不能当面交钥匙。",
    ))
    assert attempted.status_code == 400
    assert "同一地点" in attempted.text
    assert service.repository.get(session_id) == separated

    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    inventory_section = keeper_page.text.split('id="keeper-inventory-adjustment"', 1)[1]
    source_card = inventory_section.split(f'data-actor-id="{SOURCE_ID}"', 1)[1].split('</article>', 1)[0]
    assert "档案室" in source_card
    assert 'value="investigator-2" disabled' in source_card
    assert "同一地点" in keeper_page.text

    service.move_keeper_investigators(session_id, KeeperInvestigatorSceneRequest(
        operator_id=KEEPER_ID,
        expected_state_version=separated.state_version,
        actor_ids=[DESTINATION_ID],
        target_scene_id=archive_id,
        reason="调查员2 到档案室与同伴汇合。",
        transition_confirmed=True,
    ))
    reunited_page = client.get(f"/app/sessions/{session_id}/keeper")
    reunited_section = reunited_page.text.split('id="keeper-inventory-adjustment"', 1)[1]
    reunited_card = reunited_section.split(f'data-actor-id="{SOURCE_ID}"', 1)[1].split('</article>', 1)[0]
    assert 'value="investigator-2" disabled' not in reunited_card
    transferred = _adjust(client, session_id, _payload(
        _get_snapshot(client, session_id),
        operation="transfer",
        item_name="档案钥匙",
        destination_actor_id=DESTINATION_ID,
        reason="两人在档案室当面交接钥匙。",
    ))
    assert transferred.status_code == 201, transferred.text
    assert transferred.json()["primary_after"]["inventory"] == []
    assert transferred.json()["destination_after"]["inventory"] == ["档案钥匙"]
