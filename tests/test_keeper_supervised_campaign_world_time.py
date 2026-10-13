from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from coc_runner.domain.models import (
    CampaignWorldMemory,
    StartCombatContextRequest,
    UpdateSessionLifecycleRequest,
)
from coc_runner.domain.scenario_examples import build_fog_harbor_bells_scenario
from tests.test_keeper_supervised_campaign_world_memory import (
    KEEPER_ID,
    _follow_up as _create_current_follow_up,
    _resolve,
    _start_source,
)


def _snapshot(client: TestClient, session_id: str) -> dict:
    return client.app.state.session_service.snapshot_session(session_id)


def _legacy_time_storage(client: TestClient, session_id: str) -> dict:
    """Simulate importing a pre-v2 follow-up; new creations now carry campaign time."""
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    version = session.state_version
    clock = session.canonical_state.world_time_state
    clock.clock_configured = False
    clock.game_day, clock.minute_of_day, clock.elapsed_minutes_total = 1, 0, 0
    clock.last_advance_minutes = 0
    clock.clock_last_changed_at = clock.last_advance_reason = None
    for state in session.character_states.values():
        state.wound_recovery_accounted_through_elapsed_minutes = None
        state.magic_point_recovery_accounted_through_elapsed_minutes = None
    session.continuity.carryover_policy = 'keeper-confirmed-character-sheet-carryover-v1'
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason='synthetic_legacy_time_import')
    return _snapshot(client, session_id)


def _follow_up(client: TestClient, source: dict) -> dict:
    child = _create_current_follow_up(client, source)
    return _legacy_time_storage(client, child['session_id'])


def _activate(client: TestClient, session_id: str) -> dict:
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    assert session is not None
    service.update_keeper_session_lifecycle(
        session_id,
        UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID,
            target_status="active",
            expected_state_version=session.state_version,
        ),
    )
    return _snapshot(client, session_id)


def _initialize_clock(
    client: TestClient,
    session_id: str,
    *,
    game_day: int = 2,
    hour: int = 23,
    minute: int = 45,
    reason: str = "夜间调查开始",
) -> dict:
    before = _snapshot(client, session_id)
    response = client.post(
        f"/sessions/{session_id}/keeper/world-time/initialize",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": before["state_version"],
            "game_day": game_day,
            "hour": hour,
            "minute": minute,
            "reason": reason,
            "time_position_confirmed": True,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _advance_clock(
    client: TestClient,
    session_id: str,
    *,
    expected_state_version: int,
    elapsed_minutes: int,
    reason: str,
) -> dict:
    response = client.post(
        f"/sessions/{session_id}/keeper/world-time/advance",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": expected_state_version,
            "elapsed_minutes": elapsed_minutes,
            "reason": reason,
            "elapsed_interval_confirmed": True,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _adopt_payload(
    snapshot: dict,
    *,
    source_session_id: str,
    operator_id: str = KEEPER_ID,
    confirmed: bool = True,
) -> dict:
    return {
        "operator_id": operator_id,
        "expected_state_version": snapshot["state_version"],
        "source_session_id": source_session_id,
        "reason": "沿用前案结案时间",
        "adoption_confirmed": confirmed,
    }


def _adopt(
    client: TestClient,
    session_id: str,
    *,
    source_session_id: str,
) -> dict:
    snapshot = _snapshot(client, session_id)
    response = client.post(
        f"/sessions/{session_id}/keeper/world-time/adopt-campaign",
        json=_adopt_payload(snapshot, source_session_id=source_session_id),
    )
    assert response.status_code == 201, response.text
    return response.json()


def _follow_up_scenario(*, suffix: str) -> dict:
    scenario = build_fog_harbor_bells_scenario().model_dump(mode="json")
    scenario["scenario_id"] = f"scenario.fog_harbor.{suffix}"
    scenario["title"] = f"雾港钟声：{suffix}"
    return scenario


def _start_follow_up_with_scenario(
    client: TestClient,
    source: dict,
    *,
    suffix: str,
) -> dict:
    response = client.post(
        f"/sessions/{source['session_id']}/keeper/follow-up",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": source["state_version"],
            "scenario": _follow_up_scenario(suffix=suffix),
            "carryover_confirmed": True,
        },
    )
    assert response.status_code == 201, response.text
    return _legacy_time_storage(client, response.json()["session_id"])


def _without_recovery_cursors(state: dict) -> dict:
    return {
        key: value
        for key, value in state.items()
        if key
        not in {
            "wound_recovery_accounted_through_elapsed_minutes",
            "magic_point_recovery_accounted_through_elapsed_minutes",
        }
    }


def _without_world_time(canonical_state: dict) -> dict:
    return {
        key: value
        for key, value in canonical_state.items()
        if key != "world_time_state"
    }


def test_legacy_configured_closing_time_requires_keeper_adoption_and_is_public_safe(
    client: TestClient,
) -> None:
    source_id = _start_source(client, participant_count=4)
    initialized = _initialize_clock(client, source_id)
    _advance_clock(
        client,
        source_id,
        expected_state_version=initialized["state_version"],
        elapsed_minutes=90,
        reason="夜间检索与返程",
    )
    source = _resolve(client, source_id)
    child = _follow_up(client, source)
    child_id = child["session_id"]

    memory = child["campaign_world_memory_history"][-1]
    assert memory["world_time_configured"] is True
    assert memory["final_world_day"] == 3
    assert memory["final_minute_of_day"] == 75
    assert memory["elapsed_minutes_total"] == 90
    assert memory["final_world_time_reason"] == "夜间检索与返程"
    assert "PDF p154" in memory["rules_reference"]
    assert "B8:N8" in memory["character_sheet_reference"]
    assert "T10:AA11" in memory["character_sheet_reference"]
    assert child["canonical_state"]["world_time_state"]["clock_configured"] is False
    assert all(
        state["wound_recovery_accounted_through_elapsed_minutes"] is None
        for state in child["character_states"].values()
    )
    assert all(
        state["magic_point_recovery_accounted_through_elapsed_minutes"] is None
        for state in child["character_states"].values()
    )

    active = _activate(client, child_id)
    keeper_page = client.get(f"/app/sessions/{child_id}/keeper")
    assert keeper_page.status_code == 200
    assert "沿用前案结案时间" in keeper_page.text
    assert "第 3 日 01:15" in keeper_page.text
    assert "只采纳结案时钟位置" in keeper_page.text
    assert "手动设置当前时间" in keeper_page.text
    assert "/keeper/world-time/adopt-campaign" in keeper_page.text

    before_character_states = {
        actor_id: _without_recovery_cursors(state)
        for actor_id, state in active["character_states"].items()
    }
    before_non_time_canonical = _without_world_time(active["canonical_state"])
    response = client.post(
        f"/sessions/{child_id}/keeper/world-time/adopt-campaign",
        json=_adopt_payload(active, source_session_id=source_id),
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    clock = payload["world_time_state"]
    assert clock["clock_configured"] is True
    assert clock["game_day"] == 3
    assert clock["minute_of_day"] == 75
    assert clock["elapsed_minutes_total"] == 0
    assert clock["last_advance_minutes"] == 0
    assert clock["last_advance_reason"] == "沿用前案结案时间"
    assert "本场恢复计时从 0 重新开始" in payload["message"]
    event_serialized = json.dumps(payload["authoritative_event"], ensure_ascii=False)
    assert source_id not in event_serialized
    assert payload["authoritative_event"]["structured_payload"] == {
        "control_type": "keeper_campaign_world_time_adopted",
        "reason": "沿用前案结案时间",
        "game_day": 3,
        "minute_of_day": 75,
        "elapsed_minutes_total": 0,
        "adopted_from_campaign_memory": True,
    }

    after = _snapshot(client, child_id)
    assert _without_world_time(after["canonical_state"]) == before_non_time_canonical
    assert {
        actor_id: _without_recovery_cursors(state)
        for actor_id, state in after["character_states"].items()
    } == before_character_states
    assert all(
        state["wound_recovery_accounted_through_elapsed_minutes"] == 0
        for state in after["character_states"].values()
    )
    assert all(
        state["magic_point_recovery_accounted_through_elapsed_minutes"] == 0
        for state in after["character_states"].values()
    )
    for index in range(1, 5):
        actor_id = f"investigator-{index}"
        view = client.get(
            f"/sessions/{child_id}/state",
            params={"viewer_id": actor_id, "viewer_role": "investigator"},
        )
        assert view.status_code == 200
        view_payload = view.json()
        assert view_payload["canonical_projection"]["world_time_state"][
            "minute_of_day"
        ] == 75
        assert view_payload["keeper_campaign_world_memory_history"] == []


def test_keeper_html_form_adopts_latest_campaign_time(client: TestClient) -> None:
    source_id = _start_source(client)
    _initialize_clock(client, source_id, game_day=7, hour=9, minute=20)
    child = _follow_up(client, _resolve(client, source_id))
    child_id = child["session_id"]
    active = _activate(client, child_id)

    response = client.post(
        f"/app/sessions/{child_id}/keeper/world-time/adopt-campaign",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(active["state_version"]),
            "source_session_id": source_id,
            "reason": "沿用前案清晨时间",
            "adoption_confirmed": "true",
        },
    )

    assert response.status_code == 200
    assert "Keeper 采纳前案结案时间为第 7 日 09:20" in response.text
    after = _snapshot(client, child_id)
    assert after["canonical_state"]["world_time_state"]["clock_configured"] is True
    assert after["canonical_state"]["world_time_state"]["game_day"] == 7
    assert after["canonical_state"]["world_time_state"]["minute_of_day"] == 560


def test_unconfigured_archive_does_not_offer_or_allow_time_adoption(
    client: TestClient,
) -> None:
    source_id = _start_source(client)
    child = _follow_up(client, _resolve(client, source_id))
    child_id = child["session_id"]
    memory = child["campaign_world_memory_history"][-1]
    assert memory["world_time_configured"] is False
    assert memory["final_world_time_reason"] is None

    active = _activate(client, child_id)
    keeper_page = client.get(f"/app/sessions/{child_id}/keeper")
    assert keeper_page.status_code == 200
    assert "最新前案未设置游戏内时钟" in keeper_page.text
    assert "世界时间：时钟未设置（未自动推断）" in keeper_page.text
    assert "/keeper/world-time/adopt-campaign" not in keeper_page.text

    before = _snapshot(client, child_id)
    response = client.post(
        f"/sessions/{child_id}/keeper/world-time/adopt-campaign",
        json=_adopt_payload(active, source_session_id=source_id),
    )
    assert response.status_code == 400
    assert "没有设置游戏内时钟" in json.dumps(
        response.json(), ensure_ascii=False
    )
    assert _snapshot(client, child_id) == before


def test_campaign_time_adoption_rejects_unauthorized_unconfirmed_and_stale_inputs(
    client: TestClient,
) -> None:
    source_id = _start_source(client)
    _initialize_clock(client, source_id, game_day=4, hour=6, minute=30)
    child = _follow_up(client, _resolve(client, source_id))
    child_id = child["session_id"]
    active = _activate(client, child_id)
    endpoint = f"/sessions/{child_id}/keeper/world-time/adopt-campaign"

    attempts = [
        (
            403,
            _adopt_payload(
                active,
                source_session_id=source_id,
                operator_id="investigator-1",
            ),
        ),
        (
            400,
            _adopt_payload(
                active,
                source_session_id=source_id,
                confirmed=False,
            ),
        ),
        (409, _adopt_payload(active, source_session_id="session-not-latest")),
        (
            409,
            {
                **_adopt_payload(active, source_session_id=source_id),
                "expected_state_version": active["state_version"] - 1,
            },
        ),
    ]
    for expected_status, request_payload in attempts:
        before = _snapshot(client, child_id)
        response = client.post(endpoint, json=request_payload)
        assert response.status_code == expected_status, response.text
        assert _snapshot(client, child_id) == before

    adopted = client.post(
        endpoint,
        json=_adopt_payload(active, source_session_id=source_id),
    )
    assert adopted.status_code == 201, adopted.text
    after_adoption = _snapshot(client, child_id)
    duplicate = client.post(
        endpoint,
        json=_adopt_payload(after_adoption, source_session_id=source_id),
    )
    assert duplicate.status_code == 400
    assert _snapshot(client, child_id) == after_adoption


def test_campaign_time_adoption_is_blocked_during_active_combat(
    client: TestClient,
) -> None:
    source_id = _start_source(client)
    _initialize_clock(client, source_id)
    child = _follow_up(client, _resolve(client, source_id))
    child_id = child["session_id"]
    _activate(client, child_id)
    service = client.app.state.session_service
    combat = service.start_combat_context(
        child_id,
        StartCombatContextRequest(operator_id=KEEPER_ID),
    )
    before = _snapshot(client, child_id)

    response = client.post(
        f"/sessions/{child_id}/keeper/world-time/adopt-campaign",
        json={
            **_adopt_payload(before, source_session_id=source_id),
            "expected_state_version": combat.state_version,
        },
    )
    assert response.status_code == 400
    assert "战斗尚未结束" in json.dumps(response.json(), ensure_ascii=False)
    assert _snapshot(client, child_id) == before


def test_three_session_chain_adopts_only_latest_exact_closing_time(
    client: TestClient,
) -> None:
    first_id = _start_source(client)
    initialized = _initialize_clock(client, first_id, game_day=5, hour=21, minute=0)
    _advance_clock(
        client,
        first_id,
        expected_state_version=initialized["state_version"],
        elapsed_minutes=60,
        reason="第一案收束",
    )
    first = _resolve(client, first_id)
    second = _start_follow_up_with_scenario(client, first, suffix="第二案")
    second_id = second["session_id"]
    _activate(client, second_id)
    adopted_second = _adopt(
        client,
        second_id,
        source_session_id=first_id,
    )
    _advance_clock(
        client,
        second_id,
        expected_state_version=adopted_second["state_version"],
        elapsed_minutes=75,
        reason="第二案收束",
    )
    second = _resolve(client, second_id)

    third = _start_follow_up_with_scenario(client, second, suffix="第三案")
    third_id = third["session_id"]
    assert len(third["campaign_world_memory_history"]) == 2
    latest = third["campaign_world_memory_history"][-1]
    assert latest["source_session_id"] == second_id
    assert latest["world_time_configured"] is True
    assert latest["final_world_day"] == 5
    assert latest["final_minute_of_day"] == 23 * 60 + 15
    assert latest["elapsed_minutes_total"] == 75
    assert latest["final_world_time_reason"] == "第二案收束"

    active_third = _activate(client, third_id)
    stale = client.post(
        f"/sessions/{third_id}/keeper/world-time/adopt-campaign",
        json=_adopt_payload(active_third, source_session_id=first_id),
    )
    assert stale.status_code == 409
    adopted_third = _adopt(
        client,
        third_id,
        source_session_id=second_id,
    )
    assert adopted_third["world_time_state"]["game_day"] == 5
    assert adopted_third["world_time_state"]["minute_of_day"] == 23 * 60 + 15
    assert adopted_third["world_time_state"]["elapsed_minutes_total"] == 0


def test_legacy_campaign_memory_defaults_to_non_adoptable_clock() -> None:
    now = datetime.now(timezone.utc)
    memory = CampaignWorldMemory.model_validate(
        {
            "source_session_id": "session-legacy-clock",
            "campaign_sequence_number": 1,
            "scenario_id": "scenario.legacy",
            "scenario_title": "旧存档",
            "conclusion_title": "旧案结案",
            "outcome": "resolved",
            "final_scene_title": "旧地点",
            "final_world_day": 8,
            "final_minute_of_day": 600,
            "elapsed_minutes_total": 120,
            "resolved_at": now,
            "confirmed_by_operator_id": "keeper-legacy",
            "archived_at": now,
            "archive_policy": "legacy-archive",
            "rules_reference": "legacy rules reference",
            "character_sheet_reference": "legacy sheet reference",
        }
    )

    assert memory.world_time_configured is False
    assert memory.final_world_time_reason is None
