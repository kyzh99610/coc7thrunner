from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.errors import ConflictError
from coc_runner.domain.magic_point_recovery import (
    MAGIC_POINT_RECOVERY_RULE_REFERENCE,
    MAGIC_POINT_RECOVERY_SHEET_REFERENCE,
    natural_magic_point_recovery_rate,
    resolve_magic_point_recovery,
)
from coc_runner.domain.models import (
    KeeperMagicPointRecoveryRequest,
    LanguagePreference,
    StartCombatContextRequest,
)
from tests.helpers import make_participant, make_scenario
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
    actor_id: str = "investigator-1",
    current_magic_points: int,
) -> int:
    service = client.app.state.session_service
    session = service._load_session(session_id, language=LanguagePreference.ZH_CN)
    expected_version = session.state_version
    session.character_states[actor_id].current_magic_points = current_magic_points
    session.state_version += 1
    service.repository.save(
        session,
        reason="test_magic_point_recovery_fixture",
        expected_version=expected_version,
    )
    return session.state_version


def _investigator_view(client: TestClient, session_id: str, actor_id: str) -> dict:
    response = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": actor_id},
    )
    assert response.status_code == 200
    return response.json()


def test_rule_resolves_hourly_recovery_cap_and_surplus_without_clamping() -> None:
    regular = resolve_magic_point_recovery(
        power=55,
        current_magic_points=4,
        elapsed_hours=3,
    )
    assert regular.recovery_rate_per_hour == 1
    assert regular.natural_max_magic_points == 11
    assert regular.mp_recovered == 3
    assert regular.mp_after == 7
    assert regular.surplus_preserved is False

    capped = resolve_magic_point_recovery(
        power=55,
        current_magic_points=10,
        elapsed_hours=12,
    )
    assert capped.mp_recovered == 1
    assert capped.mp_after == 11

    surplus = resolve_magic_point_recovery(
        power=55,
        current_magic_points=13,
        elapsed_hours=8,
    )
    assert surplus.mp_recovered == 0
    assert surplus.mp_after == 13
    assert surplus.surplus_preserved is True
    assert natural_magic_point_recovery_rate(99) == 1
    assert natural_magic_point_recovery_rate(100) == 2
    assert natural_magic_point_recovery_rate(200) == 3
    low_power = resolve_magic_point_recovery(
        power=1,
        current_magic_points=0,
        elapsed_hours=1,
    )
    assert low_power.natural_max_magic_points == 1
    assert low_power.mp_after == 1


@pytest.mark.parametrize("elapsed_hours", [0, 169])
def test_rule_rejects_invalid_elapsed_hours(elapsed_hours: int) -> None:
    with pytest.raises(ValueError, match="elapsed_hours"):
        resolve_magic_point_recovery(
            power=55,
            current_magic_points=4,
            elapsed_hours=elapsed_hours,
        )


def test_keeper_records_private_mp_recovery_for_only_one_of_four_investigators(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    version = _set_magic_points(client, session_id, current_magic_points=4)
    before = _get_snapshot(client, session_id)

    response = client.post(
        f"/sessions/{session_id}/keeper/investigators/investigator-1/"
        "magic-point-recovery",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": version,
            "elapsed_hours": 3,
            "elapsed_interval_confirmed": True,
        },
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["recovery"]["mp_before"] == 4
    assert payload["recovery"]["mp_recovered"] == 3
    assert payload["recovery"]["mp_after"] == 7
    assert payload["recovery"]["recovery_rate_per_hour"] == 1
    assert payload["recovery"]["rules_reference"] == MAGIC_POINT_RECOVERY_RULE_REFERENCE
    assert (
        payload["recovery"]["character_sheet_reference"]
        == MAGIC_POINT_RECOVERY_SHEET_REFERENCE
    )
    assert payload["authoritative_event"]["visibility_scope"] == "investigator_private"
    after = _get_snapshot(client, session_id)
    target_state = after["character_states"]["investigator-1"]
    assert target_state["current_magic_points"] == 7
    assert len(target_state["magic_point_recovery_history"]) == 1
    assert target_state["current_hit_points"] == before["character_states"]["investigator-1"][
        "current_hit_points"
    ]
    assert target_state["current_sanity"] == before["character_states"]["investigator-1"][
        "current_sanity"
    ]
    assert target_state["current_luck"] == before["character_states"]["investigator-1"][
        "current_luck"
    ]
    for actor_id in ("investigator-2", "investigator-3", "investigator-4"):
        assert after["character_states"][actor_id] == before["character_states"][actor_id]
        assert payload["message"] not in json.dumps(
            _investigator_view(client, session_id, actor_id),
            ensure_ascii=False,
        )
    assert payload["message"] in json.dumps(
        _investigator_view(client, session_id, "investigator-1"),
        ensure_ascii=False,
    )

    with pytest.raises(ConflictError, match="重新加载"):
        client.app.state.session_service.record_keeper_magic_point_recovery(
            session_id,
            "investigator-1",
            KeeperMagicPointRecoveryRequest(
                operator_id=KEEPER_ID,
                expected_state_version=version,
                elapsed_hours=1,
                elapsed_interval_confirmed=True,
            ),
        )
    assert _get_snapshot(client, session_id) == after


def test_mp_recovery_requires_keeper_confirmation_and_safe_session_state(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    version = _set_magic_points(client, session_id, current_magic_points=4)
    service = client.app.state.session_service
    before = _get_snapshot(client, session_id)

    unauthorized = client.post(
        f"/sessions/{session_id}/keeper/investigators/investigator-1/"
        "magic-point-recovery",
        json={
            "operator_id": "investigator-2",
            "expected_state_version": version,
            "elapsed_hours": 1,
            "elapsed_interval_confirmed": True,
        },
    )
    assert unauthorized.status_code == 403
    assert _get_snapshot(client, session_id) == before

    unconfirmed = client.post(
        f"/sessions/{session_id}/keeper/investigators/investigator-1/"
        "magic-point-recovery",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": version,
            "elapsed_hours": 1,
            "elapsed_interval_confirmed": False,
        },
    )
    assert unconfirmed.status_code == 400
    assert "明确确认" in unconfirmed.json()["detail"]["message"]
    assert _get_snapshot(client, session_id) == before

    combat = service.start_combat_context(
        session_id,
        StartCombatContextRequest(operator_id=KEEPER_ID),
    )
    combat_snapshot = _get_snapshot(client, session_id)
    blocked = client.post(
        f"/sessions/{session_id}/keeper/investigators/investigator-1/"
        "magic-point-recovery",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": combat.state_version,
            "elapsed_hours": 1,
            "elapsed_interval_confirmed": True,
        },
    )
    assert blocked.status_code == 400
    assert "战斗尚未结束" in blocked.json()["detail"]["message"]
    assert _get_snapshot(client, session_id) == combat_snapshot


def test_mp_recovery_rejects_natural_cap_without_mutation(client: TestClient) -> None:
    session_id = _start_session(client, participant_count=2)
    snapshot = _get_snapshot(client, session_id)
    state = snapshot["character_states"]["investigator-1"]
    participant = next(
        participant
        for participant in snapshot["participants"]
        if participant["actor_id"] == "investigator-1"
    )
    assert state["current_magic_points"] == participant["character"]["max_magic_points"]

    response = client.post(
        f"/sessions/{session_id}/keeper/investigators/investigator-1/"
        "magic-point-recovery",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": snapshot["state_version"],
            "elapsed_hours": 8,
            "elapsed_interval_confirmed": True,
        },
    )

    assert response.status_code == 400
    assert "自然恢复上限" in response.json()["detail"]["message"]
    assert _get_snapshot(client, session_id) == snapshot


def test_rollback_removes_mp_recovery_record_and_restores_balance(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    target_version = _set_magic_points(client, session_id, current_magic_points=4)
    recovered = client.post(
        f"/sessions/{session_id}/keeper/investigators/investigator-1/"
        "magic-point-recovery",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": target_version,
            "elapsed_hours": 5,
            "elapsed_interval_confirmed": True,
        },
    )
    assert recovered.status_code == 201
    assert _get_snapshot(client, session_id)["character_states"]["investigator-1"][
        "current_magic_points"
    ] == 9

    rollback = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": target_version},
    )
    assert rollback.status_code == 200
    restored = _get_snapshot(client, session_id)["character_states"]["investigator-1"]
    assert restored["current_magic_points"] == 4
    assert restored["magic_point_recovery_history"] == []


def test_main_and_legacy_workspaces_record_and_show_mp_recovery(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    version = _set_magic_points(client, session_id, current_magic_points=4)

    main_page = client.get(f"/app/sessions/{session_id}/keeper")
    legacy_page = client.get(f"/playtest/sessions/{session_id}/keeper")
    for page in (main_page, legacy_page):
        assert page.status_code == 200
        assert "魔法值自然恢复" in page.text
        assert "每小时自然恢复 1 MP" in page.text
        assert "COC7 核心规则书 v1.2.1 · p146" in page.text
        assert "空白人物卡 T10–T12" in page.text
        assert f'name="expected_state_version" value="{version}"' in page.text
        assert "不会自动推进场景时钟" in page.text

    recovered = client.post(
        f"/app/sessions/{session_id}/keeper/magic-points/investigator-1/recover",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": version,
            "elapsed_hours": 3,
            "elapsed_interval_confirmed": "true",
        },
    )
    assert recovered.status_code == 200
    assert "自然恢复 3 MP（4 → 7）" in recovered.text

    for path in (
        f"/app/sessions/{session_id}/investigator/investigator-1",
        f"/playtest/sessions/{session_id}/investigator/investigator-1",
    ):
        page = client.get(path)
        assert page.status_code == 200
        assert "最近魔法值恢复" in page.text
        assert "3 小时 · +3 MP · 4 → 7" in page.text

    unrelated = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    )
    assert unrelated.status_code == 200
    assert "最近魔法值恢复" not in unrelated.text
    assert "自然恢复 3 MP（4 → 7）" not in unrelated.text
