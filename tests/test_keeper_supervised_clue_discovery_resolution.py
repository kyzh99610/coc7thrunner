from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.application.player_turn_resolution import (
    KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE,
    inspect_player_turn,
)
from coc_runner.config import Settings
from coc_runner.domain.clue_discovery import (
    CLUE_DISCOVERY_HOUSE_RULE_REFERENCE,
    COC7_CLUE_DISCOVERY_RULE_REFERENCE,
    COC7_CLUE_DISCOVERY_SHEET_REFERENCE,
    ClueDiscoveryOutcomeKind,
    clue_discovery_outcome_allowed,
)
from coc_runner.domain.dice import D100Roll, evaluate_d100_roll
from coc_runner.domain.models import (
    InvestigatorAttributeCheckRequest,
    InvestigatorLuckSpendRequest,
    InvestigatorPushCheckRequest,
    InvestigatorSkillCheckRequest,
    KPDraftRequest,
    PlayerActionRequest,
)
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario


KEEPER_ID = "keeper-clue-discovery"
SCENE_ID = "scene.archive"
FUTURE_SCENE_ID = "scene.bell-tower"
CORE_CLUE_ID = "clue.damp-ledger"
CORE_CLUE_TITLE = "潮湿登记簿"
CORE_CLUE_TEXT = "登记簿夹页记录了午夜后被抹去的第三次巡查。"
OPTIONAL_CLUE_ID = "clue.ink-flake"
FUTURE_CLUE_ID = "clue.bell-rope"


def _snapshot(client: TestClient, session_id: str) -> dict[str, Any]:
    return client.app.state.session_service.snapshot_session(session_id)


def _view(
    client: TestClient,
    session_id: str,
    *,
    viewer_role: str,
    viewer_id: str | None = None,
) -> dict[str, Any]:
    params = {"viewer_role": viewer_role}
    if viewer_id is not None:
        params["viewer_id"] = viewer_id
    response = client.get(f"/sessions/{session_id}/state", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def _clue(snapshot: dict[str, Any], clue_id: str) -> dict[str, Any]:
    return next(
        item
        for item in snapshot["scenario"]["clues"]
        if item["clue_id"] == clue_id
    )


def _pending_action_ids(client: TestClient, session_id: str) -> set[str]:
    session = client.app.state.session_service.repository.get(session_id)
    assert session is not None
    return set(inspect_player_turn(session).source_action_ids)


def _scenario(
    *,
    core_title: str = CORE_CLUE_TITLE,
    core_text: str = CORE_CLUE_TEXT,
) -> dict[str, Any]:
    return make_scenario(
        start_scene_id=SCENE_ID,
        scenes=[
            {
                "scene_id": SCENE_ID,
                "title": "雾港档案室",
                "summary": "潮气浸透了夜班记录与旧木柜。",
                "phase": "investigation",
                "revealed": True,
                "linked_clue_ids": [CORE_CLUE_ID, OPTIONAL_CLUE_ID],
            },
            {
                "scene_id": FUTURE_SCENE_ID,
                "title": "钟楼",
                "summary": "尚未公开的上层空间。",
                "phase": "investigation",
                "revealed": False,
                "visibility_scope": "kp_only",
                "linked_clue_ids": [FUTURE_CLUE_ID],
            },
        ],
        clues=[
            {
                "clue_id": CORE_CLUE_ID,
                "title": core_title,
                "text": core_text,
                "visibility_scope": "kp_only",
                "core_clue_flag": True,
                "alternate_paths": ["询问夜班柜员", "比对港务处副本"],
                "fail_forward_text": "即使检定失败，也会发现页码顺序存在异常。",
            },
            {
                "clue_id": OPTIONAL_CLUE_ID,
                "title": "蓝黑墨屑",
                "text": "抽屉缝里残留了新鲜蓝黑墨屑。",
                "visibility_scope": "kp_only",
            },
            {
                "clue_id": FUTURE_CLUE_ID,
                "title": "磨损钟绳",
                "text": "钟绳在异常高度留下新磨痕。",
                "visibility_scope": "kp_only",
                "core_clue_flag": True,
                "alternate_paths": ["检查钟锤"],
                "fail_forward_text": "即使失败，也会听见绳索摩擦声。",
            },
        ],
    )


def _participant(index: int) -> dict[str, Any]:
    participant = make_participant(f"investigator-{index}", f"调查员{index}")
    participant["character"]["skills"].update(
        {
            "侦查": 60,
            "图书馆使用": 70,
            "聆听": 55,
        }
    )
    participant["character"]["starting_luck"] = 20
    return participant


def _start_session(
    client: TestClient,
    *,
    participant_count: int = 2,
    scenario: dict[str, Any] | None = None,
) -> str:
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "线索裁定 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": scenario or _scenario(),
            "participants": [
                _participant(index) for index in range(1, participant_count + 1)
            ],
        },
    )
    assert response.status_code == 201, response.text
    session_id = str(response.json()["session_id"])
    activated = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activated.status_code == 200, activated.text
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
    skill_name: str = "侦查",
    action_text: str = "我按页码逐行检查夜班登记簿被撕补的痕迹。",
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
    clue_id: str = CORE_CLUE_ID,
    outcome: str = "shared_with_party",
    narration: str = "翻页时，页码断层暴露了被抹去的第三次巡查记录。",
    expected_state_version: int | None = None,
    operator_id: str = KEEPER_ID,
    confirmed: bool = True,
    audience_expansion_confirmed: bool = False,
) -> Any:
    version = expected_state_version or int(_snapshot(client, session_id)["state_version"])
    return client.post(
        f"/sessions/{session_id}/keeper/clues/{clue_id}/discovery-resolution",
        json={
            "operator_id": operator_id,
            "expected_state_version": version,
            "source_player_action_id": source_action_id,
            "rule_check_receipt_action_id": receipt_action_id,
            "outcome": outcome,
            "result_narration": narration,
            "resolution_confirmed": confirmed,
            "audience_expansion_confirmed": audience_expansion_confirmed,
        },
    )


def test_clue_discovery_contract_uses_local_rules_sheet_and_fail_forward_policy() -> None:
    assert "COC7th核心规则书v1.2.1.pdf" in COC7_CLUE_DISCOVERY_RULE_REFERENCE
    assert "COC七版规则空白卡.xlsx" in COC7_CLUE_DISCOVERY_SHEET_REFERENCE
    assert "house_rules.md" in CLUE_DISCOVERY_HOUSE_RULE_REFERENCE
    assert clue_discovery_outcome_allowed(
        outcome=ClueDiscoveryOutcomeKind.PARTIAL_FAIL_FORWARD,
        core_clue=True,
        check_succeeded=False,
        fail_forward_supported=True,
    )
    assert not clue_discovery_outcome_allowed(
        outcome=ClueDiscoveryOutcomeKind.NO_NEW_INFORMATION,
        core_clue=True,
        check_succeeded=False,
        fail_forward_supported=True,
    )
    assert clue_discovery_outcome_allowed(
        outcome=ClueDiscoveryOutcomeKind.NO_NEW_INFORMATION,
        core_clue=False,
        check_succeeded=False,
        fail_forward_supported=False,
    )


@pytest.mark.parametrize("participant_count", [1, 2, 3, 4])
def test_keeper_links_successful_investigation_to_public_clue_for_one_to_four_players(
    client: TestClient,
    participant_count: int,
) -> None:
    session_id = _start_session(client, participant_count=participant_count)
    source, receipt = _declare_and_check(client, session_id)
    before = _snapshot(client, session_id)
    time_before = before["canonical_state"]["world_time_state"]
    character_states_before = before["character_states"]

    response = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        expected_state_version=before["state_version"],
    )

    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["outcome"] == "shared_with_party"
    assert payload["effective_roll_total"] == 20
    assert payload["success"] is True
    after = _snapshot(client, session_id)
    revealed = _clue(after, CORE_CLUE_ID)
    assert revealed["status"] == "shared_with_party"
    assert revealed["visibility_scope"] == "public"
    assert revealed["discovered_by"] == ["investigator-1"]
    assert source["action_id"] not in _pending_action_ids(client, session_id)
    assert after["canonical_state"]["world_time_state"] == time_before
    assert after["character_states"] == character_states_before

    keeper = _view(client, session_id, viewer_role="keeper")
    action = next(
        item
        for item in keeper["visible_authoritative_actions"]
        if item["structured_action"].get("type")
        == KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE
    )
    assert action["source_type"] == "manual_operator"
    assert action["visibility_scope"] == "kp_only"
    assert action["structured_action"]["automatic_clue_outcome_applied"] is False
    assert action["structured_action"]["rule_references"] == [
        COC7_CLUE_DISCOVERY_RULE_REFERENCE,
        COC7_CLUE_DISCOVERY_SHEET_REFERENCE,
        CLUE_DISCOVERY_HOUSE_RULE_REFERENCE,
    ]

    for index in range(1, participant_count + 1):
        actor_id = f"investigator-{index}"
        state = _view(
            client,
            session_id,
            viewer_role="investigator",
            viewer_id=actor_id,
        )
        serialized = json.dumps(state, ensure_ascii=False)
        assert CORE_CLUE_TITLE in serialized
        assert CORE_CLUE_TEXT in serialized
        event = next(
            item
            for item in state["visible_events"]
            if (item.get("structured_payload") or {}).get("type")
            == KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE
        )
        assert event["structured_payload"]["clue_id"] == CORE_CLUE_ID
        assert event["structured_payload"]["source_player_action_ids"] == [
            source["action_id"]
        ]
        assert all(
            item["structured_action"].get("type")
            != KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE
            for item in state["visible_authoritative_actions"]
        )
    actor_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "Keeper 已确认你的行动结果" in actor_page.text
    assert CORE_CLUE_TITLE in actor_page.text


def test_keeper_can_bind_attribute_check_receipt_to_clue_discovery(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    service = client.app.state.session_service
    before = service.repository.get(session_id)
    assert before is not None
    declaration = service.submit_player_action(
        session_id,
        PlayerActionRequest(
            actor_id="investigator-1",
            action_text="我凭教育背景判断登记簿的编排方式是否被人动过手脚。",
            expected_state_version=before.state_version,
        ),
    )
    assert declaration.authoritative_action is not None
    source = declaration.authoritative_action.model_dump(mode="json")
    _use_rolls(client, [20])
    current = service.repository.get(session_id)
    assert current is not None
    check = service.perform_investigator_attribute_check(
        session_id,
        InvestigatorAttributeCheckRequest(
            actor_id="investigator-1",
            attribute_name="education",
            expected_state_version=current.state_version,
            source_player_action_id=source["action_id"],
        ),
    )
    assert check.authoritative_action is not None
    receipt = check.authoritative_action.model_dump(mode="json")

    response = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
    )

    assert response.status_code == 201, response.text
    assert response.json()["check_kind"] == "attribute"
    assert response.json()["check_label"] == "教育"
    assert _clue(_snapshot(client, session_id), CORE_CLUE_ID)["status"] == (
        "shared_with_party"
    )


def test_private_discovery_is_visible_only_to_source_investigator(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=3)
    source, receipt = _declare_and_check(client, session_id)
    narration = "你独自辨认出夹页上的第三次巡查记录，尚未告诉队友。"

    response = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        outcome="private_to_investigator",
        narration=narration,
    )

    assert response.status_code == 201, response.text
    after = _snapshot(client, session_id)
    private_clue = _clue(after, CORE_CLUE_ID)
    assert private_clue["status"] == "private_to_actor"
    assert private_clue["visibility_scope"] == "investigator_private"
    assert private_clue["visible_to"] == ["investigator-1"]
    assert private_clue["owner_actor_ids"] == ["investigator-1"]
    owner_state = _view(
        client,
        session_id,
        viewer_role="investigator",
        viewer_id="investigator-1",
    )
    owner_serialized = json.dumps(owner_state, ensure_ascii=False)
    assert CORE_CLUE_TITLE in owner_serialized
    assert CORE_CLUE_TEXT in owner_serialized
    assert narration in owner_serialized
    for actor_id in ("investigator-2", "investigator-3"):
        peer = _view(
            client,
            session_id,
            viewer_role="investigator",
            viewer_id=actor_id,
        )
        peer_serialized = json.dumps(peer, ensure_ascii=False)
        assert CORE_CLUE_TITLE not in peer_serialized
        assert CORE_CLUE_TEXT not in peer_serialized
        assert narration not in peer_serialized


def test_failed_core_clue_requires_fail_forward_without_leaking_hidden_text(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    source, receipt = _declare_and_check(client, session_id, roll_total=80)
    before = _snapshot(client, session_id)

    rejected = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        outcome="no_new_information",
        expected_state_version=before["state_version"],
    )

    assert rejected.status_code == 400
    assert "不能裁定为完全没有新信息" in rejected.text
    assert _snapshot(client, session_id) == before
    partial_narration = "虽然无法复原内容，但页码断层证明至少有一页记录被替换。"
    accepted = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        outcome="partial_fail_forward",
        narration=partial_narration,
        expected_state_version=before["state_version"],
    )
    assert accepted.status_code == 201, accepted.text
    after = _snapshot(client, session_id)
    clue = _clue(after, CORE_CLUE_ID)
    assert clue["status"] == "partially_understood"
    assert clue["visibility_scope"] == "kp_only"
    assert CORE_CLUE_ID in after["progress_state"]["activated_fail_forward_clues"]
    assert (
        after["progress_state"]["last_updated_at"]
        != before["progress_state"]["last_updated_at"]
    )
    for actor_id in ("investigator-1", "investigator-2"):
        state = _view(
            client,
            session_id,
            viewer_role="investigator",
            viewer_id=actor_id,
        )
        serialized = json.dumps(state, ensure_ascii=False)
        assert partial_narration in serialized
        assert CORE_CLUE_TITLE not in serialized
        assert CORE_CLUE_TEXT not in serialized
        event = next(
            item
            for item in state["visible_events"]
            if (item.get("structured_payload") or {}).get("type")
            == KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE
        )
        assert event["structured_payload"]["fail_forward_applied"] is True
        assert "core_clue_flag" not in event["structured_payload"]
        assert "clue_id" not in event["structured_payload"]
        assert "clue_title" not in event["structured_payload"]


def test_non_core_failure_may_close_action_without_discovering_or_leaking_clue(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    source, receipt = _declare_and_check(client, session_id, roll_total=90)
    narration = "你只找到几片普通墨屑，暂时无法判断它们来自哪份记录。"

    response = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        clue_id=OPTIONAL_CLUE_ID,
        outcome="no_new_information",
        narration=narration,
    )

    assert response.status_code == 201, response.text
    after = _snapshot(client, session_id)
    clue = _clue(after, OPTIONAL_CLUE_ID)
    assert clue["status"] == "undiscovered"
    assert clue["visibility_scope"] == "kp_only"
    assert source["action_id"] not in _pending_action_ids(client, session_id)
    player = _view(
        client,
        session_id,
        viewer_role="investigator",
        viewer_id="investigator-1",
    )
    serialized = json.dumps(player, ensure_ascii=False)
    assert narration in serialized
    assert "蓝黑墨屑" not in serialized
    event = next(
        item
        for item in player["visible_events"]
        if (item.get("structured_payload") or {}).get("type")
        == KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE
    )
    assert "clue_id" not in event["structured_payload"]
    assert "clue_title" not in event["structured_payload"]


def test_workspace_exposes_rule_grounded_current_scene_forms_without_player_leak(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    source, receipt = _declare_and_check(client, session_id, roll_total=80)

    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")

    assert keeper_page.status_code == 200
    for expected in (
        "调查行动与线索裁定",
        "最终有效回执",
        "侦查 80/60 · 失败",
        CORE_CLUE_TITLE,
        CORE_CLUE_TEXT,
        "失败不能彻底锁死",
        "部分信息 / fail-forward",
        "完整发现，仅行动者可见",
        "确认线索发现裁定",
        COC7_CLUE_DISCOVERY_RULE_REFERENCE,
        COC7_CLUE_DISCOVERY_SHEET_REFERENCE,
        CLUE_DISCOVERY_HOUSE_RULE_REFERENCE,
    ):
        assert expected in keeper_page.text
    assert "暂无新信息（线索仍保留）" in keeper_page.text
    core_form_start = keeper_page.text.index(
        f'/keeper/clues/{CORE_CLUE_ID}/discovery-resolution'
    )
    core_form_end = keeper_page.text.index("</form>", core_form_start)
    core_form = keeper_page.text[core_form_start:core_form_end]
    assert 'value="no_new_information"' not in core_form
    assert f'value="{receipt["action_id"]}"' in keeper_page.text
    assert f'value="{source["action_id"]}"' in keeper_page.text
    for actor_id in ("investigator-1", "investigator-2"):
        player_page = client.get(f"/app/sessions/{session_id}/investigator/{actor_id}")
        assert CORE_CLUE_TITLE not in player_page.text
        assert CORE_CLUE_TEXT not in player_page.text
        assert "调查行动与线索裁定" not in player_page.text
        assert "/keeper/clues/" not in player_page.text


def test_keeper_workspace_form_submits_discovery_and_closes_source_action(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    source, receipt = _declare_and_check(client, session_id, roll_total=20)
    before = _snapshot(client, session_id)
    narration = "Keeper 对照装订孔后确认：登记簿确实被替换过一页。"

    response = client.post(
        f"/app/sessions/{session_id}/keeper/clues/{CORE_CLUE_ID}/discovery-resolution",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": before["state_version"],
            "source_player_action_id": source["action_id"],
            "rule_check_receipt_action_id": receipt["action_id"],
            "outcome": "shared_with_party",
            "result_narration": narration,
            "resolution_confirmed": "true",
        },
    )

    assert response.status_code == 200, response.text
    assert "调查行动与线索已由 Keeper 裁定" in response.text
    assert "Keeper 裁定：完整发现并公开给全桌 · shared_with_party" in response.text
    assert "已保存的裁定回执：以下是当时记录" in response.text
    assert _clue(_snapshot(client, session_id), CORE_CLUE_ID)["status"] == "shared_with_party"
    assert narration in response.text
    assert source["action_id"] not in _pending_action_ids(client, session_id)
    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "Keeper 已确认你的行动结果" in player_page.text
    assert CORE_CLUE_TITLE in player_page.text


def test_invalid_targets_receipts_outcomes_and_duplicate_fail_atomically(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    source, receipt = _declare_and_check(client, session_id, roll_total=80)
    before = _snapshot(client, session_id)
    attempts = [
        _resolve(
            client,
            session_id,
            source_action_id=source["action_id"],
            receipt_action_id=receipt["action_id"],
            confirmed=False,
            expected_state_version=before["state_version"],
        ),
        _resolve(
            client,
            session_id,
            source_action_id=source["action_id"],
            receipt_action_id=receipt["action_id"],
            operator_id="investigator-1",
            expected_state_version=before["state_version"],
        ),
        _resolve(
            client,
            session_id,
            source_action_id=source["action_id"],
            receipt_action_id="missing-receipt",
            expected_state_version=before["state_version"],
        ),
        _resolve(
            client,
            session_id,
            source_action_id=source["action_id"],
            receipt_action_id=receipt["action_id"],
            clue_id=FUTURE_CLUE_ID,
            outcome="partial_fail_forward",
            expected_state_version=before["state_version"],
        ),
        _resolve(
            client,
            session_id,
            source_action_id=source["action_id"],
            receipt_action_id=receipt["action_id"],
            clue_id=OPTIONAL_CLUE_ID,
            outcome="partial_fail_forward",
            expected_state_version=before["state_version"],
        ),
        _resolve(
            client,
            session_id,
            source_action_id=source["action_id"],
            receipt_action_id=receipt["action_id"],
            clue_id="clue.missing",
            expected_state_version=before["state_version"],
        ),
    ]
    assert [item.status_code for item in attempts] == [400, 403, 400, 400, 400, 404]
    assert _snapshot(client, session_id) == before

    accepted = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        outcome="partial_fail_forward",
        expected_state_version=before["state_version"],
    )
    assert accepted.status_code == 201
    after = _snapshot(client, session_id)
    duplicate = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        outcome="partial_fail_forward",
        expected_state_version=after["state_version"],
    )
    assert duplicate.status_code == 409
    assert _snapshot(client, session_id) == after


def test_stale_version_and_cross_action_receipt_fail_atomically(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    first_source, first_receipt = _declare_and_check(
        client,
        session_id,
        actor_id="investigator-1",
        action_text="我检查登记簿的页码断层。",
        roll_total=20,
    )
    second_source, second_receipt = _declare_and_check(
        client,
        session_id,
        actor_id="investigator-2",
        action_text="我检查柜台附近残留的墨屑。",
        roll_total=30,
    )
    before = _snapshot(client, session_id)
    version = int(before["state_version"])

    stale = _resolve(
        client,
        session_id,
        source_action_id=first_source["action_id"],
        receipt_action_id=first_receipt["action_id"],
        expected_state_version=version - 1,
    )
    crossed = _resolve(
        client,
        session_id,
        source_action_id=first_source["action_id"],
        receipt_action_id=second_receipt["action_id"],
        expected_state_version=version,
    )

    assert stale.status_code == 409
    assert crossed.status_code == 400
    assert _snapshot(client, session_id) == before
    assert first_source["action_id"] in _pending_action_ids(client, session_id)
    assert second_source["action_id"] in _pending_action_ids(client, session_id)


def test_pending_ai_draft_and_open_push_workflow_block_clue_resolution(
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
            draft_text="待审线索结果草稿。",
            expected_state_version=current.state_version,
            structured_action={
                "type": "generic_supervised_outcome",
                "source_player_action_ids": [draft_source["action_id"]],
            },
        ),
    )
    before_draft = _snapshot(client, draft_session_id)
    blocked_draft = _resolve(
        client,
        draft_session_id,
        source_action_id=draft_source["action_id"],
        receipt_action_id=draft_receipt["action_id"],
        expected_state_version=before_draft["state_version"],
    )
    assert blocked_draft.status_code == 409
    assert _snapshot(client, draft_session_id) == before_draft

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
            justification="我拆开封皮，逐页检查装订线。",
            expected_state_version=current.state_version,
        ),
    )
    before_push = _snapshot(client, push_session_id)
    blocked_push = _resolve(
        client,
        push_session_id,
        source_action_id=push_source["action_id"],
        receipt_action_id=push_receipt["action_id"],
        outcome="partial_fail_forward",
        expected_state_version=before_push["state_version"],
    )
    assert blocked_push.status_code == 409
    assert "孤注一掷" in blocked_push.text
    assert _snapshot(client, push_session_id) == before_push
    keeper_page = client.get(f"/app/sessions/{push_session_id}/keeper")
    assert "孤注一掷待处理" in keeper_page.text
    assert "最终规则结果确定前不能裁定线索" in keeper_page.text


def test_luck_receipt_is_the_only_effective_clue_resolution_receipt(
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
    before = _snapshot(client, session_id)
    wrong = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=failed_receipt["action_id"],
        expected_state_version=before["state_version"],
    )
    assert wrong.status_code == 400
    assert _snapshot(client, session_id) == before
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert "侦查 60/60 · 成功" in keeper_page.text
    assert f'value="{luck_receipt["action_id"]}"' in keeper_page.text

    accepted = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=luck_receipt["action_id"],
        expected_state_version=before["state_version"],
    )
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["effective_roll_total"] == 60
    assert accepted.json()["effective_outcome"] == "success"
    assert _snapshot(client, session_id)["character_states"]["investigator-1"][
        "current_luck"
    ] == 15


def test_resolution_rollback_restart_and_hostile_content_remain_safe(
    client: TestClient,
) -> None:
    hostile_title = '<script>alert("hidden-clue")</script>'
    hostile_text = '<img src=x onerror="alert(\'hidden-body\')">'
    session_id = _start_session(
        client,
        participant_count=2,
        scenario=_scenario(core_title=hostile_title, core_text=hostile_text),
    )
    source, receipt = _declare_and_check(client, session_id)
    before = _snapshot(client, session_id)
    rollback_version = int(before["state_version"])
    narration = '<b onclick="alert(1)">公开安全结果</b>'
    response = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        outcome="private_to_investigator",
        narration=narration,
        expected_state_version=rollback_version,
    )
    assert response.status_code == 201
    owner_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    peer_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    )
    assert hostile_title not in owner_page.text
    assert hostile_text not in owner_page.text
    assert "&lt;script&gt;" in owner_page.text
    assert "&lt;img" in owner_page.text
    assert narration not in owner_page.text
    assert "&lt;b onclick=" in owner_page.text
    assert "hidden-clue" not in peer_page.text
    assert "hidden-body" not in peer_page.text
    assert "公开安全结果" not in peer_page.text

    rolled_back = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": rollback_version},
    )
    assert rolled_back.status_code == 200, rolled_back.text
    restored = _snapshot(client, session_id)
    assert _clue(restored, CORE_CLUE_ID)["status"] == "undiscovered"
    assert source["action_id"] in _pending_action_ids(client, session_id)

    revealed_again = _resolve(
        client,
        session_id,
        source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"],
        outcome="shared_with_party",
        expected_state_version=restored["state_version"],
    )
    assert revealed_again.status_code == 201
    db_url = str(client.app.state.settings.db_url)
    restarted_app = create_app(Settings(db_url=db_url))
    with TestClient(restarted_app) as restarted:
        restarted_snapshot = _snapshot(restarted, session_id)
        assert _clue(restarted_snapshot, CORE_CLUE_ID)["status"] == "shared_with_party"
        assert source["action_id"] not in _pending_action_ids(restarted, session_id)
        restarted_player = restarted.get(
            f"/app/sessions/{session_id}/investigator/investigator-2"
        )
        assert "&lt;script&gt;" in restarted_player.text
        assert "&lt;img" in restarted_player.text
