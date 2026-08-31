from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.canonical_state import (
    CanonicalObjectiveStatus,
    CanonicalSceneStatus,
    CanonicalVisibilityScope,
)
from coc_runner.domain.models import (
    SessionState,
    SessionStatus,
    UpdateSessionLifecycleRequest,
    ViewerRole,
    VisibilityScope,
)
from coc_runner.domain.scenario_examples import (
    blackout_clinic_payload,
    build_fog_harbor_bells_scenario,
    midnight_archive_payload,
)
from tests.helpers import make_participant


KEEPER_ID = "keeper-world-memory"
SOURCE_ID = "session-world-memory-source"
SECRET_NPC_NOTE = "Keeper 密语：阿岚受何船长威胁，不能向调查员公开。"
SECRET_LOCATION_NOTE = "Keeper 密语：旅店后门通向未公开的旧货梯。"
SECRET_THREAD = "Keeper 秘密未解：确认潮洞备用撤离名单。"


def _participants(count: int = 2) -> list[dict]:
    return [
        make_participant(f"investigator-{index}", f"调查员{index}")
        for index in range(1, count + 1)
    ]


def _start_source(client: TestClient, *, participant_count: int = 2) -> str:
    response = client.post(
        "/sessions/start",
        json={
            "session_id": SOURCE_ID,
            "keeper_id": KEEPER_ID,
            "keeper_name": "世界连续性 Keeper",
            "playtest_group": "跨场世界连续性测试",
            "scenario": build_fog_harbor_bells_scenario().model_dump(mode="json"),
            "participants": _participants(participant_count),
        },
    )
    assert response.status_code == 201, response.text
    service = client.app.state.session_service
    snapshot = service.snapshot_session(SOURCE_ID)
    service.update_keeper_session_lifecycle(
        SOURCE_ID,
        UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID,
            target_status=SessionStatus.ACTIVE,
            expected_state_version=snapshot["state_version"],
        ),
    )
    return SOURCE_ID


def _resolve(client: TestClient, session_id: str) -> dict:
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    assert session is not None
    if session.status == SessionStatus.PLANNED:
        service.update_keeper_session_lifecycle(
            session_id,
            UpdateSessionLifecycleRequest(
                operator_id=KEEPER_ID,
                target_status=SessionStatus.ACTIVE,
                expected_state_version=session.state_version,
            ),
        )
    snapshot = service.snapshot_session(session_id)
    response = client.post(
        f"/sessions/{session_id}/keeper/scenario-resolution",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": snapshot["state_version"],
            "conclusion_id": "conclusion.fog_harbor_resolved",
            "public_epilogue": "调查员保住公开证据，并把仍待确认的问题交给下一场。",
            "keeper_note": "只在 Keeper 侧归档世界状态。",
            "override_reason": "测试显式确认后的跨场世界记忆，不跳过运行中工作。",
            "resolution_confirmed": True,
            "override_confirmed": True,
        },
    )
    assert response.status_code == 201, response.text
    return service.snapshot_session(session_id)


def _seed_resolved_world_state(client: TestClient, session_id: str) -> dict:
    service = client.app.state.session_service
    session = service.repository.get(session_id)
    assert session is not None
    assert session.canonical_state is not None
    expected_version = session.state_version
    current_time = datetime.now(timezone.utc)

    dock = session.canonical_state.scene_runtime["scene.fog_harbor_dock"]
    dock.status = CanonicalSceneStatus.COMPLETED
    dock.entry_count = 2
    inn = session.canonical_state.scene_runtime["scene.fog_harbor_inn"]
    inn.status = CanonicalSceneStatus.ACTIVE
    inn.entry_count = 3
    inn.current_location_ref = "潮线旅店公共厅"
    inn.flags = ["witness_interview_complete"]
    session.canonical_state.active_scene_id = "scene.fog_harbor_inn"
    session.canonical_state.current_location_ref = "潮线旅店公共厅"
    session.canonical_state.world_time_state.clock_configured = True
    session.canonical_state.world_time_state.game_day = 2
    session.canonical_state.world_time_state.minute_of_day = 75
    session.canonical_state.world_time_state.elapsed_minutes_total = 1515
    session.current_scene = session.current_scene.model_copy(
        update={
            "scene_id": "scene.fog_harbor_inn",
            "title": "潮线旅店公共厅",
            "summary": "调查员已完成一轮证言核对。",
        }
    )

    npc = session.canonical_state.npc_runtime["npc.fog_harbor.alan"]
    npc.known_to_investigators = True
    npc.present_in_scene = True
    npc.active_scene_id = "scene.fog_harbor_inn"
    npc.stance = "cautiously_cooperative"
    npc.state_tags = ["witness_interviewed", "follow_up_possible"]
    session.progress_state.npc_attitudes[npc.npc_id] = "cautiously_cooperative"
    scenario_npc = next(
        item for item in session.scenario.npcs if item.npc_id == npc.npc_id
    )
    scenario_npc.keeper_notes.append(SECRET_NPC_NOTE)
    scenario_inn = next(
        item
        for item in session.scenario.scenes
        if item.scene_id == "scene.fog_harbor_inn"
    )
    scenario_inn.keeper_notes.append(SECRET_LOCATION_NOTE)
    hidden_scene = next(
        item
        for item in session.scenario.scenes
        if item.scene_id == "scene.fog_harbor_bell_tower"
    )
    hidden_scene.revealed = True
    hidden_scene.visibility_scope = VisibilityScope.KP_ONLY
    hidden_scene.scene_objectives[0].text = SECRET_THREAD
    if hidden_scene.scene_id not in session.progress_state.revealed_scene_refs:
        session.progress_state.revealed_scene_refs.append(hidden_scene.scene_id)

    session.canonical_state.objective_runtime[
        "objective.fog_harbor.choose_first_lead"
    ].status = CanonicalObjectiveStatus.COMPLETED
    public_thread = session.canonical_state.objective_runtime[
        "objective.fog_harbor.question_alan"
    ]
    public_thread.status = CanonicalObjectiveStatus.ACTIVE
    public_thread.visibility_scope = CanonicalVisibilityScope.PUBLIC
    hidden_thread = session.canonical_state.objective_runtime[
        "objective.fog_harbor.connect_evidence"
    ]
    hidden_thread.status = CanonicalObjectiveStatus.HIDDEN
    hidden_thread.visibility_scope = CanonicalVisibilityScope.KP_ONLY
    hidden_thread.text = SECRET_THREAD

    session.state_version += 1
    session.updated_at = current_time
    service.repository.save(
        session,
        reason="test_seed_resolved_campaign_world_memory",
        expected_version=expected_version,
    )
    return service.snapshot_session(session_id)


def _start_seeded_source(client: TestClient, *, participant_count: int = 2) -> dict:
    source_id = _start_source(client, participant_count=participant_count)
    _resolve(client, source_id)
    return _seed_resolved_world_state(client, source_id)


def _follow_up(
    client: TestClient,
    source: dict,
    *,
    scenario: dict | None = None,
) -> dict:
    response = client.post(
        f"/sessions/{source['session_id']}/keeper/follow-up",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": source["state_version"],
            "scenario": scenario or midnight_archive_payload(),
            "carryover_confirmed": True,
        },
    )
    assert response.status_code == 201, response.text
    return client.app.state.session_service.snapshot_session(
        response.json()["session_id"]
    )


def test_follow_up_archives_keeper_world_memory_without_reusing_canonical_state(
    client: TestClient,
) -> None:
    source = _start_seeded_source(client)
    service = client.app.state.session_service
    source_serialized = json.dumps(source, ensure_ascii=False, sort_keys=True)

    child = _follow_up(client, source)

    assert len(child["campaign_world_memory_history"]) == 1
    memory = child["campaign_world_memory_history"][0]
    assert memory["source_session_id"] == SOURCE_ID
    assert memory["campaign_sequence_number"] == 1
    assert memory["scenario_title"] == "雾港钟声"
    assert memory["final_scene_title"] == "潮线旅店公共厅"
    assert memory["final_world_day"] == 2
    assert memory["final_minute_of_day"] == 75
    assert memory["elapsed_minutes_total"] == 1515
    assert "COC7th核心规则书v1.2.1.pdf" in memory["rules_reference"]
    assert "COC七版规则空白卡.xlsx" in memory["character_sheet_reference"]

    assert [item["name"] for item in memory["npc_memories"]] == ["阿岚"]
    npc = memory["npc_memories"][0]
    assert npc["final_stance"] == "cautiously_cooperative"
    assert npc["present_in_scene"] is True
    assert npc["final_scene_title"] == "潮线旅店公共厅"
    assert npc["state_tags"] == ["witness_interviewed", "follow_up_possible"]
    assert SECRET_NPC_NOTE in npc["keeper_notes"]

    assert [item["title"] for item in memory["location_memories"]] == [
        "雾港码头",
        "潮线旅店公共厅",
        "旧钟楼外侧广场",
    ]
    location = memory["location_memories"][1]
    assert location["final_status"] == "active"
    assert location["entry_count"] == 3
    assert SECRET_LOCATION_NOTE in location["keeper_notes"]
    assert "旧钟楼机械层" not in {
        item["title"] for item in memory["location_memories"]
    }

    threads = {item["source_objective_id"]: item for item in memory["unresolved_threads"]}
    assert threads["objective.fog_harbor.question_alan"][
        "public_to_investigators"
    ] is True
    assert threads["objective.fog_harbor.connect_evidence"]["text"] == SECRET_THREAD
    assert threads["objective.fog_harbor.connect_evidence"][
        "visibility_scope"
    ] == "kp_only"

    child_canonical = child["canonical_state"]
    assert not set(child_canonical["scene_runtime"]) & set(
        source["canonical_state"]["scene_runtime"]
    )
    assert not set(child_canonical["npc_runtime"]) & set(
        source["canonical_state"]["npc_runtime"]
    )
    assert not set(child_canonical["objective_runtime"]) & set(
        source["canonical_state"]["objective_runtime"]
    )
    event_serialized = json.dumps(child["timeline"], ensure_ascii=False)
    assert SECRET_NPC_NOTE not in event_serialized
    assert SECRET_THREAD not in event_serialized
    assert (
        json.dumps(
            service.snapshot_session(SOURCE_ID),
            ensure_ascii=False,
            sort_keys=True,
        )
        == source_serialized
    )


def test_world_memory_is_keeper_only_and_feeds_keeper_context_without_raw_notes(
    client: TestClient,
) -> None:
    child = _follow_up(client, _start_seeded_source(client))
    child_id = child["session_id"]
    service = client.app.state.session_service
    keeper_view = service.get_session_view(
        child_id,
        viewer_id=KEEPER_ID,
        viewer_role=ViewerRole.KEEPER,
    )
    first_view = service.get_session_view(
        child_id,
        viewer_id="investigator-1",
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    second_view = service.get_session_view(
        child_id,
        viewer_id="investigator-2",
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    assert len(keeper_view.keeper_campaign_world_memory_history) == 1
    assert first_view.keeper_campaign_world_memory_history == []
    assert second_view.keeper_campaign_world_memory_history == []

    session, workspace_view, _, _ = service.get_keeper_workspace(child_id)
    context_pack = service.build_keeper_context_pack_from_workspace(
        session=session,
        keeper_view=workspace_view,
        runtime_assistance=service.get_keeper_runtime_assistance(
            keeper_view=workspace_view
        ),
    )
    compressed = service.build_keeper_compressed_context_from_context_pack(
        context_pack
    )
    serialized_context = json.dumps(
        {
            "pack": context_pack.model_dump(mode="json"),
            "compressed": compressed.model_dump(mode="json"),
        },
        ensure_ascii=False,
    )
    assert "前案 NPC：阿岚" in serialized_context
    assert "前案未解：" in serialized_context
    assert SECRET_THREAD in serialized_context
    assert SECRET_NPC_NOTE not in serialized_context
    assert SECRET_LOCATION_NOTE not in serialized_context

    keeper_page = client.get(f"/app/sessions/{child_id}/keeper")
    overview_page = client.get(f"/app/sessions/{child_id}")
    first_page = client.get(f"/app/sessions/{child_id}/investigator/investigator-1")
    second_page = client.get(f"/app/sessions/{child_id}/investigator/investigator-2")
    recap_page = client.get(f"/app/sessions/{child_id}/recap")
    recap_assistant_page = client.post(
        f"/app/sessions/{child_id}/recap/assistant",
        data={"assistant_task": "recap_draft"},
    )
    assert keeper_page.status_code == 200
    assert "前案世界交接" in keeper_page.text
    assert "不会自动套用到当前案件" in keeper_page.text
    assert SECRET_NPC_NOTE in keeper_page.text
    assert SECRET_LOCATION_NOTE in keeper_page.text
    assert SECRET_THREAD in keeper_page.text
    api_view = client.get(
        f"/sessions/{child_id}/state",
        params={
            "viewer_id": "investigator-1",
            "viewer_role": "investigator",
        },
    )
    assert api_view.status_code == 200
    assert api_view.json()["keeper_campaign_world_memory_history"] == []
    for page_label, response in (
        ("public-overview", overview_page),
        ("investigator-1", first_page),
        ("investigator-2", second_page),
        ("public-recap", recap_page),
        ("public-recap-assistant", recap_assistant_page),
    ):
        assert response.status_code == 200
        assert "前案世界交接" not in response.text, page_label
        assert SECRET_NPC_NOTE not in response.text, page_label
        assert SECRET_LOCATION_NOTE not in response.text, page_label
        assert SECRET_THREAD not in response.text, page_label
        assert "npc.fog_harbor.alan" not in response.text, page_label
        assert "objective.fog_harbor.connect_evidence" not in response.text, page_label


def test_world_memory_accumulates_once_per_confirmed_case_in_sequence(
    client: TestClient,
) -> None:
    first_source = _start_seeded_source(client)
    second_scenario = build_fog_harbor_bells_scenario().model_dump(mode="json")
    second_scenario["scenario_id"] = "scenario.fog_harbor_return"
    second_scenario["title"] = "雾港余波"
    second = _follow_up(client, first_source, scenario=second_scenario)
    _resolve(client, second["session_id"])
    second_source = _seed_resolved_world_state(client, second["session_id"])

    third = _follow_up(client, second_source, scenario=blackout_clinic_payload())
    assert [
        item["campaign_sequence_number"]
        for item in third["campaign_world_memory_history"]
    ] == [1, 2]
    assert [
        item["scenario_title"] for item in third["campaign_world_memory_history"]
    ] == ["雾港钟声", "雾港余波"]
    assert len(
        {
            item["source_session_id"]
            for item in third["campaign_world_memory_history"]
        }
    ) == 2

    repeated = _follow_up(client, second_source, scenario=blackout_clinic_payload())
    assert repeated["session_id"] == third["session_id"]
    assert len(repeated["campaign_world_memory_history"]) == 2


def test_legacy_session_without_world_memory_history_restores_empty(
    client: TestClient,
) -> None:
    source = _start_seeded_source(client)
    source.pop("campaign_world_memory_history")

    restored = SessionState.model_validate(source)

    assert restored.campaign_world_memory_history == []


@pytest.mark.parametrize("participant_count", [1, 2, 3, 4])
def test_world_memory_follow_up_preserves_supported_human_party_sizes(
    client: TestClient,
    participant_count: int,
) -> None:
    child = _follow_up(
        client,
        _start_seeded_source(client, participant_count=participant_count),
    )

    assert len(child["participants"]) == participant_count
    assert len(child["campaign_world_memory_history"]) == 1
    assert child["continuity"]["carried_fields"].count(
        "session.campaign_world_memory_history"
    ) == 1
