from __future__ import annotations

import json
from collections import deque

from fastapi.testclient import TestClient

from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.application.player_turn_resolution import (
    KEEPER_GROUP_SKILL_CHECK_RESOLUTION_ACTION_TYPE,
    inspect_player_turn,
)
from coc_runner.config import Settings
from coc_runner.domain.dice import D100Roll, evaluate_d100_roll
from coc_runner.domain.models import (
    InvestigatorAttributeCheckRequest,
    InvestigatorPushCheckRequest,
    InvestigatorSkillCheckRequest,
    KPDraftRequest,
    PlayerActionRequest,
)
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot


def _start_session(client: TestClient, *, participant_count: int = 3) -> str:
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "keeper_id": KEEPER_ID,
            "scenario": make_scenario(),
            "participants": [
                make_participant(f"investigator-{index}", f"调查员{index}")
                for index in range(1, participant_count + 1)
            ],
        },
    )
    assert response.status_code == 201, response.text
    session_id = response.json()["session_id"]
    activated = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activated.status_code == 200
    return session_id


def _use_d100_rolls(client: TestClient, *totals: int) -> None:
    pending = deque(totals)

    def roller(
        target: int,
        *,
        seed: int | None = None,
        bonus_dice: int = 0,
        penalty_dice: int = 0,
    ) -> D100Roll:
        if not pending:
            raise AssertionError("group resolution attempted an unexpected reroll")
        total = pending.popleft()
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
    actor_index: int,
    skill_name: str = "图书馆使用",
    visibility_scope: str = "public",
) -> tuple[dict, dict]:
    service = client.app.state.session_service
    actor_id = f"investigator-{actor_index}"
    session = service.repository.get(session_id)
    assert session is not None
    declaration = service.submit_player_action(
        session_id,
        PlayerActionRequest(
            actor_id=actor_id,
            action_text=f"调查员{actor_index}参与共同调查目标。",
            expected_state_version=session.state_version,
            visibility_scope=visibility_scope,
            visible_to=([actor_id] if visibility_scope == "investigator_private" else []),
        ),
    ).authoritative_action
    assert declaration is not None
    session = service.repository.get(session_id)
    assert session is not None
    receipt = service.perform_investigator_skill_check(
        session_id,
        InvestigatorSkillCheckRequest(
            actor_id=actor_id,
            skill_name=skill_name,
            expected_state_version=session.state_version,
            source_player_action_id=declaration.action_id,
        ),
    ).authoritative_action
    assert receipt is not None
    return (
        declaration.model_dump(mode="json"),
        receipt.model_dump(mode="json"),
    )


def _resolve_group(
    client: TestClient,
    session_id: str,
    *,
    receipt_ids: list[str],
    mode: str,
    expected_state_version: int,
    skill_mode: str = "shared_skill",
    objective_label: str = "在档案库中找到失踪船员名册",
    result_narration: str = "调查员合并各自索引，锁定了同一份公开航运记录。",
) -> object:
    return client.post(
        f"/sessions/{session_id}/keeper/group-skill-check-resolution",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": expected_state_version,
            "rule_check_receipt_action_ids": receipt_ids,
            "skill_mode": skill_mode,
            "resolution_mode": mode,
            "objective_label": objective_label,
            "result_narration": result_narration,
            "resolution_confirmed": True,
        },
    )


def _pending_source_ids(client: TestClient, session_id: str) -> set[str]:
    session = client.app.state.session_service.repository.get(session_id)
    assert session is not None
    return set(inspect_player_turn(session).source_action_ids)


def _public_view(client: TestClient, session_id: str, actor_id: str) -> dict:
    response = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": actor_id},
    )
    assert response.status_code == 200
    return response.json()


def test_any_success_group_check_reuses_receipts_and_closes_only_selected_sources(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=3)
    _use_d100_rolls(client, 80, 20, 30)
    records = [
        _declare_and_check(client, session_id, actor_index=index)
        for index in range(1, 4)
    ]
    source_ids = [record[0]["action_id"] for record in records]
    receipt_ids = [record[1]["action_id"] for record in records]
    before = _get_snapshot(client, session_id)
    before_character_states = before["character_states"]
    before_clues = before["scenario"]["clues"]
    before_time = before["canonical_state"]["world_time_state"]

    response = _resolve_group(
        client,
        session_id,
        receipt_ids=receipt_ids[:2],
        mode="any_success",
        expected_state_version=before["state_version"],
    )

    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["success_count"] == 1
    assert payload["failure_count"] == 1
    assert payload["aggregate_success"] is True
    assert [item["actor_id"] for item in payload["participant_results"]] == [
        "investigator-1",
        "investigator-2",
    ]
    structured = payload["authoritative_action"]["structured_action"]
    assert structured["type"] == KEEPER_GROUP_SKILL_CHECK_RESOLUTION_ACTION_TYPE
    assert structured["source_player_action_ids"] == source_ids[:2]
    assert structured["rule_check_receipt_action_ids"] == receipt_ids[:2]
    assert structured["deterministic_receipts_reused"] is True
    assert structured["automatic_dice_roll_performed"] is False
    assert structured["automatic_consequence_applied"] is False
    assert structured["fail_forward_review_required"] is False
    assert _pending_source_ids(client, session_id) == {source_ids[2]}

    after = _get_snapshot(client, session_id)
    assert after["character_states"] == before_character_states
    assert after["scenario"]["clues"] == before_clues
    assert after["canonical_state"]["world_time_state"] == before_time
    for index in range(1, 4):
        view = _public_view(client, session_id, f"investigator-{index}")
        event = next(
            item
            for item in view["visible_events"]
            if (item.get("structured_payload") or {}).get("type")
            == KEEPER_GROUP_SKILL_CHECK_RESOLUTION_ACTION_TYPE
        )
        assert event["structured_payload"]["participant_results"][0]["actor_name"] == (
            "调查员1"
        )
        serialized = json.dumps(event, ensure_ascii=False)
        assert "私人笔记" not in serialized
        assert "secret_state_refs" not in serialized
    assert "Keeper 已确认你的行动结果" in client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    ).text
    assert "行动已提交，等待 Keeper 裁定" in client.get(
        f"/app/sessions/{session_id}/investigator/investigator-3"
    ).text

    restarted_app = create_app(Settings(db_url=str(client.app.state.settings.db_url)))
    with TestClient(restarted_app) as restarted:
        assert _pending_source_ids(restarted, session_id) == {source_ids[2]}


def test_all_succeed_group_failure_is_public_safe_and_rollback_restores_sources(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    _use_d100_rolls(client, 20, 90)
    records = [
        _declare_and_check(
            client,
            session_id,
            actor_index=index,
            skill_name="侦查",
        )
        for index in range(1, 3)
    ]
    source_ids = [record[0]["action_id"] for record in records]
    receipt_ids = [record[1]["action_id"] for record in records]
    before = _get_snapshot(client, session_id)
    rollback_version = before["state_version"]

    response = _resolve_group(
        client,
        session_id,
        receipt_ids=receipt_ids,
        mode="all_succeed",
        expected_state_version=rollback_version,
        objective_label="全员潜行绕过夜班守卫",
        result_narration="一人碰响金属柜，守卫开始警觉；调查仍可通过承担时间代价继续。",
    )

    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["aggregate_success"] is False
    assert payload["success_count"] == 1
    assert payload["failure_count"] == 1
    assert payload["authoritative_action"]["structured_action"][
        "fail_forward_review_required"
    ] is True
    assert _pending_source_ids(client, session_id) == set()

    rollback = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": rollback_version},
    )
    assert rollback.status_code == 200, rollback.text
    assert _pending_source_ids(client, session_id) == set(source_ids)


def test_group_check_rejects_cross_session_private_draft_and_attribute_receipts(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=3)
    other_session_id = _start_session(client, participant_count=1)
    _use_d100_rolls(client, 20, 20, 20, 20)
    first = _declare_and_check(client, session_id, actor_index=1)
    foreign = _declare_and_check(client, other_session_id, actor_index=1)
    before = _get_snapshot(client, session_id)
    cross_session = _resolve_group(
        client,
        session_id,
        receipt_ids=[first[1]["action_id"], foreign[1]["action_id"]],
        mode="any_success",
        expected_state_version=before["state_version"],
    )
    assert cross_session.status_code == 400
    assert "不存在、已失效" in cross_session.text
    assert _get_snapshot(client, session_id) == before

    private = _declare_and_check(
        client,
        session_id,
        actor_index=2,
        visibility_scope="investigator_private",
    )
    before = _get_snapshot(client, session_id)
    private_response = _resolve_group(
        client,
        session_id,
        receipt_ids=[first[1]["action_id"], private[1]["action_id"]],
        mode="any_success",
        expected_state_version=before["state_version"],
    )
    assert private_response.status_code == 400
    assert "只能绑定公开" in private_response.text
    assert _get_snapshot(client, session_id) == before

    service = client.app.state.session_service
    third_source = service.submit_player_action(
        session_id,
        PlayerActionRequest(
            actor_id="investigator-3",
            action_text="我用教育属性回忆档案分类惯例。",
            expected_state_version=service.repository.get(session_id).state_version,
        ),
    ).authoritative_action
    assert third_source is not None
    current = service.repository.get(session_id)
    assert current is not None
    attribute_receipt = service.perform_investigator_attribute_check(
        session_id,
        InvestigatorAttributeCheckRequest(
            actor_id="investigator-3",
            attribute_name="education",
            expected_state_version=current.state_version,
            source_player_action_id=third_source.action_id,
        ),
    ).authoritative_action
    assert attribute_receipt is not None
    before = _get_snapshot(client, session_id)
    attribute_response = _resolve_group(
        client,
        session_id,
        receipt_ids=[first[1]["action_id"], attribute_receipt.action_id],
        mode="any_success",
        expected_state_version=before["state_version"],
    )
    assert attribute_response.status_code == 400
    assert "只能聚合技能检定" in attribute_response.text
    assert _get_snapshot(client, session_id) == before


def test_group_check_rejects_pending_draft_and_open_push_workflow(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    _use_d100_rolls(client, 20, 90)
    first = _declare_and_check(client, session_id, actor_index=1)
    second = _declare_and_check(client, session_id, actor_index=2)
    service = client.app.state.session_service
    current = service.repository.get(session_id)
    assert current is not None
    service.submit_kp_draft(
        session_id,
        KPDraftRequest(
            draft_text="待审多人检定草稿。",
            expected_state_version=current.state_version,
            structured_action={
                "type": "generic_supervised_outcome",
                "source_player_action_ids": [first[0]["action_id"]],
            },
        ),
    )
    before = _get_snapshot(client, session_id)
    draft_blocked = _resolve_group(
        client,
        session_id,
        receipt_ids=[first[1]["action_id"], second[1]["action_id"]],
        mode="any_success",
        expected_state_version=before["state_version"],
    )
    assert draft_blocked.status_code == 409
    assert "待审 AI 草稿" in draft_blocked.text
    assert _get_snapshot(client, session_id) == before

    second_session_id = _start_session(client, participant_count=2)
    _use_d100_rolls(client, 90, 20)
    pushed_source, pushed_receipt = _declare_and_check(
        client,
        second_session_id,
        actor_index=1,
    )
    _, peer_receipt = _declare_and_check(
        client,
        second_session_id,
        actor_index=2,
    )
    current = service.repository.get(second_session_id)
    assert current is not None
    service.request_investigator_pushed_check(
        second_session_id,
        InvestigatorPushCheckRequest(
            actor_id="investigator-1",
            rule_check_receipt_action_id=pushed_receipt["action_id"],
            justification="我改按年代索引重新核对一次。",
            expected_state_version=current.state_version,
        ),
    )
    before = _get_snapshot(client, second_session_id)
    push_blocked = _resolve_group(
        client,
        second_session_id,
        receipt_ids=[pushed_receipt["action_id"], peer_receipt["action_id"]],
        mode="any_success",
        expected_state_version=before["state_version"],
    )
    assert push_blocked.status_code == 409
    assert "孤注一掷流程" in push_blocked.text
    assert _get_snapshot(client, second_session_id) == before
    assert pushed_source["action_id"] in _pending_source_ids(client, second_session_id)


def test_group_check_rejects_mixed_skill_receipts_atomically(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    _use_d100_rolls(client, 20, 30)
    library = _declare_and_check(
        client,
        session_id,
        actor_index=1,
        skill_name="图书馆使用",
    )
    spot_hidden = _declare_and_check(
        client,
        session_id,
        actor_index=2,
        skill_name="侦查",
    )
    before = _get_snapshot(client, session_id)

    response = _resolve_group(
        client,
        session_id,
        receipt_ids=[library[1]["action_id"], spot_hidden[1]["action_id"]],
        mode="any_success",
        expected_state_version=before["state_version"],
    )

    assert response.status_code == 400
    assert "同技能协作" in response.text
    assert _get_snapshot(client, session_id) == before


def test_group_check_accepts_explicit_complementary_skills_for_one_objective(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    _use_d100_rolls(client, 20, 30)
    psychology = _declare_and_check(
        client,
        session_id,
        actor_index=1,
        skill_name="心理学",
    )
    spot_hidden = _declare_and_check(
        client,
        session_id,
        actor_index=2,
        skill_name="侦查",
    )
    before = _get_snapshot(client, session_id)

    response = _resolve_group(
        client,
        session_id,
        receipt_ids=[psychology[1]["action_id"], spot_hidden[1]["action_id"]],
        mode="any_success",
        skill_mode="complementary_skills",
        expected_state_version=before["state_version"],
        objective_label="让证人说出隐瞒的码头交易",
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["skill_mode"] == "complementary_skills"
    assert [result["skill_name"] for result in body["participant_results"]] == [
        "心理学",
        "侦查",
    ]
    payload = body["authoritative_action"]["structured_action"]
    assert payload["skill_mode"] == "complementary_skills"
    assert payload["participants_colocated"] is True
    assert payload["keeper_focus_confirmed"] is True
    assert _pending_source_ids(client, session_id) == set()


def test_group_result_can_be_kept_between_participants_via_keeper_form(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=4)
    _use_d100_rolls(client, 20, 30)
    receipts = [
        _declare_and_check(client, session_id, actor_index=index)[1]["action_id"]
        for index in (1, 2)
    ]
    before = _get_snapshot(client, session_id)
    page = client.get(f"/app/sessions/{session_id}/keeper")
    assert 'name="participants_only"' in page.text
    result_text = "暗格里的蓝色账册只被两名调查员发现。"
    response = client.post(
        f"/app/sessions/{session_id}/keeper/group-skill-check-resolution",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(before["state_version"]),
            **{f"group_skill_check_receipt__{receipt}": "true" for receipt in receipts},
            "skill_mode": "shared_skill",
            "resolution_mode": "any_success",
            "objective_label": "检查书柜暗格",
            "result_narration": result_text,
            "participants_only": "true",
            "resolution_confirmed": "true",
        },
    )
    assert response.status_code == 200, response.text
    session = client.app.state.session_service.repository.get(session_id)
    result = next(
        action for action in session.authoritative_actions
        if action.structured_action.get("type") == KEEPER_GROUP_SKILL_CHECK_RESOLUTION_ACTION_TYPE
    )
    assert result.visibility_scope.value == "shared_subset"
    assert set(result.visible_to) == {"investigator-1", "investigator-2"}
    for index in range(1, 5):
        actor_id = f"investigator-{index}"
        view = _public_view(client, session_id, actor_id)
        assert (result_text in json.dumps(view, ensure_ascii=False)) is (index <= 2)
    assert _pending_source_ids(client, session_id) == set()


def test_keeper_workspace_renders_and_submits_escaped_group_check(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    _use_d100_rolls(client, 20, 30)
    records = [
        _declare_and_check(client, session_id, actor_index=index)
        for index in range(1, 3)
    ]
    receipt_ids = [record[1]["action_id"] for record in records]
    page = client.get(f"/app/sessions/{session_id}/keeper")
    assert page.status_code == 200
    assert "多人技能检定" in page.text
    assert "任一成功即可" in page.text
    assert "所有人都须成功" in page.text
    assert "同技能协作" in page.text
    assert "互补技能配合" in page.text
    assert "当前主持地点" in page.text
    assert "5.4 复数玩家为一项技能检定掷骰" in page.text
    assert "COC七版规则空白卡.xlsx" in page.text
    for receipt_id in receipt_ids:
        assert f"group_skill_check_receipt__{receipt_id}" in page.text

    before = _get_snapshot(client, session_id)
    hostile_objective = '<script>alert("group")</script>'
    response = client.post(
        f"/app/sessions/{session_id}/keeper/group-skill-check-resolution",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(before["state_version"]),
            f"group_skill_check_receipt__{receipt_ids[0]}": "true",
            f"group_skill_check_receipt__{receipt_ids[1]}": "true",
            "skill_mode": "shared_skill",
            "resolution_mode": "any_success",
            "objective_label": hostile_objective,
            "result_narration": "两名调查员都找到了同一份公开记录。",
            "resolution_confirmed": "true",
        },
    )
    assert response.status_code == 200, response.text
    assert "Keeper 已按所选聚合方式记录多人技能检定" in response.text
    assert hostile_objective not in response.text
    assert "&lt;script&gt;" in response.text
    assert _pending_source_ids(client, session_id) == set()
