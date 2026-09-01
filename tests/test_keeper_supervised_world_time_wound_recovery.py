from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import coc_runner.application.session_service as session_service_module
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.dice import AttackDefenseMode
from coc_runner.domain.models import (
    InvestigatorNpcDefenseRequest,
    KeeperWoundRecoveryRequest,
    LanguagePreference,
)
from coc_runner.domain.recovery import RecoveryRestQuality
from tests.helpers import make_participant, make_scenario
from tests.test_keeper_supervised_campaign_world_memory import (
    KEEPER_ID as CAMPAIGN_KEEPER_ID,
    _follow_up,
    _resolve,
    _start_source,
)
from tests.test_keeper_supervised_campaign_world_time import (
    _activate,
    _adopt,
    _advance_clock as _advance_campaign_clock,
    _initialize_clock as _initialize_campaign_clock,
)
from tests.test_keeper_supervised_npc_combat import (
    NPC_ID,
    _declare_attack,
    _reveal_npc,
    _start_active_session as _start_npc_combat_session,
    _start_combat,
    _use_rolls,
)
from tests.test_keeper_supervised_wound_recovery import _scripted_roller
from tests.test_session_import import KEEPER_ID, _get_snapshot


def _start_session(client: TestClient, *, participant_count: int = 4) -> str:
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


def _initialize_clock(client: TestClient, session_id: str) -> dict:
    snapshot = _get_snapshot(client, session_id)
    response = client.post(
        f"/sessions/{session_id}/keeper/world-time/initialize",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": snapshot["state_version"],
            "game_day": 1,
            "hour": 8,
            "minute": 0,
            "reason": "开场时间",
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
) -> dict:
    response = client.post(
        f"/sessions/{session_id}/keeper/world-time/advance",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": expected_state_version,
            "elapsed_minutes": elapsed_minutes,
            "reason": "休养与调查",
            "elapsed_interval_confirmed": True,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _apply_hp_loss(
    client: TestClient,
    session_id: str,
    *,
    operator_id: str,
    hp_delta: int,
) -> dict:
    response = client.post(
        f"/sessions/{session_id}/manual-action",
        json={
            "operator_id": operator_id,
            "actor_id": "investigator-1",
            "actor_type": "investigator",
            "action_text": "Keeper 记录已确认的伤害。",
            "visibility_scope": "investigator_private",
            "visible_to": ["investigator-1"],
            "effects": {
                "character_stat_effects": [
                    {"actor_id": "investigator-1", "hp_delta": hp_delta}
                ]
            },
        },
    )
    assert response.status_code == 202, response.text
    return client.app.state.session_service.snapshot_session(session_id)


def test_regular_recovery_uses_only_complete_days_after_the_injury(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    initialized = _initialize_clock(client, session_id)
    before_injury = _advance_clock(
        client,
        session_id,
        expected_state_version=initialized["state_version"],
        elapsed_minutes=12 * 60,
    )
    injured = _apply_hp_loss(
        client,
        session_id,
        operator_id=KEEPER_ID,
        hp_delta=-3,
    )
    target = injured["character_states"]["investigator-1"]
    assert target["wound_recovery_accounted_through_elapsed_minutes"] == 720

    almost_one_day = _advance_clock(
        client,
        session_id,
        expected_state_version=injured["state_version"],
        elapsed_minutes=1439,
    )
    before_failed_recovery = _get_snapshot(client, session_id)
    service = client.app.state.session_service
    with pytest.raises(ValueError, match="0 个尚未结算的完整日"):
        service.record_keeper_wound_recovery(
            session_id,
            "investigator-1",
            KeeperWoundRecoveryRequest(
                operator_id=KEEPER_ID,
                expected_state_version=almost_one_day["state_version"],
                elapsed_days=1,
                elapsed_interval_confirmed=True,
                use_world_clock=True,
            ),
        )
    assert _get_snapshot(client, session_id) == before_failed_recovery

    one_complete_day = _advance_clock(
        client,
        session_id,
        expected_state_version=almost_one_day["state_version"],
        elapsed_minutes=1,
    )
    for path in (
        f"/app/sessions/{session_id}/keeper",
        f"/playtest/sessions/{session_id}/keeper",
    ):
        page = client.get(path)
        assert page.status_code == 200
        assert "时钟中有 1 个尚未结算的完整日" in page.text
        assert 'name="use_world_clock" value="true"' in page.text
        assert 'name="elapsed_days" value="1" min="1" max="1"' in page.text

    with pytest.raises(ValueError, match="必须使用尚未结算的时钟时间"):
        service.record_keeper_wound_recovery(
            session_id,
            "investigator-1",
            KeeperWoundRecoveryRequest(
                operator_id=KEEPER_ID,
                expected_state_version=one_complete_day["state_version"],
                elapsed_days=1,
                elapsed_interval_confirmed=True,
                use_world_clock=False,
            ),
        )

    before_recovery = _get_snapshot(client, session_id)
    recovered = service.record_keeper_wound_recovery(
        session_id,
        "investigator-1",
        KeeperWoundRecoveryRequest(
            operator_id=KEEPER_ID,
            expected_state_version=one_complete_day["state_version"],
            elapsed_days=1,
            elapsed_interval_confirmed=True,
            use_world_clock=True,
        ),
    )
    assert recovered.recovery.world_clock_bound is True
    assert recovered.recovery.world_time_accounted_from_elapsed_minute == 720
    assert recovered.recovery.world_time_accounted_through_elapsed_minute == 2160
    assert recovered.recovery.hp_recovered == 1
    assert "PDF p104" in recovered.recovery.rules_reference
    assert "B125:L129" in recovered.recovery.character_sheet_reference
    after_recovery = _get_snapshot(client, session_id)
    assert (
        after_recovery["character_states"]["investigator-1"][
            "wound_recovery_accounted_through_elapsed_minutes"
        ]
        == 2160
    )
    for index in range(2, 5):
        actor_id = f"investigator-{index}"
        assert (
            after_recovery["character_states"][actor_id]
            == before_recovery["character_states"][actor_id]
        )

    with pytest.raises(ValueError, match="0 个尚未结算的完整日"):
        service.record_keeper_wound_recovery(
            session_id,
            "investigator-1",
            KeeperWoundRecoveryRequest(
                operator_id=KEEPER_ID,
                expected_state_version=recovered.state_version,
                elapsed_days=1,
                elapsed_interval_confirmed=True,
                use_world_clock=True,
            ),
        )

    target_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-1"},
    ).json()
    peer_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-2"},
    ).json()
    assert recovered.message in [event["text"] for event in target_view["visible_events"]]
    assert recovered.message not in [event["text"] for event in peer_view["visible_events"]]


def test_failed_major_wound_week_consumes_exactly_one_clock_week(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    initialized = _initialize_clock(client, session_id)
    service = client.app.state.session_service
    session = service._load_session(session_id, language=LanguagePreference.ZH_CN)
    expected_version = session.state_version
    state = session.character_states["investigator-1"]
    state.current_hit_points = 4
    state.heavy_wound_active = True
    state.wound_recovery_accounted_through_elapsed_minutes = 0
    service._sync_wound_condition_labels(state)
    session.state_version += 1
    service.repository.save(
        session,
        reason="test_clock_bound_major_wound_fixture",
        expected_version=expected_version,
    )
    injured = _get_snapshot(client, session_id)
    assert injured["state_version"] == initialized["state_version"] + 1

    almost_week = _advance_clock(
        client,
        session_id,
        expected_state_version=injured["state_version"],
        elapsed_minutes=7 * 24 * 60 - 1,
    )
    with pytest.raises(ValueError, match="只有 6 个尚未结算的完整日"):
        service.record_keeper_wound_recovery(
            session_id,
            "investigator-1",
            KeeperWoundRecoveryRequest(
                operator_id=KEEPER_ID,
                expected_state_version=almost_week["state_version"],
                elapsed_days=7,
                rest_quality=RecoveryRestQuality.STANDARD,
                elapsed_interval_confirmed=True,
                use_world_clock=True,
            ),
        )

    full_week = _advance_clock(
        client,
        session_id,
        expected_state_version=almost_week["state_version"],
        elapsed_minutes=1,
    )
    captured: list[tuple[int, int, int]] = []
    service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=_scripted_roller([90], captured)
    )
    failed = service.record_keeper_wound_recovery(
        session_id,
        "investigator-1",
        KeeperWoundRecoveryRequest(
            operator_id=KEEPER_ID,
            expected_state_version=full_week["state_version"],
            elapsed_days=7,
            rest_quality=RecoveryRestQuality.STANDARD,
            elapsed_interval_confirmed=True,
            use_world_clock=True,
        ),
    )
    assert captured == [(55, 0, 0)]
    assert failed.recovery.hp_recovered == 0
    assert failed.recovery.heavy_wound_after is True
    assert failed.recovery.world_time_accounted_from_elapsed_minute == 0
    assert failed.recovery.world_time_accounted_through_elapsed_minute == 10080

    with pytest.raises(ValueError, match="0 个尚未结算的完整日"):
        service.record_keeper_wound_recovery(
            session_id,
            "investigator-1",
            KeeperWoundRecoveryRequest(
                operator_id=KEEPER_ID,
                expected_state_version=failed.state_version,
                elapsed_days=7,
                elapsed_interval_confirmed=True,
                use_world_clock=True,
            ),
        )


def test_npc_combat_damage_anchors_recovery_after_preinjury_time(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_npc_combat_session(client)
    initialized = _initialize_clock(client, session_id)
    advanced = _advance_clock(
        client,
        session_id,
        expected_state_version=initialized["state_version"],
        elapsed_minutes=2 * 24 * 60,
    )
    _reveal_npc(client, session_id)
    _start_combat(client, session_id, starting_actor_id=NPC_ID)
    pending_version = _declare_attack(client, session_id, "investigator-1")
    _use_rolls(client, 40, 80)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 2,
    )

    response = client.app.state.session_service.resolve_investigator_npc_defense(
        session_id,
        InvestigatorNpcDefenseRequest(
            actor_id="investigator-1",
            defense_mode=AttackDefenseMode.DODGE,
            expected_state_version=pending_version,
        ),
    )

    assert response.final_damage == 2
    target = _get_snapshot(client, session_id)["character_states"]["investigator-1"]
    assert target["current_hit_points"] == 9
    assert target["wound_recovery_accounted_through_elapsed_minutes"] == 2880
    assert advanced["world_time_state"]["elapsed_minutes_total"] == 2880


def test_follow_up_adopts_clock_and_starts_a_fresh_recovery_cursor(
    client: TestClient,
) -> None:
    source_id = _start_source(client, participant_count=2)
    initialized = _initialize_campaign_clock(
        client,
        source_id,
        game_day=3,
        hour=9,
        minute=0,
    )
    _advance_campaign_clock(
        client,
        source_id,
        expected_state_version=initialized["state_version"],
        elapsed_minutes=12 * 60,
        reason="白天调查",
    )
    source_after_injury = _apply_hp_loss(
        client,
        source_id,
        operator_id=CAMPAIGN_KEEPER_ID,
        hp_delta=-2,
    )
    assert (
        source_after_injury["character_states"]["investigator-1"][
            "wound_recovery_accounted_through_elapsed_minutes"
        ]
        == 720
    )

    child = _follow_up(client, _resolve(client, source_id))
    child_id = child["session_id"]
    assert child["character_states"]["investigator-1"]["current_hit_points"] == (
        source_after_injury["character_states"]["investigator-1"]["current_hit_points"]
    )
    active = _activate(client, child_id)
    adopted = _adopt(client, child_id, source_session_id=source_id)
    after_adoption = client.app.state.session_service.snapshot_session(child_id)
    assert adopted["world_time_state"]["elapsed_minutes_total"] == 0
    assert (
        after_adoption["character_states"]["investigator-1"][
            "wound_recovery_accounted_through_elapsed_minutes"
        ]
        == 0
    )

    advanced = _advance_campaign_clock(
        client,
        child_id,
        expected_state_version=adopted["state_version"],
        elapsed_minutes=24 * 60,
        reason="前案后休养一日",
    )
    recovered = client.app.state.session_service.record_keeper_wound_recovery(
        child_id,
        "investigator-1",
        KeeperWoundRecoveryRequest(
            operator_id=CAMPAIGN_KEEPER_ID,
            expected_state_version=advanced["state_version"],
            elapsed_days=1,
            elapsed_interval_confirmed=True,
            use_world_clock=True,
        ),
    )
    assert recovered.recovery.world_time_accounted_from_elapsed_minute == 0
    assert recovered.recovery.world_time_accounted_through_elapsed_minute == 1440
    assert recovered.recovery.hp_recovered == 1
    assert active["canonical_state"]["world_time_state"]["clock_configured"] is False
