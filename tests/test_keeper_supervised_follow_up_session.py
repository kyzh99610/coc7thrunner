from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from tests.restore_helpers import restore_form

from coc_runner.application.session_continuity import (
    FOLLOW_UP_CHARACTER_SHEET_REFERENCE,
    FOLLOW_UP_RULE_REFERENCE,
    collect_follow_up_session_blockers,
)
from coc_runner.domain.models import (
    ClueProgressState,
    KeeperFollowUpSessionRequest,
    SessionContinuityRecord,
    SessionStatus,
    UpdateSessionLifecycleRequest,
    ViewerRole,
    VisibilityScope,
)
from coc_runner.domain.errors import ConflictError
from coc_runner.infrastructure.models import SessionRecord, SessionSnapshotRecord
from coc_runner.domain.scenario_examples import (
    blackout_clinic_payload,
    build_fog_harbor_bells_scenario,
    midnight_archive_payload,
)
from tests.helpers import make_participant


KEEPER_ID = "keeper-follow-up"
FULL_CONCLUSION_ID = "conclusion.fog_harbor_resolved"
PRIVATE_CLUE_ID = "clue.fog_harbor_footprints"
SHARED_CLUE_ID = "clue.fog_harbor_unsent_message"
KEEPER_ONLY_CLUE_ID = "clue.fog_harbor_missing_ledger_page"
UNDISCOVERED_CLUE_ID = "clue.fog_harbor_tide_mechanism"


def _participants(*, include_ai: bool = True) -> list[dict]:
    first = make_participant("investigator-1", "林舟")
    first["character"]["skills"].update({"信用评级": 40, "手枪": 55})
    first["character"]["weapons"] = [
        {
            "weapon_id": "weapon.follow-up-pistol",
            "name": "旧式左轮",
            "skill_name": "手枪",
            "card_skill_value": 55,
            "damage_expression": "1d10",
            "base_range_yards": 15,
            "magazine_capacity": 6,
            "malfunction_threshold": 100,
            "starting_reserve_ammo": 12,
            "source_anchor": "COC七版规则空白卡.xlsx · 武器栏",
        }
    ]
    values = [first, make_participant("investigator-2", "许雾")]
    if include_ai:
        values.append(make_participant("ai-investigator", "AI 测试员", kind="ai"))
    return values


def _create_source(client: TestClient, *, include_ai: bool = True) -> str:
    response = client.post(
        "/sessions/start",
        json={
            "session_id": "session-follow-up-source",
            "keeper_id": KEEPER_ID,
            "keeper_name": "连续团 Keeper",
            "playtest_group": "跨场连续团",
            "scenario": build_fog_harbor_bells_scenario().model_dump(mode="json"),
            "participants": _participants(include_ai=include_ai),
        },
    )
    assert response.status_code == 201, response.text
    service = client.app.state.session_service
    snapshot = service.snapshot_session(response.json()["session_id"])
    service.update_keeper_session_lifecycle(
        response.json()["session_id"],
        UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID,
            target_status=SessionStatus.ACTIVE,
            expected_state_version=snapshot["state_version"],
        ),
    )
    return response.json()["session_id"]


def _seed_authoritative_character_state(client: TestClient, session_id: str) -> None:
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    assert session is not None
    expected_version = session.state_version
    first_state = session.character_states["investigator-1"]
    second_state = session.character_states["investigator-2"]
    first_state.current_hit_points = 7
    first_state.current_magic_points = 8
    first_state.current_sanity = 44
    first_state.current_luck = 31
    first_state.skill_baseline["手枪"] = 67
    first_state.skill_baseline["侦查"] = 66
    first_state.inventory = ["黄铜钥匙", "折叠相机"]
    first_state.status_effects = ["重伤"]
    first_state.temporary_conditions = ["脚踝扭伤"]
    first_state.heavy_wound_active = True
    first_state.private_notes = ["跨场私密治疗备注"]
    first_state.clue_ids = [
        PRIVATE_CLUE_ID,
        SHARED_CLUE_ID,
        KEEPER_ONLY_CLUE_ID,
        UNDISCOVERED_CLUE_ID,
    ]
    second_state.clue_ids = [SHARED_CLUE_ID]
    first_state.secret_state_refs = ["secret.fog_harbor.keeper-only"]
    for clue in session.scenario.clues:
        if clue.clue_id == PRIVATE_CLUE_ID:
            clue.status = ClueProgressState.PRIVATE_TO_ACTOR
            clue.visibility_scope = VisibilityScope.INVESTIGATOR_PRIVATE
            clue.visible_to = ["investigator-1"]
            clue.discovered_by = ["investigator-1"]
            clue.owner_actor_ids = ["investigator-1"]
        elif clue.clue_id == SHARED_CLUE_ID:
            clue.status = ClueProgressState.SHARED_WITH_PARTY
            clue.visibility_scope = VisibilityScope.SHARED_CLUE
            clue.visible_to = ["investigator-1", "investigator-2"]
            clue.discovered_by = ["investigator-1", "investigator-2"]
            clue.owner_actor_ids = ["investigator-1", "investigator-2"]
        elif clue.clue_id == KEEPER_ONLY_CLUE_ID:
            clue.status = ClueProgressState.DISCOVERED
            clue.visibility_scope = VisibilityScope.KP_ONLY
            clue.visible_to = []
            clue.discovered_by = [KEEPER_ID]
            clue.owner_actor_ids = []
    weapon = first_state.weapon_states["weapon.follow-up-pistol"]
    weapon.loaded_ammo = 3
    weapon.reserve_ammo = 9
    weapon.malfunctioned = True
    weapon.aimed_target_npc_id = "npc.fog_harbor.he"
    assert first_state.financial_state is not None
    first_state.financial_state.current_cash_cents = 1234
    first_state.financial_state.other_assets_cents = 45600
    first_state.last_updated_at = datetime.now(timezone.utc)
    second_state.last_updated_at = datetime.now(timezone.utc)
    session.state_version += 1
    session.updated_at = datetime.now(timezone.utc)
    service.repository.save(
        session,
        reason="test_follow_up_source_character_state",
        expected_version=expected_version,
    )


def _resolve_source(client: TestClient, session_id: str) -> dict:
    service = client.app.state.session_service
    snapshot = service.snapshot_session(session_id)
    response = client.post(
        f"/sessions/{session_id}/keeper/scenario-resolution",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": snapshot["state_version"],
            "conclusion_id": FULL_CONCLUSION_ID,
            "public_epilogue": "调查员保住了已核验的证据，准备前往下一处调查地点。",
            "keeper_note": "下一场仍需保留人物卡伤势与资源。",
            "override_reason": "本测试只验证 Keeper 明确确认后的跨场人物状态，不跳过任何运行中工作。",
            "resolution_confirmed": True,
            "override_confirmed": True,
        },
    )
    assert response.status_code == 201, response.text
    return service.snapshot_session(session_id)


def _follow_up_payload(source: dict, *, scenario: dict | None = None) -> dict:
    return {
        "operator_id": KEEPER_ID,
        "expected_state_version": source["state_version"],
        "scenario": scenario or midnight_archive_payload(),
        "carryover_confirmed": True,
    }


def _second_case_scenario_payload() -> dict:
    payload = build_fog_harbor_bells_scenario().model_dump(mode="json")
    payload["scenario_id"] = "scenario.fog_harbor_return"
    payload["title"] = "雾港余波"
    for clue in payload["clues"]:
        if clue["clue_id"] == PRIVATE_CLUE_ID:
            clue["title"] = "封存室铜屑"
            clue["text"] = "封存室门轴里卡着新鲜铜屑，纹路只与昨夜更换的锁芯吻合。"
        elif clue["clue_id"] == SHARED_CLUE_ID:
            clue["title"] = "雨夜值班簿"
            clue["text"] = "两名调查员共同核对的值班簿记录了封存室断电前后的出入时间。"
    return payload


def _seed_second_case_clues(client: TestClient, session_id: str) -> None:
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    assert session is not None
    expected_version = session.state_version
    first_state = session.character_states["investigator-1"]
    second_state = session.character_states["investigator-2"]
    first_state.clue_ids = [SHARED_CLUE_ID]
    second_state.clue_ids = [PRIVATE_CLUE_ID, SHARED_CLUE_ID]
    for clue in session.scenario.clues:
        if clue.clue_id == PRIVATE_CLUE_ID:
            clue.status = ClueProgressState.PRIVATE_TO_ACTOR
            clue.visibility_scope = VisibilityScope.INVESTIGATOR_PRIVATE
            clue.visible_to = ["investigator-2"]
            clue.discovered_by = ["investigator-2"]
            clue.owner_actor_ids = ["investigator-2"]
        elif clue.clue_id == SHARED_CLUE_ID:
            clue.status = ClueProgressState.SHARED_WITH_PARTY
            clue.visibility_scope = VisibilityScope.SHARED_CLUE
            clue.visible_to = ["investigator-1", "investigator-2"]
            clue.discovered_by = ["investigator-1", "investigator-2"]
            clue.owner_actor_ids = ["investigator-1", "investigator-2"]
    session.state_version += 1
    session.updated_at = datetime.now(timezone.utc)
    service.repository.save(
        session,
        reason="test_follow_up_second_case_clues",
        expected_version=expected_version,
    )


def test_follow_up_carries_long_term_sheet_state_and_resets_scenario_state(
    client: TestClient,
) -> None:
    source_id = _create_source(client)
    _seed_authoritative_character_state(client, source_id)
    source = _resolve_source(client, source_id)
    source_serialized = json.dumps(source, ensure_ascii=False, sort_keys=True)

    response = client.post(
        f"/sessions/{source_id}/keeper/follow-up",
        json=_follow_up_payload(source),
    )

    assert response.status_code == 201, response.text
    payload = response.json()
    service = client.app.state.session_service
    child = service.snapshot_session(payload["session_id"])
    assert child["status"] == "planned"
    assert child["scenario"]["scenario_id"] == "scenario.midnight_archive"
    assert [item["actor_id"] for item in child["participants"]] == [
        "investigator-1",
        "investigator-2",
    ]
    assert "ai-investigator" not in child["character_states"]

    continuity = child["continuity"]
    assert continuity["sequence_number"] == 2
    assert continuity["previous_session_id"] == source_id
    assert continuity["previous_session_version"] == source["state_version"]
    assert continuity["previous_resolution_id"] == source["scenario_resolution"]["resolution_id"]
    assert continuity["carried_actor_ids"] == ["investigator-1", "investigator-2"]
    assert continuity["confirmed_by_operator_id"] == KEEPER_ID
    assert continuity["rules_reference"] == FOLLOW_UP_RULE_REFERENCE
    assert continuity["character_sheet_reference"] == FOLLOW_UP_CHARACTER_SHEET_REFERENCE
    assert continuity["previous_conclusion_title"] == "钟声止于退潮"
    assert continuity["previous_outcome"] == "resolved"
    assert (
        continuity["previous_public_epilogue"]
        == "调查员保住了已核验的证据，准备前往下一处调查地点。"
    )
    assert "外港仓库暗号" in continuity["previous_public_follow_up_hook"]
    legacy_continuity = dict(continuity)
    for field_name in (
        "previous_conclusion_title",
        "previous_outcome",
        "previous_public_epilogue",
        "previous_public_follow_up_hook",
    ):
        legacy_continuity.pop(field_name)
    assert (
        SessionContinuityRecord.model_validate(legacy_continuity).previous_session_id
        == source_id
    )

    state = child["character_states"]["investigator-1"]
    assert (
        state["current_hit_points"],
        state["current_magic_points"],
        state["current_sanity"],
        state["current_luck"],
    ) == (7, 8, 44, 31)
    assert state["skill_baseline"] == {"手枪": 67, "侦查": 66}
    assert state["inventory"] == ["黄铜钥匙", "折叠相机"]
    assert state["status_effects"] == ["重伤"]
    assert state["temporary_conditions"] == ["脚踝扭伤"]
    assert state["heavy_wound_active"] is True
    assert state["private_notes"] == ["跨场私密治疗备注"]
    assert state["financial_state"]["current_cash_cents"] == 1234
    assert state["financial_state"]["other_assets_cents"] == 45600
    assert state["clue_ids"] == []
    assert state["secret_state_refs"] == []
    assert state["pending_damage_context"] is None
    assert state.get("fighting_maneuver_effects", []) == []
    assert state["skill_development_marks"] == []
    weapon_state = state["weapon_states"]["weapon.follow-up-pistol"]
    assert weapon_state["loaded_ammo"] == 3
    assert weapon_state["reserve_ammo"] == 9
    assert weapon_state["malfunctioned"] is True
    assert weapon_state.get("aimed_target_npc_id") is None
    participant = child["participants"][0]
    assert participant["character"]["skills"]["手枪"] == 67
    assert participant["character"]["starting_luck"] == 31
    assert participant["character"]["weapons"][0]["card_skill_value"] == 67

    memory = state["case_memory_history"]
    assert len(memory) == 1
    assert memory[0]["source_session_id"] == source_id
    assert memory[0]["campaign_sequence_number"] == 1
    assert memory[0]["scenario_title"] == "雾港钟声"
    assert memory[0]["conclusion_title"] == "钟声止于退潮"
    assert memory[0]["outcome"] == "resolved"
    assert [clue["title"] for clue in memory[0]["known_clues"]] == [
        "半串潮湿脚印",
        "未寄出的短信",
    ]
    assert [clue["shared_with_party"] for clue in memory[0]["known_clues"]] == [
        False,
        True,
    ]
    memory_serialized = json.dumps(memory, ensure_ascii=False)
    assert PRIVATE_CLUE_ID not in memory_serialized
    assert SHARED_CLUE_ID not in memory_serialized
    assert KEEPER_ONLY_CLUE_ID not in memory_serialized
    assert UNDISCOVERED_CLUE_ID not in memory_serialized
    assert "第三夜账册缺页" not in memory_serialized
    assert "钟锤下的退潮刻度" not in memory_serialized

    second_memory = child["character_states"]["investigator-2"][
        "case_memory_history"
    ]
    assert [clue["title"] for clue in second_memory[0]["known_clues"]] == [
        "未寄出的短信"
    ]
    assert (
        json.dumps(
            service.snapshot_session(source_id),
            ensure_ascii=False,
            sort_keys=True,
        )
        == source_serialized
    )


def test_follow_up_is_idempotent_and_conflicting_scenario_is_rejected(
    client: TestClient,
) -> None:
    source_id = _create_source(client, include_ai=False)
    source = _resolve_source(client, source_id)
    payload = _follow_up_payload(source)
    first = client.post(f"/sessions/{source_id}/keeper/follow-up", json=payload)
    second = client.post(f"/sessions/{source_id}/keeper/follow-up", json=payload)
    assert first.status_code == second.status_code == 201
    assert first.json()["session_id"] == second.json()["session_id"]
    assert len(client.app.state.session_service.list_sessions()) == 2

    conflict = client.post(
        f"/sessions/{source_id}/keeper/follow-up",
        json=_follow_up_payload(source, scenario=blackout_clinic_payload()),
    )
    assert conflict.status_code == 409
    assert "follow_up_session_already_exists" in conflict.text
    assert len(client.app.state.session_service.list_sessions()) == 2

    service = client.app.state.session_service
    parent = service.repository.get(source_id)
    assert parent is not None
    parent_version = parent.state_version
    parent.state_version += 1
    parent.updated_at = datetime.now(timezone.utc)
    with pytest.raises(ConflictError, match="follow_up_source_read_only"):
        service.repository.save(
            parent,
            reason="test_parent_changed_after_follow_up_creation",
            expected_version=parent_version,
        )
    assert service.snapshot_session(source_id) == source
    duplicate_branch = client.post(
        f"/sessions/{source_id}/keeper/follow-up",
        json={**payload, "expected_state_version": parent.state_version},
    )
    assert duplicate_branch.status_code == 409
    assert len(service.list_sessions()) == 2


def test_case_memory_accumulates_across_three_sessions_without_cross_actor_leaks(
    client: TestClient,
) -> None:
    source_id = _create_source(client, include_ai=False)
    _seed_authoritative_character_state(client, source_id)
    source = _resolve_source(client, source_id)

    second_response = client.post(
        f"/sessions/{source_id}/keeper/follow-up",
        json=_follow_up_payload(source, scenario=_second_case_scenario_payload()),
    )
    assert second_response.status_code == 201, second_response.text
    second_id = second_response.json()["session_id"]
    service = client.app.state.session_service
    second_planned = service.snapshot_session(second_id)
    service.update_keeper_session_lifecycle(
        second_id,
        UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID,
            target_status=SessionStatus.ACTIVE,
            expected_state_version=second_planned["state_version"],
        ),
    )
    _seed_second_case_clues(client, second_id)
    second = _resolve_source(client, second_id)

    third_payload = _follow_up_payload(second, scenario=midnight_archive_payload())
    third_response = client.post(
        f"/sessions/{second_id}/keeper/follow-up",
        json=third_payload,
    )
    retry_response = client.post(
        f"/sessions/{second_id}/keeper/follow-up",
        json=third_payload,
    )
    assert third_response.status_code == retry_response.status_code == 201
    assert third_response.json()["session_id"] == retry_response.json()["session_id"]

    third_id = third_response.json()["session_id"]
    third = service.snapshot_session(third_id)
    assert third["continuity"]["sequence_number"] == 3
    assert third["continuity"]["previous_session_id"] == second_id
    first_history = third["character_states"]["investigator-1"][
        "case_memory_history"
    ]
    second_history = third["character_states"]["investigator-2"][
        "case_memory_history"
    ]
    for history in (first_history, second_history):
        assert [item["source_session_id"] for item in history] == [
            source_id,
            second_id,
        ]
        assert [item["campaign_sequence_number"] for item in history] == [1, 2]
        assert [item["scenario_title"] for item in history] == [
            "雾港钟声",
            "雾港余波",
        ]

    assert [
        clue["title"] for clue in first_history[1]["known_clues"]
    ] == ["雨夜值班簿"]
    assert [
        clue["title"] for clue in second_history[1]["known_clues"]
    ] == ["封存室铜屑", "雨夜值班簿"]
    assert third["character_states"]["investigator-1"]["clue_ids"] == []
    assert third["character_states"]["investigator-2"]["clue_ids"] == []

    first_view = service.get_session_view(
        third_id,
        viewer_id="investigator-1",
        viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump(mode="json")
    second_view = service.get_session_view(
        third_id,
        viewer_id="investigator-2",
        viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump(mode="json")
    first_serialized = json.dumps(first_view, ensure_ascii=False)
    second_serialized = json.dumps(second_view, ensure_ascii=False)
    assert "封存室铜屑" not in first_serialized
    assert "封存室铜屑" in second_serialized
    assert "雨夜值班簿" in first_serialized
    assert "雨夜值班簿" in second_serialized
    assert len(service.list_sessions()) == 3


def test_follow_up_requires_completion_confirmation_authorization_and_fresh_version(
    client: TestClient,
) -> None:
    source_id = _create_source(client, include_ai=False)
    service = client.app.state.session_service
    active = service.snapshot_session(source_id)
    active_call = client.post(
        f"/sessions/{source_id}/keeper/follow-up",
        json=_follow_up_payload(active),
    )
    assert active_call.status_code == 409
    assert "source_session_not_completed" in active_call.text
    resolved = _resolve_source(client, source_id)

    unconfirmed = client.post(
        f"/sessions/{source_id}/keeper/follow-up",
        json={**_follow_up_payload(resolved), "carryover_confirmed": False},
    )
    assert unconfirmed.status_code == 400
    unauthorized = client.post(
        f"/sessions/{source_id}/keeper/follow-up",
        json={**_follow_up_payload(resolved), "operator_id": "not-the-keeper"},
    )
    assert unauthorized.status_code == 403
    stale = client.post(
        f"/sessions/{source_id}/keeper/follow-up",
        json={
            **_follow_up_payload(resolved),
            "expected_state_version": resolved["state_version"] - 1,
        },
    )
    assert stale.status_code == 409
    assert len(service.list_sessions()) == 1


def test_follow_up_blocks_unresolved_or_unsafe_character_state(client: TestClient) -> None:
    source_id = _create_source(client, include_ai=False)
    source = _resolve_source(client, source_id)
    service = client.app.state.session_service
    session = service.repository.get(source_id)
    assert session is not None
    state = session.character_states["investigator-1"]
    state.death_confirmed = True
    state.temporary_conditions.append("理智后续：逃避（2 回合）")
    blockers = collect_follow_up_session_blockers(session)
    assert "investigator_death_confirmed:investigator-1" in blockers
    assert "active_san_aftermath_condition:investigator-1" in blockers

    expected_version = session.state_version
    session.state_version += 1
    session.updated_at = datetime.now(timezone.utc)
    service.repository.save(
        session,
        reason="test_follow_up_unsafe_state",
        expected_version=expected_version,
    )
    current = service.snapshot_session(source_id)
    response = client.post(
        f"/sessions/{source_id}/keeper/follow-up",
        json=_follow_up_payload(current),
    )
    assert response.status_code == 409
    assert "investigator_death_confirmed:investigator-1" in response.text
    assert len(service.list_sessions()) == 1


def test_follow_up_continuity_is_public_safe_and_investigator_secrets_stay_isolated(
    client: TestClient,
) -> None:
    source_id = _create_source(client, include_ai=False)
    _seed_authoritative_character_state(client, source_id)
    source = _resolve_source(client, source_id)
    response = client.post(
        f"/sessions/{source_id}/keeper/follow-up",
        json=_follow_up_payload(source),
    )
    child_id = response.json()["session_id"]
    service = client.app.state.session_service
    own_view = service.get_session_view(
        child_id,
        viewer_id="investigator-1",
        viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump(mode="json")
    teammate_view = service.get_session_view(
        child_id,
        viewer_id="investigator-2",
        viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump(mode="json")
    keeper_view = service.get_session_view(
        child_id,
        viewer_id=KEEPER_ID,
        viewer_role=ViewerRole.KEEPER,
    ).model_dump(mode="json")
    serialized = json.dumps(own_view, ensure_ascii=False)
    teammate_serialized = json.dumps(teammate_view, ensure_ascii=False)
    keeper_serialized = json.dumps(keeper_view, ensure_ascii=False)
    assert own_view["continuity"]["previous_session_id"] == source_id
    assert "半串潮湿脚印" in serialized
    assert "未寄出的短信" in serialized
    assert "半串潮湿脚印" not in teammate_serialized
    assert "未寄出的短信" in teammate_serialized
    assert "半串潮湿脚印" in keeper_serialized
    assert "未寄出的短信" in keeper_serialized
    assert "第三夜账册缺页" not in serialized
    assert "第三夜账册缺页" not in teammate_serialized
    assert "林舟 的私人笔记" in serialized
    assert "许雾 的私人笔记" not in serialized
    assert "许雾 的私有线索" not in serialized
    assert "跨场私密治疗备注" not in teammate_serialized
    assert "investigator-1" not in teammate_view["visible_character_states_by_actor"]
    assert '\"keeper_note\":' not in serialized
    assert '\"keeper_note\":' not in teammate_serialized
    assert "下一场仍需保留人物卡伤势与资源" not in serialized
    assert "下一场仍需保留人物卡伤势与资源" not in teammate_serialized


def test_keeper_workspace_renders_and_submits_explicit_follow_up_form(
    client: TestClient,
) -> None:
    source_id = _create_source(client, include_ai=False)
    _seed_authoritative_character_state(client, source_id)
    source = _resolve_source(client, source_id)
    page = client.get(f"/app/sessions/{source_id}/keeper")
    assert page.status_code == 200
    assert "创建下一场连续团" in page.text
    assert "跨场调查员连续性" in page.text
    assert "林舟" in page.text
    assert "HP 7" in page.text
    assert 'value="fog_harbor_bells"' not in page.text
    assert "COC7th核心规则书v1.2.1.pdf" in page.text
    assert "COC七版规则空白卡.xlsx" in page.text
    assert 'name="carryover_confirmed"' in page.text

    created = client.post(
        f"/app/sessions/{source_id}/keeper/follow-up",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": source["state_version"],
            "scenario_template": "midnight_archive",
            "carryover_confirmed": "true",
        },
    )
    assert created.status_code == 200, created.text
    assert "连续团第 2 场已创建" in created.text
    assert "雨夜档案馆" in created.text
    assert "计划中" in created.text
    assert "跨场案件记忆" in created.text
    assert "林舟 的案件记忆" in created.text
    assert "半串潮湿脚印" in created.text
    assert "未寄出的短信" in created.text
    assert f'href="/app/sessions/{source_id}/recap"' in created.text
    assert len(client.app.state.session_service.list_sessions()) == 2

    child_id = next(
        item.session_id
        for item in client.app.state.session_service.list_sessions()
        if item.session_id != source_id
    )
    first_player_page = client.get(
        f"/app/sessions/{child_id}/investigator/investigator-1"
    )
    second_player_page = client.get(
        f"/app/sessions/{child_id}/investigator/investigator-2"
    )
    recap_page = client.get(f"/app/sessions/{child_id}/recap")
    assert first_player_page.status_code == 200
    assert second_player_page.status_code == 200
    assert recap_page.status_code == 200
    assert "往期案件记忆" in first_player_page.text
    assert "半串潮湿脚印" in first_player_page.text
    assert "未寄出的短信" in first_player_page.text
    assert f'href="/app/sessions/{source_id}/recap"' not in first_player_page.text
    assert "半串潮湿脚印" not in second_player_page.text
    assert "未寄出的短信" in second_player_page.text
    assert f'href="/app/sessions/{source_id}/recap"' not in second_player_page.text
    assert "上一场公开回顾" in recap_page.text
    assert "调查员保住了已核验的证据" in recap_page.text
    assert "半串潮湿脚印" not in recap_page.text
    assert "第三夜账册缺页" not in recap_page.text
    assert "下一场仍需保留人物卡伤势与资源" not in recap_page.text


def test_keeper_workspace_rejects_missing_confirmation_without_creating_child(
    client: TestClient,
) -> None:
    source_id = _create_source(client, include_ai=False)
    source = _resolve_source(client, source_id)
    response = client.post(
        f"/app/sessions/{source_id}/keeper/follow-up",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": source["state_version"],
            "scenario_template": "midnight_archive",
        },
    )
    assert response.status_code == 400
    assert "follow_up_session_carryover_unconfirmed" in response.text
    assert len(client.app.state.session_service.list_sessions()) == 1


def _source_with_child(client: TestClient) -> tuple[dict, dict]:
    source = _resolve_source(client, _create_source(client, include_ai=False))
    created = client.post(
        f"/sessions/{source['session_id']}/keeper/follow-up", json=_follow_up_payload(source),
    )
    assert created.status_code == 201, created.text
    child = client.app.state.session_service.snapshot_session(created.json()["session_id"])
    return source, child


def _persisted_rows(client: TestClient) -> tuple[list, list]:
    repository = client.app.state.session_service.repository
    with repository.session_factory() as db:
        return (
            list(db.execute(select(SessionRecord.__table__).order_by(SessionRecord.session_id)).tuples()),
            list(db.execute(select(SessionSnapshotRecord.__table__).order_by(SessionSnapshotRecord.snapshot_id)).tuples()),
        )


def test_continued_source_shows_next_session_instead_of_growth_or_new_fork(client: TestClient) -> None:
    source, child = _source_with_child(client)
    page = client.get(f"/app/sessions/{source['session_id']}/keeper")
    assert page.status_code == 200
    assert "下一场已建立，旧场只读" in page.text
    assert f'/app/sessions/{child["session_id"]}/keeper' in page.text
    assert "继续下一场：雨夜档案馆" in page.text
    assert "开启幕间成长" not in page.text
    assert 'name="carryover_confirmed"' not in page.text
    assert "创建命名存档" in page.text
    assert "恢复为独立副本" in page.text
    assert client.app.state.session_service.snapshot_session(source['session_id']) == source


@pytest.mark.parametrize("operation", ["growth", "rollback"])
def test_continued_source_rejects_stale_tab_writes_without_changing_either_session(
    client: TestClient, operation: str,
) -> None:
    source, child = _source_with_child(client)
    sid = source['session_id']
    before = _persisted_rows(client)
    if operation == "growth":
        response = client.post(f"/app/sessions/{sid}/keeper/development/open", data={
            "operator_id": KEEPER_ID, "expected_state_version": source['state_version'],
            "interval_label": "旧标签页的成长", "interval_confirmed": "true", "luck_recovery_enabled": "true",
        })
    else:
        response = client.post(f"/sessions/{sid}/rollback", json={"target_version": 1})
    assert response.status_code == 409, response.text
    assert "下一场已创建" in response.text
    assert _persisted_rows(client) == before
    service = client.app.state.session_service
    assert service.snapshot_session(sid) == source
    assert service.snapshot_session(child['session_id']) == child


@pytest.mark.parametrize("operation", ["save", "rollback"])
def test_repository_enforces_continued_source_freeze_atomically(client: TestClient, operation: str) -> None:
    source, child = _source_with_child(client)
    repository = client.app.state.session_service.repository
    before = _persisted_rows(client)
    with pytest.raises(ConflictError, match="follow_up_source_read_only"):
        if operation == "save":
            session = repository.get(source['session_id'])
            session.character_states['investigator-1'].current_luck = 1
            session.state_version += 1
            repository.save(session, reason="stale_parent_writer", expected_version=source['state_version'])
        else:
            repository.rollback(source['session_id'], target_version=1, event_text="过期窗口回滚")
    assert _persisted_rows(client) == before
    # A rejected parent transaction must release its lock and leave the child usable.
    service = client.app.state.session_service
    service.update_keeper_session_lifecycle(child['session_id'], UpdateSessionLifecycleRequest(
        operator_id=KEEPER_ID, target_status=SessionStatus.ACTIVE, expected_state_version=child['state_version'],
    ))
    assert service.snapshot_session(child['session_id'])['status'] == 'active'
    assert service.snapshot_session(source['session_id']) == source


def test_follow_up_created_after_growth_preflight_still_blocks_parent_commit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = _resolve_source(client, _create_source(client, include_ai=False))
    service = client.app.state.session_service
    repository = service.repository
    save = repository.save
    child_ids: list[str] = []
    def create_child_then_save(*args, **kwargs) -> None:
        child = service.start_follow_up_session(source['session_id'], KeeperFollowUpSessionRequest.model_validate(_follow_up_payload(source)))
        child_ids.append(child.session_id)
        save(*args, **kwargs)
    monkeypatch.setattr(repository, 'save', create_child_then_save)
    response = client.post(f"/app/sessions/{source['session_id']}/keeper/development/open", data={
        "operator_id": KEEPER_ID, "interval_label": "并发旧窗口", "interval_confirmed": "true",
        "expected_state_version": source['state_version'],
    })
    assert response.status_code == 409 and "下一场已创建" in response.text
    assert len(child_ids) == 1
    assert service.snapshot_session(source['session_id']) == source
    assert service.snapshot_session(child_ids[0])['continuity']['previous_session_version'] == source['state_version']


@pytest.mark.parametrize("parent_operation", ["save", "rollback"])
def test_concurrent_follow_up_and_parent_write_cannot_create_divergent_campaign(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, parent_operation: str,
) -> None:
    source = _resolve_source(client, _create_source(client, include_ai=False))
    service = client.app.state.session_service
    repository = service.repository
    captured = []
    def capture_child(session, *, reason: str) -> None:
        captured.append(session.model_copy(deep=True))
        raise RuntimeError('capture without creating')
    with monkeypatch.context() as patch:
        patch.setattr(repository, 'create', capture_child)
        with pytest.raises(RuntimeError, match='capture without creating'):
            service.start_follow_up_session(source['session_id'], KeeperFollowUpSessionRequest.model_validate(_follow_up_payload(source)))
    assert len(captured) == 1
    parent = repository.get(source['session_id'])
    parent.character_states['investigator-1'].current_luck = 1
    parent.state_version += 1
    barrier = Barrier(2)
    def run(operation: str) -> tuple[str, bool]:
        barrier.wait(timeout=10)
        try:
            if operation == 'child':
                repository.create(captured[0], reason='keeper_follow_up_session_started')
            elif parent_operation == 'save':
                repository.save(parent, reason='concurrent_parent_write', expected_version=source['state_version'])
            else:
                repository.rollback(parent.session_id, target_version=1, event_text='并发回滚')
            return operation, True
        except ConflictError:
            return operation, False
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = dict(pool.map(run, ['child', 'parent']))
    assert sum(results.values()) == 1, results
    if results['child']:
        assert service.snapshot_session(source['session_id']) == source
        assert repository.get(captured[0].session_id) is not None
    else:
        assert repository.get(captured[0].session_id) is None
        assert service.snapshot_session(source['session_id'])['state_version'] == source['state_version'] + 1
    with repository.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(SessionSnapshotRecord)) == source['state_version'] + 1


def test_completed_source_without_follow_up_still_supports_growth(client: TestClient) -> None:
    source = _resolve_source(client, _create_source(client, include_ai=False))
    response = client.post(f"/app/sessions/{source['session_id']}/keeper/development/open", data={
        "operator_id": KEEPER_ID, "interval_label": "续团前成长", "interval_confirmed": "true",
        "expected_state_version": source['state_version'],
    })
    assert response.status_code == 200, response.text
    assert client.app.state.session_service.snapshot_session(source['session_id'])['active_development_phase']['status'] == 'open'


def test_continued_source_allows_checkpoint_and_independent_restore_not_in_place_rollback(
    client: TestClient,
) -> None:
    sid = _create_source(client, include_ai=False)
    service = client.app.state.session_service
    created = client.post(f'/app/sessions/{sid}/keeper/checkpoints/create', data={'label': '结案前'})
    assert created.status_code == 200
    checkpoint = client.get(f'/sessions/{sid}/checkpoints').json()['checkpoints'][0]
    source = _resolve_source(client, sid)
    child_response = client.post(f'/sessions/{sid}/keeper/follow-up', json=_follow_up_payload(source))
    child_id = child_response.json()['session_id']
    child = service.snapshot_session(child_id)
    # Archival writes do not change a session's character state or authoritative history.
    assert client.post(f'/app/sessions/{sid}/keeper/checkpoints/create', data={'label': '续团后的只读档案'}).status_code == 200
    restored = client.post(
        f'/app/sessions/{sid}/keeper/checkpoints/{checkpoint["checkpoint_id"]}/restore',
        data=restore_form(client, sid, 'checkpoint', checkpoint['checkpoint_id'])[1], follow_redirects=False,
    )
    assert restored.status_code == 303, restored.text
    restored_id = restored.headers['location'].split('/sessions/', 1)[1].split('/', 1)[0]
    assert restored_id not in {sid, child_id}
    assert service.snapshot_session(restored_id)['status'] == 'active'
    action = client.post(f'/sessions/{restored_id}/player-action', json={
        'actor_id': 'investigator-1', 'action_text': '我在独立恢复副本中继续调查。',
    })
    assert action.status_code == 202
    assert service.snapshot_session(sid) == source
    assert service.snapshot_session(child_id) == child
