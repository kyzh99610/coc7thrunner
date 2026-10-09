from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.domain.errors import ConflictError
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


def _register_spot_hidden_rule(client: TestClient, *, source_id: str = "authoritative-rule") -> None:
    register_response = client.post(
        "/knowledge/register-source",
        json={
            "source_id": source_id,
            "source_kind": "rulebook",
            "source_format": "markdown",
            "source_title_zh": "侦查规则",
            "document_identity": source_id,
            "default_priority": 40,
            "is_authoritative": True,
        },
    )
    assert register_response.status_code == 201
    ingest_response = client.post(
        "/knowledge/ingest-text",
        json={
            "source_id": source_id,
            "content": "# 侦查\n侦查用于发现隐藏线索与可疑痕迹。",
        },
    )
    assert ingest_response.status_code == 200


def _get_snapshot(client: TestClient, session_id: str) -> dict:
    snapshot_response = client.get(f"/sessions/{session_id}/snapshot")
    assert snapshot_response.status_code == 200
    return snapshot_response.json()


def test_human_authoritative_action_executes_structured_effects(
    client: TestClient,
) -> None:
    _register_spot_hidden_rule(client, source_id="human-authoritative-rule")
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "scenario": make_scenario(
                clues=[
                    {
                        "title": "地板灰痕",
                        "text": "地板上的灰痕指向旅店走廊深处。",
                        "visibility_scope": "kp_only",
                    }
                ]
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
            "action_text": "我检查地板灰痕并收起一枚破损徽章。",
            "structured_action": {
                "type": "investigate_floor",
                "required_handoff_topic": "term:spot_hidden",
            },
            "effects": {
                "scene_transitions": [
                    {
                        "title": "旅店走廊",
                        "summary": "调查员沿着灰痕推进到旅店走廊。",
                        "phase": "investigation",
                        "required_current_phase": "setup",
                        "consequence_tags": ["警觉提升"],
                    }
                ],
                "clue_state_effects": [
                    {
                        "clue_title": "地板灰痕",
                        "status": "private_to_actor",
                        "private_to_actor_ids": ["investigator-1"],
                        "add_discovered_by": ["investigator-1"],
                        "add_owner_actor_ids": ["investigator-1"],
                        "discovered_via": "investigate_floor",
                    }
                ],
                "character_stat_effects": [{"actor_id": "investigator-1", "san_delta": -1}],
                "inventory_effects": [
                    {"actor_id": "investigator-1", "add_items": ["破损徽章"]}
                ],
                "status_effects": [
                    {"actor_id": "investigator-1", "add_status_effects": ["紧张"]}
                ],
            },
            "rules_query_text": "侦察能发现隐藏线索吗",
            "deterministic_resolution_required": True,
        },
    )
    assert action_response.status_code == 202
    action_payload = action_response.json()

    assert action_payload["authoritative_action"]["source_type"] == "human_player"
    assert action_payload["authoritative_action"]["effects"]["scene_transitions"]
    assert action_payload["authoritative_action"]["applied_effects"]
    assert action_payload["authoritative_event"]["structured_payload"]["effects"]["inventory_effects"]

    investigator_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()
    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    snapshot_state = _get_snapshot(client, session_id)

    assert investigator_state["current_scene"]["title"] == "旅店走廊"
    assert investigator_state["own_character_state"]["current_sanity"] == 59
    assert investigator_state["own_character_state"]["inventory"] == ["破损徽章"]
    assert investigator_state["own_character_state"]["status_effects"] == ["紧张"]
    clue = investigator_state["scenario"]["clues"][0]
    assert clue["title"] == "地板灰痕"
    assert clue["status"] == "private_to_actor"
    assert clue["discovered_via"] == "investigate_floor"
    assert keeper_state["visible_authoritative_actions"][0]["source_type"] == "human_player"
    assert keeper_state["visible_authoritative_actions"][0]["applied_effects"]
    assert keeper_state["canonical_projection"]["active_scene_title"] == "旅店走廊"
    assert keeper_state["canonical_projection"]["clues"][0]["revealed"] is True
    assert snapshot_state["canonical_state"]["active_scene_id"] == investigator_state["current_scene"]["scene_id"]
    assert snapshot_state["canonical_state"]["scene_runtime"][investigator_state["current_scene"]["scene_id"]]["status"] == "active"
    assert snapshot_state["canonical_state"]["clue_runtime"][clue["clue_id"]]["discovered"] is True
    assert snapshot_state["canonical_state"]["clue_runtime"][clue["clue_id"]]["owner_actor_ids"] == ["investigator-1"]
    assert snapshot_state["canonical_state"]["clue_runtime"][clue["clue_id"]]["reveal_source"] == "direct"


def test_authoritative_action_updates_canonical_beat_scene_gate_and_npc_runtime(
    client: TestClient,
) -> None:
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
                        "summary": "煤气灯照着空荡的大堂。",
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
                        "scene_objectives": [
                            {
                                "objective_id": "objective.office.find_records",
                                "text": "找到能指向地下储物间的记录",
                                "beat_id": "beat.office_records",
                            }
                        ],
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
                npcs=[
                    {
                        "npc_id": "npc.innkeeper",
                        "name": "秦老板",
                        "role": "旅店老板",
                        "initial_attitude": "guarded",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.lobby_pressure",
                        "title": "在前厅确认账房线索",
                        "start_unlocked": True,
                        "complete_conditions": {
                            "clue_discovered": {"clue_id": "clue.floorplan"}
                        },
                        "consequences": [
                            {
                                "reveal_scenes": [{"scene_id": "scene.office"}],
                                "unlock_beat_ids": ["beat.office_records"],
                                "npc_attitude_updates": [
                                    {
                                        "npc_id": "npc.innkeeper",
                                        "attitude": "defensive",
                                        "note": "老板开始回避账房与储物间的话题。",
                                    }
                                ],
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
                ],
            ),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    initial_npc = _get_snapshot(client, session_id)["canonical_state"]["npc_runtime"]["npc.innkeeper"]
    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我从柜台后翻出旧图纸，确认账房后方有异常通道。",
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
    authoritative_action_id = action_payload["authoritative_action"]["action_id"]
    applied_version = action_payload["state_version"]

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    snapshot_state = _get_snapshot(client, session_id)

    assert keeper_state["canonical_projection"]["active_beat_id"] == "beat.office_records"
    assert keeper_state["canonical_projection"]["completed_beat_ids"] == ["beat.lobby_pressure"]
    assert {
        beat["beat_id"]: beat["status"] for beat in keeper_state["canonical_projection"]["beats"]
    }["beat.lobby_pressure"] == "completed"
    assert {
        beat["beat_id"]: beat["status"] for beat in keeper_state["canonical_projection"]["beats"]
    }["beat.office_records"] == "current"

    office_gate = next(
        gate
        for gate in keeper_state["canonical_projection"]["scene_gates"]
        if gate["target_scene_id"] == "scene.office"
    )
    assert office_gate["status"] == "available"
    assert office_gate["source_kind"] == "beat_completion"
    lobby_objective = next(
        objective
        for objective in keeper_state["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.lobby.observe_keeper"
    )
    assert lobby_objective["status"] == "completed"
    assert lobby_objective["activation_source"] == "imported_scaffold"
    assert lobby_objective["completion_source"] == "beat_consequence"
    assert lobby_objective["consequence_source"] == "beat_consequence"
    assert lobby_objective["attribution_mode"] == "objective_scoped"
    assert "scene.office" in lobby_objective["triggered_gate_refs"]
    assert "beat.office_records" in lobby_objective["triggered_beat_refs"]
    assert lobby_objective["normalized_source_refs"] == [
        {
            "source_ref_id": "scene.office",
            "source_ref_kind": "gate_ref",
            "source_ref_origin": "objective_triggered_gate",
            "target_kind": "scene",
            "ownership_status": "owned",
            "visibility_hint": "target_visible",
        },
        {
            "source_ref_id": "beat.office_records",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "objective_triggered_beat",
            "target_kind": "beat",
            "ownership_status": "owned",
            "visibility_hint": "target_visible",
        },
    ]
    assert lobby_objective["applied_by_action_id"] == authoritative_action_id
    assert lobby_objective["applied_at_version"] == applied_version
    office_records_entry_key = make_keeper_source_entry_key(
        owning_layer="objective_owned",
        owning_entity_id="objective.lobby.observe_keeper",
        source_ref_id="beat.office_records",
        source_ref_kind="beat_ref",
        source_ref_origin="objective_triggered_beat",
        target_kind="beat",
        ownership_status="owned",
        visibility_hint="target_visible",
        applied_by_action_id=authoritative_action_id,
        applied_at_version=applied_version,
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
        applied_by_action_id=authoritative_action_id,
        applied_at_version=applied_version,
    )
    keeper_source_index = keeper_state["canonical_projection"]["keeper_consequence_source_index"]
    assert keeper_source_index is not None
    assert keeper_source_index["entries"] == [
        {
            "source_ref_id": "beat.office_records",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "objective_triggered_beat",
            "target_kind": "beat",
            "ownership_status": "owned",
            "visibility_hint": "target_visible",
            "owning_layer": "objective_owned",
            "owning_entity_id": "objective.lobby.observe_keeper",
            "applied_by_action_id": authoritative_action_id,
            "applied_at_version": applied_version,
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
            "applied_by_action_id": authoritative_action_id,
            "applied_at_version": applied_version,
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
    ]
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
    objective_membership_key = make_keeper_owning_entity_membership_key(
        owning_layer="objective_owned",
        owning_entity_id="objective.lobby.observe_keeper",
    )
    office_records_bucket_key = make_keeper_source_bucket_key(
        source_ref_id="beat.office_records",
        source_ref_kind="beat_ref",
    )
    office_scene_bucket_key = make_keeper_source_bucket_key(
        source_ref_id="scene.office",
        source_ref_kind="gate_ref",
    )
    keeper_source_buckets = keeper_state["canonical_projection"]["keeper_consequence_source_buckets"]
    assert keeper_source_buckets == {
        "buckets": [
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
                "visibility_hints": ["target_visible"],
                "applied_action_ids": [authoritative_action_id],
                "applied_versions": [applied_version],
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
                "applied_action_ids": [authoritative_action_id],
                "applied_versions": [applied_version],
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
    assert {"bucket", "membership", "edge"} == {
        relation["relation_kind"] for relation in keeper_source_entry_relations["relations"]
    }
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
        key in typed_relation_groups_by_source_index_key
        and typed_relation_groups_by_source_index_key[key]["group_key"] == key
        and typed_relation_groups_by_source_index_key[key]["source_index_key"]
        in bucket["source_index_keys"]
        for bucket in keeper_source_buckets["buckets"]
        for key in bucket["typed_relation_group_keys"]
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
    office_objective = next(
        objective
        for objective in keeper_state["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.office.find_records"
    )
    assert office_objective["status"] == "active"
    assert office_objective["activation_source"] == "scene_reveal"

    innkeeper_runtime = next(
        npc
        for npc in keeper_state["canonical_projection"]["npcs"]
        if npc["npc_id"] == "npc.innkeeper"
    )
    assert innkeeper_runtime["stance"] == "defensive"
    assert innkeeper_runtime["known_to_investigators"] == initial_npc["known_to_investigators"]
    assert innkeeper_runtime["present_in_scene"] == initial_npc["present_in_scene"]

    assert snapshot_state["canonical_state"]["active_beat_id"] == "beat.office_records"
    assert snapshot_state["canonical_state"]["completed_beat_ids"] == ["beat.lobby_pressure"]
    assert snapshot_state["canonical_state"]["beat_runtime"]["beat.lobby_pressure"]["status"] == "completed"
    assert snapshot_state["canonical_state"]["beat_runtime"]["beat.office_records"]["status"] == "current"
    assert snapshot_state["canonical_state"]["scene_gate_runtime"]["scene.office"]["status"] == "available"
    assert snapshot_state["canonical_state"]["scene_gate_runtime"]["scene.office"]["source_kind"] == "beat_completion"
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["status"] == "completed"
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["activation_source"] == "imported_scaffold"
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["completion_source"] == "beat_consequence"
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["consequence_source"] == "beat_consequence"
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["attribution_mode"] == "objective_scoped"
    assert "scene.office" in snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["triggered_gate_refs"]
    assert "beat.office_records" in snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["triggered_beat_refs"]
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["normalized_source_refs"] == [
        {
            "source_ref_id": "scene.office",
            "source_ref_kind": "gate_ref",
            "source_ref_origin": "objective_triggered_gate",
            "target_kind": "scene",
            "ownership_status": "owned",
            "visibility_hint": "target_visible",
        },
        {
            "source_ref_id": "beat.office_records",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "objective_triggered_beat",
            "target_kind": "beat",
            "ownership_status": "owned",
            "visibility_hint": "target_visible",
        },
    ]
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["applied_by_action_id"] == authoritative_action_id
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["applied_at_version"] == applied_version
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.office.find_records"]["status"] == "active"
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.office.find_records"]["activation_source"] == "scene_reveal"
    assert snapshot_state["canonical_state"]["npc_runtime"]["npc.innkeeper"]["stance"] == "defensive"
    current_npc = snapshot_state["canonical_state"]["npc_runtime"]["npc.innkeeper"]
    for field in ("known_to_investigators", "present_in_scene", "active_scene_id", "visibility_scope", "visible_to"):
        assert current_npc[field] == initial_npc[field]


def test_authoritative_action_tightens_next_beat_attribution_for_single_completed_objective(
    client: TestClient,
) -> None:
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

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    snapshot_state = _get_snapshot(client, session_id)

    completed_objective = next(
        objective
        for objective in keeper_state["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.setup.trace"
    )
    assert completed_objective["status"] == "completed"
    assert completed_objective["attribution_mode"] == "action_fallback"
    assert completed_objective["triggered_beat_refs"] == []
    assert completed_objective["linked_next_beat_refs"] == []
    assert completed_objective["next_beat_attribution_mode"] is None

    beat_owned_fallback = next(
        fallback
        for fallback in keeper_state["canonical_projection"]["beat_owned_fallbacks"]
        if fallback["source_beat_id"] == "beat.setup_trace"
    )
    assert beat_owned_fallback["follow_up_beat_refs"] == ["beat.hallway_followup"]
    assert beat_owned_fallback["normalized_source_refs"] == [
        {
            "source_ref_id": "beat.hallway_followup",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "beat_owned_follow_up",
            "target_kind": "beat",
            "ownership_status": "owned",
            "visibility_hint": "target_unknown",
        }
    ]
    assert beat_owned_fallback["ownership_mode"] == "default_next_beat_progression"
    hallway_entry_key = make_keeper_source_entry_key(
        owning_layer="beat_owned_fallback",
        owning_entity_id="beat.setup_trace",
        source_ref_id="beat.hallway_followup",
        source_ref_kind="beat_ref",
        source_ref_origin="beat_owned_follow_up",
        target_kind="beat",
        ownership_status="owned",
        visibility_hint="target_unknown",
        applied_by_action_id=beat_owned_fallback["applied_by_action_id"],
        applied_at_version=beat_owned_fallback["applied_at_version"],
    )
    keeper_source_index = keeper_state["canonical_projection"]["keeper_consequence_source_index"]
    assert keeper_source_index is not None
    assert keeper_source_index["entries"] == [
        {
            "source_ref_id": "beat.hallway_followup",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "beat_owned_follow_up",
            "target_kind": "beat",
            "ownership_status": "owned",
            "visibility_hint": "target_unknown",
            "owning_layer": "beat_owned_fallback",
            "owning_entity_id": "beat.setup_trace",
            "applied_by_action_id": beat_owned_fallback["applied_by_action_id"],
            "applied_at_version": beat_owned_fallback["applied_at_version"],
            "source_index_key": hallway_entry_key,
            "entry_key": hallway_entry_key,
            "bucket_keys": [
                make_keeper_source_bucket_key(
                    source_ref_id="beat.hallway_followup",
                    source_ref_kind="beat_ref",
                )
            ],
            "membership_keys": [
                make_keeper_owning_entity_membership_key(
                    owning_layer="beat_owned_fallback",
                    owning_entity_id="beat.setup_trace",
                )
            ],
            "edge_keys": [
                "=>".join(
                    [
                        make_keeper_source_bucket_key(
                            source_ref_id="beat.hallway_followup",
                            source_ref_kind="beat_ref",
                        ),
                        make_keeper_owning_entity_membership_key(
                            owning_layer="beat_owned_fallback",
                            owning_entity_id="beat.setup_trace",
                        ),
                    ]
                )
            ],
            "relation_keys": build_keeper_source_entry_relation_keys(
                source_index_key=hallway_entry_key,
                bucket_keys=[
                    make_keeper_source_bucket_key(
                        source_ref_id="beat.hallway_followup",
                        source_ref_kind="beat_ref",
                    )
                ],
                membership_keys=[
                    make_keeper_owning_entity_membership_key(
                        owning_layer="beat_owned_fallback",
                        owning_entity_id="beat.setup_trace",
                    )
                ],
                edge_keys=[
                    "=>".join(
                        [
                            make_keeper_source_bucket_key(
                                source_ref_id="beat.hallway_followup",
                                source_ref_kind="beat_ref",
                            ),
                            make_keeper_owning_entity_membership_key(
                                owning_layer="beat_owned_fallback",
                                owning_entity_id="beat.setup_trace",
                            ),
                        ]
                    )
                ],
            ),
            **build_keeper_source_entry_typed_relation_key_aliases(
                source_index_key=hallway_entry_key,
                bucket_keys=[
                    make_keeper_source_bucket_key(
                        source_ref_id="beat.hallway_followup",
                        source_ref_kind="beat_ref",
                    )
                ],
                membership_keys=[
                    make_keeper_owning_entity_membership_key(
                        owning_layer="beat_owned_fallback",
                        owning_entity_id="beat.setup_trace",
                    )
                ],
                edge_keys=[
                    "=>".join(
                        [
                            make_keeper_source_bucket_key(
                                source_ref_id="beat.hallway_followup",
                                source_ref_kind="beat_ref",
                            ),
                            make_keeper_owning_entity_membership_key(
                                owning_layer="beat_owned_fallback",
                                owning_entity_id="beat.setup_trace",
                            ),
                        ]
                    )
                ],
            ),
            **build_keeper_source_entry_typed_relation_group_key_alias(
                source_index_key=hallway_entry_key,
            ),
        }
    ]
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
    beat_membership_key = make_keeper_owning_entity_membership_key(
        owning_layer="beat_owned_fallback",
        owning_entity_id="beat.setup_trace",
    )
    hallway_bucket_key = make_keeper_source_bucket_key(
        source_ref_id="beat.hallway_followup",
        source_ref_kind="beat_ref",
    )
    assert keeper_state["canonical_projection"]["keeper_consequence_source_buckets"] == {
        "buckets": [
            {
                "bucket_key": hallway_bucket_key,
                "source_ref_id": "beat.hallway_followup",
                "source_ref_kind": "beat_ref",
                "source_ref_origins": ["beat_owned_follow_up"],
                "target_kinds": ["beat"],
                "entry_count": 1,
                "layer_memberships": ["beat_owned_fallback"],
                "owning_entity_refs": ["beat.setup_trace"],
                "ownership_statuses": ["owned"],
                "visibility_hints": ["target_unknown"],
                "applied_action_ids": [beat_owned_fallback["applied_by_action_id"]],
                "applied_versions": [beat_owned_fallback["applied_at_version"]],
                "flat_entry_keys": [hallway_entry_key],
                "source_index_keys": [hallway_entry_key],
                "relation_keys": build_keeper_relation_keys(
                    source_index_keys=[hallway_entry_key],
                    relation_kind="bucket",
                    related_key=hallway_bucket_key,
                ),
                "typed_relation_group_keys": build_keeper_typed_relation_group_keys(
                    source_index_keys=[hallway_entry_key],
                ),
                "typed_coverage_group_keys": build_keeper_typed_coverage_group_keys(
                    source_index_keys=[hallway_entry_key],
                ),
                "typed_coverage_group_owner_coverage_keys": (
                    build_keeper_typed_relation_group_coverage_keys(
                        coverage_kind="bucket",
                        owner_key=hallway_bucket_key,
                    )
                ),
                "typed_relation_group_coverage_keys": (
                    build_keeper_typed_relation_group_coverage_keys(
                        coverage_kind="bucket",
                        owner_key=hallway_bucket_key,
                    )
                ),
                "owning_entity_membership_keys": [beat_membership_key],
            }
        ]
    }
    keeper_source_bucket_map = keeper_state["canonical_projection"]["keeper_consequence_source_bucket_map"]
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
    assert {"bucket", "membership", "edge"} == {
        relation["relation_kind"] for relation in keeper_source_entry_relations["relations"]
    }
    assert all(
        key in keeper_source_entry_map["entries_by_key"]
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
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"] == "bucket"
        and keeper_source_entry_relation_map["relations_by_key"][key]["related_key"] == bucket["bucket_key"]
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
        for bucket in keeper_state["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        for key in bucket["owning_entity_membership_keys"]
    )
    bucket_keys = {
        bucket["bucket_key"]
        for bucket in keeper_state["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
    }
    assert all(
        key in bucket_keys
        for membership in keeper_memberships["memberships_by_key"].values()
        for key in membership["source_bucket_keys"]
    )
    assert all(
        bucket["bucket_key"] in keeper_source_bucket_map["buckets_by_key"]
        for bucket in keeper_state["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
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
    assert keeper_state["canonical_projection"]["scene_gate_owned_residuals"] == []
    assert keeper_state["canonical_projection"]["unresolved_residuals"] == []

    objective_runtime = snapshot_state["canonical_state"]["objective_runtime"]["objective.setup.trace"]
    assert objective_runtime["attribution_mode"] == "action_fallback"
    assert objective_runtime["triggered_beat_refs"] == []
    assert objective_runtime["linked_next_beat_refs"] == []
    assert objective_runtime["next_beat_attribution_mode"] is None
    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"]["beat.setup_trace"]["follow_up_beat_refs"] == ["beat.hallway_followup"]
    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"]["beat.setup_trace"]["normalized_source_refs"] == [
        {
            "source_ref_id": "beat.hallway_followup",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "beat_owned_follow_up",
            "target_kind": "beat",
            "ownership_status": "owned",
            "visibility_hint": "target_unknown",
        }
    ]
    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"]["beat.setup_trace"]["ownership_mode"] == "default_next_beat_progression"
    assert snapshot_state["canonical_state"]["scene_gate_owned_residual_runtime"] == {}
    assert snapshot_state["canonical_state"]["unresolved_residual_runtime"] == {}
    assert snapshot_state["canonical_state"]["active_beat_id"] == "beat.hallway_followup"


def test_authoritative_action_moves_action_level_mixed_scene_source_batch_into_unresolved_runtime(
    client: TestClient,
) -> None:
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
                        "summary": "前厅柜台旁压着一张沾灰的账房备忘。", 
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
                        "summary": "账房深处堆着未整理的账页和钥匙。", 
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
                                ]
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
            "action_text": "我翻看柜台旁的备忘，确认账房里还有一册需要立刻核对的账页。",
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

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    snapshot_state = _get_snapshot(client, session_id)

    completed_objective = next(
        objective
        for objective in keeper_state["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.lobby.note"
    )
    assert completed_objective["status"] == "completed"
    assert completed_objective["attribution_mode"] == "action_fallback"
    assert completed_objective["triggered_gate_refs"] == []
    assert completed_objective["triggered_beat_refs"] == []
    assert completed_objective["linked_next_beat_refs"] == []
    assert completed_objective["next_beat_attribution_mode"] is None

    assert keeper_state["canonical_projection"]["beat_owned_fallbacks"] == []
    assert keeper_state["canonical_projection"]["scene_gate_owned_residuals"] == []

    unresolved_residual = next(
        residual
        for residual in keeper_state["canonical_projection"]["unresolved_residuals"]
        if residual["unresolved_mode"] == "action_level_mixed_scene_source_batch"
    )
    assert unresolved_residual["source_beat_ids"] == ["beat.lobby_note"]
    assert unresolved_residual["residual_scene_refs"] == ["scene.office"]
    assert unresolved_residual["residual_gate_refs"] == ["scene.office"]
    assert unresolved_residual["residual_beat_refs"] == ["beat.office_records"]
    assert unresolved_residual["unresolved_scope"] == "action_level"
    assert unresolved_residual["unresolved_source_kind"] == "mixed_scene_gate_beat_batch"
    assert unresolved_residual["normalized_source_refs"] == [
        {
            "source_ref_id": "scene.office",
            "source_ref_kind": "scene_ref",
            "source_ref_origin": "action_triggered_scene",
            "target_kind": "scene",
            "ownership_status": "unresolved",
            "visibility_hint": "target_visible",
        },
        {
            "source_ref_id": "scene.office",
            "source_ref_kind": "gate_ref",
            "source_ref_origin": "action_triggered_gate",
            "target_kind": "scene",
            "ownership_status": "unresolved",
            "visibility_hint": "target_visible",
        },
        {
            "source_ref_id": "beat.office_records",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "action_triggered_beat",
            "target_kind": "beat",
            "ownership_status": "unresolved",
            "visibility_hint": "target_unknown",
        },
    ]

    objective_runtime = snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.note"]
    assert objective_runtime["attribution_mode"] == "action_fallback"
    assert objective_runtime["triggered_gate_refs"] == []
    assert objective_runtime["triggered_beat_refs"] == []
    unresolved_runtime = next(
        runtime
        for runtime in snapshot_state["canonical_state"]["unresolved_residual_runtime"].values()
        if runtime["unresolved_mode"] == "action_level_mixed_scene_source_batch"
    )
    assert unresolved_runtime["source_beat_ids"] == ["beat.lobby_note"]
    assert unresolved_runtime["residual_scene_refs"] == ["scene.office"]
    assert unresolved_runtime["residual_gate_refs"] == ["scene.office"]
    assert unresolved_runtime["residual_beat_refs"] == ["beat.office_records"]
    assert unresolved_runtime["unresolved_scope"] == "action_level"
    assert unresolved_runtime["unresolved_source_kind"] == "mixed_scene_gate_beat_batch"
    assert unresolved_runtime["normalized_source_refs"] == [
        {
            "source_ref_id": "scene.office",
            "source_ref_kind": "scene_ref",
            "source_ref_origin": "action_triggered_scene",
            "target_kind": "scene",
            "ownership_status": "unresolved",
            "visibility_hint": "target_visible",
        },
        {
            "source_ref_id": "scene.office",
            "source_ref_kind": "gate_ref",
            "source_ref_origin": "action_triggered_gate",
            "target_kind": "scene",
            "ownership_status": "unresolved",
            "visibility_hint": "target_visible",
        },
        {
            "source_ref_id": "beat.office_records",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "action_triggered_beat",
            "target_kind": "beat",
            "ownership_status": "unresolved",
            "visibility_hint": "target_unknown",
        },
    ]
    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"] == {}
    assert snapshot_state["canonical_state"]["scene_gate_owned_residual_runtime"] == {}


def test_authoritative_action_moves_scene_bound_follow_up_into_scene_gate_owned_runtime(
    client: TestClient,
) -> None:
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
                        "summary": "前厅里散着被人拖动过的钥匙串和泥痕。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.floorplan"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.lobby.observe_keeper",
                                "text": "确认老板是否在掩饰账房入口",
                                "beat_id": "beat.lobby_pressure",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.office",
                        "title": "旅店账房",
                        "summary": "账房里压着一叠旧维修单和发黄账页。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.floorplan",
                        "title": "账房旧图纸",
                        "text": "图纸显示账房后方还留着一条封闭通路。",
                        "visibility_scope": "kp_only",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.lobby_pressure",
                        "title": "确认前厅账房线索",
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
            "action_text": "我翻出旧图纸，确认账房通道确实存在。",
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

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    snapshot_state = _get_snapshot(client, session_id)

    completed_objective = next(
        objective
        for objective in keeper_state["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.lobby.observe_keeper"
    )
    assert completed_objective["status"] == "completed"
    assert completed_objective["triggered_gate_refs"] == ["scene.office"]
    assert completed_objective["triggered_beat_refs"] == ["beat.office_records"]
    assert completed_objective["linked_next_beat_refs"] == []
    assert completed_objective["next_beat_attribution_mode"] is None

    assert keeper_state["canonical_projection"]["beat_owned_fallbacks"] == []

    scene_gate_owned_residual = next(
        residual
        for residual in keeper_state["canonical_projection"]["scene_gate_owned_residuals"]
        if residual["target_scene_id"] == "scene.office"
    )
    assert scene_gate_owned_residual["residual_beat_refs"] == ["beat.office_handoff"]
    assert scene_gate_owned_residual["residual_gate_refs"] == []
    assert scene_gate_owned_residual["normalized_source_refs"] == [
        {
            "source_ref_id": "beat.office_handoff",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "scene_gate_residual_beat",
            "target_kind": "beat",
            "ownership_status": "owned",
            "visibility_hint": "target_visible",
        }
    ]
    assert scene_gate_owned_residual["ownership_mode"] == "scene_gate_owned"
    assert scene_gate_owned_residual["residual_source"] == "scene_reveal"

    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"] == {}
    assert (
        snapshot_state["canonical_state"]["scene_gate_owned_residual_runtime"]["scene.office"][
            "residual_beat_refs"
        ]
        == ["beat.office_handoff"]
    )
    assert (
        snapshot_state["canonical_state"]["scene_gate_owned_residual_runtime"]["scene.office"][
            "normalized_source_refs"
        ]
        == [
            {
                "source_ref_id": "beat.office_handoff",
                "source_ref_kind": "beat_ref",
                "source_ref_origin": "scene_gate_residual_beat",
                "target_kind": "beat",
                "ownership_status": "owned",
                "visibility_hint": "target_visible",
            }
        ]
    )
    assert (
        snapshot_state["canonical_state"]["scene_gate_owned_residual_runtime"]["scene.office"][
            "ownership_mode"
        ]
        == "scene_gate_owned"
    )
    assert (
        snapshot_state["canonical_state"]["scene_gate_owned_residual_runtime"]["scene.office"][
            "residual_source"
        ]
        == "scene_reveal"
    )


def test_authoritative_action_records_unresolved_residual_for_ambiguous_scene_bound_follow_up(
    client: TestClient,
) -> None:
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
                        "summary": "前厅里散着账房与地下入口的模糊线索。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.shared_key"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.lobby.shared_route",
                                "text": "确认这串钥匙究竟对应哪条隐秘通道",
                                "beat_id": "beat.lobby_shared_route",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.office",
                        "title": "旅店账房",
                        "summary": "账房里堆着未整理的账册。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                    {
                        "scene_id": "scene.cellar",
                        "title": "地下储物间",
                        "summary": "潮湿台阶向黑暗地下延伸。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.shared_key",
                        "title": "共用钥匙串",
                        "text": "钥匙串同时刻着账房和地下门洞的旧编号。",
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
            "action_text": "我核对钥匙串的旧编号，发现它同时指向账房和地下入口。",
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

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    snapshot_state = _get_snapshot(client, session_id)

    completed_objective = next(
        objective
        for objective in keeper_state["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.lobby.shared_route"
    )
    assert completed_objective["status"] == "completed"
    assert completed_objective["triggered_gate_refs"] == ["scene.office"]
    assert completed_objective["triggered_beat_refs"] == []
    assert completed_objective["linked_next_beat_refs"] == []
    assert completed_objective["next_beat_attribution_mode"] is None

    assert keeper_state["canonical_projection"]["beat_owned_fallbacks"] == []
    assert keeper_state["canonical_projection"]["scene_gate_owned_residuals"] == []

    unresolved_residual = next(
        residual
        for residual in keeper_state["canonical_projection"]["unresolved_residuals"]
        if residual["unresolved_mode"] == "mixed_scene_gate_beat_overlap"
    )
    assert unresolved_residual["source_beat_ids"] == ["beat.lobby_shared_route"]
    assert unresolved_residual["residual_beat_refs"] == ["beat.ambiguous_route_followup"]
    assert unresolved_residual["residual_gate_refs"] == []
    assert unresolved_residual["unresolved_scope"] == "beat_follow_up"

    unresolved_runtime = next(
        runtime
        for runtime in snapshot_state["canonical_state"]["unresolved_residual_runtime"].values()
        if runtime["unresolved_mode"] == "mixed_scene_gate_beat_overlap"
    )
    assert unresolved_runtime["source_beat_ids"] == ["beat.lobby_shared_route"]
    assert unresolved_runtime["residual_beat_refs"] == ["beat.ambiguous_route_followup"]
    assert unresolved_runtime["residual_gate_refs"] == []
    assert unresolved_runtime["unresolved_scope"] == "beat_follow_up"
    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"] == {}
    assert snapshot_state["canonical_state"]["scene_gate_owned_residual_runtime"] == {}


def test_authoritative_action_distributes_multi_objective_consequence_refs_by_objective(
    client: TestClient,
) -> None:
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
                        "summary": "前厅里散着潮湿脚印和一串备用钥匙。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.master_key"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.lobby.observe_keeper",
                                "text": "确认老板是否在刻意拦住账房方向",
                                "beat_id": "beat.lobby_split",
                            },
                            {
                                "objective_id": "objective.lobby.find_cellar_path",
                                "text": "确认钥匙是否对应地下入口",
                                "beat_id": "beat.lobby_split",
                            },
                        ],
                    },
                    {
                        "scene_id": "scene.office",
                        "title": "旅店账房",
                        "summary": "账房桌上摊着一叠发黄账页。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                    {
                        "scene_id": "scene.cellar",
                        "title": "地下储物间入口",
                        "summary": "潮湿楼梯通向封死一半的地下门洞。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.master_key",
                        "title": "备用钥匙串",
                        "text": "钥匙圈上同时挂着账房和地下储物间的标记。",
                        "visibility_scope": "kp_only",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.lobby_split",
                        "title": "确认前厅双线索",
                        "start_unlocked": True,
                        "next_beats": ["beat.lobby_followup"],
                        "complete_conditions": {
                            "clue_discovered": {"clue_id": "clue.master_key"}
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
                            },
                            {
                                "reveal_scenes": [{"scene_id": "scene.cellar"}],
                                "unlock_beat_ids": ["beat.cellar_entry"],
                                "mark_scene_objectives_complete": [
                                    {
                                        "objective_id": "objective.lobby.find_cellar_path",
                                        "scene_id": "scene.lobby",
                                    }
                                ],
                            },
                        ],
                    },
                    {
                        "beat_id": "beat.office_records",
                        "title": "进入账房继续调查",
                    },
                    {
                        "beat_id": "beat.cellar_entry",
                        "title": "确认地下入口是否可进入",
                    },
                    {
                        "beat_id": "beat.lobby_followup",
                        "title": "沿前厅痕迹继续推进",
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
            "action_text": "我拿起备用钥匙，对照前厅脚印确认账房和地下入口都被人动过。",
            "structured_action": {"type": "inspect_lobby_keys"},
            "effects": {
                "clue_state_effects": [
                    {
                        "clue_id": "clue.master_key",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "inspect_lobby_keys",
                    }
                ]
            },
        },
    )
    assert action_response.status_code == 202

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    snapshot_state = _get_snapshot(client, session_id)

    objective_by_id = {
        objective["objective_id"]: objective
        for objective in keeper_state["canonical_projection"]["objectives"]
    }
    assert objective_by_id["objective.lobby.observe_keeper"]["status"] == "completed"
    assert objective_by_id["objective.lobby.observe_keeper"]["attribution_mode"] == "objective_scoped"
    assert objective_by_id["objective.lobby.observe_keeper"]["triggered_gate_refs"] == ["scene.office"]
    assert objective_by_id["objective.lobby.observe_keeper"]["triggered_beat_refs"] == ["beat.office_records"]
    assert objective_by_id["objective.lobby.observe_keeper"]["linked_next_beat_refs"] == []
    assert objective_by_id["objective.lobby.observe_keeper"]["next_beat_attribution_mode"] is None

    assert objective_by_id["objective.lobby.find_cellar_path"]["status"] == "completed"
    assert objective_by_id["objective.lobby.find_cellar_path"]["attribution_mode"] == "objective_scoped"
    assert objective_by_id["objective.lobby.find_cellar_path"]["triggered_gate_refs"] == ["scene.cellar"]
    assert objective_by_id["objective.lobby.find_cellar_path"]["triggered_beat_refs"] == ["beat.cellar_entry"]
    assert objective_by_id["objective.lobby.find_cellar_path"]["linked_next_beat_refs"] == []
    assert objective_by_id["objective.lobby.find_cellar_path"]["next_beat_attribution_mode"] is None

    beat_owned_fallback = next(
        fallback
        for fallback in keeper_state["canonical_projection"]["beat_owned_fallbacks"]
        if fallback["source_beat_id"] == "beat.lobby_split"
    )
    assert beat_owned_fallback["follow_up_beat_refs"] == ["beat.lobby_followup"]
    assert beat_owned_fallback["normalized_source_refs"] == [
        {
            "source_ref_id": "beat.lobby_followup",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "beat_owned_follow_up",
            "target_kind": "beat",
            "ownership_status": "shared_owned",
            "visibility_hint": "target_unknown",
        }
    ]
    assert beat_owned_fallback["ownership_mode"] == "shared_default_next_beat_progression"

    snapshot_objectives = snapshot_state["canonical_state"]["objective_runtime"]
    assert snapshot_objectives["objective.lobby.observe_keeper"]["attribution_mode"] == "objective_scoped"
    assert snapshot_objectives["objective.lobby.observe_keeper"]["triggered_gate_refs"] == ["scene.office"]
    assert snapshot_objectives["objective.lobby.observe_keeper"]["triggered_beat_refs"] == ["beat.office_records"]
    assert snapshot_objectives["objective.lobby.observe_keeper"]["linked_next_beat_refs"] == []
    assert snapshot_objectives["objective.lobby.observe_keeper"]["next_beat_attribution_mode"] is None
    assert snapshot_objectives["objective.lobby.find_cellar_path"]["attribution_mode"] == "objective_scoped"
    assert snapshot_objectives["objective.lobby.find_cellar_path"]["triggered_gate_refs"] == ["scene.cellar"]
    assert snapshot_objectives["objective.lobby.find_cellar_path"]["triggered_beat_refs"] == ["beat.cellar_entry"]
    assert snapshot_objectives["objective.lobby.find_cellar_path"]["linked_next_beat_refs"] == []
    assert snapshot_objectives["objective.lobby.find_cellar_path"]["next_beat_attribution_mode"] is None
    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"]["beat.lobby_split"]["follow_up_beat_refs"] == ["beat.lobby_followup"]
    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"]["beat.lobby_split"]["normalized_source_refs"] == [
        {
            "source_ref_id": "beat.lobby_followup",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "beat_owned_follow_up",
            "target_kind": "beat",
            "ownership_status": "shared_owned",
            "visibility_hint": "target_unknown",
        }
    ]
    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"]["beat.lobby_split"]["ownership_mode"] == "shared_default_next_beat_progression"

    followup_runtime = next(
        beat
        for beat in keeper_state["canonical_projection"]["beats"]
        if beat["beat_id"] == "beat.lobby_followup"
    )
    assert followup_runtime["status"] in {"current", "unlocked"}


def test_investigator_still_sees_non_review_human_authoritative_outcome_after_metadata_filtering(
    client: TestClient,
) -> None:
    _register_spot_hidden_rule(client, source_id="human-visibility-rule")
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "scenario": make_scenario(
                clues=[
                    {
                        "clue_id": "clue.floor_trace",
                        "title": "地板灰痕",
                        "text": "地板上的灰痕指向旅店走廊深处。",
                        "visibility_scope": "kp_only",
                    }
                ]
            ),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("investigator-2", "周岚"),
            ],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我检查地板灰痕并收起一枚破损徽章。",
            "structured_action": {
                "type": "investigate_floor",
                "required_handoff_topic": "term:spot_hidden",
            },
            "effects": {
                "scene_transitions": [
                    {
                        "title": "旅店走廊",
                        "summary": "调查员沿着灰痕推进到旅店走廊。",
                        "phase": "investigation",
                        "required_current_phase": "setup",
                        "consequence_tags": ["警觉提升"],
                    }
                ],
                "clue_state_effects": [
                    {
                        "clue_id": "clue.floor_trace",
                        "status": "private_to_actor",
                        "private_to_actor_ids": ["investigator-1"],
                        "add_discovered_by": ["investigator-1"],
                        "add_owner_actor_ids": ["investigator-1"],
                        "discovered_via": "investigate_floor",
                    }
                ],
                "character_stat_effects": [{"actor_id": "investigator-1", "san_delta": -1}],
                "inventory_effects": [
                    {"actor_id": "investigator-1", "add_items": ["破损徽章"]}
                ],
                "status_effects": [
                    {"actor_id": "investigator-1", "add_status_effects": ["紧张"]}
                ],
            },
            "rules_query_text": "侦察能发现隐藏线索吗",
            "deterministic_resolution_required": True,
        },
    )
    assert action_response.status_code == 202
    action_payload = action_response.json()
    authoritative_payload = action_payload["authoritative_action"]
    event_payload = action_payload["authoritative_event"]

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    investigator_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()
    investigator_two_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-2", "viewer_role": "investigator"},
    ).json()
    snapshot_state = client.get(f"/sessions/{session_id}/snapshot").json()

    keeper_action = next(
        action
        for action in keeper_state["visible_authoritative_actions"]
        if action["action_id"] == authoritative_payload["action_id"]
    )
    investigator_action = next(
        action
        for action in investigator_state["visible_authoritative_actions"]
        if action["action_id"] == authoritative_payload["action_id"]
    )
    investigator_event = next(
        event
        for event in investigator_state["visible_events"]
        if event["event_id"] == event_payload["event_id"]
    )

    assert keeper_action["source_type"] == "human_player"
    assert keeper_action["review_id"] is None
    assert keeper_action["draft_id"] is None

    assert investigator_state["visible_draft_actions"] == []
    assert investigator_state["visible_reviewed_actions"] == []
    assert investigator_action["action_id"] == authoritative_payload["action_id"]
    assert investigator_action["source_type"] == "human_player"
    assert investigator_action["text"] == "我检查地板灰痕并收起一枚破损徽章。"
    assert investigator_action["review_id"] is None
    assert investigator_action["draft_id"] is None
    assert investigator_action["execution_summary"] is not None
    assert investigator_event["text"] == "我检查地板灰痕并收起一枚破损徽章。"
    assert investigator_event["structured_payload"]["authoritative_action_id"] == authoritative_payload["action_id"]
    assert investigator_event["structured_payload"]["source_type"] == "human_player"
    assert investigator_event["structured_payload"]["effects"]["inventory_effects"][0]["add_items"] == ["破损徽章"]
    assert investigator_state["current_scene"]["title"] == "旅店走廊"
    assert investigator_state["own_character_state"]["inventory"] == ["破损徽章"]
    assert investigator_state["scenario"]["clues"][0]["clue_id"] == "clue.floor_trace"
    assert investigator_state["scenario"]["clues"][0]["status"] == "private_to_actor"
    assert investigator_state["canonical_projection"]["clues"][0]["owner_actor_ids"] == ["investigator-1"]
    assert investigator_state["canonical_projection"]["clues"][0]["visible_to"] == ["investigator-1"]
    assert investigator_two_state["canonical_projection"]["clues"] == []

    assert snapshot_state["authoritative_actions"][-1]["action_id"] == authoritative_payload["action_id"]
    assert snapshot_state["authoritative_actions"][-1]["source_type"] == "human_player"
    assert snapshot_state["authoritative_actions"][-1]["review_id"] is None
    assert snapshot_state["authoritative_actions"][-1]["draft_id"] is None
    assert snapshot_state["timeline"][-1]["event_id"] == event_payload["event_id"]
    assert snapshot_state["timeline"][-1]["structured_payload"]["authoritative_action_id"] == authoritative_payload["action_id"]
    assert snapshot_state["timeline"][-1]["structured_payload"]["source_type"] == "human_player"


def test_player_action_invalid_actor_returns_structured_400_without_mutating_session(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "scenario": make_scenario(),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]
    snapshot_before_action = _get_snapshot(client, session_id)

    invalid_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "ghost-investigator",
            "action_text": "我检查现场。",
            "structured_action": {"type": "investigate_scene"},
        },
    )

    assert invalid_response.status_code == 400
    assert invalid_response.json()["detail"] == {
        "code": "player_action_invalid",
        "message": "actor_id ghost-investigator 不属于当前会话",
        "session_id": session_id,
        "actor_id": "ghost-investigator",
        "scope": "player_action_request",
    }
    snapshot_after_action = _get_snapshot(client, session_id)
    assert snapshot_after_action == snapshot_before_action


def test_manual_authoritative_action_executes_and_checks_scene_preconditions(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "scenario": make_scenario(
                clues=[
                    {
                        "title": "祭坛裂痕",
                        "text": "祭坛上的裂痕像是被某种钝器反复敲击留下的。",
                        "visibility_scope": "kp_only",
                    }
                ]
            ),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("investigator-2", "周岚"),
            ],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    manual_response = client.post(
        f"/sessions/{session_id}/manual-action",
        json={
            "operator_id": "keeper-1",
            "actor_id": "keeper-1",
            "actor_type": "keeper",
            "action_text": "KP 手动推进到祭坛密室，并公开裂痕线索。",
            "structured_action": {"type": "manual_scene_push"},
            "effects": {
                "scene_transitions": [
                    {
                        "title": "祭坛密室",
                        "summary": "调查员被引导进入祭坛密室。",
                        "phase": "confrontation",
                        "required_current_phase": "setup",
                        "consequence_tags": ["警觉升级"],
                    }
                ],
                "clue_state_effects": [
                    {
                        "clue_title": "祭坛裂痕",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "keeper_reveal",
                    }
                ],
                "character_stat_effects": [{"actor_id": "investigator-1", "hp_delta": -2}],
                "visibility_effects": [
                    {
                        "target_kind": "clue",
                        "target_title": "祭坛裂痕",
                        "visibility_scope": "public",
                    }
                ],
            },
        },
    )
    assert manual_response.status_code == 202
    manual_payload = manual_response.json()

    assert manual_payload["authoritative_action"]["source_type"] == "manual_operator"
    assert manual_payload["authoritative_action"]["execution_summary"] is not None

    investigator_two = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-2", "viewer_role": "investigator"},
    ).json()
    assert investigator_two["current_scene"]["title"] == "祭坛密室"
    assert investigator_two["scenario"]["clues"][0]["title"] == "祭坛裂痕"
    snapshot_before_failed_manual = _get_snapshot(client, session_id)

    failed_manual_response = client.post(
        f"/sessions/{session_id}/manual-action",
        json={
            "operator_id": "keeper-1",
            "actor_id": "keeper-1",
            "actor_type": "keeper",
            "action_text": "再次按 setup 前提切换场景。",
            "structured_action": {"type": "manual_scene_push"},
            "effects": {
                "scene_transitions": [
                    {
                        "title": "二次切换",
                        "summary": "这次切换不应通过。",
                        "phase": "confrontation",
                        "required_current_phase": "setup",
                    }
                ]
            },
        },
    )
    assert failed_manual_response.status_code == 400
    assert failed_manual_response.json()["detail"] == {
        "code": "manual_action_invalid",
        "message": "场景切换前提不满足，当前阶段 confrontation，需要阶段 setup",
        "session_id": session_id,
        "actor_id": "keeper-1",
        "operator_id": "keeper-1",
        "scope": "manual_action_execution",
    }
    snapshot_after_failed_manual = _get_snapshot(client, session_id)
    assert snapshot_after_failed_manual == snapshot_before_failed_manual


def test_manual_action_forbidden_returns_structured_403_without_mutating_session(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "scenario": make_scenario(),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("investigator-2", "周岚"),
            ],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]
    snapshot_before_manual = _get_snapshot(client, session_id)

    forbidden_response = client.post(
        f"/sessions/{session_id}/manual-action",
        json={
            "operator_id": "investigator-2",
            "actor_id": "investigator-1",
            "actor_type": "investigator",
            "action_text": "非 KP 尝试提交手动权威行动。",
            "effects": {
                "character_stat_effects": [{"actor_id": "investigator-1", "hp_delta": -1}]
            },
        },
    )

    assert forbidden_response.status_code == 403
    assert forbidden_response.json()["detail"] == {
        "code": "manual_action_operator_not_authorized",
        "message": "只有本局 KP 可以提交手动权威行动",
        "session_id": session_id,
        "actor_id": "investigator-1",
        "operator_id": "investigator-2",
        "scope": "manual_action_permission",
    }
    snapshot_after_manual = _get_snapshot(client, session_id)
    assert snapshot_after_manual == snapshot_before_manual


def test_manual_action_missing_session_returns_structured_404(
    client: TestClient,
) -> None:
    missing_session_id = "session-missing-manual-action"

    missing_response = client.post(
        f"/sessions/{missing_session_id}/manual-action",
        json={
            "operator_id": "keeper-1",
            "actor_id": "keeper-1",
            "actor_type": "keeper",
            "action_text": "尝试对不存在的会话提交手动权威行动。",
        },
    )

    assert missing_response.status_code == 404
    assert missing_response.json()["detail"] == {
        "code": "manual_action_session_not_found",
        "message": f"未找到会话 {missing_session_id}",
        "session_id": missing_session_id,
        "actor_id": "keeper-1",
        "operator_id": "keeper-1",
        "scope": "manual_action_session",
    }


def test_manual_action_state_conflict_returns_structured_409_without_mutating_session(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "scenario": make_scenario(),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]
    snapshot_before_manual = _get_snapshot(client, session_id)

    def _conflicting_save_session(session, *, expected_version, reason, language, observe_npcs: bool = False):
        raise ConflictError("会话状态版本冲突，请重新加载后再试")

    client.app.state.session_service._save_session = _conflicting_save_session

    conflict_response = client.post(
        f"/sessions/{session_id}/manual-action",
        json={
            "operator_id": "keeper-1",
            "actor_id": "keeper-1",
            "actor_type": "keeper",
            "action_text": "模拟保存冲突的手动权威行动。",
            "effects": {
                "character_stat_effects": [{"actor_id": "investigator-1", "hp_delta": -1}]
            },
        },
    )

    assert conflict_response.status_code == 409
    assert conflict_response.json()["detail"] == {
        "code": "manual_action_state_conflict",
        "message": "会话状态版本冲突，请重新加载后再试",
        "session_id": session_id,
        "actor_id": "keeper-1",
        "operator_id": "keeper-1",
        "scope": "manual_action_state",
    }
    snapshot_after_manual = _get_snapshot(client, session_id)
    assert snapshot_after_manual == snapshot_before_manual


def test_investigator_still_sees_non_review_manual_authoritative_outcome_after_metadata_filtering(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "scenario": make_scenario(
                clues=[
                    {
                        "clue_id": "clue.altar_crack",
                        "title": "祭坛裂痕",
                        "text": "祭坛上的裂痕像是被某种钝器反复敲击留下的。",
                        "visibility_scope": "kp_only",
                    }
                ]
            ),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("investigator-2", "周岚"),
            ],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    manual_response = client.post(
        f"/sessions/{session_id}/manual-action",
        json={
            "operator_id": "keeper-1",
            "actor_id": "keeper-1",
            "actor_type": "keeper",
            "action_text": "KP 手动推进到祭坛密室，并公开裂痕线索。",
            "structured_action": {"type": "manual_scene_push"},
            "effects": {
                "scene_transitions": [
                    {
                        "title": "祭坛密室",
                        "summary": "调查员被引导进入祭坛密室。",
                        "phase": "confrontation",
                        "required_current_phase": "setup",
                        "consequence_tags": ["警觉升级"],
                    }
                ],
                "clue_state_effects": [
                    {
                        "clue_id": "clue.altar_crack",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "keeper_reveal",
                    }
                ],
            },
        },
    )
    assert manual_response.status_code == 202
    manual_payload = manual_response.json()
    authoritative_payload = manual_payload["authoritative_action"]
    event_payload = manual_payload["authoritative_event"]

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    investigator_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-2", "viewer_role": "investigator"},
    ).json()
    snapshot_state = client.get(f"/sessions/{session_id}/snapshot").json()

    keeper_action = next(
        action
        for action in keeper_state["visible_authoritative_actions"]
        if action["action_id"] == authoritative_payload["action_id"]
    )
    investigator_action = next(
        action
        for action in investigator_state["visible_authoritative_actions"]
        if action["action_id"] == authoritative_payload["action_id"]
    )
    investigator_event = next(
        event
        for event in investigator_state["visible_events"]
        if event["event_id"] == event_payload["event_id"]
    )

    assert keeper_action["source_type"] == "manual_operator"
    assert keeper_action["review_id"] is None
    assert keeper_action["draft_id"] is None

    assert investigator_state["visible_draft_actions"] == []
    assert investigator_state["visible_reviewed_actions"] == []
    assert investigator_action["action_id"] == authoritative_payload["action_id"]
    assert investigator_action["source_type"] == "manual_operator"
    assert investigator_action["text"] == "KP 手动推进到祭坛密室，并公开裂痕线索。"
    assert investigator_action["review_id"] is None
    assert investigator_action["draft_id"] is None
    assert investigator_action["execution_summary"] is not None
    assert investigator_event["text"] == "KP 手动推进到祭坛密室，并公开裂痕线索。"
    assert investigator_event["structured_payload"]["authoritative_action_id"] == authoritative_payload["action_id"]
    assert investigator_event["structured_payload"]["source_type"] == "manual_operator"
    assert investigator_event["structured_payload"]["effects"]["clue_state_effects"][0]["status"] == "shared_with_party"
    assert investigator_event["structured_payload"]["effects"]["clue_state_effects"][0]["discovered_via"] == "keeper_reveal"
    assert investigator_state["current_scene"]["title"] == "祭坛密室"
    assert investigator_state["scenario"]["clues"][0]["clue_id"] == "clue.altar_crack"
    assert investigator_state["scenario"]["clues"][0]["status"] == "shared_with_party"

    assert snapshot_state["authoritative_actions"][-1]["action_id"] == authoritative_payload["action_id"]
    assert snapshot_state["authoritative_actions"][-1]["source_type"] == "manual_operator"
    assert snapshot_state["authoritative_actions"][-1]["review_id"] is None
    assert snapshot_state["authoritative_actions"][-1]["draft_id"] is None
    assert snapshot_state["timeline"][-1]["event_id"] == event_payload["event_id"]
    assert snapshot_state["timeline"][-1]["structured_payload"]["authoritative_action_id"] == authoritative_payload["action_id"]
    assert snapshot_state["timeline"][-1]["structured_payload"]["source_type"] == "manual_operator"


def test_rollback_after_applied_authoritative_execution_restores_prior_state(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "scenario": make_scenario(
                clues=[
                    {
                        "title": "门后抓痕",
                        "text": "门板背后的抓痕说明有什么东西曾被困在里面。",
                        "visibility_scope": "kp_only",
                    }
                ]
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
            "action_text": "我推开门并检查门后的抓痕。",
            "structured_action": {"type": "open_door"},
            "effects": {
                "scene_transitions": [
                    {
                        "title": "门后储物间",
                        "summary": "门后是狭窄的储物间。",
                        "phase": "investigation",
                    }
                ],
                "clue_state_effects": [
                    {
                        "clue_title": "门后抓痕",
                        "status": "private_to_actor",
                        "private_to_actor_ids": ["investigator-1"],
                        "add_owner_actor_ids": ["investigator-1"],
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "open_door",
                    }
                ],
                "inventory_effects": [
                    {"actor_id": "investigator-1", "add_items": ["铁门钥匙"]}
                ],
            },
        },
    )
    assert action_response.status_code == 202
    assert action_response.json()["state_version"] == 2

    rollback_response = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": 1},
    )
    assert rollback_response.status_code == 200

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    investigator_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()

    assert keeper_state["current_scene"]["title"] == "开场"
    assert keeper_state["visible_authoritative_actions"] == []
    assert investigator_state["own_character_state"]["inventory"] == []
    assert investigator_state["scenario"]["clues"] == []


def test_trigger_based_clue_progression_activates_discovery_and_fail_forward(
    client: TestClient,
) -> None:
    _register_spot_hidden_rule(client, source_id="trigger-rule")
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "scenario": make_scenario(
                clues=[
                    {
                        "title": "窗边鞋印",
                        "text": "窗边鞋印指向有人曾从外墙翻窗进入。",
                        "visibility_scope": "kp_only",
                        "discovery_triggers": [
                            {
                                "action_types": ["investigate_search"],
                                "required_topic": "term:spot_hidden",
                                "reveal_to": "party",
                                "assign_to_actor": False,
                                "discovered_via": "search_scene",
                            }
                        ],
                    },
                    {
                        "title": "暗门划痕",
                        "text": "墙上的划痕提示这里原本有一道暗门。",
                        "visibility_scope": "kp_only",
                        "core_clue_flag": True,
                        "alternate_paths": ["图书馆使用旧图纸", "询问旅店木匠"],
                        "fail_forward_text": "即使侦查失败，也能通过墙面异常磨损逐步意识到这里不对劲。",
                        "fail_forward_triggers": [
                            {
                                "action_types": ["investigate_search"],
                                "required_topic": "term:spot_hidden",
                                "fallback_status": "partially_understood",
                                "reveal_to": "actor",
                                "assign_to_actor": True,
                                "discovered_via": "search_fail_forward",
                            }
                        ],
                    },
                ]
            ),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("investigator-2", "周岚"),
            ],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我在窗边和墙面反复搜索痕迹。",
            "structured_action": {"type": "investigate_search"},
            "rules_query_text": "侦察能发现隐藏线索吗",
            "deterministic_resolution_required": True,
        },
    )
    assert action_response.status_code == 202
    action_payload = action_response.json()["authoritative_action"]

    assert len(action_payload["effects"]["clue_state_effects"]) == 2
    assert any(effect["activate_fail_forward"] for effect in action_payload["effects"]["clue_state_effects"])

    investigator_one = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()
    investigator_two = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-2", "viewer_role": "investigator"},
    ).json()

    actor_one_clues = {clue["title"]: clue for clue in investigator_one["scenario"]["clues"]}
    actor_two_clues = {clue["title"]: clue for clue in investigator_two["scenario"]["clues"]}

    assert actor_one_clues["窗边鞋印"]["status"] == "shared_with_party"
    assert actor_one_clues["窗边鞋印"]["discovered_via"] == "search_scene"
    assert actor_one_clues["暗门划痕"]["status"] == "private_to_actor"
    assert actor_one_clues["暗门划痕"]["discovered_via"] == "search_fail_forward"
    assert actor_two_clues["窗边鞋印"]["status"] == "shared_with_party"
    assert "暗门划痕" not in actor_two_clues


def test_ai_draft_effects_do_not_mutate_state_before_review(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
            "scenario": make_scenario(
                clues=[
                    {
                        "title": "楼梯断痕",
                        "text": "楼梯扶手上的断痕像是某人匆忙下楼时留下的。",
                        "visibility_scope": "kp_only",
                    }
                ]
            ),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("ai-1", "测试调查员", kind="ai"),
            ],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    draft_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "ai-1",
            "action_text": "我建议直接冲下楼梯并夺走线索。",
            "structured_action": {"type": "risky_suggestion"},
            "effects": {
                "scene_transitions": [
                    {
                        "title": "一楼楼梯口",
                        "summary": "草稿不应直接推动场景。",
                        "phase": "investigation",
                    }
                ],
                "clue_state_effects": [
                    {
                        "clue_title": "楼梯断痕",
                        "status": "shared_with_party",
                        "share_with_party": True,
                    }
                ],
                "inventory_effects": [
                    {"actor_id": "investigator-1", "add_items": ["不应出现的线索卡"]}
                ],
            },
        },
    )
    assert draft_response.status_code == 202
    draft_payload = draft_response.json()["draft_action"]
    assert draft_payload["review_status"] == "pending"
    assert draft_payload["effects"]["scene_transitions"]

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    investigator_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()

    assert keeper_state["current_scene"]["title"] == "开场"
    assert keeper_state["visible_authoritative_actions"] == []
    operator_snapshot = keeper_state["canonical_projection"][
        "keeper_operator_turn_snapshot"
    ]
    assert operator_snapshot["current_scene_title"] == "开场"
    assert operator_snapshot["pending_review_count"] == 1
    assert operator_snapshot["latest_pending_draft_ids"] == [draft_payload["draft_id"]]
    assert operator_snapshot["suggested_operator_next_actions"][0] == (
        "review_pending_draft"
    )
    assert investigator_state["own_character_state"]["inventory"] == []
    assert investigator_state["scenario"]["clues"] == []
