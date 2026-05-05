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


def test_human_player_action_is_recorded_authoritatively(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "language_preference": "zh-CN",
            "scenario": make_scenario(),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我检查门锁。",
            "structured_action": {"type": "investigate", "target": "door_lock"},
        },
    )
    payload = action_response.json()

    assert action_response.status_code == 202
    assert payload["draft_action"] is None
    assert payload["authoritative_event"]["text"] == "我检查门锁。"
    assert payload["language_preference"] == "zh-CN"
    assert payload["state_version"] == 2

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    assert keeper_state["canonical_projection"]["active_scene_id"] == keeper_state["current_scene"]["scene_id"]
    assert keeper_state["canonical_projection"]["world_time_state"]["current_phase"] == keeper_state["current_scene"]["phase"]


def test_keeper_view_exposes_initial_canonical_beat_and_scene_gate_runtime(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "language_preference": "zh-CN",
            "scenario": make_scenario(
                start_scene_id="scene.lobby",
                scenes=[
                    {
                        "scene_id": "scene.lobby",
                        "title": "旅店前厅",
                        "summary": "调查员刚抵达旅店前厅。",
                        "phase": "setup",
                        "revealed": True,
                        "scene_objectives": [
                            {
                                "objective_id": "objective.lobby.observe",
                                "text": "确认前厅是否有新的出入痕迹",
                                "beat_id": "beat.lobby_watch",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.reading_room",
                        "title": "阅览室",
                        "summary": "一扇侧门通往一间安静的阅览室。",
                        "phase": "investigation",
                        "revealed": True,
                        "scene_objectives": [
                            {
                                "objective_id": "objective.reading_room.search",
                                "text": "在阅览室搜集账本碎页",
                                "beat_id": "beat.reading_room_search",
                            }
                        ],
                    },
                ],
                beats=[
                    {
                        "beat_id": "beat.lobby_watch",
                        "title": "观察前厅气氛",
                        "start_unlocked": True,
                    },
                    {
                        "beat_id": "beat.reading_room_search",
                        "title": "转入阅览室调查",
                        "unlock_when": {
                            "current_scene_in": {
                                "scene_ids": ["scene.reading_room"],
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

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()

    assert keeper_state["canonical_projection"]["active_beat_id"] == "beat.lobby_watch"
    beat_status_by_id = {
        beat["beat_id"]: beat["status"] for beat in keeper_state["canonical_projection"]["beats"]
    }
    assert beat_status_by_id["beat.lobby_watch"] == "current"
    assert beat_status_by_id["beat.reading_room_search"] == "locked"
    objective_status_by_id = {
        objective["objective_id"]: objective
        for objective in keeper_state["canonical_projection"]["objectives"]
    }
    assert objective_status_by_id["objective.lobby.observe"]["status"] == "active"
    assert objective_status_by_id["objective.lobby.observe"]["activation_source"] == "imported_scaffold"
    assert objective_status_by_id["objective.reading_room.search"]["status"] == "available"
    assert (
        objective_status_by_id["objective.reading_room.search"]["activation_source"]
        == "imported_scaffold"
    )
    reading_room_gate = next(
        gate
        for gate in keeper_state["canonical_projection"]["scene_gates"]
        if gate["target_scene_id"] == "scene.reading_room"
    )
    assert reading_room_gate["status"] == "available"
    assert reading_room_gate["source_kind"] == "scenario_start"


def test_keeper_view_registers_current_beat_fallback_objective_in_canonical_runtime(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "language_preference": "zh-CN",
            "scenario": make_scenario(
                start_scene_id="scene.lobby",
                scenes=[
                    {
                        "scene_id": "scene.lobby",
                        "title": "旅店前厅",
                        "summary": "调查员暂时被困在前厅里整理线索。",
                        "phase": "setup",
                        "revealed": True,
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.lobby_watch",
                        "title": "观察前厅异常",
                        "scene_objective": "确认大门附近是否有新的泥点",
                        "start_unlocked": True,
                    }
                ],
            ),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()

    fallback_objective = next(
        objective
        for objective in keeper_state["canonical_projection"]["objectives"]
        if objective["objective_id"] == "beat:beat.lobby_watch"
    )
    assert fallback_objective["status"] == "active"
    assert fallback_objective["activation_source"] == "beat_fallback"


def test_keeper_grouped_source_buckets_group_same_ref_across_layers_in_imported_snapshot(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "language_preference": "zh-CN",
            "scenario": make_scenario(
                start_scene_id="scene.lobby",
                scenes=[
                    {
                        "scene_id": "scene.lobby",
                        "title": "旅店前厅",
                        "summary": "调查员在前厅整理一组互相矛盾的线索。",
                        "phase": "setup",
                        "revealed": True,
                        "scene_objectives": [
                            {
                                "objective_id": "objective.lobby.shared",
                                "text": "确认重复出现的后续线索究竟归属哪条推进链",
                                "beat_id": "beat.lobby_watch",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.secret",
                        "title": "封闭账房",
                        "summary": "账房里还留着一条被多层后果同时指向的追查线。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                ],
                beats=[
                    {
                        "beat_id": "beat.lobby_watch",
                        "title": "观察前厅异常",
                        "start_unlocked": True,
                        "complete_when": {
                            "current_scene_in": {
                                "scene_ids": ["scene.lobby"],
                            }
                        },
                        "next_beats": ["beat.shared_target"],
                    },
                    {
                        "beat_id": "beat.shared_target",
                        "title": "追查被多层同时指向的后续线索",
                    },
                ],
            ),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    snapshot = client.get(f"/sessions/{session_id}/snapshot").json()
    canonical_state = snapshot["canonical_state"]
    progress_state = snapshot["progress_state"]
    progress_state["active_scene_objectives"] = [
        objective
        for objective in progress_state["active_scene_objectives"]
        if objective["objective_id"] != "objective.lobby.shared"
    ]
    progress_state["completed_objectives"] = ["objective.lobby.shared"]
    progress_state["completed_scene_objectives"] = ["objective.lobby.shared"]
    progress_state["completed_objective_history"] = [
        {
            "objective_id": "objective.lobby.shared",
            "text": "确认重复出现的后续线索究竟归属哪条推进链",
            "scene_id": "scene.lobby",
            "beat_id": "beat.lobby_watch",
            "origin": "scene",
            "source_action_id": "action.objective",
            "trigger_reason": "synthetic_import_alignment",
            "completed_at": snapshot["updated_at"],
        }
    ]
    objective_runtime = canonical_state["objective_runtime"]["objective.lobby.shared"]
    objective_runtime.update(
        {
            "status": "completed",
            "completion_source": "beat_consequence",
            "consequence_source": "beat_consequence",
            "attribution_mode": "objective_scoped",
            "triggered_beat_refs": ["beat.shared_target"],
            "normalized_source_refs": [
                {
                    "source_ref_id": "beat.shared_target",
                    "source_ref_kind": "beat_ref",
                    "source_ref_origin": "objective_triggered_beat",
                    "target_kind": "beat",
                    "ownership_status": "owned",
                    "visibility_hint": "target_unknown",
                }
            ],
            "applied_by_action_id": "action.objective",
            "applied_at_version": 2,
        }
    )
    canonical_state["beat_owned_fallback_runtime"] = {
        "beat.lobby_watch": {
            "source_beat_id": "beat.lobby_watch",
            "follow_up_beat_refs": ["beat.shared_target"],
            "normalized_source_refs": [
                {
                    "source_ref_id": "beat.shared_target",
                    "source_ref_kind": "beat_ref",
                    "source_ref_origin": "beat_owned_follow_up",
                    "target_kind": "beat",
                    "ownership_status": "owned",
                    "visibility_hint": "target_unknown",
                }
            ],
            "ownership_mode": "default_next_beat_progression",
            "applied_by_action_id": "action.beat",
            "applied_at_version": 3,
        }
    }
    canonical_state["scene_gate_owned_residual_runtime"] = {
        "scene.secret": {
            "target_scene_id": "scene.secret",
            "gate_id": "gate:scene.lobby->scene.secret",
            "residual_beat_refs": ["beat.shared_target"],
            "residual_gate_refs": [],
            "normalized_source_refs": [
                {
                    "source_ref_id": "beat.shared_target",
                    "source_ref_kind": "beat_ref",
                    "source_ref_origin": "scene_gate_residual_beat",
                    "target_kind": "beat",
                    "ownership_status": "owned",
                    "visibility_hint": "target_unknown",
                }
            ],
            "ownership_mode": "scene_gate_owned",
            "residual_source": "scene_reveal",
            "applied_by_action_id": "action.scene_gate",
            "applied_at_version": 4,
        }
    }
    canonical_state["unresolved_residual_runtime"] = {
        "unresolved.shared": {
            "unresolved_id": "unresolved.shared",
            "source_beat_ids": ["beat.lobby_watch"],
            "residual_scene_refs": [],
            "residual_beat_refs": ["beat.shared_target"],
            "residual_gate_refs": [],
            "normalized_source_refs": [
                {
                    "source_ref_id": "beat.shared_target",
                    "source_ref_kind": "beat_ref",
                    "source_ref_origin": "action_triggered_beat",
                    "target_kind": "beat",
                    "ownership_status": "unresolved",
                    "visibility_hint": "target_unknown",
                }
            ],
            "unresolved_scope": "action_level",
            "unresolved_mode": "action_level_mixed_gate_beat_overlap",
            "unresolved_source_kind": "action_level_batch",
            "applied_by_action_id": "action.unresolved",
            "applied_at_version": 5,
        }
    }

    import_response = client.post("/sessions/import", json=snapshot)
    assert import_response.status_code == 201
    imported_session_id = import_response.json()["new_session_id"]

    keeper_state = client.get(
        f"/sessions/{imported_session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()

    keeper_source_index = keeper_state["canonical_projection"]["keeper_consequence_source_index"]
    assert keeper_source_index is not None
    shared_entries = [
        entry
        for entry in keeper_source_index["entries"]
        if entry["source_ref_id"] == "beat.shared_target"
        and entry["source_ref_kind"] == "beat_ref"
    ]
    expected_shared_entry_keys = [
        make_keeper_source_entry_key(
            owning_layer="beat_owned_fallback",
            owning_entity_id="beat.lobby_watch",
            source_ref_id="beat.shared_target",
            source_ref_kind="beat_ref",
            source_ref_origin="beat_owned_follow_up",
            target_kind="beat",
            ownership_status="owned",
            visibility_hint="target_unknown",
            applied_by_action_id="action.beat",
            applied_at_version=3,
        ),
        make_keeper_source_entry_key(
            owning_layer="objective_owned",
            owning_entity_id="objective.lobby.shared",
            source_ref_id="beat.shared_target",
            source_ref_kind="beat_ref",
            source_ref_origin="objective_triggered_beat",
            target_kind="beat",
            ownership_status="owned",
            visibility_hint="target_unknown",
            applied_by_action_id="action.objective",
            applied_at_version=2,
        ),
        make_keeper_source_entry_key(
            owning_layer="scene_gate_owned_residual",
            owning_entity_id="gate:scene.lobby->scene.secret",
            source_ref_id="beat.shared_target",
            source_ref_kind="beat_ref",
            source_ref_origin="scene_gate_residual_beat",
            target_kind="beat",
            ownership_status="owned",
            visibility_hint="target_unknown",
            applied_by_action_id="action.scene_gate",
            applied_at_version=4,
        ),
        make_keeper_source_entry_key(
            owning_layer="unresolved_residual",
            owning_entity_id="unresolved.shared",
            source_ref_id="beat.shared_target",
            source_ref_kind="beat_ref",
            source_ref_origin="action_triggered_beat",
            target_kind="beat",
            ownership_status="unresolved",
            visibility_hint="target_unknown",
            applied_by_action_id="action.unresolved",
            applied_at_version=5,
        ),
    ]
    assert len(shared_entries) == 4
    assert {entry["owning_layer"] for entry in shared_entries} == {
        "objective_owned",
        "beat_owned_fallback",
        "scene_gate_owned_residual",
        "unresolved_residual",
    }
    shared_bucket_key = make_keeper_source_bucket_key(
        source_ref_id="beat.shared_target",
        source_ref_kind="beat_ref",
    )
    assert sorted(entry["source_index_key"] for entry in shared_entries) == expected_shared_entry_keys
    assert sorted(entry["entry_key"] for entry in shared_entries) == expected_shared_entry_keys
    assert all(entry["bucket_keys"] == [shared_bucket_key] for entry in shared_entries)
    assert all(
        entry["membership_keys"]
        == [
            make_keeper_owning_entity_membership_key(
                owning_layer=entry["owning_layer"],
                owning_entity_id=entry["owning_entity_id"],
            )
        ]
        for entry in shared_entries
    )
    assert all(
        entry["edge_keys"]
        == [
            "=>".join(
                [
                    shared_bucket_key,
                    make_keeper_owning_entity_membership_key(
                        owning_layer=entry["owning_layer"],
                        owning_entity_id=entry["owning_entity_id"],
                    ),
                ]
            )
        ]
        for entry in shared_entries
    )
    assert all(
        entry["relation_keys"]
        == build_keeper_source_entry_relation_keys(
            source_index_key=entry["source_index_key"],
            bucket_keys=entry["bucket_keys"],
            membership_keys=entry["membership_keys"],
            edge_keys=entry["edge_keys"],
        )
        for entry in shared_entries
    )
    assert all(
        {
            "bucket_relation_keys": entry["bucket_relation_keys"],
            "membership_relation_keys": entry["membership_relation_keys"],
            "edge_relation_keys": entry["edge_relation_keys"],
            "coverage_keys": entry["coverage_keys"],
            "bucket_coverage_keys": entry["bucket_coverage_keys"],
            "membership_coverage_keys": entry["membership_coverage_keys"],
            "edge_coverage_keys": entry["edge_coverage_keys"],
            "owner_coverage_keys": entry["owner_coverage_keys"],
            "bucket_owner_coverage_keys": entry["bucket_owner_coverage_keys"],
            "membership_owner_coverage_keys": entry["membership_owner_coverage_keys"],
            "edge_owner_coverage_keys": entry["edge_owner_coverage_keys"],
        }
        == build_keeper_source_entry_typed_relation_key_aliases(
            source_index_key=entry["source_index_key"],
            bucket_keys=entry["bucket_keys"],
            membership_keys=entry["membership_keys"],
            edge_keys=entry["edge_keys"],
        )
        for entry in shared_entries
    )
    keeper_source_entry_map = keeper_state["canonical_projection"]["keeper_consequence_source_entry_map"]
    assert keeper_source_entry_map == {
        "entries_by_key": build_keeper_source_entry_map(keeper_source_index["entries"])
    }
    keeper_source_index_map = keeper_state["canonical_projection"]["keeper_consequence_source_index_map"]
    assert keeper_source_index_map == {
        "entries_by_key": build_keeper_source_index_map(keeper_source_index["entries"])
    }
    assert all(
        entry["source_index_key"] == entry["entry_key"]
        for entry in keeper_source_index["entries"]
    )
    keeper_memberships = keeper_state["canonical_projection"][
        "keeper_owning_entity_consequence_memberships"
    ]
    assert keeper_memberships == build_keeper_owning_entity_membership_map(
        keeper_source_index["entries"]
    )
    keeper_membership_map = keeper_state["canonical_projection"][
        "keeper_owning_entity_consequence_membership_map"
    ]
    assert keeper_membership_map == build_keeper_owning_entity_membership_lookup_map(
        keeper_source_index["entries"]
    )
    expected_membership_keys = {
        make_keeper_owning_entity_membership_key(
            owning_layer="objective_owned",
            owning_entity_id="objective.lobby.shared",
        ),
        make_keeper_owning_entity_membership_key(
            owning_layer="beat_owned_fallback",
            owning_entity_id="beat.lobby_watch",
        ),
        make_keeper_owning_entity_membership_key(
            owning_layer="scene_gate_owned_residual",
            owning_entity_id="gate:scene.lobby->scene.secret",
        ),
        make_keeper_owning_entity_membership_key(
            owning_layer="unresolved_residual",
            owning_entity_id="unresolved.shared",
        ),
    }
    assert set(keeper_memberships["memberships_by_key"]) == expected_membership_keys

    keeper_source_buckets = keeper_state["canonical_projection"]["keeper_consequence_source_buckets"]
    assert keeper_source_buckets == {
        "buckets": [
            {
                "bucket_key": shared_bucket_key,
                "source_ref_id": "beat.shared_target",
                "source_ref_kind": "beat_ref",
                "source_ref_origins": [
                    "action_triggered_beat",
                    "beat_owned_follow_up",
                    "objective_triggered_beat",
                    "scene_gate_residual_beat",
                ],
                "target_kinds": ["beat"],
                "entry_count": 4,
                "layer_memberships": [
                    "beat_owned_fallback",
                    "objective_owned",
                    "scene_gate_owned_residual",
                    "unresolved_residual",
                ],
                "owning_entity_refs": [
                    "beat.lobby_watch",
                    "gate:scene.lobby->scene.secret",
                    "objective.lobby.shared",
                    "unresolved.shared",
                ],
                "ownership_statuses": ["owned", "unresolved"],
                "visibility_hints": ["target_unknown"],
                "applied_action_ids": [
                    "action.beat",
                    "action.objective",
                    "action.scene_gate",
                    "action.unresolved",
                ],
                "applied_versions": [2, 3, 4, 5],
                "flat_entry_keys": expected_shared_entry_keys,
                "source_index_keys": expected_shared_entry_keys,
                "relation_keys": build_keeper_relation_keys(
                    source_index_keys=expected_shared_entry_keys,
                    relation_kind="bucket",
                    related_key=shared_bucket_key,
                ),
                "typed_relation_group_keys": build_keeper_typed_relation_group_keys(
                    source_index_keys=expected_shared_entry_keys,
                ),
                "typed_coverage_group_keys": build_keeper_typed_coverage_group_keys(
                    source_index_keys=expected_shared_entry_keys,
                ),
                "typed_coverage_group_owner_coverage_keys": (
                    build_keeper_typed_relation_group_coverage_keys(
                        coverage_kind="bucket",
                        owner_key=shared_bucket_key,
                    )
                ),
                "typed_relation_group_coverage_keys": (
                    build_keeper_typed_relation_group_coverage_keys(
                        coverage_kind="bucket",
                        owner_key=shared_bucket_key,
                    )
                ),
                "owning_entity_membership_keys": sorted(expected_membership_keys),
            }
        ]
    }
    keeper_source_bucket_map = keeper_state["canonical_projection"]["keeper_consequence_source_bucket_map"]
    assert keeper_source_bucket_map == {
        "buckets_by_key": build_keeper_source_bucket_map(keeper_source_buckets["buckets"])
    }
    keeper_source_entity_edges = keeper_state["canonical_projection"][
        "keeper_consequence_source_entity_edges"
    ]
    assert keeper_source_entity_edges == build_keeper_source_entity_edge_projection(
        buckets=keeper_source_buckets["buckets"],
        memberships_by_key=keeper_memberships["memberships_by_key"],
        entries_by_key=keeper_source_entry_map["entries_by_key"],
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
        keeper_source_index["entries"]
    )
    keeper_source_entry_relation_map = keeper_state["canonical_projection"][
        "keeper_consequence_source_entry_relation_map"
    ]
    assert keeper_source_entry_relation_map == {
        "relations_by_key": build_keeper_source_entry_relation_map(
            keeper_source_entry_relations["relations"]
        )
    }
    keeper_source_entry_typed_relation_groups = keeper_state["canonical_projection"][
        "keeper_consequence_source_entry_typed_relation_groups"
    ]
    assert keeper_source_entry_typed_relation_groups == (
        build_keeper_source_entry_typed_relation_group_projection(
            keeper_source_index["entries"],
            coverages_by_key=keeper_state["canonical_projection"][
                "keeper_consequence_typed_relation_group_coverage_map"
            ]["coverages_by_key"],
        )
    )
    keeper_source_entry_typed_relation_group_map = keeper_state["canonical_projection"][
        "keeper_consequence_source_entry_typed_relation_group_map"
    ]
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
            buckets=keeper_source_buckets["buckets"],
            memberships_by_key=keeper_memberships["memberships_by_key"],
            edges=keeper_source_entity_edges["edges"],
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
    typed_relation_groups_by_source_index_key = keeper_source_entry_typed_relation_group_map[
        "groups_by_key"
    ]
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
    keeper_typed_coverage_group_owner_coverages = keeper_state["canonical_projection"][
        "keeper_consequence_typed_coverage_group_owner_coverages"
    ]
    assert keeper_typed_coverage_group_owner_coverages == (
        build_keeper_typed_coverage_group_owner_coverage_projection(
            buckets=keeper_source_buckets["buckets"],
            memberships_by_key=keeper_memberships["memberships_by_key"],
            edges=keeper_source_entity_edges["edges"],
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
        for coverage in keeper_typed_coverage_group_owner_coverages["coverages"]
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
        entries=keeper_source_index["entries"],
        entries_by_source_index_key=keeper_source_index_map["entries_by_key"],
        entries_by_entry_key=keeper_source_entry_map["entries_by_key"],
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
    typed_coverage_groups_by_source_index_key = keeper_state["canonical_projection"][
        "keeper_consequence_source_entry_typed_coverage_group_map"
    ]["groups_by_key"]
    assert all(
        group["group_key"] == group["source_index_key"]
        and group["group_key"] in typed_relation_groups_by_source_index_key
        and typed_relation_groups_by_source_index_key[group["group_key"]] == group
        for group in keeper_source_entry_typed_relation_groups["groups"]
    )
    assert all(
        relation["typed_relation_group_key"] == relation["source_index_key"]
        and relation["typed_coverage_group_key"] == relation["source_index_key"]
        and relation["typed_relation_group_key"] in typed_relation_groups_by_source_index_key
        and relation["typed_coverage_group_key"] in typed_coverage_groups_by_source_index_key
        and typed_relation_groups_by_source_index_key[
            relation["typed_relation_group_key"]
        ]["group_key"]
        == relation["typed_relation_group_key"]
        and typed_coverage_groups_by_source_index_key[
            relation["typed_coverage_group_key"]
        ]["group_key"]
        == relation["typed_coverage_group_key"]
        and typed_coverage_groups_by_source_index_key[
            relation["typed_coverage_group_key"]
        ]["source_index_key"]
        == relation["source_index_key"]
        and all(
            coverage_key in coverages_by_key
            for field_name in (
                "coverage_keys",
                "bucket_coverage_keys",
                "membership_coverage_keys",
                "edge_coverage_keys",
            )
            for coverage_key in typed_coverage_groups_by_source_index_key[
                relation["typed_coverage_group_key"]
            ][field_name]
        )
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
        for bucket in keeper_source_buckets["buckets"]
        for key in bucket["flat_entry_keys"]
    )
    assert all(
        key in keeper_source_index_map["entries_by_key"]
        for bucket in keeper_source_buckets["buckets"]
        for key in bucket["source_index_keys"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"] == "bucket"
        and keeper_source_entry_relation_map["relations_by_key"][key]["related_key"] == bucket["bucket_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        in bucket["source_index_keys"]
        for bucket in keeper_source_buckets["buckets"]
        for key in bucket["relation_keys"]
    )
    assert all(
        bucket["typed_relation_group_keys"]
        == build_keeper_typed_relation_group_keys(
            source_index_keys=bucket["source_index_keys"],
        )
        == bucket["source_index_keys"]
        == bucket["flat_entry_keys"]
        for bucket in keeper_source_buckets["buckets"]
    )
    assert all(
        bucket["typed_coverage_group_keys"]
        == build_keeper_typed_coverage_group_keys(
            source_index_keys=bucket["source_index_keys"],
        )
        == bucket["source_index_keys"]
        == bucket["flat_entry_keys"]
        for bucket in keeper_source_buckets["buckets"]
    )
    assert all(
        key in typed_relation_groups_by_source_index_key
        and typed_relation_groups_by_source_index_key[key]["group_key"] == key
        and typed_relation_groups_by_source_index_key[key]["source_index_key"]
        in bucket["source_index_keys"]
        for bucket in keeper_source_buckets["buckets"]
        for key in bucket["typed_relation_group_keys"]
    )
    assert all(
        key in typed_coverage_groups_by_source_index_key
        and typed_coverage_groups_by_source_index_key[key]["group_key"] == key
        and typed_coverage_groups_by_source_index_key[key]["source_index_key"]
        in bucket["source_index_keys"]
        for bucket in keeper_source_buckets["buckets"]
        for key in bucket["typed_coverage_group_keys"]
    )
    assert all(
        sorted(
            keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
            for key in bucket["relation_keys"]
        )
        == bucket["source_index_keys"]
        for bucket in keeper_source_buckets["buckets"]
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
        membership["typed_coverage_group_keys"]
        == build_keeper_typed_coverage_group_keys(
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
        key in typed_coverage_groups_by_source_index_key
        and typed_coverage_groups_by_source_index_key[key]["group_key"] == key
        and typed_coverage_groups_by_source_index_key[key]["source_index_key"]
        in membership["source_index_keys"]
        for membership in keeper_membership_map["memberships_by_key"].values()
        for key in membership["typed_coverage_group_keys"]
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
        for bucket in keeper_source_buckets["buckets"]
        for key in bucket["owning_entity_membership_keys"]
    )
    bucket_keys = {bucket["bucket_key"] for bucket in keeper_source_buckets["buckets"]}
    assert all(
        key in bucket_keys
        for membership in keeper_memberships["memberships_by_key"].values()
        for key in membership["source_bucket_keys"]
    )
    assert all(
        bucket["bucket_key"] in keeper_source_bucket_map["buckets_by_key"]
        for bucket in keeper_source_buckets["buckets"]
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
        edge["typed_coverage_group_keys"]
        == build_keeper_typed_coverage_group_keys(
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
        key in typed_coverage_groups_by_source_index_key
        and typed_coverage_groups_by_source_index_key[key]["group_key"] == key
        and typed_coverage_groups_by_source_index_key[key]["source_index_key"]
        in edge["source_index_keys"]
        for edge in keeper_source_entity_edges["edges"]
        for key in edge["typed_coverage_group_keys"]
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
    assert {"bucket", "membership", "edge"} == {
        relation["relation_kind"] for relation in keeper_source_entry_relations["relations"]
    }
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


def test_keeper_scene_reveal_registers_objective_activation_source_in_canonical_runtime(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "language_preference": "zh-CN",
            "scenario": make_scenario(
                start_scene_id="scene.lobby",
                scenes=[
                    {
                        "scene_id": "scene.lobby",
                        "title": "旅店前厅",
                        "summary": "调查员在前厅等待老板松口。",
                        "phase": "setup",
                        "revealed": True,
                    },
                    {
                        "scene_id": "scene.secret_room",
                        "title": "封闭账房",
                        "summary": "账房里有一本被撕过页的旧账册。",
                        "phase": "investigation",
                        "visibility_scope": "kp_only",
                        "scene_objectives": [
                            {
                                "objective_id": "objective.secret_room.ledgers",
                                "text": "确认账房暗格里是否藏着旧账本",
                            }
                        ],
                    },
                ],
            ),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    reveal_response = client.post(
        f"/playtest/sessions/{session_id}/keeper/reveal/scenes/scene.secret_room",
        data={"operator_id": "keeper-1"},
    )
    assert reveal_response.status_code == 200

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    investigator_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()

    secret_objective = next(
        objective
        for objective in keeper_state["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.secret_room.ledgers"
    )
    assert secret_objective["status"] == "active"
    assert secret_objective["activation_source"] == "keeper_action"
    assert investigator_state["canonical_projection"]["objectives"] == []


def test_ai_player_action_creates_reviewable_draft(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "language_preference": "zh-CN",
            "scenario": make_scenario(),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("ai-1", "测试调查员", kind="ai"),
            ],
        },
    )
    session_id = start_response.json()["session_id"]

    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "ai-1",
            "action_text": "我建议先检查壁炉。",
            "structured_action": {"type": "suggest_action", "target": "fireplace"},
        },
    )
    payload = action_response.json()

    assert action_response.status_code == 202
    assert payload["authoritative_event"] is None
    assert payload["draft_action"]["review_status"] == "pending"
    assert payload["draft_action"]["behavior_context"] == []
    assert payload["state_version"] == 2

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    assert all(
        event["event_type"] != "reviewed_action" for event in keeper_state["visible_events"]
    )
    assert all(
        event["text"] != "我建议先检查壁炉。" for event in keeper_state["visible_events"]
    )
    assert len(keeper_state["visible_draft_actions"]) == 1
    snapshot = keeper_state["canonical_projection"]["keeper_operator_turn_snapshot"]
    assert snapshot["session_id"] == session_id
    assert snapshot["state_version"] == keeper_state["state_version"]
    assert snapshot["projection_generated_from_version"] == keeper_state["state_version"]
    assert snapshot["pending_draft_action_count"] == 1
    assert snapshot["pending_review_count"] == 1
    assert snapshot["latest_pending_draft_ids"] == [payload["draft_action"]["draft_id"]]
    assert snapshot["suggested_operator_next_actions"][0] == "review_pending_draft"

    repeated_keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    assert (
        repeated_keeper_state["canonical_projection"]["keeper_operator_turn_snapshot"]
        == snapshot
    )
