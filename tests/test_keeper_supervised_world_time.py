from __future__ import annotations

import json
import re

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.models import LanguagePreference, StartCombatContextRequest
from coc_runner.domain.world_time import (
    MAX_KEEPER_TIME_ADVANCE_MINUTES,
    format_elapsed_minutes,
    format_world_time,
    resolve_world_time_advance,
    validate_world_time_position,
)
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
    assert response.status_code == 201
    session_id = response.json()["session_id"]
    activated = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activated.status_code == 200
    return session_id


def _set_magic_points(
    client: TestClient,
    session_id: str,
    *,
    current_magic_points: int,
    actor_id: str = "investigator-1",
) -> int:
    service = client.app.state.session_service
    session = service._load_session(session_id, language=LanguagePreference.ZH_CN)
    expected_version = session.state_version
    session.character_states[actor_id].current_magic_points = current_magic_points
    session.state_version += 1
    service.repository.save(
        session,
        reason="test_world_time_magic_point_fixture",
        expected_version=expected_version,
    )
    return session.state_version


def _initialize_clock(
    client: TestClient,
    session_id: str,
    *,
    expected_state_version: int,
    game_day: int = 1,
    hour: int = 8,
    minute: int = 0,
    reason: str = "开场时间",
) -> dict:
    response = client.post(
        f"/sessions/{session_id}/keeper/world-time/initialize",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": expected_state_version,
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
    reason: str = "调查与移动",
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


def _view(
    client: TestClient,
    session_id: str,
    *,
    viewer_role: str,
    viewer_id: str,
) -> dict:
    response = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": viewer_role, "viewer_id": viewer_id},
    )
    assert response.status_code == 200
    return response.json()


def _runtime_stats(state: dict) -> dict:
    keys = (
        "current_hit_points",
        "current_magic_points",
        "current_sanity",
        "current_luck",
        "status_effects",
        "temporary_conditions",
        "pending_damage_context",
    )
    return {key: state.get(key) for key in keys}


def test_world_time_rule_crosses_midnight_and_formats_both_locales() -> None:
    minute_of_day = validate_world_time_position(game_day=2, hour=23, minute=30)
    resolution = resolve_world_time_advance(
        game_day=2,
        minute_of_day=minute_of_day,
        elapsed_minutes_total=45,
        elapsed_minutes=150,
    )

    assert resolution.game_day_after == 3
    assert resolution.minute_of_day_after == 120
    assert resolution.elapsed_minutes_total_after == 195
    assert format_world_time(game_day=3, minute_of_day=120) == "第 3 日 02:00"
    assert (
        format_world_time(game_day=3, minute_of_day=120, zh_cn=False)
        == "Day 3 02:00"
    )
    assert format_elapsed_minutes(150) == "2 小时 30 分钟"
    assert format_elapsed_minutes(150, zh_cn=False) == "2h 30m"

    with pytest.raises(ValueError, match="elapsed_minutes"):
        resolve_world_time_advance(
            game_day=1,
            minute_of_day=0,
            elapsed_minutes_total=0,
            elapsed_minutes=MAX_KEEPER_TIME_ADVANCE_MINUTES + 1,
        )


def test_modern_time_form_requires_duration_and_does_not_add_a_default_hour(client: TestClient) -> None:
    sid = _start_session(client, participant_count=2)
    before = _get_snapshot(client, sid)
    _initialize_clock(client, sid, expected_state_version=before["state_version"], hour=18)
    page = client.get(f"/app/sessions/{sid}/keeper")
    match = re.search(r'<form[^>]*action="[^"]*/world-time/advance".*?</form>', page.text, re.S)
    assert match is not None
    defaults = dict(re.findall(r'name="([^"]+)" value="([^"]*)"', match.group()))
    assert defaults["elapsed_hours"] == defaults["elapsed_minutes_remainder"] == "0"
    assert "默认不预填经过时长" in page.text
    defaults["elapsed_interval_confirmed"] = "true"
    before = _get_snapshot(client, sid)
    zero = client.post(f"/app/sessions/{sid}/keeper/world-time/advance", data=defaults)
    assert zero.status_code in {400, 422}
    assert _get_snapshot(client, sid) == before
    submitted = {**defaults, "elapsed_minutes_remainder": "35", "reason": "核对记录经过三十五分钟"}
    result = client.post(f"/app/sessions/{sid}/keeper/world-time/advance", data=submitted,
                         follow_redirects=False)
    assert result.status_code == 303
    after = _get_snapshot(client, sid)
    clock = after["canonical_state"]["world_time_state"]
    assert clock["minute_of_day"] == 18 * 60 + 35
    assert clock["last_advance_minutes"] == clock["elapsed_minutes_total"] == 35
    assert after["character_states"] == before["character_states"]
    saved = _get_snapshot(client, sid)
    assert client.get(result.headers["location"]).status_code == 200
    assert _get_snapshot(client, sid) == saved
    assert client.post(f"/app/sessions/{sid}/keeper/world-time/advance", data=submitted).status_code == 409
    assert _get_snapshot(client, sid) == saved


def test_keeper_initializes_and_advances_public_clock_without_implicit_effects(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    before = _get_snapshot(client, session_id)
    before_stats = {
        actor_id: _runtime_stats(state)
        for actor_id, state in before["character_states"].items()
    }
    initialized = _initialize_clock(
        client,
        session_id,
        expected_state_version=before["state_version"],
        game_day=2,
        hour=23,
        minute=30,
        reason="抵达旅店",
    )

    initialized_clock = initialized["world_time_state"]
    assert initialized_clock["clock_configured"] is True
    assert initialized_clock["game_day"] == 2
    assert initialized_clock["minute_of_day"] == 23 * 60 + 30
    assert initialized_clock["elapsed_minutes_total"] == 0
    assert initialized_clock["clock_last_changed_at"] is not None
    assert (
        initialized_clock["last_advanced_at"]
        == before["canonical_state"]["world_time_state"]["last_advanced_at"]
    )
    assert initialized["authoritative_event"]["visibility_scope"] == "public"
    assert (
        initialized["authoritative_event"]["structured_payload"]["control_type"]
        == "keeper_world_time_initialized"
    )
    after_initialize = _get_snapshot(client, session_id)
    for actor_id, state in after_initialize["character_states"].items():
        assert _runtime_stats(state) == before_stats[actor_id]
        assert state["wound_recovery_accounted_through_elapsed_minutes"] == 0
        assert state["magic_point_recovery_accounted_through_elapsed_minutes"] == 0

    advanced = _advance_clock(
        client,
        session_id,
        expected_state_version=initialized["state_version"],
        elapsed_minutes=150,
        reason="核对账簿后休息",
    )
    advanced_clock = advanced["world_time_state"]
    assert advanced_clock["game_day"] == 3
    assert advanced_clock["minute_of_day"] == 120
    assert advanced_clock["elapsed_minutes_total"] == 150
    assert advanced_clock["last_advance_minutes"] == 150
    assert (
        advanced_clock["last_advanced_at"]
        == before["canonical_state"]["world_time_state"]["last_advanced_at"]
    )
    assert "第 2 日 23:30" in advanced["message"]
    assert "第 3 日 02:00" in advanced["message"]

    after_advance = _get_snapshot(client, session_id)
    assert after_advance["current_scene"] == after_initialize["current_scene"]
    for actor_id, state in after_advance["character_states"].items():
        assert _runtime_stats(state) == before_stats[actor_id]
        assert state["wound_recovery_accounted_through_elapsed_minutes"] == 0
        assert state["magic_point_recovery_accounted_through_elapsed_minutes"] == 0

    for viewer_role, viewer_id in (
        ("keeper", KEEPER_ID),
        ("investigator", "investigator-1"),
        ("investigator", "investigator-2"),
        ("investigator", "investigator-3"),
    ):
        view = _view(
            client,
            session_id,
            viewer_role=viewer_role,
            viewer_id=viewer_id,
        )
        world_time = view["canonical_projection"]["world_time_state"]
        assert world_time["game_day"] == 3
        assert world_time["minute_of_day"] == 120
        assert world_time["elapsed_minutes_total"] == 150

    service = client.app.state.session_service
    context_pack = service.build_keeper_context_pack(session_id)
    compressed = service.build_keeper_compressed_context_from_context_pack(context_pack)
    assert context_pack.identity.in_game_time == "第 3 日 02:00"
    assert compressed.in_game_time == "第 3 日 02:00"


def test_world_time_requires_keeper_confirmation_version_and_safe_interval(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    before = _get_snapshot(client, session_id)
    initialize_url = f"/sessions/{session_id}/keeper/world-time/initialize"

    unauthorized = client.post(
        initialize_url,
        json={
            "operator_id": "investigator-1",
            "expected_state_version": before["state_version"],
            "game_day": 1,
            "hour": 8,
            "minute": 0,
            "reason": "越权设置",
            "time_position_confirmed": True,
        },
    )
    assert unauthorized.status_code == 403
    assert _get_snapshot(client, session_id) == before

    unconfirmed = client.post(
        initialize_url,
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": before["state_version"],
            "game_day": 1,
            "hour": 8,
            "minute": 0,
            "reason": "未确认设置",
            "time_position_confirmed": False,
        },
    )
    assert unconfirmed.status_code == 400
    assert "明确确认" in json.dumps(unconfirmed.json(), ensure_ascii=False)
    assert _get_snapshot(client, session_id) == before

    initialized = _initialize_clock(
        client,
        session_id,
        expected_state_version=before["state_version"],
    )
    initialized_snapshot = _get_snapshot(client, session_id)
    duplicate = client.post(
        initialize_url,
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": initialized["state_version"],
            "game_day": 2,
            "hour": 9,
            "minute": 0,
            "reason": "重复设置",
            "time_position_confirmed": True,
        },
    )
    assert duplicate.status_code == 400
    assert "回滚" in json.dumps(duplicate.json(), ensure_ascii=False)
    assert _get_snapshot(client, session_id) == initialized_snapshot

    stale = client.post(
        f"/sessions/{session_id}/keeper/world-time/advance",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": before["state_version"],
            "elapsed_minutes": 60,
            "reason": "陈旧页面",
            "elapsed_interval_confirmed": True,
        },
    )
    assert stale.status_code == 409
    assert _get_snapshot(client, session_id) == initialized_snapshot

    combat = client.app.state.session_service.start_combat_context(
        session_id,
        StartCombatContextRequest(operator_id=KEEPER_ID),
    )
    combat_snapshot = _get_snapshot(client, session_id)
    blocked = client.post(
        f"/sessions/{session_id}/keeper/world-time/advance",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": combat.state_version,
            "elapsed_minutes": 10,
            "reason": "战斗中推进",
            "elapsed_interval_confirmed": True,
        },
    )
    assert blocked.status_code == 400
    assert "战斗尚未结束" in json.dumps(blocked.json(), ensure_ascii=False)
    assert _get_snapshot(client, session_id) == combat_snapshot


def test_clock_bound_mp_recovery_consumes_each_full_hour_once(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    version = _set_magic_points(client, session_id, current_magic_points=4)
    before_clock = _get_snapshot(client, session_id)
    premature_clock_recovery = client.post(
        f"/sessions/{session_id}/keeper/investigators/investigator-1/"
        "magic-point-recovery",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": version,
            "elapsed_hours": 1,
            "elapsed_interval_confirmed": True,
            "use_world_clock": True,
        },
    )
    assert premature_clock_recovery.status_code == 400
    assert "时钟尚未设置" in json.dumps(
        premature_clock_recovery.json(),
        ensure_ascii=False,
    )
    assert _get_snapshot(client, session_id) == before_clock

    initialized = _initialize_clock(
        client,
        session_id,
        expected_state_version=version,
        hour=22,
        minute=30,
    )
    advanced = _advance_clock(
        client,
        session_id,
        expected_state_version=initialized["state_version"],
        elapsed_minutes=190,
    )
    before_recovery = _get_snapshot(client, session_id)
    recovery_url = (
        f"/sessions/{session_id}/keeper/investigators/investigator-1/"
        "magic-point-recovery"
    )

    manual_interval = client.post(
        recovery_url,
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": advanced["state_version"],
            "elapsed_hours": 3,
            "elapsed_interval_confirmed": True,
            "use_world_clock": False,
        },
    )
    assert manual_interval.status_code == 400
    assert "必须使用" in json.dumps(manual_interval.json(), ensure_ascii=False)
    assert _get_snapshot(client, session_id) == before_recovery

    recovered = client.post(
        recovery_url,
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": advanced["state_version"],
            "elapsed_hours": 3,
            "elapsed_interval_confirmed": True,
            "use_world_clock": True,
        },
    )
    assert recovered.status_code == 201, recovered.text
    recovery = recovered.json()["recovery"]
    assert recovery["mp_before"] == 4
    assert recovery["mp_after"] == 7
    assert recovery["world_clock_bound"] is True
    assert recovery["world_time_accounted_from_elapsed_minute"] == 0
    assert recovery["world_time_accounted_through_elapsed_minute"] == 180
    after_recovery = _get_snapshot(client, session_id)
    for actor_id in ("investigator-2", "investigator-3"):
        assert (
            after_recovery["character_states"][actor_id]
            == before_recovery["character_states"][actor_id]
        )

    duplicate = client.post(
        recovery_url,
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": recovered.json()["state_version"],
            "elapsed_hours": 1,
            "elapsed_interval_confirmed": True,
            "use_world_clock": True,
        },
    )
    assert duplicate.status_code == 400
    assert "0 个尚未结算" in json.dumps(duplicate.json(), ensure_ascii=False)
    assert _get_snapshot(client, session_id) == after_recovery

    advanced_again = _advance_clock(
        client,
        session_id,
        expected_state_version=recovered.json()["state_version"],
        elapsed_minutes=50,
    )
    recovered_again = client.post(
        recovery_url,
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": advanced_again["state_version"],
            "elapsed_hours": 1,
            "elapsed_interval_confirmed": True,
            "use_world_clock": True,
        },
    )
    assert recovered_again.status_code == 201
    second = recovered_again.json()["recovery"]
    assert second["mp_before"] == 7
    assert second["mp_after"] == 8
    assert second["world_time_accounted_from_elapsed_minute"] == 180
    assert second["world_time_accounted_through_elapsed_minute"] == 240

    target_view = json.dumps(
        _view(
            client,
            session_id,
            viewer_role="investigator",
            viewer_id="investigator-1",
        ),
        ensure_ascii=False,
    )
    assert recovered_again.json()["message"] in target_view
    for actor_id in ("investigator-2", "investigator-3"):
        peer_view = json.dumps(
            _view(
                client,
                session_id,
                viewer_role="investigator",
                viewer_id=actor_id,
            ),
            ensure_ascii=False,
        )
        assert recovered_again.json()["message"] not in peer_view


def test_mp_mutation_resets_recovery_anchor_to_current_game_time(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    initial = _get_snapshot(client, session_id)
    initialized = _initialize_clock(
        client,
        session_id,
        expected_state_version=initial["state_version"],
    )
    advanced = _advance_clock(
        client,
        session_id,
        expected_state_version=initialized["state_version"],
        elapsed_minutes=120,
    )

    spent = client.post(
        f"/sessions/{session_id}/manual-action",
        json={
            "operator_id": KEEPER_ID,
            "actor_id": "investigator-1",
            "actor_type": "investigator",
            "action_text": "Keeper 记录施法消耗 1 MP。",
            "visibility_scope": "investigator_private",
            "visible_to": ["investigator-1"],
            "effects": {
                "character_stat_effects": [
                    {"actor_id": "investigator-1", "mp_delta": -1}
                ]
            },
        },
    )
    assert spent.status_code == 202, spent.text
    after_spend = _get_snapshot(client, session_id)
    target_state = after_spend["character_states"]["investigator-1"]
    assert target_state["magic_point_recovery_accounted_through_elapsed_minutes"] == 120

    advanced_again = _advance_clock(
        client,
        session_id,
        expected_state_version=after_spend["state_version"],
        elapsed_minutes=60,
    )
    recovered = client.post(
        f"/sessions/{session_id}/keeper/investigators/investigator-1/"
        "magic-point-recovery",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": advanced_again["state_version"],
            "elapsed_hours": 1,
            "elapsed_interval_confirmed": True,
            "use_world_clock": True,
        },
    )
    assert recovered.status_code == 201, recovered.text
    record = recovered.json()["recovery"]
    assert record["world_time_accounted_from_elapsed_minute"] == 120
    assert record["world_time_accounted_through_elapsed_minute"] == 180


def test_rollback_restores_clock_recovery_anchor_and_magic_points(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    version = _set_magic_points(client, session_id, current_magic_points=4)
    initialized = _initialize_clock(
        client,
        session_id,
        expected_state_version=version,
        game_day=4,
        hour=6,
    )
    target_version = initialized["state_version"]
    advanced = _advance_clock(
        client,
        session_id,
        expected_state_version=target_version,
        elapsed_minutes=180,
    )
    recovered = client.post(
        f"/sessions/{session_id}/keeper/investigators/investigator-1/"
        "magic-point-recovery",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": advanced["state_version"],
            "elapsed_hours": 2,
            "elapsed_interval_confirmed": True,
            "use_world_clock": True,
        },
    )
    assert recovered.status_code == 201

    rollback = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": target_version},
    )
    assert rollback.status_code == 200
    restored = _get_snapshot(client, session_id)
    world_time = restored["canonical_state"]["world_time_state"]
    target_state = restored["character_states"]["investigator-1"]
    assert world_time["clock_configured"] is True
    assert world_time["game_day"] == 4
    assert world_time["minute_of_day"] == 6 * 60
    assert world_time["elapsed_minutes_total"] == 0
    assert target_state["current_magic_points"] == 4
    assert target_state["magic_point_recovery_history"] == []
    assert target_state["magic_point_recovery_accounted_through_elapsed_minutes"] == 0


def test_main_and_legacy_keeper_workspaces_show_clock_and_safe_public_reason(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    version = _set_magic_points(client, session_id, current_magic_points=4)
    for path in (
        f"/app/sessions/{session_id}/keeper",
        f"/playtest/sessions/{session_id}/keeper",
    ):
        page = client.get(path)
        assert page.status_code == 200
        assert "游戏内时钟" in page.text
        assert "尚未设置" in page.text
        assert "设置游戏内时钟" in page.text
        assert "公开场景说明（会展示给全桌）" in page.text
        assert "请勿填写 Keeper-only 真相" in page.text

    hostile_reason = '抵达旅店 <img src=x onerror="alert(1)">'
    initialized = client.post(
        f"/app/sessions/{session_id}/keeper/world-time/initialize",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": version,
            "game_day": 2,
            "hour": 23,
            "minute": 30,
            "reason": hostile_reason,
            "time_position_confirmed": "true",
        },
    )
    assert initialized.status_code == 200
    assert "第 2 日 23:30" in initialized.text
    assert "&lt;img" in initialized.text
    assert '<img src=x onerror="alert(1)">' not in initialized.text

    snapshot = _get_snapshot(client, session_id)
    advanced = client.post(
        f"/playtest/sessions/{session_id}/keeper/world-time/advance",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": snapshot["state_version"],
            "elapsed_hours": 2,
            "elapsed_minutes_remainder": 30,
            "reason": "查账与休息",
            "elapsed_interval_confirmed": "true",
        },
    )
    assert advanced.status_code == 200
    assert "第 3 日 02:00" in advanced.text

    for path in (
        f"/app/sessions/{session_id}/keeper",
        f"/playtest/sessions/{session_id}/keeper",
    ):
        page = client.get(path)
        assert page.status_code == 200
        assert "第 3 日 02:00" in page.text
        assert "2 个尚未结算的完整小时" in page.text
        assert 'name="use_world_clock" value="true"' in page.text
        assert "不会自动切换场景" in page.text or "不会自动推进场景" in page.text

    for actor_id in ("investigator-1", "investigator-2"):
        for path in (
            f"/app/sessions/{session_id}/investigator/{actor_id}",
            f"/playtest/sessions/{session_id}/investigator/{actor_id}",
        ):
            page = client.get(path)
            assert page.status_code == 200
            assert "第 3 日 02:00" in page.text
