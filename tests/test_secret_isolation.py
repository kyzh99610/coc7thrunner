from __future__ import annotations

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


def test_investigator_view_does_not_leak_other_private_state(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "language_preference": "zh-CN",
            "scenario": make_scenario(
                start_scene_id="scene.public_lobby",
                scenes=[
                    {
                        "scene_id": "scene.public_lobby",
                        "title": "旅店前厅",
                        "summary": "调查员站在旅店前厅，门外雨声不断。",
                        "phase": "setup",
                        "revealed": True,
                    },
                    {
                        "scene_id": "scene.secret_room",
                        "title": "封闭账房",
                        "summary": "账房里藏着不该公开的旧档案。",
                        "phase": "investigation",
                        "revealed": True,
                        "visibility_scope": "kp_only",
                        "scene_objectives": [
                            {
                                "objective_id": "objective.secret_ledgers",
                                "text": "确认账房暗格里的旧账本",
                            }
                        ],
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.secret_key",
                        "title": "暗袋钥匙",
                        "text": "一枚只记录在 keeper 侧的备用钥匙。",
                        "visibility_scope": "kp_only",
                    }
                ],
                npcs=[
                    {
                        "npc_id": "npc.hidden_witness",
                        "name": "账房目击者",
                        "role": "隐藏证人",
                        "initial_attitude": "silent",
                    }
                ],
            ),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("investigator-2", "周岚"),
            ],
        },
    )
    session_id = start_response.json()["session_id"]

    private_action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我偷偷把信纸藏进外套口袋。",
            "structured_action": {"type": "hide_item", "target": "letter"},
            "visibility_scope": "investigator_private",
        },
    )
    assert private_action_response.status_code == 202

    actor_one_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    )
    actor_two_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-2", "viewer_role": "investigator"},
    )
    keeper_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    )

    actor_one_payload = actor_one_view.json()
    actor_two_payload = actor_two_view.json()
    keeper_payload = keeper_view.json()

    assert any(
        event["text"] == "我偷偷把信纸藏进外套口袋。"
        for event in actor_one_payload["visible_events"]
    )
    assert all(
        event["text"] != "我偷偷把信纸藏进外套口袋。"
        for event in actor_two_payload["visible_events"]
    )
    assert actor_one_payload["own_private_state"]["private_notes"] == ["林舟 的私人笔记"]
    assert actor_two_payload["own_private_state"]["private_notes"] == ["周岚 的私人笔记"]
    assert actor_two_payload["visible_private_state_by_actor"] == {}
    assert actor_two_payload["behavior_memory_by_actor"] == {}
    assert actor_one_payload["canonical_projection"]["clues"] == []
    assert actor_two_payload["canonical_projection"]["clues"] == []
    assert actor_one_payload["canonical_projection"]["scene_gates"] == []
    assert actor_two_payload["canonical_projection"]["scene_gates"] == []
    assert actor_one_payload["canonical_projection"]["objectives"] == []
    assert actor_two_payload["canonical_projection"]["objectives"] == []
    assert actor_one_payload["canonical_projection"]["keeper_operator_turn_snapshot"] is None
    assert actor_two_payload["canonical_projection"]["keeper_operator_turn_snapshot"] is None
    assert actor_one_payload["canonical_projection"]["keeper_consequence_source_index"] is None
    assert actor_one_payload["canonical_projection"]["keeper_consequence_source_index_map"] is None
    assert actor_one_payload["canonical_projection"]["keeper_consequence_source_buckets"] is None
    assert actor_one_payload["canonical_projection"]["keeper_consequence_source_bucket_map"] is None
    assert actor_one_payload["canonical_projection"]["keeper_consequence_source_entry_map"] is None
    assert actor_one_payload["canonical_projection"]["keeper_owning_entity_consequence_memberships"] is None
    assert actor_one_payload["canonical_projection"]["keeper_owning_entity_consequence_membership_map"] is None
    assert actor_one_payload["canonical_projection"]["keeper_consequence_source_entity_edges"] is None
    assert actor_one_payload["canonical_projection"]["keeper_consequence_source_entity_edge_map"] is None
    assert actor_one_payload["canonical_projection"]["keeper_consequence_source_entry_relations"] is None
    assert actor_one_payload["canonical_projection"]["keeper_consequence_source_entry_relation_map"] is None
    assert (
        actor_one_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_relation_groups"
        ]
        is None
    )
    assert (
        actor_one_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_relation_group_map"
        ]
        is None
    )
    assert (
        actor_one_payload["canonical_projection"][
            "keeper_consequence_typed_relation_group_coverages"
        ]
        is None
    )
    assert (
        actor_one_payload["canonical_projection"][
            "keeper_consequence_typed_relation_group_coverage_map"
        ]
        is None
    )
    assert (
        actor_one_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_groups"
        ]
        is None
    )
    assert (
        actor_one_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_group_map"
        ]
        is None
    )
    assert (
        actor_one_payload["canonical_projection"][
            "keeper_consequence_typed_coverage_group_owner_coverages"
        ]
        is None
    )
    assert (
        actor_one_payload["canonical_projection"][
            "keeper_consequence_typed_coverage_group_owner_coverage_map"
        ]
        is None
    )
    assert actor_two_payload["canonical_projection"]["keeper_consequence_source_index"] is None
    assert actor_two_payload["canonical_projection"]["keeper_consequence_source_index_map"] is None
    assert actor_two_payload["canonical_projection"]["keeper_consequence_source_buckets"] is None
    assert actor_two_payload["canonical_projection"]["keeper_consequence_source_bucket_map"] is None
    assert actor_two_payload["canonical_projection"]["keeper_consequence_source_entry_map"] is None
    assert actor_two_payload["canonical_projection"]["keeper_owning_entity_consequence_memberships"] is None
    assert actor_two_payload["canonical_projection"]["keeper_owning_entity_consequence_membership_map"] is None
    assert actor_two_payload["canonical_projection"]["keeper_consequence_source_entity_edges"] is None
    assert actor_two_payload["canonical_projection"]["keeper_consequence_source_entity_edge_map"] is None
    assert actor_two_payload["canonical_projection"]["keeper_consequence_source_entry_relations"] is None
    assert actor_two_payload["canonical_projection"]["keeper_consequence_source_entry_relation_map"] is None
    assert (
        actor_two_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_relation_groups"
        ]
        is None
    )
    assert (
        actor_two_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_relation_group_map"
        ]
        is None
    )
    assert (
        actor_two_payload["canonical_projection"][
            "keeper_consequence_typed_relation_group_coverages"
        ]
        is None
    )
    assert (
        actor_two_payload["canonical_projection"][
            "keeper_consequence_typed_relation_group_coverage_map"
        ]
        is None
    )
    assert (
        actor_two_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_groups"
        ]
        is None
    )
    assert (
        actor_two_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_group_map"
        ]
        is None
    )
    assert (
        actor_two_payload["canonical_projection"][
            "keeper_consequence_typed_coverage_group_owner_coverages"
        ]
        is None
    )
    assert (
        actor_two_payload["canonical_projection"][
            "keeper_consequence_typed_coverage_group_owner_coverage_map"
        ]
        is None
    )
    assert actor_one_payload["canonical_projection"]["npcs"] == []
    assert actor_two_payload["canonical_projection"]["npcs"] == []
    assert keeper_payload["canonical_projection"]["clues"][0]["clue_id"] == "clue.secret_key"
    assert (
        keeper_payload["canonical_projection"]["keeper_operator_turn_snapshot"]
        is not None
    )
    assert keeper_payload["canonical_projection"]["scene_gates"][0]["target_scene_id"] == "scene.secret_room"
    hidden_objective = next(
        objective
        for objective in keeper_payload["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.secret_ledgers"
    )
    assert hidden_objective["status"] == "hidden"
    assert hidden_objective["activation_source"] == "imported_scaffold"
    assert keeper_payload["canonical_projection"]["npcs"][0]["npc_id"] == "npc.hidden_witness"
    assert set(keeper_payload["visible_private_state_by_actor"].keys()) == {
        "investigator-1",
        "investigator-2",
    }


def test_investigator_projection_does_not_leak_hidden_objective_consequence_refs(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "language_preference": "zh-CN",
            "scenario": make_scenario(
                start_scene_id="scene.public_lobby",
                scenes=[
                    {
                        "scene_id": "scene.public_lobby",
                        "title": "旅店前厅",
                        "summary": "前厅里散着潮湿脚印。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.hidden_ledger_hint"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.public_trace",
                                "text": "确认脚印是否通向隐藏账房",
                                "beat_id": "beat.public_trace",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.secret_room",
                        "title": "封闭账房",
                        "summary": "账房深处藏着一本不该被公开的旧账本。",
                        "phase": "investigation",
                        "visibility_scope": "kp_only",
                        "scene_objectives": [
                            {
                                "objective_id": "objective.secret_ledgers",
                                "text": "确认账房暗格里的旧账本",
                                "beat_id": "beat.secret_ledgers",
                            }
                        ],
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.hidden_ledger_hint",
                        "title": "带泥灰的账房钥匙",
                        "text": "钥匙表面沾着通往账房的灰痕。",
                        "visibility_scope": "shared_clue",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.public_trace",
                        "title": "确认脚印方向",
                        "start_unlocked": True,
                        "next_beats": ["beat.secret_ledgers"],
                        "complete_conditions": {
                            "clue_discovered": {"clue_id": "clue.hidden_ledger_hint"}
                        },
                        "consequences": [
                            {
                                "reveal_scenes": [{"scene_id": "scene.secret_room"}],
                                "mark_scene_objectives_complete": [
                                    {
                                        "objective_id": "objective.public_trace",
                                        "scene_id": "scene.public_lobby",
                                    }
                                ],
                            }
                        ],
                    },
                    {
                        "beat_id": "beat.secret_ledgers",
                        "title": "深入账房调查",
                        "unlock_when": {
                            "current_scene_in": {
                                "scene_ids": ["scene.secret_room"],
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
            "action_text": "我捡起钥匙，确认脚印直通封闭账房。",
            "structured_action": {"type": "inspect_trace"},
            "effects": {
                "clue_state_effects": [
                    {
                        "clue_id": "clue.hidden_ledger_hint",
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

    investigator_payload = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()
    keeper_payload = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()

    assert investigator_payload["canonical_projection"]["objectives"] == []
    assert investigator_payload["canonical_projection"]["scene_gates"] == []
    assert investigator_payload["canonical_projection"]["available_scene_gate_refs"] == []
    assert investigator_payload["canonical_projection"]["beat_owned_fallbacks"] == []
    assert investigator_payload["canonical_projection"]["scene_gate_owned_residuals"] == []
    assert investigator_payload["canonical_projection"]["unresolved_residuals"] == []
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_index"] is None
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_index_map"] is None
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_buckets"] is None
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_bucket_map"] is None
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_entry_map"] is None
    assert investigator_payload["canonical_projection"]["keeper_owning_entity_consequence_memberships"] is None
    assert investigator_payload["canonical_projection"]["keeper_owning_entity_consequence_membership_map"] is None
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_entity_edges"] is None
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_entity_edge_map"] is None
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_entry_relations"] is None
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_entry_relation_map"] is None
    assert (
        investigator_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_relation_groups"
        ]
        is None
    )
    assert (
        investigator_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_relation_group_map"
        ]
        is None
    )
    assert (
        investigator_payload["canonical_projection"][
            "keeper_consequence_typed_relation_group_coverages"
        ]
        is None
    )
    assert (
        investigator_payload["canonical_projection"][
            "keeper_consequence_typed_relation_group_coverage_map"
        ]
        is None
    )
    assert (
        investigator_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_groups"
        ]
        is None
    )
    assert (
        investigator_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_group_map"
        ]
        is None
    )
    assert (
        investigator_payload["canonical_projection"][
            "keeper_consequence_typed_coverage_group_owner_coverages"
        ]
        is None
    )
    assert (
        investigator_payload["canonical_projection"][
            "keeper_consequence_typed_coverage_group_owner_coverage_map"
        ]
        is None
    )
    assert all(
        beat["beat_id"] != "beat.secret_ledgers"
        for beat in investigator_payload["canonical_projection"]["beats"]
    )

    completed_objective = next(
        objective
        for objective in keeper_payload["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.public_trace"
    )
    assert completed_objective["status"] == "completed"
    assert completed_objective["consequence_source"] == "beat_consequence"
    assert completed_objective["attribution_mode"] == "objective_scoped"
    assert "scene.secret_room" in completed_objective["triggered_gate_refs"]
    assert completed_objective["triggered_beat_refs"] == []
    assert completed_objective["linked_next_beat_refs"] == []
    assert completed_objective["next_beat_attribution_mode"] is None
    assert completed_objective["normalized_source_refs"] == [
        {
            "source_ref_id": "scene.secret_room",
            "source_ref_kind": "gate_ref",
            "source_ref_origin": "objective_triggered_gate",
            "target_kind": "scene",
            "ownership_status": "owned",
            "visibility_hint": "target_hidden",
        }
    ]

    assert keeper_payload["canonical_projection"]["beat_owned_fallbacks"] == []
    scene_gate_owned_residual = next(
        residual
        for residual in keeper_payload["canonical_projection"]["scene_gate_owned_residuals"]
        if residual["target_scene_id"] == "scene.secret_room"
    )
    assert scene_gate_owned_residual["residual_beat_refs"] == ["beat.secret_ledgers"]
    assert scene_gate_owned_residual["normalized_source_refs"] == [
        {
            "source_ref_id": "beat.secret_ledgers",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "scene_gate_residual_beat",
            "target_kind": "beat",
            "ownership_status": "owned",
            "visibility_hint": "target_hidden",
        }
    ]
    assert scene_gate_owned_residual["ownership_mode"] == "scene_gate_owned"
    assert scene_gate_owned_residual["residual_source"] == "scene_reveal"
    objective_gate_entry_key = make_keeper_source_entry_key(
        owning_layer="objective_owned",
        owning_entity_id="objective.public_trace",
        source_ref_id="scene.secret_room",
        source_ref_kind="gate_ref",
        source_ref_origin="objective_triggered_gate",
        target_kind="scene",
        ownership_status="owned",
        visibility_hint="target_hidden",
        applied_by_action_id=completed_objective["applied_by_action_id"],
        applied_at_version=completed_objective["applied_at_version"],
    )
    scene_gate_residual_entry_key = make_keeper_source_entry_key(
        owning_layer="scene_gate_owned_residual",
        owning_entity_id="gate:scene.public_lobby->scene.secret_room",
        source_ref_id="beat.secret_ledgers",
        source_ref_kind="beat_ref",
        source_ref_origin="scene_gate_residual_beat",
        target_kind="beat",
        ownership_status="owned",
        visibility_hint="target_hidden",
        applied_by_action_id=scene_gate_owned_residual["applied_by_action_id"],
        applied_at_version=scene_gate_owned_residual["applied_at_version"],
    )
    keeper_source_index = keeper_payload["canonical_projection"]["keeper_consequence_source_index"]
    assert keeper_source_index is not None
    assert keeper_source_index["entries"] == [
        {
            "source_ref_id": "scene.secret_room",
            "source_ref_kind": "gate_ref",
            "source_ref_origin": "objective_triggered_gate",
            "target_kind": "scene",
            "ownership_status": "owned",
            "visibility_hint": "target_hidden",
            "owning_layer": "objective_owned",
            "owning_entity_id": "objective.public_trace",
            "applied_by_action_id": completed_objective["applied_by_action_id"],
            "applied_at_version": completed_objective["applied_at_version"],
            "source_index_key": objective_gate_entry_key,
            "entry_key": objective_gate_entry_key,
            "bucket_keys": [
                make_keeper_source_bucket_key(
                    source_ref_id="scene.secret_room",
                    source_ref_kind="gate_ref",
                )
            ],
            "membership_keys": [
                make_keeper_owning_entity_membership_key(
                    owning_layer="objective_owned",
                    owning_entity_id="objective.public_trace",
                )
            ],
            "edge_keys": [
                "=>".join(
                    [
                        make_keeper_source_bucket_key(
                            source_ref_id="scene.secret_room",
                            source_ref_kind="gate_ref",
                        ),
                        make_keeper_owning_entity_membership_key(
                            owning_layer="objective_owned",
                            owning_entity_id="objective.public_trace",
                        ),
                    ]
                )
            ],
            "relation_keys": build_keeper_source_entry_relation_keys(
                source_index_key=objective_gate_entry_key,
                bucket_keys=[
                    make_keeper_source_bucket_key(
                        source_ref_id="scene.secret_room",
                        source_ref_kind="gate_ref",
                    )
                ],
                membership_keys=[
                    make_keeper_owning_entity_membership_key(
                        owning_layer="objective_owned",
                        owning_entity_id="objective.public_trace",
                    )
                ],
                edge_keys=[
                    "=>".join(
                        [
                            make_keeper_source_bucket_key(
                                source_ref_id="scene.secret_room",
                                source_ref_kind="gate_ref",
                            ),
                            make_keeper_owning_entity_membership_key(
                                owning_layer="objective_owned",
                                owning_entity_id="objective.public_trace",
                            ),
                        ]
                    )
                ],
            ),
            **build_keeper_source_entry_typed_relation_key_aliases(
                source_index_key=objective_gate_entry_key,
                bucket_keys=[
                    make_keeper_source_bucket_key(
                        source_ref_id="scene.secret_room",
                        source_ref_kind="gate_ref",
                    )
                ],
                membership_keys=[
                    make_keeper_owning_entity_membership_key(
                        owning_layer="objective_owned",
                        owning_entity_id="objective.public_trace",
                    )
                ],
                edge_keys=[
                    "=>".join(
                        [
                            make_keeper_source_bucket_key(
                                source_ref_id="scene.secret_room",
                                source_ref_kind="gate_ref",
                            ),
                            make_keeper_owning_entity_membership_key(
                                owning_layer="objective_owned",
                                owning_entity_id="objective.public_trace",
                            ),
                        ]
                    )
                ],
            ),
            **build_keeper_source_entry_typed_relation_group_key_alias(
                source_index_key=objective_gate_entry_key,
            ),
        },
        {
            "source_ref_id": "beat.secret_ledgers",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "scene_gate_residual_beat",
            "target_kind": "beat",
            "ownership_status": "owned",
            "visibility_hint": "target_hidden",
            "owning_layer": "scene_gate_owned_residual",
            "owning_entity_id": "gate:scene.public_lobby->scene.secret_room",
            "applied_by_action_id": scene_gate_owned_residual["applied_by_action_id"],
            "applied_at_version": scene_gate_owned_residual["applied_at_version"],
            "source_index_key": scene_gate_residual_entry_key,
            "entry_key": scene_gate_residual_entry_key,
            "bucket_keys": [
                make_keeper_source_bucket_key(
                    source_ref_id="beat.secret_ledgers",
                    source_ref_kind="beat_ref",
                )
            ],
            "membership_keys": [
                make_keeper_owning_entity_membership_key(
                    owning_layer="scene_gate_owned_residual",
                    owning_entity_id="gate:scene.public_lobby->scene.secret_room",
                )
            ],
            "edge_keys": [
                "=>".join(
                    [
                        make_keeper_source_bucket_key(
                            source_ref_id="beat.secret_ledgers",
                            source_ref_kind="beat_ref",
                        ),
                        make_keeper_owning_entity_membership_key(
                            owning_layer="scene_gate_owned_residual",
                            owning_entity_id="gate:scene.public_lobby->scene.secret_room",
                        ),
                    ]
                )
            ],
            "relation_keys": build_keeper_source_entry_relation_keys(
                source_index_key=scene_gate_residual_entry_key,
                bucket_keys=[
                    make_keeper_source_bucket_key(
                        source_ref_id="beat.secret_ledgers",
                        source_ref_kind="beat_ref",
                    )
                ],
                membership_keys=[
                    make_keeper_owning_entity_membership_key(
                        owning_layer="scene_gate_owned_residual",
                        owning_entity_id="gate:scene.public_lobby->scene.secret_room",
                    )
                ],
                edge_keys=[
                    "=>".join(
                        [
                            make_keeper_source_bucket_key(
                                source_ref_id="beat.secret_ledgers",
                                source_ref_kind="beat_ref",
                            ),
                            make_keeper_owning_entity_membership_key(
                                owning_layer="scene_gate_owned_residual",
                                owning_entity_id="gate:scene.public_lobby->scene.secret_room",
                            ),
                        ]
                    )
                ],
            ),
            **build_keeper_source_entry_typed_relation_key_aliases(
                source_index_key=scene_gate_residual_entry_key,
                bucket_keys=[
                    make_keeper_source_bucket_key(
                        source_ref_id="beat.secret_ledgers",
                        source_ref_kind="beat_ref",
                    )
                ],
                membership_keys=[
                    make_keeper_owning_entity_membership_key(
                        owning_layer="scene_gate_owned_residual",
                        owning_entity_id="gate:scene.public_lobby->scene.secret_room",
                    )
                ],
                edge_keys=[
                    "=>".join(
                        [
                            make_keeper_source_bucket_key(
                                source_ref_id="beat.secret_ledgers",
                                source_ref_kind="beat_ref",
                            ),
                            make_keeper_owning_entity_membership_key(
                                owning_layer="scene_gate_owned_residual",
                                owning_entity_id="gate:scene.public_lobby->scene.secret_room",
                            ),
                        ]
                    )
                ],
            ),
            **build_keeper_source_entry_typed_relation_group_key_alias(
                source_index_key=scene_gate_residual_entry_key,
            ),
        },
    ]
    keeper_source_entry_map = keeper_payload["canonical_projection"]["keeper_consequence_source_entry_map"]
    assert keeper_source_entry_map == {
        "entries_by_key": build_keeper_source_entry_map(keeper_source_index["entries"])
    }
    keeper_source_index_map = keeper_payload["canonical_projection"]["keeper_consequence_source_index_map"]
    assert keeper_source_index_map == {
        "entries_by_key": build_keeper_source_index_map(keeper_source_index["entries"])
    }
    assert all(
        entry["source_index_key"] == entry["entry_key"]
        for entry in keeper_source_index["entries"]
    )
    keeper_memberships = keeper_payload["canonical_projection"][
        "keeper_owning_entity_consequence_memberships"
    ]
    assert keeper_memberships == build_keeper_owning_entity_membership_map(
        keeper_source_index["entries"]
    )
    keeper_membership_map = keeper_payload["canonical_projection"][
        "keeper_owning_entity_consequence_membership_map"
    ]
    assert keeper_membership_map == build_keeper_owning_entity_membership_lookup_map(
        keeper_source_index["entries"]
    )
    objective_membership_key = make_keeper_owning_entity_membership_key(
        owning_layer="objective_owned",
        owning_entity_id="objective.public_trace",
    )
    scene_gate_membership_key = make_keeper_owning_entity_membership_key(
        owning_layer="scene_gate_owned_residual",
        owning_entity_id="gate:scene.public_lobby->scene.secret_room",
    )
    scene_gate_bucket_key = make_keeper_source_bucket_key(
        source_ref_id="beat.secret_ledgers",
        source_ref_kind="beat_ref",
    )
    objective_bucket_key = make_keeper_source_bucket_key(
        source_ref_id="scene.secret_room",
        source_ref_kind="gate_ref",
    )
    assert keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"] == {
        "buckets": [
            {
                "bucket_key": scene_gate_bucket_key,
                "source_ref_id": "beat.secret_ledgers",
                "source_ref_kind": "beat_ref",
                "source_ref_origins": ["scene_gate_residual_beat"],
                "target_kinds": ["beat"],
                "entry_count": 1,
                "layer_memberships": ["scene_gate_owned_residual"],
                "owning_entity_refs": ["gate:scene.public_lobby->scene.secret_room"],
                "ownership_statuses": ["owned"],
                "visibility_hints": ["target_hidden"],
                "applied_action_ids": [scene_gate_owned_residual["applied_by_action_id"]],
                "applied_versions": [scene_gate_owned_residual["applied_at_version"]],
                "flat_entry_keys": [scene_gate_residual_entry_key],
                "source_index_keys": [scene_gate_residual_entry_key],
                "relation_keys": build_keeper_relation_keys(
                    source_index_keys=[scene_gate_residual_entry_key],
                    relation_kind="bucket",
                    related_key=scene_gate_bucket_key,
                ),
                "typed_relation_group_keys": build_keeper_typed_relation_group_keys(
                    source_index_keys=[scene_gate_residual_entry_key],
                ),
                "typed_coverage_group_keys": build_keeper_typed_coverage_group_keys(
                    source_index_keys=[scene_gate_residual_entry_key],
                ),
                "typed_coverage_group_owner_coverage_keys": (
                    build_keeper_typed_relation_group_coverage_keys(
                        coverage_kind="bucket",
                        owner_key=scene_gate_bucket_key,
                    )
                ),
                "typed_relation_group_coverage_keys": (
                    build_keeper_typed_relation_group_coverage_keys(
                        coverage_kind="bucket",
                        owner_key=scene_gate_bucket_key,
                    )
                ),
                "owning_entity_membership_keys": [scene_gate_membership_key],
            },
            {
                "bucket_key": objective_bucket_key,
                "source_ref_id": "scene.secret_room",
                "source_ref_kind": "gate_ref",
                "source_ref_origins": ["objective_triggered_gate"],
                "target_kinds": ["scene"],
                "entry_count": 1,
                "layer_memberships": ["objective_owned"],
                "owning_entity_refs": ["objective.public_trace"],
                "ownership_statuses": ["owned"],
                "visibility_hints": ["target_hidden"],
                "applied_action_ids": [completed_objective["applied_by_action_id"]],
                "applied_versions": [completed_objective["applied_at_version"]],
                "flat_entry_keys": [objective_gate_entry_key],
                "source_index_keys": [objective_gate_entry_key],
                "relation_keys": build_keeper_relation_keys(
                    source_index_keys=[objective_gate_entry_key],
                    relation_kind="bucket",
                    related_key=objective_bucket_key,
                ),
                "typed_relation_group_keys": build_keeper_typed_relation_group_keys(
                    source_index_keys=[objective_gate_entry_key],
                ),
                "typed_coverage_group_keys": build_keeper_typed_coverage_group_keys(
                    source_index_keys=[objective_gate_entry_key],
                ),
                "typed_coverage_group_owner_coverage_keys": (
                    build_keeper_typed_relation_group_coverage_keys(
                        coverage_kind="bucket",
                        owner_key=objective_bucket_key,
                    )
                ),
                "typed_relation_group_coverage_keys": (
                    build_keeper_typed_relation_group_coverage_keys(
                        coverage_kind="bucket",
                        owner_key=objective_bucket_key,
                    )
                ),
                "owning_entity_membership_keys": [objective_membership_key],
            },
        ]
    }
    keeper_source_bucket_map = keeper_payload["canonical_projection"]["keeper_consequence_source_bucket_map"]
    assert keeper_source_bucket_map == {
        "buckets_by_key": build_keeper_source_bucket_map(
            keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        )
    }
    keeper_source_entity_edges = keeper_payload["canonical_projection"][
        "keeper_consequence_source_entity_edges"
    ]
    assert keeper_source_entity_edges == build_keeper_source_entity_edge_projection(
        buckets=keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"],
        memberships_by_key=keeper_memberships["memberships_by_key"],
        entries_by_key=keeper_source_entry_map["entries_by_key"],
    )
    keeper_source_entity_edge_map = keeper_payload["canonical_projection"][
        "keeper_consequence_source_entity_edge_map"
    ]
    assert keeper_source_entity_edge_map == {
        "edges_by_key": build_keeper_source_entity_edge_map(keeper_source_entity_edges["edges"])
    }
    keeper_source_entry_relations = keeper_payload["canonical_projection"][
        "keeper_consequence_source_entry_relations"
    ]
    assert keeper_source_entry_relations == build_keeper_source_entry_relation_projection(
        keeper_source_index["entries"]
    )
    keeper_source_entry_relation_map = keeper_payload["canonical_projection"][
        "keeper_consequence_source_entry_relation_map"
    ]
    assert keeper_source_entry_relation_map == {
        "relations_by_key": build_keeper_source_entry_relation_map(
            keeper_source_entry_relations["relations"]
        )
    }
    keeper_source_entry_typed_relation_groups = keeper_payload["canonical_projection"][
        "keeper_consequence_source_entry_typed_relation_groups"
    ]
    assert keeper_source_entry_typed_relation_groups == (
        build_keeper_source_entry_typed_relation_group_projection(
            keeper_source_index["entries"],
            coverages_by_key=keeper_payload["canonical_projection"][
                "keeper_consequence_typed_relation_group_coverage_map"
            ]["coverages_by_key"],
        )
    )
    keeper_source_entry_typed_relation_group_map = keeper_payload["canonical_projection"][
        "keeper_consequence_source_entry_typed_relation_group_map"
    ]
    assert keeper_source_entry_typed_relation_group_map == {
        "groups_by_key": build_keeper_source_entry_typed_relation_group_map(
            keeper_source_entry_typed_relation_groups["groups"]
        )
    }
    keeper_typed_relation_group_coverages = keeper_payload["canonical_projection"][
        "keeper_consequence_typed_relation_group_coverages"
    ]
    assert keeper_typed_relation_group_coverages == (
        build_keeper_typed_relation_group_coverage_projection(
            buckets=keeper_payload["canonical_projection"][
                "keeper_consequence_source_buckets"
            ]["buckets"],
            memberships_by_key=keeper_payload["canonical_projection"][
                "keeper_owning_entity_consequence_memberships"
            ]["memberships_by_key"],
            edges=keeper_payload["canonical_projection"][
                "keeper_consequence_source_entity_edges"
            ]["edges"],
        )
    )
    keeper_typed_relation_group_coverage_map = keeper_payload["canonical_projection"][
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
    typed_relation_groups_by_source_index_key = keeper_source_entry_typed_relation_group_map[
        "groups_by_key"
    ]
    assert keeper_typed_relation_group_coverage_owner_refs_are_consistent(
        coverages_by_key=coverages_by_key,
        typed_relation_groups_by_key=typed_relation_groups_by_source_index_key,
        buckets_by_key=keeper_payload["canonical_projection"][
            "keeper_consequence_source_bucket_map"
        ]["buckets_by_key"],
        memberships_by_key=keeper_payload["canonical_projection"][
            "keeper_owning_entity_consequence_membership_map"
        ]["memberships_by_key"],
        edges_by_key=keeper_payload["canonical_projection"][
            "keeper_consequence_source_entity_edge_map"
        ]["edges_by_key"],
        typed_coverage_groups_by_key=keeper_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_group_map"
        ]["groups_by_key"],
    )
    keeper_typed_coverage_group_owner_coverages = keeper_payload["canonical_projection"][
        "keeper_consequence_typed_coverage_group_owner_coverages"
    ]
    assert keeper_typed_coverage_group_owner_coverages == (
        build_keeper_typed_coverage_group_owner_coverage_projection(
            buckets=keeper_payload["canonical_projection"][
                "keeper_consequence_source_buckets"
            ]["buckets"],
            memberships_by_key=keeper_payload["canonical_projection"][
                "keeper_owning_entity_consequence_memberships"
            ]["memberships_by_key"],
            edges=keeper_payload["canonical_projection"][
                "keeper_consequence_source_entity_edges"
            ]["edges"],
        )
    )
    assert {"bucket", "membership", "edge"} == {
        coverage["coverage_kind"]
        for coverage in keeper_typed_coverage_group_owner_coverages["coverages"]
    }
    keeper_typed_coverage_group_owner_coverage_map = keeper_payload[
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
        for coverage in keeper_typed_coverage_group_owner_coverages["coverages"]
    )
    assert keeper_typed_coverage_group_owner_coverages_are_consistent(
        owner_coverages=keeper_typed_coverage_group_owner_coverages["coverages"],
        owner_coverage_map=owner_coverages_by_key,
        typed_coverage_groups_by_key=keeper_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_group_map"
        ]["groups_by_key"],
        buckets_by_key=keeper_payload["canonical_projection"][
            "keeper_consequence_source_bucket_map"
        ]["buckets_by_key"],
        memberships_by_key=keeper_payload["canonical_projection"][
            "keeper_owning_entity_consequence_membership_map"
        ]["memberships_by_key"],
        edges_by_key=keeper_payload["canonical_projection"][
            "keeper_consequence_source_entity_edge_map"
        ]["edges_by_key"],
    )
    assert keeper_source_entry_coverage_refs_are_consistent(
        entries=keeper_source_index["entries"],
        entries_by_source_index_key=keeper_source_index_map["entries_by_key"],
        entries_by_entry_key=keeper_source_entry_map["entries_by_key"],
        typed_relation_groups_by_key=typed_relation_groups_by_source_index_key,
        coverages_by_key=coverages_by_key,
        typed_coverage_groups=keeper_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_groups"
        ]["groups"],
        typed_coverage_group_map=keeper_payload["canonical_projection"][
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
        and keeper_source_entry_relation_map["relations_by_key"][relation["relation_key"]]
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
        for entry in keeper_source_index["entries"]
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
                ][
                    "bucket_relation_keys"
                ],
                *typed_relation_groups_by_source_index_key[
                    entry["typed_relation_group_key"]
                ][
                    "membership_relation_keys"
                ],
                *typed_relation_groups_by_source_index_key[
                    entry["typed_relation_group_key"]
                ][
                    "edge_relation_keys"
                ],
            ]
        )
        == entry["relation_keys"]
        for entry in keeper_source_index["entries"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        == group["source_index_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
        == "bucket"
        and keeper_source_entry_relation_map["relations_by_key"][key]["bucket_key"]
        == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
        for group in keeper_source_entry_typed_relation_groups["groups"]
        for key in group["bucket_relation_keys"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        == group["source_index_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
        == "membership"
        and keeper_source_entry_relation_map["relations_by_key"][key]["membership_key"]
        == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
        for group in keeper_source_entry_typed_relation_groups["groups"]
        for key in group["membership_relation_keys"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        == group["source_index_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
        == "edge"
        and keeper_source_entry_relation_map["relations_by_key"][key]["edge_key"]
        == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
        for group in keeper_source_entry_typed_relation_groups["groups"]
        for key in group["edge_relation_keys"]
    )
    assert all(
        key in keeper_source_bucket_map["buckets_by_key"]
        for entry in keeper_source_index["entries"]
        for key in entry["bucket_keys"]
    )
    assert all(
        key in keeper_membership_map["memberships_by_key"]
        for entry in keeper_source_index["entries"]
        for key in entry["membership_keys"]
    )
    assert all(
        key in keeper_source_entity_edge_map["edges_by_key"]
        for entry in keeper_source_index["entries"]
        for key in entry["edge_keys"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        == entry["source_index_key"]
        for entry in keeper_source_index["entries"]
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
        for entry in keeper_source_index["entries"]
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
        for entry in keeper_source_index["entries"]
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
        for entry in keeper_source_index["entries"]
    )
    assert all(
        key in keeper_source_entry_map["entries_by_key"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        for key in bucket["flat_entry_keys"]
    )
    assert all(
        key in keeper_source_index_map["entries_by_key"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        for key in bucket["source_index_keys"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"] == "bucket"
        and keeper_source_entry_relation_map["relations_by_key"][key]["related_key"] == bucket["bucket_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        in bucket["source_index_keys"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        for key in bucket["relation_keys"]
    )
    assert all(
        bucket["typed_relation_group_keys"]
        == build_keeper_typed_relation_group_keys(
            source_index_keys=bucket["source_index_keys"],
        )
        == bucket["source_index_keys"]
        == bucket["flat_entry_keys"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
    )
    assert all(
        key in typed_relation_groups_by_source_index_key
        and typed_relation_groups_by_source_index_key[key]["group_key"] == key
        and typed_relation_groups_by_source_index_key[key]["source_index_key"]
        in bucket["source_index_keys"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        for key in bucket["typed_relation_group_keys"]
    )
    assert all(
        sorted(
            keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
            for key in bucket["relation_keys"]
        )
        == bucket["source_index_keys"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
    )
    assert all(
        key in keeper_source_entry_map["entries_by_key"]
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
        for membership in keeper_memberships["memberships_by_key"].values()
    )
    assert all(
        key in keeper_memberships["memberships_by_key"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        for key in bucket["owning_entity_membership_keys"]
    )
    bucket_keys = {
        bucket["bucket_key"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
    }
    assert all(
        key in bucket_keys
        for membership in keeper_memberships["memberships_by_key"].values()
        for key in membership["source_bucket_keys"]
    )
    assert all(
        bucket["bucket_key"] in keeper_source_bucket_map["buckets_by_key"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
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
        and edge["membership_key"] in keeper_membership_map["memberships_by_key"]
        for edge in keeper_source_entity_edges["edges"]
    )
    assert all(
        entry_key in keeper_source_entry_map["entries_by_key"]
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
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"] == "edge"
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


def test_investigator_projection_does_not_leak_hidden_action_level_unresolved_scene_source_batch(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "language_preference": "zh-CN",
            "scenario": make_scenario(
                start_scene_id="scene.public_lobby",
                scenes=[
                    {
                        "scene_id": "scene.public_lobby",
                        "title": "旅店前厅",
                        "summary": "柜台旁压着一张写有账房编号的备忘。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.hidden_ledger_hint"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.public_trace",
                                "text": "确认备忘是否真的指向隐藏账房",
                                "beat_id": "beat.public_trace",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.secret_room",
                        "title": "封闭账房",
                        "summary": "账房深处藏着一本不该公开的旧账本。",
                        "phase": "investigation",
                        "visibility_scope": "kp_only",
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.hidden_ledger_hint",
                        "title": "带泥灰的账房备忘",
                        "text": "备忘里写着账房还有一册必须立即核对的账页。",
                        "visibility_scope": "shared_clue",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.public_trace",
                        "title": "确认备忘指向",
                        "start_unlocked": True,
                        "complete_conditions": {
                            "clue_discovered": {"clue_id": "clue.hidden_ledger_hint"}
                        },
                        "consequences": [
                            {
                                "mark_scene_objectives_complete": [
                                    {
                                        "objective_id": "objective.public_trace",
                                        "scene_id": "scene.public_lobby",
                                    }
                                ],
                            },
                            {
                                "reveal_scenes": [{"scene_id": "scene.secret_room"}],
                                "unlock_beat_ids": ["beat.secret_ledgers"],
                            },
                        ],
                    },
                    {
                        "beat_id": "beat.secret_ledgers",
                        "title": "深入账房核对旧账页",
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
            "action_text": "我翻看备忘，确认它确实指向封闭账房里的旧账页。",
            "structured_action": {"type": "inspect_hidden_note"},
            "effects": {
                "clue_state_effects": [
                    {
                        "clue_id": "clue.hidden_ledger_hint",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "inspect_hidden_note",
                    }
                ]
            },
        },
    )
    assert action_response.status_code == 202

    investigator_payload = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()
    keeper_payload = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()

    assert investigator_payload["canonical_projection"]["objectives"] == []
    assert investigator_payload["canonical_projection"]["scene_gates"] == []
    assert investigator_payload["canonical_projection"]["available_scene_gate_refs"] == []
    assert investigator_payload["canonical_projection"]["beat_owned_fallbacks"] == []
    assert investigator_payload["canonical_projection"]["scene_gate_owned_residuals"] == []
    assert investigator_payload["canonical_projection"]["unresolved_residuals"] == []
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_index"] is None
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_index_map"] is None
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_buckets"] is None
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_bucket_map"] is None
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_entry_map"] is None
    assert investigator_payload["canonical_projection"]["keeper_owning_entity_consequence_memberships"] is None
    assert investigator_payload["canonical_projection"]["keeper_owning_entity_consequence_membership_map"] is None
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_entity_edges"] is None
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_entity_edge_map"] is None
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_entry_relations"] is None
    assert investigator_payload["canonical_projection"]["keeper_consequence_source_entry_relation_map"] is None
    assert (
        investigator_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_relation_groups"
        ]
        is None
    )
    assert (
        investigator_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_relation_group_map"
        ]
        is None
    )
    assert (
        investigator_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_groups"
        ]
        is None
    )
    assert (
        investigator_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_group_map"
        ]
        is None
    )
    assert (
        investigator_payload["canonical_projection"][
            "keeper_consequence_typed_coverage_group_owner_coverages"
        ]
        is None
    )
    assert (
        investigator_payload["canonical_projection"][
            "keeper_consequence_typed_coverage_group_owner_coverage_map"
        ]
        is None
    )
    assert all(
        beat["beat_id"] != "beat.secret_ledgers"
        for beat in investigator_payload["canonical_projection"]["beats"]
    )

    completed_objective = next(
        objective
        for objective in keeper_payload["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.public_trace"
    )
    assert completed_objective["status"] == "completed"
    assert completed_objective["attribution_mode"] == "action_fallback"
    assert completed_objective["triggered_gate_refs"] == []
    assert completed_objective["triggered_beat_refs"] == []

    unresolved_residual = next(
        residual
        for residual in keeper_payload["canonical_projection"]["unresolved_residuals"]
        if residual["unresolved_mode"] == "action_level_mixed_scene_source_batch"
    )
    assert unresolved_residual["source_beat_ids"] == ["beat.public_trace"]
    assert unresolved_residual["residual_scene_refs"] == ["scene.secret_room"]
    assert unresolved_residual["residual_gate_refs"] == ["scene.secret_room"]
    assert unresolved_residual["residual_beat_refs"] == ["beat.secret_ledgers"]
    assert unresolved_residual["unresolved_scope"] == "action_level"
    assert unresolved_residual["unresolved_source_kind"] == "mixed_scene_gate_beat_batch"
    assert unresolved_residual["normalized_source_refs"] == [
        {
            "source_ref_id": "scene.secret_room",
            "source_ref_kind": "scene_ref",
            "source_ref_origin": "action_triggered_scene",
            "target_kind": "scene",
            "ownership_status": "unresolved",
            "visibility_hint": "target_hidden",
        },
        {
            "source_ref_id": "scene.secret_room",
            "source_ref_kind": "gate_ref",
            "source_ref_origin": "action_triggered_gate",
            "target_kind": "scene",
            "ownership_status": "unresolved",
            "visibility_hint": "target_hidden",
        },
        {
            "source_ref_id": "beat.secret_ledgers",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "action_triggered_beat",
            "target_kind": "beat",
            "ownership_status": "unresolved",
            "visibility_hint": "target_unknown",
        },
    ]
    unresolved_beat_entry_key = make_keeper_source_entry_key(
        owning_layer="unresolved_residual",
        owning_entity_id=unresolved_residual["unresolved_id"],
        source_ref_id="beat.secret_ledgers",
        source_ref_kind="beat_ref",
        source_ref_origin="action_triggered_beat",
        target_kind="beat",
        ownership_status="unresolved",
        visibility_hint="target_unknown",
        applied_by_action_id=unresolved_residual["applied_by_action_id"],
        applied_at_version=unresolved_residual["applied_at_version"],
    )
    unresolved_gate_entry_key = make_keeper_source_entry_key(
        owning_layer="unresolved_residual",
        owning_entity_id=unresolved_residual["unresolved_id"],
        source_ref_id="scene.secret_room",
        source_ref_kind="gate_ref",
        source_ref_origin="action_triggered_gate",
        target_kind="scene",
        ownership_status="unresolved",
        visibility_hint="target_hidden",
        applied_by_action_id=unresolved_residual["applied_by_action_id"],
        applied_at_version=unresolved_residual["applied_at_version"],
    )
    unresolved_scene_entry_key = make_keeper_source_entry_key(
        owning_layer="unresolved_residual",
        owning_entity_id=unresolved_residual["unresolved_id"],
        source_ref_id="scene.secret_room",
        source_ref_kind="scene_ref",
        source_ref_origin="action_triggered_scene",
        target_kind="scene",
        ownership_status="unresolved",
        visibility_hint="target_hidden",
        applied_by_action_id=unresolved_residual["applied_by_action_id"],
        applied_at_version=unresolved_residual["applied_at_version"],
    )
    keeper_source_index = keeper_payload["canonical_projection"]["keeper_consequence_source_index"]
    assert keeper_source_index is not None
    assert keeper_source_index["entries"] == [
        {
            "source_ref_id": "beat.secret_ledgers",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "action_triggered_beat",
            "target_kind": "beat",
            "ownership_status": "unresolved",
            "visibility_hint": "target_unknown",
            "owning_layer": "unresolved_residual",
            "owning_entity_id": unresolved_residual["unresolved_id"],
            "applied_by_action_id": unresolved_residual["applied_by_action_id"],
            "applied_at_version": unresolved_residual["applied_at_version"],
            "source_index_key": unresolved_beat_entry_key,
            "entry_key": unresolved_beat_entry_key,
            "bucket_keys": [
                make_keeper_source_bucket_key(
                    source_ref_id="beat.secret_ledgers",
                    source_ref_kind="beat_ref",
                )
            ],
            "membership_keys": [
                make_keeper_owning_entity_membership_key(
                    owning_layer="unresolved_residual",
                    owning_entity_id=unresolved_residual["unresolved_id"],
                )
            ],
            "edge_keys": [
                "=>".join(
                    [
                        make_keeper_source_bucket_key(
                            source_ref_id="beat.secret_ledgers",
                            source_ref_kind="beat_ref",
                        ),
                        make_keeper_owning_entity_membership_key(
                            owning_layer="unresolved_residual",
                            owning_entity_id=unresolved_residual["unresolved_id"],
                        ),
                    ]
                )
            ],
            "relation_keys": build_keeper_source_entry_relation_keys(
                source_index_key=unresolved_beat_entry_key,
                bucket_keys=[
                    make_keeper_source_bucket_key(
                        source_ref_id="beat.secret_ledgers",
                        source_ref_kind="beat_ref",
                    )
                ],
                membership_keys=[
                    make_keeper_owning_entity_membership_key(
                        owning_layer="unresolved_residual",
                        owning_entity_id=unresolved_residual["unresolved_id"],
                    )
                ],
                edge_keys=[
                    "=>".join(
                        [
                            make_keeper_source_bucket_key(
                                source_ref_id="beat.secret_ledgers",
                                source_ref_kind="beat_ref",
                            ),
                            make_keeper_owning_entity_membership_key(
                                owning_layer="unresolved_residual",
                                owning_entity_id=unresolved_residual["unresolved_id"],
                            ),
                        ]
                    )
                ],
            ),
            **build_keeper_source_entry_typed_relation_key_aliases(
                source_index_key=unresolved_beat_entry_key,
                bucket_keys=[
                    make_keeper_source_bucket_key(
                        source_ref_id="beat.secret_ledgers",
                        source_ref_kind="beat_ref",
                    )
                ],
                membership_keys=[
                    make_keeper_owning_entity_membership_key(
                        owning_layer="unresolved_residual",
                        owning_entity_id=unresolved_residual["unresolved_id"],
                    )
                ],
                edge_keys=[
                    "=>".join(
                        [
                            make_keeper_source_bucket_key(
                                source_ref_id="beat.secret_ledgers",
                                source_ref_kind="beat_ref",
                            ),
                            make_keeper_owning_entity_membership_key(
                                owning_layer="unresolved_residual",
                                owning_entity_id=unresolved_residual["unresolved_id"],
                            ),
                        ]
                    )
                ],
            ),
            **build_keeper_source_entry_typed_relation_group_key_alias(
                source_index_key=unresolved_beat_entry_key,
            ),
        },
        {
            "source_ref_id": "scene.secret_room",
            "source_ref_kind": "gate_ref",
            "source_ref_origin": "action_triggered_gate",
            "target_kind": "scene",
            "ownership_status": "unresolved",
            "visibility_hint": "target_hidden",
            "owning_layer": "unresolved_residual",
            "owning_entity_id": unresolved_residual["unresolved_id"],
            "applied_by_action_id": unresolved_residual["applied_by_action_id"],
            "applied_at_version": unresolved_residual["applied_at_version"],
            "source_index_key": unresolved_gate_entry_key,
            "entry_key": unresolved_gate_entry_key,
            "bucket_keys": [
                make_keeper_source_bucket_key(
                    source_ref_id="scene.secret_room",
                    source_ref_kind="gate_ref",
                )
            ],
            "membership_keys": [
                make_keeper_owning_entity_membership_key(
                    owning_layer="unresolved_residual",
                    owning_entity_id=unresolved_residual["unresolved_id"],
                )
            ],
            "edge_keys": [
                "=>".join(
                    [
                        make_keeper_source_bucket_key(
                            source_ref_id="scene.secret_room",
                            source_ref_kind="gate_ref",
                        ),
                        make_keeper_owning_entity_membership_key(
                            owning_layer="unresolved_residual",
                            owning_entity_id=unresolved_residual["unresolved_id"],
                        ),
                    ]
                )
            ],
            "relation_keys": build_keeper_source_entry_relation_keys(
                source_index_key=unresolved_gate_entry_key,
                bucket_keys=[
                    make_keeper_source_bucket_key(
                        source_ref_id="scene.secret_room",
                        source_ref_kind="gate_ref",
                    )
                ],
                membership_keys=[
                    make_keeper_owning_entity_membership_key(
                        owning_layer="unresolved_residual",
                        owning_entity_id=unresolved_residual["unresolved_id"],
                    )
                ],
                edge_keys=[
                    "=>".join(
                        [
                            make_keeper_source_bucket_key(
                                source_ref_id="scene.secret_room",
                                source_ref_kind="gate_ref",
                            ),
                            make_keeper_owning_entity_membership_key(
                                owning_layer="unresolved_residual",
                                owning_entity_id=unresolved_residual["unresolved_id"],
                            ),
                        ]
                    )
                ],
            ),
            **build_keeper_source_entry_typed_relation_key_aliases(
                source_index_key=unresolved_gate_entry_key,
                bucket_keys=[
                    make_keeper_source_bucket_key(
                        source_ref_id="scene.secret_room",
                        source_ref_kind="gate_ref",
                    )
                ],
                membership_keys=[
                    make_keeper_owning_entity_membership_key(
                        owning_layer="unresolved_residual",
                        owning_entity_id=unresolved_residual["unresolved_id"],
                    )
                ],
                edge_keys=[
                    "=>".join(
                        [
                            make_keeper_source_bucket_key(
                                source_ref_id="scene.secret_room",
                                source_ref_kind="gate_ref",
                            ),
                            make_keeper_owning_entity_membership_key(
                                owning_layer="unresolved_residual",
                                owning_entity_id=unresolved_residual["unresolved_id"],
                            ),
                        ]
                    )
                ],
            ),
            **build_keeper_source_entry_typed_relation_group_key_alias(
                source_index_key=unresolved_gate_entry_key,
            ),
        },
        {
            "source_ref_id": "scene.secret_room",
            "source_ref_kind": "scene_ref",
            "source_ref_origin": "action_triggered_scene",
            "target_kind": "scene",
            "ownership_status": "unresolved",
            "visibility_hint": "target_hidden",
            "owning_layer": "unresolved_residual",
            "owning_entity_id": unresolved_residual["unresolved_id"],
            "applied_by_action_id": unresolved_residual["applied_by_action_id"],
            "applied_at_version": unresolved_residual["applied_at_version"],
            "source_index_key": unresolved_scene_entry_key,
            "entry_key": unresolved_scene_entry_key,
            "bucket_keys": [
                make_keeper_source_bucket_key(
                    source_ref_id="scene.secret_room",
                    source_ref_kind="scene_ref",
                )
            ],
            "membership_keys": [
                make_keeper_owning_entity_membership_key(
                    owning_layer="unresolved_residual",
                    owning_entity_id=unresolved_residual["unresolved_id"],
                )
            ],
            "edge_keys": [
                "=>".join(
                    [
                        make_keeper_source_bucket_key(
                            source_ref_id="scene.secret_room",
                            source_ref_kind="scene_ref",
                        ),
                        make_keeper_owning_entity_membership_key(
                            owning_layer="unresolved_residual",
                            owning_entity_id=unresolved_residual["unresolved_id"],
                        ),
                    ]
                )
            ],
            "relation_keys": build_keeper_source_entry_relation_keys(
                source_index_key=unresolved_scene_entry_key,
                bucket_keys=[
                    make_keeper_source_bucket_key(
                        source_ref_id="scene.secret_room",
                        source_ref_kind="scene_ref",
                    )
                ],
                membership_keys=[
                    make_keeper_owning_entity_membership_key(
                        owning_layer="unresolved_residual",
                        owning_entity_id=unresolved_residual["unresolved_id"],
                    )
                ],
                edge_keys=[
                    "=>".join(
                        [
                            make_keeper_source_bucket_key(
                                source_ref_id="scene.secret_room",
                                source_ref_kind="scene_ref",
                            ),
                            make_keeper_owning_entity_membership_key(
                                owning_layer="unresolved_residual",
                                owning_entity_id=unresolved_residual["unresolved_id"],
                            ),
                        ]
                    )
                ],
            ),
            **build_keeper_source_entry_typed_relation_key_aliases(
                source_index_key=unresolved_scene_entry_key,
                bucket_keys=[
                    make_keeper_source_bucket_key(
                        source_ref_id="scene.secret_room",
                        source_ref_kind="scene_ref",
                    )
                ],
                membership_keys=[
                    make_keeper_owning_entity_membership_key(
                        owning_layer="unresolved_residual",
                        owning_entity_id=unresolved_residual["unresolved_id"],
                    )
                ],
                edge_keys=[
                    "=>".join(
                        [
                            make_keeper_source_bucket_key(
                                source_ref_id="scene.secret_room",
                                source_ref_kind="scene_ref",
                            ),
                            make_keeper_owning_entity_membership_key(
                                owning_layer="unresolved_residual",
                                owning_entity_id=unresolved_residual["unresolved_id"],
                            ),
                        ]
                    )
                ],
            ),
            **build_keeper_source_entry_typed_relation_group_key_alias(
                source_index_key=unresolved_scene_entry_key,
            ),
        },
    ]
    keeper_source_entry_map = keeper_payload["canonical_projection"]["keeper_consequence_source_entry_map"]
    assert keeper_source_entry_map == {
        "entries_by_key": build_keeper_source_entry_map(keeper_source_index["entries"])
    }
    keeper_source_index_map = keeper_payload["canonical_projection"]["keeper_consequence_source_index_map"]
    assert keeper_source_index_map == {
        "entries_by_key": build_keeper_source_index_map(keeper_source_index["entries"])
    }
    assert all(
        entry["source_index_key"] == entry["entry_key"]
        for entry in keeper_source_index["entries"]
    )
    keeper_memberships = keeper_payload["canonical_projection"][
        "keeper_owning_entity_consequence_memberships"
    ]
    assert keeper_memberships == build_keeper_owning_entity_membership_map(
        keeper_source_index["entries"]
    )
    keeper_membership_map = keeper_payload["canonical_projection"][
        "keeper_owning_entity_consequence_membership_map"
    ]
    assert keeper_membership_map == build_keeper_owning_entity_membership_lookup_map(
        keeper_source_index["entries"]
    )
    unresolved_membership_key = make_keeper_owning_entity_membership_key(
        owning_layer="unresolved_residual",
        owning_entity_id=unresolved_residual["unresolved_id"],
    )
    unresolved_beat_bucket_key = make_keeper_source_bucket_key(
        source_ref_id="beat.secret_ledgers",
        source_ref_kind="beat_ref",
    )
    unresolved_gate_bucket_key = make_keeper_source_bucket_key(
        source_ref_id="scene.secret_room",
        source_ref_kind="gate_ref",
    )
    unresolved_scene_bucket_key = make_keeper_source_bucket_key(
        source_ref_id="scene.secret_room",
        source_ref_kind="scene_ref",
    )
    assert keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"] == {
        "buckets": [
            {
                "bucket_key": unresolved_beat_bucket_key,
                "source_ref_id": "beat.secret_ledgers",
                "source_ref_kind": "beat_ref",
                "source_ref_origins": ["action_triggered_beat"],
                "target_kinds": ["beat"],
                "entry_count": 1,
                "layer_memberships": ["unresolved_residual"],
                "owning_entity_refs": [unresolved_residual["unresolved_id"]],
                "ownership_statuses": ["unresolved"],
                "visibility_hints": ["target_unknown"],
                "applied_action_ids": [unresolved_residual["applied_by_action_id"]],
                "applied_versions": [unresolved_residual["applied_at_version"]],
                "flat_entry_keys": [unresolved_beat_entry_key],
                "source_index_keys": [unresolved_beat_entry_key],
                "relation_keys": build_keeper_relation_keys(
                    source_index_keys=[unresolved_beat_entry_key],
                    relation_kind="bucket",
                    related_key=unresolved_beat_bucket_key,
                ),
                "typed_relation_group_keys": build_keeper_typed_relation_group_keys(
                    source_index_keys=[unresolved_beat_entry_key],
                ),
                "typed_coverage_group_keys": build_keeper_typed_coverage_group_keys(
                    source_index_keys=[unresolved_beat_entry_key],
                ),
                "typed_coverage_group_owner_coverage_keys": (
                    build_keeper_typed_relation_group_coverage_keys(
                        coverage_kind="bucket",
                        owner_key=unresolved_beat_bucket_key,
                    )
                ),
                "typed_relation_group_coverage_keys": (
                    build_keeper_typed_relation_group_coverage_keys(
                        coverage_kind="bucket",
                        owner_key=unresolved_beat_bucket_key,
                    )
                ),
                "owning_entity_membership_keys": [unresolved_membership_key],
            },
            {
                "bucket_key": unresolved_gate_bucket_key,
                "source_ref_id": "scene.secret_room",
                "source_ref_kind": "gate_ref",
                "source_ref_origins": ["action_triggered_gate"],
                "target_kinds": ["scene"],
                "entry_count": 1,
                "layer_memberships": ["unresolved_residual"],
                "owning_entity_refs": [unresolved_residual["unresolved_id"]],
                "ownership_statuses": ["unresolved"],
                "visibility_hints": ["target_hidden"],
                "applied_action_ids": [unresolved_residual["applied_by_action_id"]],
                "applied_versions": [unresolved_residual["applied_at_version"]],
                "flat_entry_keys": [unresolved_gate_entry_key],
                "source_index_keys": [unresolved_gate_entry_key],
                "relation_keys": build_keeper_relation_keys(
                    source_index_keys=[unresolved_gate_entry_key],
                    relation_kind="bucket",
                    related_key=unresolved_gate_bucket_key,
                ),
                "typed_relation_group_keys": build_keeper_typed_relation_group_keys(
                    source_index_keys=[unresolved_gate_entry_key],
                ),
                "typed_coverage_group_keys": build_keeper_typed_coverage_group_keys(
                    source_index_keys=[unresolved_gate_entry_key],
                ),
                "typed_coverage_group_owner_coverage_keys": (
                    build_keeper_typed_relation_group_coverage_keys(
                        coverage_kind="bucket",
                        owner_key=unresolved_gate_bucket_key,
                    )
                ),
                "typed_relation_group_coverage_keys": (
                    build_keeper_typed_relation_group_coverage_keys(
                        coverage_kind="bucket",
                        owner_key=unresolved_gate_bucket_key,
                    )
                ),
                "owning_entity_membership_keys": [unresolved_membership_key],
            },
            {
                "bucket_key": unresolved_scene_bucket_key,
                "source_ref_id": "scene.secret_room",
                "source_ref_kind": "scene_ref",
                "source_ref_origins": ["action_triggered_scene"],
                "target_kinds": ["scene"],
                "entry_count": 1,
                "layer_memberships": ["unresolved_residual"],
                "owning_entity_refs": [unresolved_residual["unresolved_id"]],
                "ownership_statuses": ["unresolved"],
                "visibility_hints": ["target_hidden"],
                "applied_action_ids": [unresolved_residual["applied_by_action_id"]],
                "applied_versions": [unresolved_residual["applied_at_version"]],
                "flat_entry_keys": [unresolved_scene_entry_key],
                "source_index_keys": [unresolved_scene_entry_key],
                "relation_keys": build_keeper_relation_keys(
                    source_index_keys=[unresolved_scene_entry_key],
                    relation_kind="bucket",
                    related_key=unresolved_scene_bucket_key,
                ),
                "typed_relation_group_keys": build_keeper_typed_relation_group_keys(
                    source_index_keys=[unresolved_scene_entry_key],
                ),
                "typed_coverage_group_keys": build_keeper_typed_coverage_group_keys(
                    source_index_keys=[unresolved_scene_entry_key],
                ),
                "typed_coverage_group_owner_coverage_keys": (
                    build_keeper_typed_relation_group_coverage_keys(
                        coverage_kind="bucket",
                        owner_key=unresolved_scene_bucket_key,
                    )
                ),
                "typed_relation_group_coverage_keys": (
                    build_keeper_typed_relation_group_coverage_keys(
                        coverage_kind="bucket",
                        owner_key=unresolved_scene_bucket_key,
                    )
                ),
                "owning_entity_membership_keys": [unresolved_membership_key],
            },
        ]
    }
    keeper_source_bucket_map = keeper_payload["canonical_projection"]["keeper_consequence_source_bucket_map"]
    assert keeper_source_bucket_map == {
        "buckets_by_key": build_keeper_source_bucket_map(
            keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        )
    }
    keeper_source_entity_edges = keeper_payload["canonical_projection"][
        "keeper_consequence_source_entity_edges"
    ]
    assert keeper_source_entity_edges == build_keeper_source_entity_edge_projection(
        buckets=keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"],
        memberships_by_key=keeper_memberships["memberships_by_key"],
        entries_by_key=keeper_source_entry_map["entries_by_key"],
    )
    keeper_source_entity_edge_map = keeper_payload["canonical_projection"][
        "keeper_consequence_source_entity_edge_map"
    ]
    assert keeper_source_entity_edge_map == {
        "edges_by_key": build_keeper_source_entity_edge_map(keeper_source_entity_edges["edges"])
    }
    keeper_source_entry_relations = keeper_payload["canonical_projection"][
        "keeper_consequence_source_entry_relations"
    ]
    assert keeper_source_entry_relations == build_keeper_source_entry_relation_projection(
        keeper_source_index["entries"]
    )
    keeper_source_entry_relation_map = keeper_payload["canonical_projection"][
        "keeper_consequence_source_entry_relation_map"
    ]
    assert keeper_source_entry_relation_map == {
        "relations_by_key": build_keeper_source_entry_relation_map(
            keeper_source_entry_relations["relations"]
        )
    }
    keeper_source_entry_typed_relation_groups = keeper_payload["canonical_projection"][
        "keeper_consequence_source_entry_typed_relation_groups"
    ]
    assert keeper_source_entry_typed_relation_groups == (
        build_keeper_source_entry_typed_relation_group_projection(
            keeper_source_index["entries"],
            coverages_by_key=keeper_payload["canonical_projection"][
                "keeper_consequence_typed_relation_group_coverage_map"
            ]["coverages_by_key"],
        )
    )
    keeper_source_entry_typed_relation_group_map = keeper_payload["canonical_projection"][
        "keeper_consequence_source_entry_typed_relation_group_map"
    ]
    assert keeper_source_entry_typed_relation_group_map == {
        "groups_by_key": build_keeper_source_entry_typed_relation_group_map(
            keeper_source_entry_typed_relation_groups["groups"]
        )
    }
    keeper_typed_relation_group_coverages = keeper_payload["canonical_projection"][
        "keeper_consequence_typed_relation_group_coverages"
    ]
    assert keeper_typed_relation_group_coverages == (
        build_keeper_typed_relation_group_coverage_projection(
            buckets=keeper_payload["canonical_projection"][
                "keeper_consequence_source_buckets"
            ]["buckets"],
            memberships_by_key=keeper_payload["canonical_projection"][
                "keeper_owning_entity_consequence_memberships"
            ]["memberships_by_key"],
            edges=keeper_payload["canonical_projection"][
                "keeper_consequence_source_entity_edges"
            ]["edges"],
        )
    )
    keeper_typed_relation_group_coverage_map = keeper_payload["canonical_projection"][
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
    typed_relation_groups_by_source_index_key = keeper_source_entry_typed_relation_group_map[
        "groups_by_key"
    ]
    assert keeper_typed_relation_group_coverage_owner_refs_are_consistent(
        coverages_by_key=coverages_by_key,
        typed_relation_groups_by_key=typed_relation_groups_by_source_index_key,
        buckets_by_key=keeper_payload["canonical_projection"][
            "keeper_consequence_source_bucket_map"
        ]["buckets_by_key"],
        memberships_by_key=keeper_payload["canonical_projection"][
            "keeper_owning_entity_consequence_membership_map"
        ]["memberships_by_key"],
        edges_by_key=keeper_payload["canonical_projection"][
            "keeper_consequence_source_entity_edge_map"
        ]["edges_by_key"],
        typed_coverage_groups_by_key=keeper_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_group_map"
        ]["groups_by_key"],
    )
    keeper_typed_coverage_group_owner_coverages = keeper_payload["canonical_projection"][
        "keeper_consequence_typed_coverage_group_owner_coverages"
    ]
    assert keeper_typed_coverage_group_owner_coverages == (
        build_keeper_typed_coverage_group_owner_coverage_projection(
            buckets=keeper_payload["canonical_projection"][
                "keeper_consequence_source_buckets"
            ]["buckets"],
            memberships_by_key=keeper_payload["canonical_projection"][
                "keeper_owning_entity_consequence_memberships"
            ]["memberships_by_key"],
            edges=keeper_payload["canonical_projection"][
                "keeper_consequence_source_entity_edges"
            ]["edges"],
        )
    )
    assert {"bucket", "membership", "edge"} == {
        coverage["coverage_kind"]
        for coverage in keeper_typed_coverage_group_owner_coverages["coverages"]
    }
    keeper_typed_coverage_group_owner_coverage_map = keeper_payload[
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
        for coverage in keeper_typed_coverage_group_owner_coverages["coverages"]
    )
    assert keeper_typed_coverage_group_owner_coverages_are_consistent(
        owner_coverages=keeper_typed_coverage_group_owner_coverages["coverages"],
        owner_coverage_map=owner_coverages_by_key,
        typed_coverage_groups_by_key=keeper_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_group_map"
        ]["groups_by_key"],
        buckets_by_key=keeper_payload["canonical_projection"][
            "keeper_consequence_source_bucket_map"
        ]["buckets_by_key"],
        memberships_by_key=keeper_payload["canonical_projection"][
            "keeper_owning_entity_consequence_membership_map"
        ]["memberships_by_key"],
        edges_by_key=keeper_payload["canonical_projection"][
            "keeper_consequence_source_entity_edge_map"
        ]["edges_by_key"],
    )
    assert keeper_source_entry_coverage_refs_are_consistent(
        entries=keeper_source_index["entries"],
        entries_by_source_index_key=keeper_source_index_map["entries_by_key"],
        entries_by_entry_key=keeper_source_entry_map["entries_by_key"],
        typed_relation_groups_by_key=typed_relation_groups_by_source_index_key,
        coverages_by_key=coverages_by_key,
        typed_coverage_groups=keeper_payload["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_groups"
        ]["groups"],
        typed_coverage_group_map=keeper_payload["canonical_projection"][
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
        and keeper_source_entry_relation_map["relations_by_key"][relation["relation_key"]]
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
        for entry in keeper_source_index["entries"]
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
                ][
                    "bucket_relation_keys"
                ],
                *typed_relation_groups_by_source_index_key[
                    entry["typed_relation_group_key"]
                ][
                    "membership_relation_keys"
                ],
                *typed_relation_groups_by_source_index_key[
                    entry["typed_relation_group_key"]
                ][
                    "edge_relation_keys"
                ],
            ]
        )
        == entry["relation_keys"]
        for entry in keeper_source_index["entries"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        == group["source_index_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
        == "bucket"
        and keeper_source_entry_relation_map["relations_by_key"][key]["bucket_key"]
        == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
        for group in keeper_source_entry_typed_relation_groups["groups"]
        for key in group["bucket_relation_keys"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        == group["source_index_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
        == "membership"
        and keeper_source_entry_relation_map["relations_by_key"][key]["membership_key"]
        == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
        for group in keeper_source_entry_typed_relation_groups["groups"]
        for key in group["membership_relation_keys"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        == group["source_index_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
        == "edge"
        and keeper_source_entry_relation_map["relations_by_key"][key]["edge_key"]
        == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
        for group in keeper_source_entry_typed_relation_groups["groups"]
        for key in group["edge_relation_keys"]
    )
    assert all(
        key in keeper_source_bucket_map["buckets_by_key"]
        for entry in keeper_source_index["entries"]
        for key in entry["bucket_keys"]
    )
    assert all(
        key in keeper_membership_map["memberships_by_key"]
        for entry in keeper_source_index["entries"]
        for key in entry["membership_keys"]
    )
    assert all(
        key in keeper_source_entity_edge_map["edges_by_key"]
        for entry in keeper_source_index["entries"]
        for key in entry["edge_keys"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        == entry["source_index_key"]
        for entry in keeper_source_index["entries"]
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
        for entry in keeper_source_index["entries"]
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
        for entry in keeper_source_index["entries"]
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
        for entry in keeper_source_index["entries"]
    )
    assert all(
        key in keeper_source_entry_map["entries_by_key"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        for key in bucket["flat_entry_keys"]
    )
    assert all(
        key in keeper_source_index_map["entries_by_key"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        for key in bucket["source_index_keys"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"] == "bucket"
        and keeper_source_entry_relation_map["relations_by_key"][key]["related_key"] == bucket["bucket_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        in bucket["source_index_keys"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        for key in bucket["relation_keys"]
    )
    assert all(
        bucket["typed_relation_group_keys"]
        == build_keeper_typed_relation_group_keys(
            source_index_keys=bucket["source_index_keys"],
        )
        == bucket["source_index_keys"]
        == bucket["flat_entry_keys"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
    )
    assert all(
        key in typed_relation_groups_by_source_index_key
        and typed_relation_groups_by_source_index_key[key]["group_key"] == key
        and typed_relation_groups_by_source_index_key[key]["source_index_key"]
        in bucket["source_index_keys"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        for key in bucket["typed_relation_group_keys"]
    )
    assert all(
        sorted(
            keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
            for key in bucket["relation_keys"]
        )
        == bucket["source_index_keys"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
    )
    assert all(
        key in keeper_source_entry_map["entries_by_key"]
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
        for membership in keeper_memberships["memberships_by_key"].values()
    )
    assert all(
        key in keeper_memberships["memberships_by_key"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        for key in bucket["owning_entity_membership_keys"]
    )
    bucket_keys = {
        bucket["bucket_key"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
    }
    assert all(
        key in bucket_keys
        for membership in keeper_memberships["memberships_by_key"].values()
        for key in membership["source_bucket_keys"]
    )
    assert all(
        bucket["bucket_key"] in keeper_source_bucket_map["buckets_by_key"]
        for bucket in keeper_payload["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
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
        and edge["membership_key"] in keeper_membership_map["memberships_by_key"]
        for edge in keeper_source_entity_edges["edges"]
    )
    assert all(
        entry_key in keeper_source_entry_map["entries_by_key"]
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
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"] == "edge"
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
