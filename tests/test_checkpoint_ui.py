from __future__ import annotations

import json
import re
import shutil

from fastapi.testclient import TestClient

from tests.helpers import (
    build_keeper_relation_keys,
    build_keeper_relation_related_keys,
    build_keeper_owning_entity_membership_map,
    build_keeper_owning_entity_membership_lookup_map,
    build_keeper_source_index_map,
    build_keeper_source_bucket_map,
    build_keeper_source_entity_edge_map,
    build_keeper_source_entity_edge_projection,
    build_keeper_source_entry_relation_keys,
    build_keeper_source_entry_typed_relation_group_key_alias,
    build_keeper_source_entry_typed_relation_group_map,
    build_keeper_source_entry_typed_relation_group_projection,
    build_keeper_source_entry_typed_relation_key_aliases,
    build_keeper_source_entry_relation_map,
    build_keeper_source_entry_relation_projection,
    build_keeper_source_entry_map,
    build_keeper_typed_relation_group_coverage_map,
    build_keeper_typed_relation_group_coverage_keys,
    build_keeper_typed_relation_group_coverage_projection,
    build_keeper_typed_relation_group_keys,
    build_keeper_typed_coverage_group_keys,
    build_keeper_typed_coverage_group_owner_coverage_map,
    build_keeper_typed_coverage_group_owner_coverage_projection,
    keeper_source_entry_coverage_refs_are_consistent,
    keeper_typed_coverage_group_owner_coverages_are_consistent,
    keeper_typed_relation_group_coverage_owner_refs_are_consistent,
    make_keeper_source_bucket_key,
    make_keeper_source_entry_key,
    make_keeper_owning_entity_membership_key,
    make_participant,
    make_scenario,
)
from tests.test_session_import import (
    KEEPER_ID,
    _create_checkpoint,
    _export_checkpoint,
    _get_snapshot,
    _import_character_sheet_source,
    _import_snapshot,
    _list_checkpoints,
    _make_cross_environment_client,
    _snapshot_scenario,
    _start_snapshot_session,
)


def test_session_checkpoint_page_displays_list_and_actions(client: TestClient) -> None:
    session_id = _start_snapshot_session(client)
    checkpoint = _create_checkpoint(
        client,
        session_id,
        label="发现纸条后",
        operator_id=KEEPER_ID,
    )["checkpoint"]

    response = client.get(f"/playtest/sessions/{session_id}")

    assert response.status_code == 200
    html = response.text
    assert "检查点" in html
    assert "创建检查点" in html
    assert "导入检查点" in html
    assert 'name="checkpoint_payload"' in html
    assert "发现纸条后" in html
    assert "未写备注" in html
    assert str(checkpoint["source_session_version"]) in html
    assert checkpoint["created_by"] in html
    assert 'href="/playtest/sessions"' in html
    assert f'/playtest/sessions/{session_id}/home"' in html
    assert f'/playtest/sessions/{session_id}/checkpoints/{checkpoint["checkpoint_id"]}/export' in html
    assert f"/playtest/sessions/{session_id}/checkpoints/{checkpoint['checkpoint_id']}/restore" in html
    assert "恢复会创建一个新的 session，不会覆盖当前 session。确定继续吗？" in html
    assert "确认删除该检查点吗？" in html


def test_checkpoint_ui_export_page_displays_copyable_json_without_mutating_state(client: TestClient) -> None:
    session_id = _start_snapshot_session(client)
    checkpoint = _create_checkpoint(
        client,
        session_id,
        label="导出用检查点",
        note="导出给另一台环境。",
        operator_id=KEEPER_ID,
    )["checkpoint"]
    checkpoints_before_export = _list_checkpoints(client, session_id)
    snapshot_before_export = _get_snapshot(client, session_id)

    response = client.get(
        f"/playtest/sessions/{session_id}/checkpoints/{checkpoint['checkpoint_id']}/export"
    )

    assert response.status_code == 200
    html = response.text
    assert "导出检查点" in html
    assert "可复制的 checkpoint JSON" in html
    assert "&quot;format_version&quot;: 1" in html
    assert f"&quot;checkpoint_id&quot;: &quot;{checkpoint['checkpoint_id']}&quot;" in html
    assert f"&quot;source_session_id&quot;: &quot;{session_id}&quot;" in html
    assert "&quot;snapshot_payload&quot;: {" in html
    assert "&quot;canonical_state&quot;: {" in html
    assert "&quot;beat_runtime&quot;: {" in html
    assert "&quot;scene_gate_runtime&quot;: {" in html
    assert "&quot;objective_runtime&quot;: {" in html
    assert "&quot;npc_runtime&quot;: {" in html
    assert f'/playtest/sessions/{session_id}' in html
    assert _list_checkpoints(client, session_id) == checkpoints_before_export
    assert _get_snapshot(client, session_id) == snapshot_before_export


def test_checkpoint_ui_export_includes_objective_activation_source_runtime(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "scenario": {
                **_snapshot_scenario(),
                "scenes": [
                    {
                        "scene_id": "scene.foyer",
                        "title": "旅店前厅",
                        "summary": "潮湿前厅里摆着旧登记簿和一盏忽明忽暗的煤气灯。",
                        "revealed": True,
                        "scene_objectives": [
                            {
                                "objective_id": "objective.foyer.watch",
                                "text": "确认登记簿上是否有被撕掉的页码",
                                "beat_id": "beat.foyer_watch",
                            }
                        ],
                    }
                ],
                "beats": [
                    {
                        "beat_id": "beat.foyer_watch",
                        "title": "观察前厅登记簿",
                        "start_unlocked": True,
                    }
                ],
            },
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]
    checkpoint = _create_checkpoint(
        client,
        session_id,
        label="含 objective runtime 的检查点",
        operator_id=KEEPER_ID,
    )["checkpoint"]

    response = client.get(
        f"/playtest/sessions/{session_id}/checkpoints/{checkpoint['checkpoint_id']}/export"
    )

    assert response.status_code == 200
    html = response.text
    assert "&quot;objective_runtime&quot;: {" in html
    assert "&quot;activation_source&quot;: &quot;imported_scaffold&quot;" in html


def test_checkpoint_ui_export_includes_objective_consequence_runtime(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "scenario": make_scenario(
                start_scene_id="scene.lobby",
                scenes=[
                    {
                        "scene_id": "scene.lobby",
                        "title": "旅店前厅",
                        "summary": "调查员在前厅检查账房钥匙留下的灰痕。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.floorplan"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.lobby.observe_keeper",
                                "text": "确认老板是否在掩饰账房去向",
                                "beat_id": "beat.lobby_pressure",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.office",
                        "title": "旅店账房",
                        "summary": "账房里堆着旧账册和发黄的维修单。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.floorplan",
                        "title": "旧图纸",
                        "text": "旧图纸显示账房后方原本有通往地下储物间的通道。",
                        "visibility_scope": "kp_only",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.lobby_pressure",
                        "title": "在前厅确认账房线索",
                        "start_unlocked": True,
                        "next_beats": ["beat.office_handoff"],
                        "complete_conditions": {
                            "clue_discovered": {"clue_id": "clue.floorplan"}
                        },
                        "consequences": [
                            {
                                "reveal_scenes": [{"scene_id": "scene.office"}],
                                "unlock_beat_ids": ["beat.office_records"],
                                "mark_scene_objectives_complete": [
                                    {
                                        "objective_id": "objective.lobby.observe_keeper",
                                        "scene_id": "scene.lobby",
                                    }
                                ],
                            }
                        ],
                    },
                    {
                        "beat_id": "beat.office_records",
                        "title": "进入账房继续调查",
                    },
                    {
                        "beat_id": "beat.office_handoff",
                        "title": "沿前厅痕迹继续追查",
                        "unlock_when": {
                            "current_scene_in": {
                                "scene_ids": ["scene.office"],
                            }
                        },
                    },
                ],
            ),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我翻出旧图纸，确认账房通道真实存在。",
            "structured_action": {"type": "inspect_lobby_records"},
            "effects": {
                "clue_state_effects": [
                    {
                        "clue_id": "clue.floorplan",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "inspect_lobby_records",
                    }
                ]
            },
        },
    )
    assert action_response.status_code == 202
    action_payload = action_response.json()
    checkpoint = _create_checkpoint(
        client,
        session_id,
        label="含 objective consequence runtime 的检查点",
        operator_id=KEEPER_ID,
    )["checkpoint"]

    response = client.get(
        f"/playtest/sessions/{session_id}/checkpoints/{checkpoint['checkpoint_id']}/export"
    )

    assert response.status_code == 200
    html = response.text
    assert "&quot;objective_runtime&quot;: {" in html
    assert "&quot;scene_gate_owned_residual_runtime&quot;: {" in html
    assert "&quot;normalized_source_refs&quot;: [" in html
    assert "&quot;consequence_source&quot;: &quot;beat_consequence&quot;" in html
    assert "&quot;attribution_mode&quot;: &quot;objective_scoped&quot;" in html
    assert "&quot;source_ref_origin&quot;: &quot;objective_triggered_gate&quot;" in html
    assert "&quot;source_ref_origin&quot;: &quot;scene_gate_residual_beat&quot;" in html
    assert "&quot;ownership_status&quot;: &quot;owned&quot;" in html
    assert "&quot;residual_beat_refs&quot;: [" in html
    assert "&quot;beat.office_handoff&quot;" in html
    assert "&quot;ownership_mode&quot;: &quot;scene_gate_owned&quot;" in html
    assert "&quot;residual_source&quot;: &quot;scene_reveal&quot;" in html
    assert f"&quot;applied_by_action_id&quot;: &quot;{action_payload['authoritative_action']['action_id']}&quot;" in html
    assert f"&quot;applied_at_version&quot;: {action_payload['state_version']}" in html


def test_checkpoint_ui_export_includes_unresolved_residual_runtime(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "scenario": make_scenario(
                start_scene_id="scene.lobby",
                scenes=[
                    {
                        "scene_id": "scene.lobby",
                        "title": "旅店前厅",
                        "summary": "前厅里散着通往账房与地下入口的模糊线索。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.shared_key"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.lobby.shared_route",
                                "text": "确认钥匙串究竟对应哪条隐秘通道",
                                "beat_id": "beat.lobby_shared_route",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.office",
                        "title": "旅店账房",
                        "summary": "账房深处传来翻动账页的声音。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                    {
                        "scene_id": "scene.cellar",
                        "title": "地下储物间",
                        "summary": "潮湿台阶通向被封住一半的储物间。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.shared_key",
                        "title": "共用钥匙串",
                        "text": "钥匙串同时挂着账房与地下入口的旧编号。",
                        "visibility_scope": "kp_only",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.lobby_shared_route",
                        "title": "确认钥匙串的双重指向",
                        "start_unlocked": True,
                        "next_beats": ["beat.ambiguous_route_followup"],
                        "complete_conditions": {
                            "clue_discovered": {"clue_id": "clue.shared_key"}
                        },
                        "consequences": [
                            {
                                "reveal_scenes": [{"scene_id": "scene.office"}],
                                "mark_scene_objectives_complete": [
                                    {
                                        "objective_id": "objective.lobby.shared_route",
                                        "scene_id": "scene.lobby",
                                    }
                                ],
                            },
                            {
                                "reveal_scenes": [{"scene_id": "scene.cellar"}],
                            },
                        ],
                    },
                    {
                        "beat_id": "beat.ambiguous_route_followup",
                        "title": "追查账房与地下入口之间的共用路线",
                        "unlock_when": {
                            "current_scene_in": {
                                "scene_ids": ["scene.office", "scene.cellar"],
                            }
                        },
                    },
                ],
            ),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我比对钥匙串上的旧编号，确认它同时指向账房和地下入口。",
            "structured_action": {"type": "inspect_shared_key"},
            "effects": {
                "clue_state_effects": [
                    {
                        "clue_id": "clue.shared_key",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "inspect_shared_key",
                    }
                ]
            },
        },
    )
    assert action_response.status_code == 202
    action_payload = action_response.json()
    checkpoint = _create_checkpoint(
        client,
        session_id,
        label="含 unresolved residual runtime 的检查点",
        operator_id=KEEPER_ID,
    )["checkpoint"]

    response = client.get(
        f"/playtest/sessions/{session_id}/checkpoints/{checkpoint['checkpoint_id']}/export"
    )

    assert response.status_code == 200
    html = response.text
    assert "&quot;unresolved_residual_runtime&quot;: {" in html
    assert "&quot;unresolved_scope&quot;: &quot;beat_follow_up&quot;" in html
    assert "&quot;unresolved_mode&quot;: &quot;mixed_scene_gate_beat_overlap&quot;" in html
    assert "&quot;beat.ambiguous_route_followup&quot;" in html
    assert f"&quot;applied_by_action_id&quot;: &quot;{action_payload['authoritative_action']['action_id']}&quot;" in html
    assert f"&quot;applied_at_version&quot;: {action_payload['state_version']}" in html


def test_checkpoint_ui_export_includes_beat_owned_normalized_source_refs(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "scenario": make_scenario(
                start_scene_id="scene.setup",
                scenes=[
                    {
                        "scene_id": "scene.setup",
                        "title": "旅店前厅",
                        "summary": "调查员盯着地板上的新鲜泥痕。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.floor_trace"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.setup.trace",
                                "text": "确认灰痕是否真的通向更深处",
                                "beat_id": "beat.setup_trace",
                            }
                        ],
                    }
                ],
                clues=[
                    {
                        "clue_id": "clue.floor_trace",
                        "title": "地板灰痕",
                        "text": "灰痕一路延伸向后门。",
                        "visibility_scope": "kp_only",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.setup_trace",
                        "title": "确认灰痕方向",
                        "start_unlocked": True,
                        "next_beats": ["beat.hallway_followup"],
                        "complete_conditions": {
                            "clue_discovered": {"clue_id": "clue.floor_trace"}
                        },
                        "consequences": [
                            {
                                "mark_scene_objectives_complete": [
                                    {
                                        "objective_id": "objective.setup.trace",
                                        "scene_id": "scene.setup",
                                    }
                                ]
                            }
                        ],
                    },
                    {
                        "beat_id": "beat.hallway_followup",
                        "title": "沿灰痕继续推进",
                    },
                ],
            ),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我蹲下确认灰痕确实延伸向后门。",
            "structured_action": {"type": "inspect_trace"},
            "effects": {
                "clue_state_effects": [
                    {
                        "clue_id": "clue.floor_trace",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "inspect_trace",
                    }
                ]
            },
        },
    )
    assert action_response.status_code == 202
    checkpoint = _create_checkpoint(
        client,
        session_id,
        label="含 beat-owned source refs 的检查点",
        operator_id=KEEPER_ID,
    )["checkpoint"]

    response = client.get(
        f"/playtest/sessions/{session_id}/checkpoints/{checkpoint['checkpoint_id']}/export"
    )

    assert response.status_code == 200
    html = response.text
    assert "&quot;beat_owned_fallback_runtime&quot;: {" in html
    assert "&quot;follow_up_beat_refs&quot;: [" in html
    assert "&quot;normalized_source_refs&quot;: [" in html
    assert "&quot;source_ref_origin&quot;: &quot;beat_owned_follow_up&quot;" in html
    assert "&quot;ownership_status&quot;: &quot;owned&quot;" in html
    assert "&quot;target_kind&quot;: &quot;beat&quot;" in html
    assert "&quot;beat.hallway_followup&quot;" in html
    assert "&quot;ownership_mode&quot;: &quot;default_next_beat_progression&quot;" in html


def test_checkpoint_exported_snapshot_rebuilds_keeper_consequence_source_index() -> None:
    source_client, source_run_dir = _make_cross_environment_client("keeper_source_index_source")
    target_client, target_run_dir = _make_cross_environment_client("keeper_source_index_target")
    try:
        with source_client, target_client:
            start_response = source_client.post(
                "/sessions/start",
                json={
                    "keeper_name": "KP",
                    "scenario": make_scenario(
                        start_scene_id="scene.lobby",
                        scenes=[
                            {
                                "scene_id": "scene.lobby",
                                "title": "旅店前厅",
                                "summary": "调查员在前厅检查账房钥匙留下的灰痕。",
                                "phase": "setup",
                                "revealed": True,
                                "linked_clue_ids": ["clue.floorplan"],
                                "scene_objectives": [
                                    {
                                        "objective_id": "objective.lobby.observe_keeper",
                                        "text": "确认老板是否在掩饰账房去向",
                                        "beat_id": "beat.lobby_pressure",
                                    }
                                ],
                            },
                            {
                                "scene_id": "scene.office",
                                "title": "旅店账房",
                                "summary": "账房里堆着旧账册和发黄的维修单。",
                                "phase": "investigation",
                                "revealed": False,
                            },
                        ],
                        clues=[
                            {
                                "clue_id": "clue.floorplan",
                                "title": "旧图纸",
                                "text": "旧图纸显示账房后方原本有通往地下储物间的通道。",
                                "visibility_scope": "kp_only",
                            }
                        ],
                        beats=[
                            {
                                "beat_id": "beat.lobby_pressure",
                                "title": "在前厅确认账房线索",
                                "start_unlocked": True,
                                "next_beats": ["beat.office_handoff"],
                                "complete_conditions": {
                                    "clue_discovered": {"clue_id": "clue.floorplan"}
                                },
                                "consequences": [
                                    {
                                        "reveal_scenes": [{"scene_id": "scene.office"}],
                                        "unlock_beat_ids": ["beat.office_records"],
                                        "mark_scene_objectives_complete": [
                                            {
                                                "objective_id": "objective.lobby.observe_keeper",
                                                "scene_id": "scene.lobby",
                                            }
                                        ],
                                    }
                                ],
                            },
                            {
                                "beat_id": "beat.office_records",
                                "title": "进入账房继续调查",
                            },
                            {
                                "beat_id": "beat.office_handoff",
                                "title": "沿前厅痕迹继续追查",
                                "unlock_when": {
                                    "current_scene_in": {
                                        "scene_ids": ["scene.office"],
                                    }
                                },
                            },
                        ],
                    ),
                    "participants": [make_participant("investigator-1", "林舟")],
                },
            )
            assert start_response.status_code == 201
            session_id = start_response.json()["session_id"]

            action_response = source_client.post(
                f"/sessions/{session_id}/player-action",
                json={
                    "actor_id": "investigator-1",
                    "action_text": "我翻出旧图纸，确认账房通道真实存在。",
                    "structured_action": {"type": "inspect_lobby_records"},
                    "effects": {
                        "clue_state_effects": [
                            {
                                "clue_id": "clue.floorplan",
                                "status": "shared_with_party",
                                "share_with_party": True,
                                "add_discovered_by": ["investigator-1"],
                                "discovered_via": "inspect_lobby_records",
                            }
                        ]
                    },
                },
            )
            assert action_response.status_code == 202
            action_payload = action_response.json()
            checkpoint = _create_checkpoint(
                source_client,
                session_id,
                label="跨环境 keeper source index",
                operator_id=KEEPER_ID,
            )["checkpoint"]
            export_payload = _export_checkpoint(
                source_client,
                session_id,
                checkpoint["checkpoint_id"],
            )

            imported = _import_snapshot(
                target_client,
                export_payload["checkpoint"]["snapshot_payload"],
            )
            imported_session_id = imported["new_session_id"]
            keeper_state = target_client.get(
                f"/sessions/{imported_session_id}/state",
                params={"viewer_role": "keeper"},
            ).json()
            operator_snapshot = keeper_state["canonical_projection"][
                "keeper_operator_turn_snapshot"
            ]
            assert operator_snapshot["session_id"] == imported_session_id
            assert operator_snapshot["state_version"] == keeper_state["state_version"]
            assert operator_snapshot["projection_generated_from_version"] == (
                keeper_state["state_version"]
            )
            assert operator_snapshot["top_source_index_keys"]
            imported_keeper_dashboard = target_client.get(
                f"/playtest/sessions/{imported_session_id}/keeper"
            )
            assert imported_keeper_dashboard.status_code == 200
            imported_keeper_html = imported_keeper_dashboard.text
            assert "Keeper Operator Turn Snapshot" in imported_keeper_html
            assert "Consequence & coverage" in imported_keeper_html
            assert operator_snapshot["top_source_index_keys"][0] in imported_keeper_html
            office_records_entry_key = make_keeper_source_entry_key(
                owning_layer="objective_owned",
                owning_entity_id="objective.lobby.observe_keeper",
                source_ref_id="beat.office_records",
                source_ref_kind="beat_ref",
                source_ref_origin="objective_triggered_beat",
                target_kind="beat",
                ownership_status="owned",
                visibility_hint="target_unknown",
                applied_by_action_id=action_payload["authoritative_action"]["action_id"],
                applied_at_version=action_payload["state_version"],
            )
            office_scene_entry_key = make_keeper_source_entry_key(
                owning_layer="objective_owned",
                owning_entity_id="objective.lobby.observe_keeper",
                source_ref_id="scene.office",
                source_ref_kind="gate_ref",
                source_ref_origin="objective_triggered_gate",
                target_kind="scene",
                ownership_status="owned",
                visibility_hint="target_visible",
                applied_by_action_id=action_payload["authoritative_action"]["action_id"],
                applied_at_version=action_payload["state_version"],
            )
            office_handoff_entry_key = make_keeper_source_entry_key(
                owning_layer="scene_gate_owned_residual",
                owning_entity_id="gate:scene.lobby->scene.office",
                source_ref_id="beat.office_handoff",
                source_ref_kind="beat_ref",
                source_ref_origin="scene_gate_residual_beat",
                target_kind="beat",
                ownership_status="owned",
                visibility_hint="target_visible",
                applied_by_action_id=action_payload["authoritative_action"]["action_id"],
                applied_at_version=action_payload["state_version"],
            )

            assert keeper_state["canonical_projection"]["keeper_consequence_source_index"] == {
                "entries": [
                    {
                        "source_ref_id": "beat.office_records",
                        "source_ref_kind": "beat_ref",
                        "source_ref_origin": "objective_triggered_beat",
                        "target_kind": "beat",
                        "ownership_status": "owned",
                        "visibility_hint": "target_unknown",
                        "owning_layer": "objective_owned",
                        "owning_entity_id": "objective.lobby.observe_keeper",
                        "applied_by_action_id": action_payload["authoritative_action"]["action_id"],
                        "applied_at_version": action_payload["state_version"],
                        "source_index_key": office_records_entry_key,
                        "entry_key": office_records_entry_key,
                        "bucket_keys": [
                            make_keeper_source_bucket_key(
                                source_ref_id="beat.office_records",
                                source_ref_kind="beat_ref",
                            )
                        ],
                        "membership_keys": [
                            make_keeper_owning_entity_membership_key(
                                owning_layer="objective_owned",
                                owning_entity_id="objective.lobby.observe_keeper",
                            )
                        ],
                        "edge_keys": [
                            "=>".join(
                                [
                                    make_keeper_source_bucket_key(
                                        source_ref_id="beat.office_records",
                                        source_ref_kind="beat_ref",
                                    ),
                                    make_keeper_owning_entity_membership_key(
                                        owning_layer="objective_owned",
                                        owning_entity_id="objective.lobby.observe_keeper",
                                    ),
                                ]
                            )
                        ],
                        "relation_keys": build_keeper_source_entry_relation_keys(
                            source_index_key=office_records_entry_key,
                            bucket_keys=[
                                make_keeper_source_bucket_key(
                                    source_ref_id="beat.office_records",
                                    source_ref_kind="beat_ref",
                                )
                            ],
                            membership_keys=[
                                make_keeper_owning_entity_membership_key(
                                    owning_layer="objective_owned",
                                    owning_entity_id="objective.lobby.observe_keeper",
                                )
                            ],
                            edge_keys=[
                                "=>".join(
                                    [
                                        make_keeper_source_bucket_key(
                                            source_ref_id="beat.office_records",
                                            source_ref_kind="beat_ref",
                                        ),
                                        make_keeper_owning_entity_membership_key(
                                            owning_layer="objective_owned",
                                            owning_entity_id="objective.lobby.observe_keeper",
                                        ),
                                    ]
                                )
                            ],
                        ),
                        **build_keeper_source_entry_typed_relation_key_aliases(
                            source_index_key=office_records_entry_key,
                            bucket_keys=[
                                make_keeper_source_bucket_key(
                                    source_ref_id="beat.office_records",
                                    source_ref_kind="beat_ref",
                                )
                            ],
                            membership_keys=[
                                make_keeper_owning_entity_membership_key(
                                    owning_layer="objective_owned",
                                    owning_entity_id="objective.lobby.observe_keeper",
                                )
                            ],
                            edge_keys=[
                                "=>".join(
                                    [
                                        make_keeper_source_bucket_key(
                                            source_ref_id="beat.office_records",
                                            source_ref_kind="beat_ref",
                                        ),
                                        make_keeper_owning_entity_membership_key(
                                            owning_layer="objective_owned",
                                            owning_entity_id="objective.lobby.observe_keeper",
                                        ),
                                    ]
                                )
                            ],
                        ),
                        **build_keeper_source_entry_typed_relation_group_key_alias(
                            source_index_key=office_records_entry_key,
                        ),
                    },
                    {
                        "source_ref_id": "scene.office",
                        "source_ref_kind": "gate_ref",
                        "source_ref_origin": "objective_triggered_gate",
                        "target_kind": "scene",
                        "ownership_status": "owned",
                        "visibility_hint": "target_visible",
                        "owning_layer": "objective_owned",
                        "owning_entity_id": "objective.lobby.observe_keeper",
                        "applied_by_action_id": action_payload["authoritative_action"]["action_id"],
                        "applied_at_version": action_payload["state_version"],
                        "source_index_key": office_scene_entry_key,
                        "entry_key": office_scene_entry_key,
                        "bucket_keys": [
                            make_keeper_source_bucket_key(
                                source_ref_id="scene.office",
                                source_ref_kind="gate_ref",
                            )
                        ],
                        "membership_keys": [
                            make_keeper_owning_entity_membership_key(
                                owning_layer="objective_owned",
                                owning_entity_id="objective.lobby.observe_keeper",
                            )
                        ],
                        "edge_keys": [
                            "=>".join(
                                [
                                    make_keeper_source_bucket_key(
                                        source_ref_id="scene.office",
                                        source_ref_kind="gate_ref",
                                    ),
                                    make_keeper_owning_entity_membership_key(
                                        owning_layer="objective_owned",
                                        owning_entity_id="objective.lobby.observe_keeper",
                                    ),
                                ]
                            )
                        ],
                        "relation_keys": build_keeper_source_entry_relation_keys(
                            source_index_key=office_scene_entry_key,
                            bucket_keys=[
                                make_keeper_source_bucket_key(
                                    source_ref_id="scene.office",
                                    source_ref_kind="gate_ref",
                                )
                            ],
                            membership_keys=[
                                make_keeper_owning_entity_membership_key(
                                    owning_layer="objective_owned",
                                    owning_entity_id="objective.lobby.observe_keeper",
                                )
                            ],
                            edge_keys=[
                                "=>".join(
                                    [
                                        make_keeper_source_bucket_key(
                                            source_ref_id="scene.office",
                                            source_ref_kind="gate_ref",
                                        ),
                                        make_keeper_owning_entity_membership_key(
                                            owning_layer="objective_owned",
                                            owning_entity_id="objective.lobby.observe_keeper",
                                        ),
                                    ]
                                )
                            ],
                        ),
                        **build_keeper_source_entry_typed_relation_key_aliases(
                            source_index_key=office_scene_entry_key,
                            bucket_keys=[
                                make_keeper_source_bucket_key(
                                    source_ref_id="scene.office",
                                    source_ref_kind="gate_ref",
                                )
                            ],
                            membership_keys=[
                                make_keeper_owning_entity_membership_key(
                                    owning_layer="objective_owned",
                                    owning_entity_id="objective.lobby.observe_keeper",
                                )
                            ],
                            edge_keys=[
                                "=>".join(
                                    [
                                        make_keeper_source_bucket_key(
                                            source_ref_id="scene.office",
                                            source_ref_kind="gate_ref",
                                        ),
                                        make_keeper_owning_entity_membership_key(
                                            owning_layer="objective_owned",
                                            owning_entity_id="objective.lobby.observe_keeper",
                                        ),
                                    ]
                                )
                            ],
                        ),
                        **build_keeper_source_entry_typed_relation_group_key_alias(
                            source_index_key=office_scene_entry_key,
                        ),
                    },
                    {
                        "source_ref_id": "beat.office_handoff",
                        "source_ref_kind": "beat_ref",
                        "source_ref_origin": "scene_gate_residual_beat",
                        "target_kind": "beat",
                        "ownership_status": "owned",
                        "visibility_hint": "target_visible",
                        "owning_layer": "scene_gate_owned_residual",
                        "owning_entity_id": "gate:scene.lobby->scene.office",
                        "applied_by_action_id": action_payload["authoritative_action"]["action_id"],
                        "applied_at_version": action_payload["state_version"],
                        "source_index_key": office_handoff_entry_key,
                        "entry_key": office_handoff_entry_key,
                        "bucket_keys": [
                            make_keeper_source_bucket_key(
                                source_ref_id="beat.office_handoff",
                                source_ref_kind="beat_ref",
                            )
                        ],
                        "membership_keys": [
                            make_keeper_owning_entity_membership_key(
                                owning_layer="scene_gate_owned_residual",
                                owning_entity_id="gate:scene.lobby->scene.office",
                            )
                        ],
                        "edge_keys": [
                            "=>".join(
                                [
                                    make_keeper_source_bucket_key(
                                        source_ref_id="beat.office_handoff",
                                        source_ref_kind="beat_ref",
                                    ),
                                    make_keeper_owning_entity_membership_key(
                                        owning_layer="scene_gate_owned_residual",
                                        owning_entity_id="gate:scene.lobby->scene.office",
                                    ),
                                ]
                            )
                        ],
                        "relation_keys": build_keeper_source_entry_relation_keys(
                            source_index_key=office_handoff_entry_key,
                            bucket_keys=[
                                make_keeper_source_bucket_key(
                                    source_ref_id="beat.office_handoff",
                                    source_ref_kind="beat_ref",
                                )
                            ],
                            membership_keys=[
                                make_keeper_owning_entity_membership_key(
                                    owning_layer="scene_gate_owned_residual",
                                    owning_entity_id="gate:scene.lobby->scene.office",
                                )
                            ],
                            edge_keys=[
                                "=>".join(
                                    [
                                        make_keeper_source_bucket_key(
                                            source_ref_id="beat.office_handoff",
                                            source_ref_kind="beat_ref",
                                        ),
                                        make_keeper_owning_entity_membership_key(
                                            owning_layer="scene_gate_owned_residual",
                                            owning_entity_id="gate:scene.lobby->scene.office",
                                        ),
                                    ]
                                )
                            ],
                        ),
                        **build_keeper_source_entry_typed_relation_key_aliases(
                            source_index_key=office_handoff_entry_key,
                            bucket_keys=[
                                make_keeper_source_bucket_key(
                                    source_ref_id="beat.office_handoff",
                                    source_ref_kind="beat_ref",
                                )
                            ],
                            membership_keys=[
                                make_keeper_owning_entity_membership_key(
                                    owning_layer="scene_gate_owned_residual",
                                    owning_entity_id="gate:scene.lobby->scene.office",
                                )
                            ],
                            edge_keys=[
                                "=>".join(
                                    [
                                        make_keeper_source_bucket_key(
                                            source_ref_id="beat.office_handoff",
                                            source_ref_kind="beat_ref",
                                        ),
                                        make_keeper_owning_entity_membership_key(
                                            owning_layer="scene_gate_owned_residual",
                                            owning_entity_id="gate:scene.lobby->scene.office",
                                        ),
                                    ]
                                )
                            ],
                        ),
                        **build_keeper_source_entry_typed_relation_group_key_alias(
                            source_index_key=office_handoff_entry_key,
                        ),
                    },
                ]
            }
            assert keeper_state["canonical_projection"]["keeper_consequence_source_entry_map"] == {
                "entries_by_key": build_keeper_source_entry_map(
                    keeper_state["canonical_projection"]["keeper_consequence_source_index"]["entries"]
                )
            }
            keeper_source_index_map = keeper_state["canonical_projection"][
                "keeper_consequence_source_index_map"
            ]
            assert keeper_source_index_map == {
                "entries_by_key": build_keeper_source_index_map(
                    keeper_state["canonical_projection"]["keeper_consequence_source_index"]["entries"]
                )
            }
            assert all(
                entry["source_index_key"] == entry["entry_key"]
                for entry in keeper_state["canonical_projection"]["keeper_consequence_source_index"]["entries"]
            )
            assert keeper_state["canonical_projection"][
                "keeper_owning_entity_consequence_memberships"
            ] == build_keeper_owning_entity_membership_map(
                keeper_state["canonical_projection"]["keeper_consequence_source_index"]["entries"]
            )
            keeper_membership_map = keeper_state["canonical_projection"][
                "keeper_owning_entity_consequence_membership_map"
            ]
            assert keeper_membership_map == build_keeper_owning_entity_membership_lookup_map(
                keeper_state["canonical_projection"]["keeper_consequence_source_index"]["entries"]
            )
            objective_membership_key = make_keeper_owning_entity_membership_key(
                owning_layer="objective_owned",
                owning_entity_id="objective.lobby.observe_keeper",
            )
            scene_gate_membership_key = make_keeper_owning_entity_membership_key(
                owning_layer="scene_gate_owned_residual",
                owning_entity_id="gate:scene.lobby->scene.office",
            )
            office_handoff_bucket_key = make_keeper_source_bucket_key(
                source_ref_id="beat.office_handoff",
                source_ref_kind="beat_ref",
            )
            office_records_bucket_key = make_keeper_source_bucket_key(
                source_ref_id="beat.office_records",
                source_ref_kind="beat_ref",
            )
            office_scene_bucket_key = make_keeper_source_bucket_key(
                source_ref_id="scene.office",
                source_ref_kind="gate_ref",
            )
            assert keeper_state["canonical_projection"]["keeper_consequence_source_buckets"] == {
                "buckets": [
                    {
                        "bucket_key": office_handoff_bucket_key,
                        "source_ref_id": "beat.office_handoff",
                        "source_ref_kind": "beat_ref",
                        "source_ref_origins": ["scene_gate_residual_beat"],
                        "target_kinds": ["beat"],
                        "entry_count": 1,
                        "layer_memberships": ["scene_gate_owned_residual"],
                        "owning_entity_refs": ["gate:scene.lobby->scene.office"],
                        "ownership_statuses": ["owned"],
                        "visibility_hints": ["target_visible"],
                        "applied_action_ids": [action_payload["authoritative_action"]["action_id"]],
                        "applied_versions": [action_payload["state_version"]],
                        "flat_entry_keys": [office_handoff_entry_key],
                        "source_index_keys": [office_handoff_entry_key],
                        "relation_keys": build_keeper_relation_keys(
                            source_index_keys=[office_handoff_entry_key],
                            relation_kind="bucket",
                            related_key=office_handoff_bucket_key,
                        ),
                        "typed_relation_group_keys": build_keeper_typed_relation_group_keys(
                            source_index_keys=[office_handoff_entry_key],
                        ),
                        "typed_coverage_group_keys": build_keeper_typed_coverage_group_keys(
                            source_index_keys=[office_handoff_entry_key],
                        ),
                        "typed_coverage_group_owner_coverage_keys": (
                            build_keeper_typed_relation_group_coverage_keys(
                                coverage_kind="bucket",
                                owner_key=office_handoff_bucket_key,
                            )
                        ),
                        "typed_relation_group_coverage_keys": (
                            build_keeper_typed_relation_group_coverage_keys(
                                coverage_kind="bucket",
                                owner_key=office_handoff_bucket_key,
                            )
                        ),
                        "owning_entity_membership_keys": [scene_gate_membership_key],
                    },
                    {
                        "bucket_key": office_records_bucket_key,
                        "source_ref_id": "beat.office_records",
                        "source_ref_kind": "beat_ref",
                        "source_ref_origins": ["objective_triggered_beat"],
                        "target_kinds": ["beat"],
                        "entry_count": 1,
                        "layer_memberships": ["objective_owned"],
                        "owning_entity_refs": ["objective.lobby.observe_keeper"],
                        "ownership_statuses": ["owned"],
                        "visibility_hints": ["target_unknown"],
                        "applied_action_ids": [action_payload["authoritative_action"]["action_id"]],
                        "applied_versions": [action_payload["state_version"]],
                        "flat_entry_keys": [office_records_entry_key],
                        "source_index_keys": [office_records_entry_key],
                        "relation_keys": build_keeper_relation_keys(
                            source_index_keys=[office_records_entry_key],
                            relation_kind="bucket",
                            related_key=office_records_bucket_key,
                        ),
                        "typed_relation_group_keys": build_keeper_typed_relation_group_keys(
                            source_index_keys=[office_records_entry_key],
                        ),
                        "typed_coverage_group_keys": build_keeper_typed_coverage_group_keys(
                            source_index_keys=[office_records_entry_key],
                        ),
                        "typed_coverage_group_owner_coverage_keys": (
                            build_keeper_typed_relation_group_coverage_keys(
                                coverage_kind="bucket",
                                owner_key=office_records_bucket_key,
                            )
                        ),
                        "typed_relation_group_coverage_keys": (
                            build_keeper_typed_relation_group_coverage_keys(
                                coverage_kind="bucket",
                                owner_key=office_records_bucket_key,
                            )
                        ),
                        "owning_entity_membership_keys": [objective_membership_key],
                    },
                    {
                        "bucket_key": office_scene_bucket_key,
                        "source_ref_id": "scene.office",
                        "source_ref_kind": "gate_ref",
                        "source_ref_origins": ["objective_triggered_gate"],
                        "target_kinds": ["scene"],
                        "entry_count": 1,
                        "layer_memberships": ["objective_owned"],
                        "owning_entity_refs": ["objective.lobby.observe_keeper"],
                        "ownership_statuses": ["owned"],
                        "visibility_hints": ["target_visible"],
                        "applied_action_ids": [action_payload["authoritative_action"]["action_id"]],
                        "applied_versions": [action_payload["state_version"]],
                        "flat_entry_keys": [office_scene_entry_key],
                        "source_index_keys": [office_scene_entry_key],
                        "relation_keys": build_keeper_relation_keys(
                            source_index_keys=[office_scene_entry_key],
                            relation_kind="bucket",
                            related_key=office_scene_bucket_key,
                        ),
                        "typed_relation_group_keys": build_keeper_typed_relation_group_keys(
                            source_index_keys=[office_scene_entry_key],
                        ),
                        "typed_coverage_group_keys": build_keeper_typed_coverage_group_keys(
                            source_index_keys=[office_scene_entry_key],
                        ),
                        "typed_coverage_group_owner_coverage_keys": (
                            build_keeper_typed_relation_group_coverage_keys(
                                coverage_kind="bucket",
                                owner_key=office_scene_bucket_key,
                            )
                        ),
                        "typed_relation_group_coverage_keys": (
                            build_keeper_typed_relation_group_coverage_keys(
                                coverage_kind="bucket",
                                owner_key=office_scene_bucket_key,
                            )
                        ),
                        "owning_entity_membership_keys": [objective_membership_key],
                    },
                ]
            }
            keeper_source_bucket_map = keeper_state["canonical_projection"][
                "keeper_consequence_source_bucket_map"
            ]
            assert keeper_source_bucket_map == {
                "buckets_by_key": build_keeper_source_bucket_map(
                    keeper_state["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
                )
            }
            keeper_source_entity_edges = keeper_state["canonical_projection"][
                "keeper_consequence_source_entity_edges"
            ]
            assert keeper_source_entity_edges == build_keeper_source_entity_edge_projection(
                buckets=keeper_state["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"],
                memberships_by_key=keeper_state["canonical_projection"][
                    "keeper_owning_entity_consequence_memberships"
                ]["memberships_by_key"],
                entries_by_key=keeper_state["canonical_projection"][
                    "keeper_consequence_source_entry_map"
                ]["entries_by_key"],
            )
            keeper_source_entity_edge_map = keeper_state["canonical_projection"][
                "keeper_consequence_source_entity_edge_map"
            ]
            assert keeper_source_entity_edge_map == {
                "edges_by_key": build_keeper_source_entity_edge_map(keeper_source_entity_edges["edges"])
            }
            keeper_source_entry_relations = keeper_state["canonical_projection"][
                "keeper_consequence_source_entry_relations"
            ]
            assert keeper_source_entry_relations == build_keeper_source_entry_relation_projection(
                keeper_state["canonical_projection"]["keeper_consequence_source_index"]["entries"]
            )
            keeper_source_entry_relation_map = keeper_state["canonical_projection"][
                "keeper_consequence_source_entry_relation_map"
            ]
            assert keeper_source_entry_relation_map == {
                "relations_by_key": build_keeper_source_entry_relation_map(
                    keeper_source_entry_relations["relations"]
                )
            }
            keeper_source_entry_typed_relation_groups = keeper_state[
                "canonical_projection"
            ]["keeper_consequence_source_entry_typed_relation_groups"]
            assert keeper_source_entry_typed_relation_groups == (
                build_keeper_source_entry_typed_relation_group_projection(
                    keeper_state["canonical_projection"][
                        "keeper_consequence_source_index"
                    ]["entries"],
                    coverages_by_key=keeper_state["canonical_projection"][
                        "keeper_consequence_typed_relation_group_coverage_map"
                    ]["coverages_by_key"],
                )
            )
            keeper_source_entry_typed_relation_group_map = keeper_state[
                "canonical_projection"
            ]["keeper_consequence_source_entry_typed_relation_group_map"]
            assert keeper_source_entry_typed_relation_group_map == {
                "groups_by_key": build_keeper_source_entry_typed_relation_group_map(
                    keeper_source_entry_typed_relation_groups["groups"]
                )
            }
            keeper_typed_relation_group_coverages = keeper_state["canonical_projection"][
                "keeper_consequence_typed_relation_group_coverages"
            ]
            assert keeper_typed_relation_group_coverages == (
                build_keeper_typed_relation_group_coverage_projection(
                    buckets=keeper_state["canonical_projection"][
                        "keeper_consequence_source_buckets"
                    ]["buckets"],
                    memberships_by_key=keeper_state["canonical_projection"][
                        "keeper_owning_entity_consequence_memberships"
                    ]["memberships_by_key"],
                    edges=keeper_state["canonical_projection"][
                        "keeper_consequence_source_entity_edges"
                    ]["edges"],
                )
            )
            keeper_typed_relation_group_coverage_map = keeper_state["canonical_projection"][
                "keeper_consequence_typed_relation_group_coverage_map"
            ]
            assert keeper_typed_relation_group_coverage_map == {
                "coverages_by_key": build_keeper_typed_relation_group_coverage_map(
                    keeper_typed_relation_group_coverages["coverages"]
                )
            }
            coverages_by_key = keeper_typed_relation_group_coverage_map["coverages_by_key"]
            assert all(
                coverage["coverage_key"] in coverages_by_key
                and coverages_by_key[coverage["coverage_key"]] == coverage
                for coverage in keeper_typed_relation_group_coverages["coverages"]
            )
            typed_relation_groups_by_source_index_key = (
                keeper_source_entry_typed_relation_group_map["groups_by_key"]
            )
            assert keeper_typed_relation_group_coverage_owner_refs_are_consistent(
                coverages_by_key=coverages_by_key,
                typed_relation_groups_by_key=typed_relation_groups_by_source_index_key,
                buckets_by_key=keeper_state["canonical_projection"][
                    "keeper_consequence_source_bucket_map"
                ]["buckets_by_key"],
                memberships_by_key=keeper_state["canonical_projection"][
                    "keeper_owning_entity_consequence_membership_map"
                ]["memberships_by_key"],
                edges_by_key=keeper_state["canonical_projection"][
                    "keeper_consequence_source_entity_edge_map"
                ]["edges_by_key"],
                typed_coverage_groups_by_key=keeper_state["canonical_projection"][
                    "keeper_consequence_source_entry_typed_coverage_group_map"
                ]["groups_by_key"],
            )
            keeper_typed_coverage_group_owner_coverages = keeper_state[
                "canonical_projection"
            ]["keeper_consequence_typed_coverage_group_owner_coverages"]
            assert keeper_typed_coverage_group_owner_coverages == (
                build_keeper_typed_coverage_group_owner_coverage_projection(
                    buckets=keeper_state["canonical_projection"][
                        "keeper_consequence_source_buckets"
                    ]["buckets"],
                    memberships_by_key=keeper_state["canonical_projection"][
                        "keeper_owning_entity_consequence_memberships"
                    ]["memberships_by_key"],
                    edges=keeper_state["canonical_projection"][
                        "keeper_consequence_source_entity_edges"
                    ]["edges"],
                )
            )
            assert {"bucket", "membership", "edge"} == {
                coverage["coverage_kind"]
                for coverage in keeper_typed_coverage_group_owner_coverages["coverages"]
            }
            keeper_typed_coverage_group_owner_coverage_map = keeper_state[
                "canonical_projection"
            ]["keeper_consequence_typed_coverage_group_owner_coverage_map"]
            owner_coverages_by_key = keeper_typed_coverage_group_owner_coverage_map[
                "coverages_by_key"
            ]
            assert owner_coverages_by_key == (
                build_keeper_typed_coverage_group_owner_coverage_map(
                    keeper_typed_coverage_group_owner_coverages["coverages"]
                )
            )
            assert all(
                coverage["owner_coverage_key"] in owner_coverages_by_key
                and owner_coverages_by_key[coverage["owner_coverage_key"]] == coverage
                for coverage in keeper_typed_coverage_group_owner_coverages[
                    "coverages"
                ]
            )
            assert keeper_typed_coverage_group_owner_coverages_are_consistent(
                owner_coverages=keeper_typed_coverage_group_owner_coverages["coverages"],
                owner_coverage_map=owner_coverages_by_key,
                typed_coverage_groups_by_key=keeper_state["canonical_projection"][
                    "keeper_consequence_source_entry_typed_coverage_group_map"
                ]["groups_by_key"],
                buckets_by_key=keeper_state["canonical_projection"][
                    "keeper_consequence_source_bucket_map"
                ]["buckets_by_key"],
                memberships_by_key=keeper_state["canonical_projection"][
                    "keeper_owning_entity_consequence_membership_map"
                ]["memberships_by_key"],
                edges_by_key=keeper_state["canonical_projection"][
                    "keeper_consequence_source_entity_edge_map"
                ]["edges_by_key"],
            )
            assert keeper_source_entry_coverage_refs_are_consistent(
                entries=keeper_state["canonical_projection"][
                    "keeper_consequence_source_index"
                ]["entries"],
                entries_by_source_index_key=keeper_source_index_map["entries_by_key"],
                entries_by_entry_key=keeper_state["canonical_projection"][
                    "keeper_consequence_source_entry_map"
                ]["entries_by_key"],
                typed_relation_groups_by_key=typed_relation_groups_by_source_index_key,
                coverages_by_key=coverages_by_key,
                typed_coverage_groups=keeper_state["canonical_projection"][
                    "keeper_consequence_source_entry_typed_coverage_groups"
                ]["groups"],
                typed_coverage_group_map=keeper_state["canonical_projection"][
                    "keeper_consequence_source_entry_typed_coverage_group_map"
                ],
                owner_coverages_by_key=owner_coverages_by_key,
            )
            assert {"bucket", "membership", "edge"} == {
                coverage["coverage_kind"]
                for coverage in keeper_typed_relation_group_coverages["coverages"]
            }
            assert all(
                group["group_key"] == group["source_index_key"]
                and group["group_key"] in typed_relation_groups_by_source_index_key
                and typed_relation_groups_by_source_index_key[group["group_key"]] == group
                for group in keeper_source_entry_typed_relation_groups["groups"]
            )
            assert all(
                relation["typed_relation_group_key"] == relation["source_index_key"]
                and relation["typed_relation_group_key"] in typed_relation_groups_by_source_index_key
                and typed_relation_groups_by_source_index_key[
                    relation["typed_relation_group_key"]
                ]["group_key"]
                == relation["typed_relation_group_key"]
                and typed_relation_groups_by_source_index_key[
                    relation["typed_relation_group_key"]
                ]["source_index_key"]
                == relation["source_index_key"]
                and keeper_source_entry_relation_map["relations_by_key"][
                    relation["relation_key"]
                ]
                == relation
                for relation in keeper_source_entry_relations["relations"]
            )
            assert all(
                key in typed_relation_groups_by_source_index_key
                and typed_relation_groups_by_source_index_key[key]["group_key"] == key
                for coverage in coverages_by_key.values()
                for key in coverage["typed_relation_group_keys"]
            )
            assert all(
                entry["source_index_key"] in keeper_source_index_map["entries_by_key"]
                and entry["typed_relation_group_key"]
                == entry["source_index_key"]
                == entry["entry_key"]
                and entry["typed_relation_group_key"] in typed_relation_groups_by_source_index_key
                and typed_relation_groups_by_source_index_key[
                    entry["typed_relation_group_key"]
                ]["group_key"]
                == entry["typed_relation_group_key"]
                and typed_relation_groups_by_source_index_key[
                    entry["typed_relation_group_key"]
                ]["source_index_key"]
                == entry["source_index_key"]
                for entry in keeper_state["canonical_projection"]["keeper_consequence_source_index"]["entries"]
            )
            assert all(
                typed_relation_groups_by_source_index_key[entry["typed_relation_group_key"]][
                    "bucket_relation_keys"
                ]
                == entry["bucket_relation_keys"]
                and typed_relation_groups_by_source_index_key[entry["typed_relation_group_key"]][
                    "membership_relation_keys"
                ]
                == entry["membership_relation_keys"]
                and typed_relation_groups_by_source_index_key[entry["typed_relation_group_key"]][
                    "edge_relation_keys"
                ]
                == entry["edge_relation_keys"]
                and typed_relation_groups_by_source_index_key[entry["typed_relation_group_key"]][
                    "bucket_relation_count"
                ]
                == len(entry["bucket_relation_keys"])
                and typed_relation_groups_by_source_index_key[entry["typed_relation_group_key"]][
                    "membership_relation_count"
                ]
                == len(entry["membership_relation_keys"])
                and typed_relation_groups_by_source_index_key[entry["typed_relation_group_key"]][
                    "edge_relation_count"
                ]
                == len(entry["edge_relation_keys"])
                and sorted(
                    [
                        *typed_relation_groups_by_source_index_key[
                            entry["typed_relation_group_key"]
                        ]["bucket_relation_keys"],
                        *typed_relation_groups_by_source_index_key[
                            entry["typed_relation_group_key"]
                        ]["membership_relation_keys"],
                        *typed_relation_groups_by_source_index_key[
                            entry["typed_relation_group_key"]
                        ]["edge_relation_keys"],
                    ]
                )
                == entry["relation_keys"]
                for entry in keeper_state["canonical_projection"][
                    "keeper_consequence_source_index"
                ]["entries"]
            )
            assert all(
                key in keeper_source_entry_relation_map["relations_by_key"]
                and keeper_source_entry_relation_map["relations_by_key"][key][
                    "source_index_key"
                ]
                == group["source_index_key"]
                and keeper_source_entry_relation_map["relations_by_key"][key][
                    "relation_kind"
                ]
                == "bucket"
                and keeper_source_entry_relation_map["relations_by_key"][key][
                    "bucket_key"
                ]
                == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
                for group in keeper_source_entry_typed_relation_groups["groups"]
                for key in group["bucket_relation_keys"]
            )
            assert all(
                key in keeper_source_entry_relation_map["relations_by_key"]
                and keeper_source_entry_relation_map["relations_by_key"][key][
                    "source_index_key"
                ]
                == group["source_index_key"]
                and keeper_source_entry_relation_map["relations_by_key"][key][
                    "relation_kind"
                ]
                == "membership"
                and keeper_source_entry_relation_map["relations_by_key"][key][
                    "membership_key"
                ]
                == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
                for group in keeper_source_entry_typed_relation_groups["groups"]
                for key in group["membership_relation_keys"]
            )
            assert all(
                key in keeper_source_entry_relation_map["relations_by_key"]
                and keeper_source_entry_relation_map["relations_by_key"][key][
                    "source_index_key"
                ]
                == group["source_index_key"]
                and keeper_source_entry_relation_map["relations_by_key"][key][
                    "relation_kind"
                ]
                == "edge"
                and keeper_source_entry_relation_map["relations_by_key"][key][
                    "edge_key"
                ]
                == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
                for group in keeper_source_entry_typed_relation_groups["groups"]
                for key in group["edge_relation_keys"]
            )
            assert all(
                key in keeper_source_bucket_map["buckets_by_key"]
                for entry in keeper_state["canonical_projection"]["keeper_consequence_source_index"]["entries"]
                for key in entry["bucket_keys"]
            )
            assert all(
                key in keeper_membership_map["memberships_by_key"]
                for entry in keeper_state["canonical_projection"]["keeper_consequence_source_index"]["entries"]
                for key in entry["membership_keys"]
            )
            assert all(
                key in keeper_source_entity_edge_map["edges_by_key"]
                for entry in keeper_state["canonical_projection"]["keeper_consequence_source_index"]["entries"]
                for key in entry["edge_keys"]
            )
            assert all(
                key in keeper_source_entry_relation_map["relations_by_key"]
                and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
                == entry["source_index_key"]
                for entry in keeper_state["canonical_projection"]["keeper_consequence_source_index"]["entries"]
                for key in entry["relation_keys"]
            )
            assert all(
                build_keeper_relation_related_keys(
                    relation_keys=entry["relation_keys"],
                    relations_by_key=keeper_source_entry_relation_map["relations_by_key"],
                    relation_kind="bucket",
                )
                == entry["bucket_keys"]
                and build_keeper_relation_related_keys(
                    relation_keys=entry["relation_keys"],
                    relations_by_key=keeper_source_entry_relation_map["relations_by_key"],
                    relation_kind="membership",
                )
                == entry["membership_keys"]
                and build_keeper_relation_related_keys(
                    relation_keys=entry["relation_keys"],
                    relations_by_key=keeper_source_entry_relation_map["relations_by_key"],
                    relation_kind="edge",
                )
                == entry["edge_keys"]
                for entry in keeper_state["canonical_projection"]["keeper_consequence_source_index"]["entries"]
            )
            assert all(
                sorted(
                    [
                        *entry["bucket_relation_keys"],
                        *entry["membership_relation_keys"],
                        *entry["edge_relation_keys"],
                    ]
                )
                == entry["relation_keys"]
                for entry in keeper_state["canonical_projection"]["keeper_consequence_source_index"]["entries"]
            )
            assert all(
                all(
                    key in keeper_source_entry_relation_map["relations_by_key"]
                    and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
                    == "bucket"
                    and keeper_source_entry_relation_map["relations_by_key"][key]["bucket_key"]
                    == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
                    for key in entry["bucket_relation_keys"]
                )
                and build_keeper_relation_related_keys(
                    relation_keys=entry["bucket_relation_keys"],
                    relations_by_key=keeper_source_entry_relation_map["relations_by_key"],
                    relation_kind="bucket",
                )
                == entry["bucket_keys"]
                and all(
                    key in keeper_source_entry_relation_map["relations_by_key"]
                    and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
                    == "membership"
                    and keeper_source_entry_relation_map["relations_by_key"][key]["membership_key"]
                    == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
                    for key in entry["membership_relation_keys"]
                )
                and build_keeper_relation_related_keys(
                    relation_keys=entry["membership_relation_keys"],
                    relations_by_key=keeper_source_entry_relation_map["relations_by_key"],
                    relation_kind="membership",
                )
                == entry["membership_keys"]
                and all(
                    key in keeper_source_entry_relation_map["relations_by_key"]
                    and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
                    == "edge"
                    and keeper_source_entry_relation_map["relations_by_key"][key]["edge_key"]
                    == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
                    for key in entry["edge_relation_keys"]
                )
                and build_keeper_relation_related_keys(
                    relation_keys=entry["edge_relation_keys"],
                    relations_by_key=keeper_source_entry_relation_map["relations_by_key"],
                    relation_kind="edge",
                )
                == entry["edge_keys"]
                for entry in keeper_state["canonical_projection"]["keeper_consequence_source_index"]["entries"]
            )
            assert all(
                key
                in keeper_state["canonical_projection"]["keeper_consequence_source_entry_map"][
                    "entries_by_key"
                ]
                for bucket in keeper_state["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
                for key in bucket["flat_entry_keys"]
            )
            assert all(
                key in keeper_source_index_map["entries_by_key"]
                for bucket in keeper_state["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
                for key in bucket["source_index_keys"]
            )
            assert all(
                key in keeper_source_entry_relation_map["relations_by_key"]
                and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
                == "bucket"
                and keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
                == bucket["bucket_key"]
                and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
                in bucket["source_index_keys"]
                for bucket in keeper_state["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
                for key in bucket["relation_keys"]
            )
            assert all(
                bucket["typed_relation_group_keys"]
                == build_keeper_typed_relation_group_keys(
                    source_index_keys=bucket["source_index_keys"],
                )
                == bucket["source_index_keys"]
                == bucket["flat_entry_keys"]
                for bucket in keeper_state["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
            )
            assert all(
                key in typed_relation_groups_by_source_index_key
                and typed_relation_groups_by_source_index_key[key]["group_key"] == key
                and typed_relation_groups_by_source_index_key[key]["source_index_key"]
                in bucket["source_index_keys"]
                for bucket in keeper_state["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
                for key in bucket["typed_relation_group_keys"]
            )
            assert all(
                sorted(
                    keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
                    for key in bucket["relation_keys"]
                )
                == bucket["source_index_keys"]
                for bucket in keeper_state["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
            )
            assert all(
                key
                in keeper_state["canonical_projection"]["keeper_consequence_source_entry_map"][
                    "entries_by_key"
                ]
                for membership in keeper_membership_map["memberships_by_key"].values()
                for key in membership["entry_keys"]
            )
            assert all(
                key in keeper_source_index_map["entries_by_key"]
                for membership in keeper_membership_map["memberships_by_key"].values()
                for key in membership["source_index_keys"]
            )
            assert all(
                key in keeper_source_entry_relation_map["relations_by_key"]
                and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
                == "membership"
                and keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
                == membership["membership_key"]
                and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
                in membership["source_index_keys"]
                for membership in keeper_membership_map["memberships_by_key"].values()
                for key in membership["relation_keys"]
            )
            assert all(
                membership["typed_relation_group_keys"]
                == build_keeper_typed_relation_group_keys(
                    source_index_keys=membership["source_index_keys"],
                )
                == membership["source_index_keys"]
                == membership["entry_keys"]
                for membership in keeper_membership_map["memberships_by_key"].values()
            )
            assert all(
                key in typed_relation_groups_by_source_index_key
                and typed_relation_groups_by_source_index_key[key]["group_key"] == key
                and typed_relation_groups_by_source_index_key[key]["source_index_key"]
                in membership["source_index_keys"]
                for membership in keeper_membership_map["memberships_by_key"].values()
                for key in membership["typed_relation_group_keys"]
            )
            assert all(
                sorted(
                    keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
                    for key in membership["relation_keys"]
                )
                == membership["source_index_keys"]
                for membership in keeper_membership_map["memberships_by_key"].values()
            )
            assert all(
                membership["membership_key"] in keeper_membership_map["memberships_by_key"]
                for membership in keeper_state["canonical_projection"][
                    "keeper_owning_entity_consequence_memberships"
                ]["memberships_by_key"].values()
            )
            assert all(
                key
                in keeper_state["canonical_projection"][
                    "keeper_owning_entity_consequence_memberships"
                ]["memberships_by_key"]
                for bucket in keeper_state["canonical_projection"][
                    "keeper_consequence_source_buckets"
                ]["buckets"]
                for key in bucket["owning_entity_membership_keys"]
            )
            bucket_keys = {
                bucket["bucket_key"]
                for bucket in keeper_state["canonical_projection"][
                    "keeper_consequence_source_buckets"
                ]["buckets"]
            }
            assert all(
                key in bucket_keys
                for membership in keeper_state["canonical_projection"][
                    "keeper_owning_entity_consequence_memberships"
                ]["memberships_by_key"].values()
                for key in membership["source_bucket_keys"]
            )
            assert all(
                bucket["bucket_key"] in keeper_source_bucket_map["buckets_by_key"]
                for bucket in keeper_state["canonical_projection"][
                    "keeper_consequence_source_buckets"
                ]["buckets"]
            )
            assert all(
                bucket_key in keeper_source_bucket_map["buckets_by_key"]
                for membership in keeper_membership_map["memberships_by_key"].values()
                for bucket_key in membership["source_bucket_keys"]
            )
            assert all(
                edge["entry_keys"]
                and all(entry_key in keeper_source_index_map["entries_by_key"] for entry_key in edge["entry_keys"])
                for edge in keeper_source_entity_edges["edges"]
            )
            assert all(
                edge["bucket_key"] in keeper_source_bucket_map["buckets_by_key"]
                and edge["membership_key"]
                in keeper_membership_map["memberships_by_key"]
                for edge in keeper_source_entity_edges["edges"]
            )
            assert all(
                entry_key
                in keeper_state["canonical_projection"]["keeper_consequence_source_entry_map"][
                    "entries_by_key"
                ]
                for edge in keeper_source_entity_edges["edges"]
                for entry_key in edge["entry_keys"]
            )
            assert all(
                key in keeper_source_index_map["entries_by_key"]
                for edge in keeper_source_entity_edges["edges"]
                for key in edge["source_index_keys"]
            )
            assert all(
                key in keeper_source_entry_relation_map["relations_by_key"]
                and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
                == "edge"
                and keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
                == edge["edge_key"]
                and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
                in edge["source_index_keys"]
                for edge in keeper_source_entity_edges["edges"]
                for key in edge["relation_keys"]
            )
            assert all(
                edge["typed_relation_group_keys"]
                == build_keeper_typed_relation_group_keys(
                    source_index_keys=edge["source_index_keys"],
                )
                == edge["source_index_keys"]
                == edge["entry_keys"]
                for edge in keeper_source_entity_edges["edges"]
            )
            assert all(
                key in typed_relation_groups_by_source_index_key
                and typed_relation_groups_by_source_index_key[key]["group_key"] == key
                and typed_relation_groups_by_source_index_key[key]["source_index_key"]
                in edge["source_index_keys"]
                for edge in keeper_source_entity_edges["edges"]
                for key in edge["typed_relation_group_keys"]
            )
            assert all(
                sorted(
                    keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
                    for key in edge["relation_keys"]
                )
                == edge["source_index_keys"]
                for edge in keeper_source_entity_edges["edges"]
            )
            assert all(
                edge["edge_key"] in keeper_source_entity_edge_map["edges_by_key"]
                for edge in keeper_source_entity_edges["edges"]
            )
            assert all(
                relation["relation_key"] in keeper_source_entry_relation_map["relations_by_key"]
                and relation["source_index_key"] in keeper_source_index_map["entries_by_key"]
                and (
                    relation["relation_kind"] == "bucket"
                    and relation["related_key"] in keeper_source_bucket_map["buckets_by_key"]
                    or relation["relation_kind"] == "membership"
                    and relation["related_key"] in keeper_membership_map["memberships_by_key"]
                    or relation["relation_kind"] == "edge"
                    and relation["related_key"] in keeper_source_entity_edge_map["edges_by_key"]
                )
                for relation in keeper_source_entry_relations["relations"]
            )
            assert all(
                relation["relation_key"] in keeper_source_entry_relation_map["relations_by_key"]
                for relation in keeper_source_entry_relation_map["relations_by_key"].values()
            )
            assert all(
                relation["source_index_key"] in keeper_source_index_map["entries_by_key"]
                and (
                    relation["relation_kind"] == "bucket"
                    and relation["related_key"] in keeper_source_bucket_map["buckets_by_key"]
                    or relation["relation_kind"] == "membership"
                    and relation["related_key"] in keeper_membership_map["memberships_by_key"]
                    or relation["relation_kind"] == "edge"
                    and relation["related_key"] in keeper_source_entity_edge_map["edges_by_key"]
                )
                for relation in keeper_source_entry_relations["relations"]
            )
            assert all(
                relation["bucket_key"] == relation["related_key"]
                and relation["membership_key"] is None
                and relation["edge_key"] is None
                and relation["bucket_key"] in keeper_source_bucket_map["buckets_by_key"]
                for relation in keeper_source_entry_relations["relations"]
                if relation["relation_kind"] == "bucket"
            )
            assert all(
                relation["membership_key"] == relation["related_key"]
                and relation["bucket_key"] is None
                and relation["edge_key"] is None
                and relation["membership_key"] in keeper_membership_map["memberships_by_key"]
                for relation in keeper_source_entry_relations["relations"]
                if relation["relation_kind"] == "membership"
            )
            assert all(
                relation["edge_key"] == relation["related_key"]
                and relation["bucket_key"] is None
                and relation["membership_key"] is None
                and relation["edge_key"] in keeper_source_entity_edge_map["edges_by_key"]
                for relation in keeper_source_entry_relations["relations"]
                if relation["relation_kind"] == "edge"
            )
    finally:
        shutil.rmtree(source_run_dir, ignore_errors=True)
        shutil.rmtree(target_run_dir, ignore_errors=True)


def test_checkpoint_ui_export_includes_action_level_unresolved_scene_source_batch_runtime(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "scenario": make_scenario(
                start_scene_id="scene.lobby",
                scenes=[
                    {
                        "scene_id": "scene.lobby",
                        "title": "旅店前厅",
                        "summary": "柜台旁压着一张写有账房编号的备忘。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.office_note"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.lobby.note",
                                "text": "确认备忘是否真的指向账房",
                                "beat_id": "beat.lobby_note",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.office",
                        "title": "旅店账房",
                        "summary": "账房里压着一册尚未核对的旧账页。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.office_note",
                        "title": "账房备忘",
                        "text": "备忘提到账房里另有一册需立即核对的账页。",
                        "visibility_scope": "kp_only",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.lobby_note",
                        "title": "核对账房备忘",
                        "start_unlocked": True,
                        "complete_conditions": {
                            "clue_discovered": {"clue_id": "clue.office_note"}
                        },
                        "consequences": [
                            {
                                "mark_scene_objectives_complete": [
                                    {
                                        "objective_id": "objective.lobby.note",
                                        "scene_id": "scene.lobby",
                                    }
                                ],
                            },
                            {
                                "reveal_scenes": [{"scene_id": "scene.office"}],
                                "unlock_beat_ids": ["beat.office_records"],
                            },
                        ],
                    },
                    {
                        "beat_id": "beat.office_records",
                        "title": "进入账房核对账页",
                    },
                ],
            ),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我翻看备忘，确认账房里还有一册账页需要马上核对。",
            "structured_action": {"type": "inspect_office_note"},
            "effects": {
                "clue_state_effects": [
                    {
                        "clue_id": "clue.office_note",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "inspect_office_note",
                    }
                ]
            },
        },
    )
    assert action_response.status_code == 202
    action_payload = action_response.json()
    checkpoint = _create_checkpoint(
        client,
        session_id,
        label="含 action-level unresolved 的检查点",
        operator_id=KEEPER_ID,
    )["checkpoint"]

    response = client.get(
        f"/playtest/sessions/{session_id}/checkpoints/{checkpoint['checkpoint_id']}/export"
    )

    assert response.status_code == 200
    html = response.text
    assert "&quot;unresolved_residual_runtime&quot;: {" in html
    assert "&quot;unresolved_scope&quot;: &quot;action_level&quot;" in html
    assert "&quot;unresolved_mode&quot;: &quot;action_level_mixed_scene_source_batch&quot;" in html
    assert "&quot;unresolved_source_kind&quot;: &quot;mixed_scene_gate_beat_batch&quot;" in html
    assert "&quot;residual_scene_refs&quot;: [" in html
    assert "&quot;normalized_source_refs&quot;: [" in html
    assert "&quot;source_ref_kind&quot;: &quot;scene_ref&quot;" in html
    assert "&quot;source_ref_origin&quot;: &quot;action_triggered_gate&quot;" in html
    assert "&quot;ownership_status&quot;: &quot;unresolved&quot;" in html
    assert "&quot;scene.office&quot;" in html
    assert "&quot;beat.office_records&quot;" in html
    assert f"&quot;applied_by_action_id&quot;: &quot;{action_payload['authoritative_action']['action_id']}&quot;" in html
    assert f"&quot;applied_at_version&quot;: {action_payload['state_version']}" in html


def test_checkpoint_ui_create_edit_delete_flow_updates_page(client: TestClient) -> None:
    session_id = _start_snapshot_session(client)

    create_response = client.post(
        f"/playtest/sessions/{session_id}/checkpoints/create",
        data={
            "label": "前厅保留点",
            "note": "第一次存档。",
            "operator_id": KEEPER_ID,
        },
    )

    assert create_response.status_code == 200
    assert "检查点已创建" in create_response.text
    assert "前厅保留点" in create_response.text
    checkpoint_id = _list_checkpoints(client, session_id)["checkpoints"][0]["checkpoint_id"]

    update_response = client.post(
        f"/playtest/sessions/{session_id}/checkpoints/{checkpoint_id}/update",
        data={
            "label": "档案室前",
            "note": "更新后的备注。",
            "operator_id": KEEPER_ID,
        },
    )

    assert update_response.status_code == 200
    assert "检查点已更新" in update_response.text
    assert "档案室前" in update_response.text
    assert "更新后的备注。" in update_response.text
    assert "前厅保留点" not in update_response.text

    delete_response = client.post(
        f"/playtest/sessions/{session_id}/checkpoints/{checkpoint_id}/delete",
        data={},
    )

    assert delete_response.status_code == 200
    assert "检查点已删除" in delete_response.text
    assert "还没有检查点" in delete_response.text


def test_checkpoint_ui_import_form_accepts_exported_json_and_updates_page(client: TestClient) -> None:
    session_id = _start_snapshot_session(client)
    checkpoint = _create_checkpoint(
        client,
        session_id,
        label="导入源检查点",
        note="准备复制再导入。",
        operator_id=KEEPER_ID,
    )["checkpoint"]
    export_payload = _export_checkpoint(client, session_id, checkpoint["checkpoint_id"])

    import_response = client.post(
        f"/playtest/sessions/{session_id}/checkpoints/import",
        data={"checkpoint_payload": json.dumps(export_payload, ensure_ascii=False)},
    )

    assert import_response.status_code == 200
    html = import_response.text
    assert "检查点已导入" in html
    assert f"original_checkpoint_id: <code>{checkpoint['checkpoint_id']}</code>" in html
    listed = _list_checkpoints(client, session_id)["checkpoints"]
    assert len(listed) == 2
    assert checkpoint["checkpoint_id"] in html
    assert listed[0]["checkpoint_id"] in html
    assert listed[1]["checkpoint_id"] in html
    assert listed[0]["checkpoint_id"] != listed[1]["checkpoint_id"]


def test_checkpoint_ui_import_invalid_json_shows_structured_error_without_half_write(
    client: TestClient,
) -> None:
    session_id = _start_snapshot_session(client)
    checkpoints_before_failure = _list_checkpoints(client, session_id)

    response = client.post(
        f"/playtest/sessions/{session_id}/checkpoints/import",
        data={"checkpoint_payload": '{"format_version": 1, bad json'},
    )

    assert response.status_code == 400
    html = response.text
    assert "检查点导入载荷校验失败" in html
    assert "session_checkpoint_import_invalid_payload" in html
    assert "&quot;format_version&quot;" in html
    assert "bad json" in html
    assert _list_checkpoints(client, session_id) == checkpoints_before_failure


def test_checkpoint_ui_restore_shows_new_session_id_link_and_warnings() -> None:
    source_client, source_run_dir = _make_cross_environment_client("checkpoint_ui_source")
    target_client, target_run_dir = _make_cross_environment_client("checkpoint_ui_target")
    source_id = "character-sheet-template-checkpoint-ui"
    try:
        with source_client, target_client:
            _import_character_sheet_source(source_client, source_id=source_id)
            start_response = source_client.post(
                "/sessions/start",
                json={
                    "keeper_name": "KP",
                    "scenario": _snapshot_scenario(),
                    "participants": [
                        make_participant(
                            "investigator-1",
                            "占位调查员",
                            imported_character_source_id=source_id,
                        )
                    ],
                },
            )
            assert start_response.status_code == 201
            source_session_id = start_response.json()["session_id"]
            snapshot = _get_snapshot(source_client, source_session_id)

            imported = _import_snapshot(target_client, snapshot)
            target_session_id = imported["new_session_id"]
            checkpoint = _create_checkpoint(
                target_client,
                target_session_id,
                label="跨环境恢复点",
                operator_id=KEEPER_ID,
            )["checkpoint"]

            restore_response = target_client.post(
                f"/playtest/sessions/{target_session_id}/checkpoints/{checkpoint['checkpoint_id']}/restore",
                data={},
            )

            assert restore_response.status_code == 200
            html = restore_response.text
            match = re.search(r"new_session_id: <code>(session-[0-9a-f]+)</code>", html)
            assert match is not None
            restored_session_id = match.group(1)
            assert "已从检查点恢复新会话" in html
            assert restored_session_id != target_session_id
            assert "后续角色再同步可能降级" in html
            assert f'/playtest/sessions/{restored_session_id}' in html

            continued_action = target_client.post(
                f"/sessions/{restored_session_id}/player-action",
                json={
                    "actor_id": "investigator-1",
                    "action_text": "我继续检查恢复后的会话是否还能推进。",
                },
            )
            assert continued_action.status_code == 202
            assert continued_action.json()["session_id"] == restored_session_id
    finally:
        shutil.rmtree(source_run_dir, ignore_errors=True)
        shutil.rmtree(target_run_dir, ignore_errors=True)


def test_checkpoint_ui_shows_structured_errors_instead_of_failing_silently(
    client: TestClient,
) -> None:
    session_id = _start_snapshot_session(client)
    checkpoint_id = _create_checkpoint(
        client,
        session_id,
        label="保留点",
        operator_id=KEEPER_ID,
    )["checkpoint"]["checkpoint_id"]

    response = client.post(
        f"/playtest/sessions/{session_id}/checkpoints/{checkpoint_id}/update",
        data={"operator_id": KEEPER_ID},
    )

    assert response.status_code == 400
    html = response.text
    assert "检查点更新请求至少要提供 label 或 note。" in html
    assert "session_checkpoint_update_invalid" in html
    assert "保留点" in html
