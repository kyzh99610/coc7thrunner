from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.combat import NpcCombatStatus
from coc_runner.domain.models import SessionStatus, UpdateSessionLifecycleRequest
from coc_runner.domain.scenario_examples import build_fog_harbor_bells_scenario
from tests.test_keeper_supervised_campaign_world_memory import (
    KEEPER_ID,
    SECRET_LOCATION_NOTE,
    SECRET_NPC_NOTE,
    SECRET_THREAD,
    SOURCE_ID,
    _follow_up,
    _resolve,
    _seed_resolved_world_state,
    _start_seeded_source,
)


NPC_ID = "npc.fog_harbor.alan"
NPC_NAME = "阿岚"
PUBLIC_REENTRY_NOTE = "阿岚认出了调查员，但是否现身仍由 Keeper 决定。"


def _returning_scenario(*, npc_name: str = NPC_NAME, suffix: str = "return") -> dict:
    scenario = build_fog_harbor_bells_scenario().model_dump(mode="json")
    scenario["scenario_id"] = f"scenario.fog_harbor_{suffix}"
    scenario["title"] = f"雾港回声 {suffix}"
    npc = next(item for item in scenario["npcs"] if item["npc_id"] == NPC_ID)
    npc["name"] = npc_name
    return scenario


def _activate(client: TestClient, snapshot: dict) -> dict:
    service = client.app.state.session_service
    service.update_keeper_session_lifecycle(
        snapshot["session_id"],
        UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID,
            target_status=SessionStatus.ACTIVE,
            expected_state_version=snapshot["state_version"],
        ),
    )
    return service.snapshot_session(snapshot["session_id"])


def _adopt(
    client: TestClient,
    snapshot: dict,
    *,
    source_session_id: str = SOURCE_ID,
    stance: str = "cautiously_cooperative",
    known: bool = True,
    present: bool = False,
    confirmed: bool = True,
    public_note: str | None = PUBLIC_REENTRY_NOTE,
):
    payload = {
        "operator_id": KEEPER_ID,
        "expected_state_version": snapshot["state_version"],
        "stance": stance,
        "known_to_investigators": known,
        "present_in_current_scene": present,
        "update_confirmed": True,
        "campaign_memory_source_session_id": source_session_id,
        "campaign_reentry_confirmed": confirmed,
    }
    if public_note is not None:
        payload["public_note"] = public_note
    return client.post(
        f"/sessions/{snapshot['session_id']}/keeper/npcs/{NPC_ID}/state",
        json=payload,
    )


def _snapshot(client: TestClient, session_id: str) -> dict:
    return client.app.state.session_service.snapshot_session(session_id)


def _hide_source_npc(client: TestClient, source: dict) -> dict:
    service = client.app.state.session_service
    session = service.repository.get(source["session_id"])
    assert session is not None
    assert session.canonical_state is not None
    expected_version = session.state_version
    npc = session.canonical_state.npc_runtime[NPC_ID]
    npc.known_to_investigators = False
    npc.present_in_scene = False
    npc.active_scene_id = None
    npc.stance = "still_hidden"
    session.progress_state.npc_attitudes[NPC_ID] = "still_hidden"
    session.state_version += 1
    session.updated_at = datetime.now(timezone.utc)
    service.repository.save(
        session,
        reason="test_seed_hidden_campaign_npc_memory",
        expected_version=expected_version,
    )
    return service.snapshot_session(source["session_id"])


@pytest.mark.parametrize("participant_count", [1, 2, 3, 4])
def test_keeper_explicitly_adopts_latest_returning_npc_baseline_without_placing_it(
    client: TestClient,
    participant_count: int,
) -> None:
    source = _start_seeded_source(client, participant_count=participant_count)
    child = _follow_up(client, source, scenario=_returning_scenario())
    child_id = child["session_id"]
    before_runtime = child["canonical_state"]["npc_runtime"][NPC_ID]
    before_scene = child["canonical_state"]["active_scene_id"]
    before_objectives = child["canonical_state"]["objective_runtime"]
    assert before_runtime["stance"] == "guarded"
    assert before_runtime["known_to_investigators"] is False
    assert before_runtime["present_in_scene"] is False

    planned_page = client.get(f"/app/sessions/{child_id}/keeper")
    assert planned_page.status_code == 200
    assert "前案 NPC 回归" in planned_page.text
    assert "等待会话开始" in planned_page.text
    assert "不会自动进入当前场景" in planned_page.text

    active = _activate(client, child)
    keeper_page = client.get(f"/app/sessions/{child_id}/keeper")
    assert keeper_page.status_code == 200
    for expected in (
        "前案 NPC 回归",
        "回归 NPC",
        NPC_NAME,
        "cautiously_cooperative",
        "采用最新前案基线",
        'name="campaign_memory_source_session_id"',
        f'value="{SOURCE_ID}"',
        'name="campaign_reentry_confirmed"',
        "不会让 NPC 自动登场",
    ):
        assert expected in keeper_page.text

    response = _adopt(client, active)

    assert response.status_code == 201, response.text
    result = response.json()
    assert "已采用" in result["message"]
    assert result["authoritative_event"]["visibility_scope"] == "public"
    assert result["authoritative_event"]["structured_payload"]["control_type"] == (
        "adopt_campaign_npc_memory"
    )
    assert result["authoritative_event"]["structured_payload"][
        "campaign_memory_source_session_id"
    ] == SOURCE_ID
    after = _snapshot(client, child_id)
    runtime = after["canonical_state"]["npc_runtime"][NPC_ID]
    assert runtime["stance"] == "cautiously_cooperative"
    assert runtime["known_to_investigators"] is True
    assert runtime["present_in_scene"] is False
    assert runtime.get("active_scene_id") is None
    assert after["canonical_state"]["active_scene_id"] == before_scene
    assert after["canonical_state"]["objective_runtime"] == before_objectives
    action = next(
        item
        for item in after["authoritative_actions"]
        if item.get("structured_action", {}).get("control_type")
        == "adopt_campaign_npc_memory"
    )
    assert action["structured_action"]["campaign_memory_source_session_id"] == SOURCE_ID
    audit = next(
        item
        for item in reversed(after["audit_log"])
        if item.get("details", {}).get("control_type")
        == "adopt_campaign_npc_memory"
    )
    assert audit["details"]["campaign_memory_source_session_id"] == SOURCE_ID

    for index in range(1, participant_count + 1):
        actor_id = f"investigator-{index}"
        state = client.get(
            f"/sessions/{child_id}/state",
            params={"viewer_role": "investigator", "viewer_id": actor_id},
        )
        assert state.status_code == 200
        payload = state.json()
        assert payload["keeper_campaign_world_memory_history"] == []
        projected_npc = payload["canonical_projection"]["npcs"][0]
        assert projected_npc["name"] == NPC_NAME
        assert projected_npc["present_in_scene"] is False
        serialized = json.dumps(payload, ensure_ascii=False)
        assert PUBLIC_REENTRY_NOTE in serialized
        assert SECRET_NPC_NOTE not in serialized
        assert SECRET_LOCATION_NOTE not in serialized
        assert SECRET_THREAD not in serialized


def test_reentry_rejects_missing_confirmation_tampering_and_auto_placement_atomically(
    client: TestClient,
) -> None:
    active = _activate(
        client,
        _follow_up(client, _start_seeded_source(client), scenario=_returning_scenario()),
    )
    before = _snapshot(client, active["session_id"])

    attempts = (
        _adopt(client, active, confirmed=False),
        _adopt(client, active, stance="instant_trust"),
        _adopt(client, active, present=True),
    )

    assert [response.status_code for response in attempts] == [422, 400, 400]
    assert _snapshot(client, active["session_id"]) == before


def test_keeper_web_form_adopts_returning_npc_with_public_safe_note(
    client: TestClient,
) -> None:
    child = _follow_up(
        client,
        _start_seeded_source(client),
        scenario=_returning_scenario(suffix="web-form"),
    )
    active = _activate(client, child)

    response = client.post(
        f"/app/sessions/{child['session_id']}/keeper/npcs/{NPC_ID}/state",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(active["state_version"]),
            "stance": "cautiously_cooperative",
            "known_to_investigators": "true",
            "present_in_current_scene": "false",
            "public_note": PUBLIC_REENTRY_NOTE,
            "update_confirmed": "true",
            "campaign_memory_source_session_id": SOURCE_ID,
            "campaign_reentry_confirmed": "true",
        },
    )

    assert response.status_code == 200, response.text
    assert "已采用" in response.text
    assert "不会自动出现在当前场景" in response.text
    runtime = _snapshot(client, child["session_id"])["canonical_state"][
        "npc_runtime"
    ][NPC_ID]
    assert runtime["stance"] == "cautiously_cooperative"
    assert runtime["present_in_scene"] is False


@pytest.mark.parametrize("remote", [False, True])
def test_reentry_does_not_overwrite_npc_already_placed_in_session(
    client: TestClient, remote: bool,
) -> None:
    child = _follow_up(
        client,
        _start_seeded_source(client),
        scenario=_returning_scenario(suffix="already-present"),
    )
    active = _activate(client, child)
    service = client.app.state.session_service
    session = service.repository.get(child["session_id"])
    assert session is not None
    assert session.canonical_state is not None
    expected_version = session.state_version
    runtime = session.canonical_state.npc_runtime[NPC_ID]
    runtime.present_in_scene = True
    runtime.active_scene_id = (
        next(scene.scene_id for scene in session.scenario.scenes if scene.scene_id != session.current_scene.scene_id)
        if remote else session.current_scene.scene_id
    )
    session.state_version += 1
    session.updated_at = datetime.now(timezone.utc)
    service.repository.save(
        session,
        reason="test_seed_returning_npc_already_present",
        expected_version=expected_version,
    )
    present = service.snapshot_session(child["session_id"])
    before = json.dumps(present, ensure_ascii=False, sort_keys=True)
    keeper_page = client.get(f"/app/sessions/{child['session_id']}/keeper")

    assert keeper_page.status_code == 200
    assert ("已在其他地点" if remote else "当前已在场") in keeper_page.text
    assert 'name="campaign_memory_source_session_id"' not in keeper_page.text
    response = _adopt(client, present)
    assert response.status_code == 400
    assert ("已在其他地点" if remote else "已在当前场景") in response.text
    assert (
        json.dumps(
            service.snapshot_session(child["session_id"]),
            ensure_ascii=False,
            sort_keys=True,
        )
        == before
    )


def test_reentry_blocks_same_id_with_different_name_before_mutation(
    client: TestClient,
) -> None:
    child = _follow_up(
        client,
        _start_seeded_source(client),
        scenario=_returning_scenario(npc_name="另一个阿岚", suffix="identity-conflict"),
    )
    active = _activate(client, child)
    before = _snapshot(client, child["session_id"])
    keeper_page = client.get(f"/app/sessions/{child['session_id']}/keeper")

    assert keeper_page.status_code == 200
    assert "身份冲突" in keeper_page.text
    assert "另一个阿岚" in keeper_page.text
    assert 'name="campaign_memory_source_session_id"' not in keeper_page.text
    response = _adopt(client, active)
    assert response.status_code == 400
    assert "姓名不一致" in response.text
    assert _snapshot(client, child["session_id"]) == before


def test_reentry_requires_manual_review_for_archived_combat_carryover(
    client: TestClient,
) -> None:
    source = _start_seeded_source(client)
    service = client.app.state.session_service
    source_session = service.repository.get(SOURCE_ID)
    assert source_session is not None
    assert source_session.canonical_state is not None
    expected_version = source_session.state_version
    npc = source_session.canonical_state.npc_runtime[NPC_ID]
    npc.combat_capable = True
    npc.max_hit_points = 10
    npc.current_hit_points = 3
    npc.combat_status = NpcCombatStatus.WOUNDED
    source_session.state_version += 1
    source_session.updated_at = datetime.now(timezone.utc)
    service.repository.save(
        source_session,
        reason="test_seed_archived_npc_combat_carryover",
        expected_version=expected_version,
    )
    source = service.snapshot_session(SOURCE_ID)
    child = _follow_up(client, source, scenario=_returning_scenario(suffix="wounded"))
    active = _activate(client, child)
    before = _snapshot(client, child["session_id"])
    keeper_page = client.get(f"/app/sessions/{child['session_id']}/keeper")

    assert keeper_page.status_code == 200
    assert "需战斗状态复核" in keeper_page.text
    assert "不会自动复活或清除伤势" in keeper_page.text
    assert 'name="campaign_memory_source_session_id"' not in keeper_page.text
    response = _adopt(client, active)
    assert response.status_code == 400
    assert "战斗遗留" in response.text
    assert _snapshot(client, child["session_id"]) == before


def test_hidden_returning_npc_adoption_remains_keeper_only(
    client: TestClient,
) -> None:
    source = _hide_source_npc(client, _start_seeded_source(client))
    child = _follow_up(
        client,
        source,
        scenario=_returning_scenario(suffix="hidden"),
    )
    active = _activate(client, child)
    keeper_page = client.get(f"/app/sessions/{child['session_id']}/keeper")

    assert keeper_page.status_code == 200
    assert "采用后继续保持 Keeper-only" in keeper_page.text
    reentry_section = keeper_page.text.split(
        '<section id="keeper-campaign-npc-reentry"',
        1,
    )[1].split("</section>", 1)[0]
    assert 'name="public_note"' not in reentry_section
    response = _adopt(
        client,
        active,
        stance="still_hidden",
        known=False,
        public_note=None,
    )
    assert response.status_code == 201, response.text
    assert response.json()["authoritative_event"]["visibility_scope"] == "kp_only"
    investigator = client.get(
        f"/sessions/{child['session_id']}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-1"},
    )
    assert investigator.status_code == 200
    serialized = json.dumps(investigator.json(), ensure_ascii=False)
    assert NPC_NAME not in serialized
    assert "still_hidden" not in serialized
    assert SECRET_NPC_NOTE not in serialized
    assert all(
        item.get("structured_action", {}).get("control_type")
        != "adopt_campaign_npc_memory"
        for item in investigator.json()["visible_authoritative_actions"]
    )


def test_old_hidden_memory_cannot_revoke_current_public_npc_identity(
    client: TestClient,
) -> None:
    source = _hide_source_npc(client, _start_seeded_source(client))
    child = _follow_up(
        client,
        source,
        scenario=_returning_scenario(suffix="visibility-conflict"),
    )
    active = _activate(client, child)
    public_update = client.post(
        f"/sessions/{child['session_id']}/keeper/npcs/{NPC_ID}/state",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": active["state_version"],
            "stance": "recognized_in_current_case",
            "known_to_investigators": True,
            "present_in_current_scene": False,
            "public_note": "调查员已在本案公开辨认出阿岚。",
            "update_confirmed": True,
        },
    )
    assert public_update.status_code == 201, public_update.text
    current = _snapshot(client, child["session_id"])
    keeper_page = client.get(f"/app/sessions/{child['session_id']}/keeper")

    assert keeper_page.status_code == 200
    assert "公开身份不可撤回" in keeper_page.text
    assert 'name="campaign_memory_source_session_id"' not in keeper_page.text
    response = _adopt(
        client,
        current,
        stance="still_hidden",
        known=False,
        public_note=None,
    )
    assert response.status_code == 400
    assert "不能直接重新隐藏" in response.text
    assert _snapshot(client, child["session_id"]) == current


def test_reentry_accepts_only_latest_memory_in_three_session_chain(
    client: TestClient,
) -> None:
    first = _start_seeded_source(client)
    second = _follow_up(client, first, scenario=_returning_scenario(suffix="second"))
    second = _activate(client, second)
    adopted = _adopt(client, second)
    assert adopted.status_code == 201, adopted.text
    _resolve(client, second["session_id"])
    second_source = _seed_resolved_world_state(client, second["session_id"])
    third = _follow_up(
        client,
        second_source,
        scenario=_returning_scenario(suffix="third"),
    )
    third = _activate(client, third)
    before = _snapshot(client, third["session_id"])

    stale = _adopt(client, third, source_session_id=SOURCE_ID)

    assert stale.status_code == 400
    assert "最新一场前案交接" in stale.text
    assert _snapshot(client, third["session_id"]) == before
    latest = _adopt(
        client,
        third,
        source_session_id=second_source["session_id"],
    )
    assert latest.status_code == 201, latest.text


def test_reentry_public_surfaces_never_expose_archived_keeper_notes(
    client: TestClient,
) -> None:
    child = _follow_up(
        client,
        _start_seeded_source(client),
        scenario=_returning_scenario(suffix="red-team"),
    )
    active = _activate(client, child)
    adopted = _adopt(client, active)
    assert adopted.status_code == 201, adopted.text

    responses = [
        client.get(f"/app/sessions/{child['session_id']}"),
        client.get(
            f"/app/sessions/{child['session_id']}/investigator/investigator-1"
        ),
        client.get(f"/app/sessions/{child['session_id']}/recap"),
        client.post(
            f"/app/sessions/{child['session_id']}/recap/assistant",
            data={"assistant_task": "recap_draft"},
        ),
    ]
    for response in responses:
        assert response.status_code == 200
        assert SECRET_NPC_NOTE not in response.text
        assert SECRET_LOCATION_NOTE not in response.text
        assert SECRET_THREAD not in response.text
        assert "前案 NPC 回归" not in response.text
