from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from coc_runner.application.session_continuity import (
    FOLLOW_UP_CHARACTER_SHEET_REFERENCE,
    FOLLOW_UP_RULE_REFERENCE,
    collect_follow_up_session_blockers,
)
from coc_runner.domain.models import SessionStatus, UpdateSessionLifecycleRequest, ViewerRole
from coc_runner.domain.scenario_examples import (
    blackout_clinic_payload,
    build_fog_harbor_bells_scenario,
    midnight_archive_payload,
)
from tests.helpers import make_participant


KEEPER_ID = "keeper-follow-up"
FULL_CONCLUSION_ID = "conclusion.fog_harbor_resolved"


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
    state = session.character_states["investigator-1"]
    state.current_hit_points = 7
    state.current_magic_points = 8
    state.current_sanity = 44
    state.current_luck = 31
    state.skill_baseline["手枪"] = 67
    state.skill_baseline["侦查"] = 66
    state.inventory = ["黄铜钥匙", "折叠相机"]
    state.status_effects = ["重伤"]
    state.temporary_conditions = ["脚踝扭伤"]
    state.heavy_wound_active = True
    state.private_notes = ["跨场私密治疗备注"]
    state.clue_ids = ["clue.fog_harbor.footprints"]
    state.secret_state_refs = ["secret.fog_harbor.keeper-only"]
    weapon = state.weapon_states["weapon.follow-up-pistol"]
    weapon.loaded_ammo = 3
    weapon.reserve_ammo = 9
    weapon.malfunctioned = True
    weapon.aimed_target_npc_id = "npc.fog_harbor.he"
    assert state.financial_state is not None
    state.financial_state.current_cash_cents = 1234
    state.financial_state.other_assets_cents = 45600
    state.last_updated_at = datetime.now(timezone.utc)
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
    assert json.dumps(service.snapshot_session(source_id), ensure_ascii=False, sort_keys=True) == source_serialized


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
    service.repository.save(
        parent,
        reason="test_parent_changed_after_follow_up_creation",
        expected_version=parent_version,
    )
    changed_parent = service.snapshot_session(source_id)
    duplicate_branch = client.post(
        f"/sessions/{source_id}/keeper/follow-up",
        json=_follow_up_payload(changed_parent),
    )
    assert duplicate_branch.status_code == 409
    assert "follow_up_session_already_exists" in duplicate_branch.text
    assert len(service.list_sessions()) == 2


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
    serialized = json.dumps(own_view, ensure_ascii=False)
    assert own_view["continuity"]["previous_session_id"] == source_id
    assert "林舟 的私人笔记" in serialized
    assert "许雾 的私人笔记" not in serialized
    assert "许雾 的私有线索" not in serialized
    assert '\"keeper_note\":' not in serialized
    assert "下一场仍需保留人物卡伤势与资源" not in serialized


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
    assert len(client.app.state.session_service.list_sessions()) == 2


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
