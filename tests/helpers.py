from __future__ import annotations


def make_character(name: str, *, include_language: bool = True) -> dict:
    character = {
        "name": name,
        "occupation": "记者",
        "age": 28,
        "attributes": {
            "strength": 50,
            "constitution": 55,
            "size": 60,
            "dexterity": 65,
            "appearance": 45,
            "intelligence": 70,
            "power": 60,
            "education": 75,
        },
        "skills": {
            "图书馆使用": 70,
            "侦查": 60,
            "心理学": 50,
        },
    }
    if include_language:
        character["language_preference"] = "zh-CN"
    return character


def make_participant(
    actor_id: str,
    display_name: str,
    kind: str = "human",
    *,
    include_language: bool = True,
    imported_character_source_id: str | None = None,
    character_import_sync_policy: str | None = None,
) -> dict:
    participant = {
        "actor_id": actor_id,
        "display_name": display_name,
        "kind": kind,
        "character": make_character(display_name, include_language=include_language),
        "secrets": {
            "private_notes": [f"{display_name} 的私人笔记"],
            "personal_clues": [f"{display_name} 的私有线索"],
            "personal_goals": [f"{display_name} 的目标"],
            "hidden_flags": [f"{display_name} 的隐藏标记"],
            "knowledge_history": [f"{display_name} 的知识记录"],
        },
    }
    if imported_character_source_id is not None:
        participant["imported_character_source_id"] = imported_character_source_id
    if character_import_sync_policy is not None:
        participant["character_import_sync_policy"] = character_import_sync_policy
    return participant


def make_scenario(
    *,
    include_language: bool = True,
    clues: list[dict] | None = None,
    beats: list[dict] | None = None,
    scenes: list[dict] | None = None,
    npcs: list[dict] | None = None,
    start_scene_id: str | None = None,
) -> dict:
    scenario = {
        "title": "迷雾中的旅店",
        "hook": "调查员收到一封来自旧友的求助信。",
        "starting_location": "阿卡姆河畔旅店",
        "start_scene_id": start_scene_id,
        "tags": ["调查", "悬疑"],
        "scenes": scenes or [],
        "clues": clues or [],
        "beats": beats or [],
        "npcs": npcs or [],
    }
    if include_language:
        scenario["language_preference"] = "zh-CN"
    return scenario


def make_keeper_source_entry_key(
    *,
    owning_layer: str,
    owning_entity_id: str,
    source_ref_id: str,
    source_ref_kind: str,
    source_ref_origin: str,
    target_kind: str,
    ownership_status: str,
    visibility_hint: str,
    applied_by_action_id: str | None,
    applied_at_version: int | None,
) -> str:
    return "|".join(
        [
            owning_layer,
            owning_entity_id,
            source_ref_id,
            source_ref_kind,
            source_ref_origin,
            target_kind,
            ownership_status,
            visibility_hint,
            applied_by_action_id or "-",
            str(applied_at_version or 0),
        ]
    )


def build_keeper_source_entry_map(entries: list[dict]) -> dict:
    return {entry["entry_key"]: entry for entry in entries}


def build_keeper_source_index_map(entries: list[dict]) -> dict:
    return {entry["source_index_key"]: entry for entry in entries}


def build_keeper_source_bucket_map(buckets: list[dict]) -> dict:
    return {bucket["bucket_key"]: bucket for bucket in buckets}


def make_keeper_source_bucket_key(
    *,
    source_ref_id: str,
    source_ref_kind: str,
) -> str:
    return "|".join([source_ref_id, source_ref_kind])


def make_keeper_owning_entity_membership_key(
    *,
    owning_layer: str,
    owning_entity_id: str,
) -> str:
    return "|".join([owning_layer, owning_entity_id])


def build_keeper_relation_keys(
    *,
    source_index_keys: list[str],
    relation_kind: str,
    related_key: str,
) -> list[str]:
    return sorted(
        make_keeper_source_entry_relation_key(
            source_index_key=source_index_key,
            relation_kind=relation_kind,
            related_key=related_key,
        )
        for source_index_key in source_index_keys
    )


def build_keeper_source_entry_relation_keys(
    *,
    source_index_key: str,
    bucket_keys: list[str],
    membership_keys: list[str],
    edge_keys: list[str],
) -> list[str]:
    relation_keys: list[str] = []
    for bucket_key in bucket_keys:
        relation_keys.extend(
            build_keeper_relation_keys(
                source_index_keys=[source_index_key],
                relation_kind="bucket",
                related_key=bucket_key,
            )
        )
    for membership_key in membership_keys:
        relation_keys.extend(
            build_keeper_relation_keys(
                source_index_keys=[source_index_key],
                relation_kind="membership",
                related_key=membership_key,
            )
        )
    for edge_key in edge_keys:
        relation_keys.extend(
            build_keeper_relation_keys(
                source_index_keys=[source_index_key],
                relation_kind="edge",
                related_key=edge_key,
            )
        )
    return sorted(relation_keys)


def build_keeper_source_entry_typed_relation_key_aliases(
    *,
    source_index_key: str,
    bucket_keys: list[str],
    membership_keys: list[str],
    edge_keys: list[str],
) -> dict[str, list[str]]:
    typed_coverage_key_aliases = build_keeper_source_entry_typed_coverage_key_aliases(
        bucket_keys=bucket_keys,
        membership_keys=membership_keys,
        edge_keys=edge_keys,
    )
    coverage_keys = build_keeper_source_entry_coverage_keys(
        bucket_keys=bucket_keys,
        membership_keys=membership_keys,
        edge_keys=edge_keys,
    )
    return {
        "bucket_relation_keys": sorted(
            relation_key
            for bucket_key in bucket_keys
            for relation_key in build_keeper_relation_keys(
                source_index_keys=[source_index_key],
                relation_kind="bucket",
                related_key=bucket_key,
            )
        ),
        "membership_relation_keys": sorted(
            relation_key
            for membership_key in membership_keys
            for relation_key in build_keeper_relation_keys(
                source_index_keys=[source_index_key],
                relation_kind="membership",
                related_key=membership_key,
            )
        ),
        "edge_relation_keys": sorted(
            relation_key
            for edge_key in edge_keys
            for relation_key in build_keeper_relation_keys(
                source_index_keys=[source_index_key],
                relation_kind="edge",
                related_key=edge_key,
            )
        ),
        "coverage_keys": coverage_keys,
        "owner_coverage_keys": list(coverage_keys),
        "bucket_owner_coverage_keys": list(typed_coverage_key_aliases["bucket_coverage_keys"]),
        "membership_owner_coverage_keys": list(
            typed_coverage_key_aliases["membership_coverage_keys"]
        ),
        "edge_owner_coverage_keys": list(typed_coverage_key_aliases["edge_coverage_keys"]),
        **typed_coverage_key_aliases,
    }


def build_keeper_source_entry_typed_relation_group_key_alias(
    *,
    source_index_key: str,
) -> dict[str, str]:
    return {
        "typed_relation_group_key": source_index_key,
        "typed_coverage_group_key": source_index_key,
    }


def build_keeper_typed_relation_group_keys(
    *,
    source_index_keys: list[str],
) -> list[str]:
    return sorted(source_index_keys)


def build_keeper_typed_coverage_group_keys(
    *,
    source_index_keys: list[str],
) -> list[str]:
    return sorted(source_index_keys)


def build_keeper_relation_related_keys(
    *,
    relation_keys: list[str],
    relations_by_key: dict[str, dict],
    relation_kind: str,
) -> list[str]:
    return sorted(
        relations_by_key[relation_key]["related_key"]
        for relation_key in relation_keys
        if relations_by_key[relation_key]["relation_kind"] == relation_kind
    )


def build_keeper_typed_relation_group_row_coverage_keys(
    *,
    group_key: str,
    coverages_by_key: dict[str, dict] | None = None,
    coverage_kind: str | None = None,
) -> list[str]:
    if coverages_by_key is None:
        return []
    return sorted(
        coverage_key
        for coverage_key, coverage in coverages_by_key.items()
        if group_key in coverage["typed_relation_group_keys"]
        and (coverage_kind is None or coverage["coverage_kind"] == coverage_kind)
    )


def build_keeper_source_entry_typed_relation_group_projection(
    entries: list[dict],
    *,
    coverages_by_key: dict[str, dict] | None = None,
) -> dict:
    return {
        "groups": [
            {
                "group_key": entry.get(
                    "typed_relation_group_key",
                    entry["source_index_key"],
                ),
                "source_index_key": entry["source_index_key"],
                "source_ref_id": entry["source_ref_id"],
                "source_ref_kind": entry["source_ref_kind"],
                "bucket_relation_keys": list(entry["bucket_relation_keys"]),
                "membership_relation_keys": list(entry["membership_relation_keys"]),
                "edge_relation_keys": list(entry["edge_relation_keys"]),
                "coverage_keys": build_keeper_typed_relation_group_row_coverage_keys(
                    group_key=entry.get(
                        "typed_relation_group_key",
                        entry["source_index_key"],
                    ),
                    coverages_by_key=coverages_by_key,
                ),
                "bucket_coverage_keys": (
                    build_keeper_typed_relation_group_row_coverage_keys(
                        group_key=entry.get(
                            "typed_relation_group_key",
                            entry["source_index_key"],
                        ),
                        coverages_by_key=coverages_by_key,
                        coverage_kind="bucket",
                    )
                ),
                "membership_coverage_keys": (
                    build_keeper_typed_relation_group_row_coverage_keys(
                        group_key=entry.get(
                            "typed_relation_group_key",
                            entry["source_index_key"],
                        ),
                        coverages_by_key=coverages_by_key,
                        coverage_kind="membership",
                    )
                ),
                "edge_coverage_keys": (
                    build_keeper_typed_relation_group_row_coverage_keys(
                        group_key=entry.get(
                            "typed_relation_group_key",
                            entry["source_index_key"],
                        ),
                        coverages_by_key=coverages_by_key,
                        coverage_kind="edge",
                    )
                ),
                "bucket_relation_count": len(entry["bucket_relation_keys"]),
                "membership_relation_count": len(entry["membership_relation_keys"]),
                "edge_relation_count": len(entry["edge_relation_keys"]),
            }
            for entry in sorted(
                entries,
                key=lambda item: item.get(
                    "typed_relation_group_key",
                    item["source_index_key"],
                ),
            )
        ]
    }


def build_keeper_source_entry_typed_relation_group_map(groups: list[dict]) -> dict:
    return {group["group_key"]: group for group in groups}


def make_keeper_typed_relation_group_coverage_key(
    *,
    coverage_kind: str,
    owner_key: str,
) -> str:
    return "=>".join([coverage_kind, owner_key])


def build_keeper_typed_relation_group_coverage_keys(
    *,
    coverage_kind: str,
    owner_key: str,
) -> list[str]:
    return [
        make_keeper_typed_relation_group_coverage_key(
            coverage_kind=coverage_kind,
            owner_key=owner_key,
        )
    ]


def build_keeper_typed_coverage_group_owner_coverage_keys(
    *,
    coverage_kind: str,
    owner_key: str,
) -> list[str]:
    return [
        make_keeper_typed_relation_group_coverage_key(
            coverage_kind=coverage_kind,
            owner_key=owner_key,
        )
    ]


def build_keeper_source_entry_typed_coverage_key_aliases(
    *,
    bucket_keys: list[str],
    membership_keys: list[str],
    edge_keys: list[str],
) -> dict[str, list[str]]:
    return {
        "bucket_coverage_keys": sorted(
            key
            for bucket_key in bucket_keys
            for key in build_keeper_typed_relation_group_coverage_keys(
                coverage_kind="bucket",
                owner_key=bucket_key,
            )
        ),
        "membership_coverage_keys": sorted(
            key
            for membership_key in membership_keys
            for key in build_keeper_typed_relation_group_coverage_keys(
                coverage_kind="membership",
                owner_key=membership_key,
            )
        ),
        "edge_coverage_keys": sorted(
            key
            for edge_key in edge_keys
            for key in build_keeper_typed_relation_group_coverage_keys(
                coverage_kind="edge",
                owner_key=edge_key,
            )
        ),
    }


def build_keeper_source_entry_coverage_keys(
    *,
    bucket_keys: list[str],
    membership_keys: list[str],
    edge_keys: list[str],
) -> list[str]:
    typed_coverage_key_aliases = build_keeper_source_entry_typed_coverage_key_aliases(
        bucket_keys=bucket_keys,
        membership_keys=membership_keys,
        edge_keys=edge_keys,
    )
    return sorted(
        [
            *typed_coverage_key_aliases["bucket_coverage_keys"],
            *typed_coverage_key_aliases["membership_coverage_keys"],
            *typed_coverage_key_aliases["edge_coverage_keys"],
        ]
    )


def build_keeper_source_entry_typed_coverage_group_projection(entries: list[dict]) -> dict:
    return {
        "groups": [
            {
                "group_key": entry["typed_coverage_group_key"],
                "source_index_key": entry["source_index_key"],
                "typed_relation_group_key": entry["typed_relation_group_key"],
                "source_ref_id": entry["source_ref_id"],
                "source_ref_kind": entry["source_ref_kind"],
                "coverage_keys": list(entry["coverage_keys"]),
                "bucket_coverage_keys": list(entry["bucket_coverage_keys"]),
                "membership_coverage_keys": list(entry["membership_coverage_keys"]),
                "edge_coverage_keys": list(entry["edge_coverage_keys"]),
                "owner_coverage_keys": list(
                    entry.get("owner_coverage_keys", entry["coverage_keys"])
                ),
                "bucket_owner_coverage_keys": list(
                    entry.get("bucket_owner_coverage_keys", entry["bucket_coverage_keys"])
                ),
                "membership_owner_coverage_keys": list(
                    entry.get(
                        "membership_owner_coverage_keys",
                        entry["membership_coverage_keys"],
                    )
                ),
                "edge_owner_coverage_keys": list(
                    entry.get("edge_owner_coverage_keys", entry["edge_coverage_keys"])
                ),
                "bucket_coverage_count": len(entry["bucket_coverage_keys"]),
                "membership_coverage_count": len(entry["membership_coverage_keys"]),
                "edge_coverage_count": len(entry["edge_coverage_keys"]),
            }
            for entry in sorted(entries, key=lambda item: item["source_index_key"])
        ]
    }


def build_keeper_source_entry_typed_coverage_group_map_projection(
    groups: list[dict],
) -> dict:
    return {
        "groups_by_key": {group["group_key"]: group for group in groups}
    }


def build_keeper_typed_relation_group_coverage_projection(
    *,
    buckets: list[dict],
    memberships_by_key: dict[str, dict],
    edges: list[dict],
) -> dict:
    coverages = [
        {
            "coverage_key": make_keeper_typed_relation_group_coverage_key(
                coverage_kind="bucket",
                owner_key=bucket["bucket_key"],
            ),
            "coverage_kind": "bucket",
            "owner_key": bucket["bucket_key"],
            "typed_relation_group_keys": list(bucket["typed_relation_group_keys"]),
            "typed_relation_group_count": len(bucket["typed_relation_group_keys"]),
            "source_index_keys": list(bucket["source_index_keys"]),
            "relation_keys": list(bucket["relation_keys"]),
            "bucket_key": bucket["bucket_key"],
            "membership_key": None,
            "edge_key": None,
        }
        for bucket in buckets
    ]
    coverages.extend(
        {
            "coverage_key": make_keeper_typed_relation_group_coverage_key(
                coverage_kind="membership",
                owner_key=membership["membership_key"],
            ),
            "coverage_kind": "membership",
            "owner_key": membership["membership_key"],
            "typed_relation_group_keys": list(membership["typed_relation_group_keys"]),
            "typed_relation_group_count": len(membership["typed_relation_group_keys"]),
            "source_index_keys": list(membership["source_index_keys"]),
            "relation_keys": list(membership["relation_keys"]),
            "bucket_key": None,
            "membership_key": membership["membership_key"],
            "edge_key": None,
        }
        for membership in sorted(
            memberships_by_key.values(),
            key=lambda item: item["membership_key"],
        )
    )
    coverages.extend(
        {
            "coverage_key": make_keeper_typed_relation_group_coverage_key(
                coverage_kind="edge",
                owner_key=edge["edge_key"],
            ),
            "coverage_kind": "edge",
            "owner_key": edge["edge_key"],
            "typed_relation_group_keys": list(edge["typed_relation_group_keys"]),
            "typed_relation_group_count": len(edge["typed_relation_group_keys"]),
            "source_index_keys": list(edge["source_index_keys"]),
            "relation_keys": list(edge["relation_keys"]),
            "bucket_key": None,
            "membership_key": None,
            "edge_key": edge["edge_key"],
        }
        for edge in edges
    )
    coverages.sort(key=lambda item: (item["coverage_kind"], item["owner_key"]))
    return {"coverages": coverages}


def build_keeper_typed_relation_group_coverage_map(coverages: list[dict]) -> dict:
    return {coverage["coverage_key"]: coverage for coverage in coverages}


def build_keeper_typed_coverage_group_owner_coverage_projection(
    *,
    buckets: list[dict],
    memberships_by_key: dict[str, dict],
    edges: list[dict],
) -> dict:
    coverages = [
        {
            "coverage_key": make_keeper_typed_relation_group_coverage_key(
                coverage_kind="bucket",
                owner_key=bucket["bucket_key"],
            ),
            "owner_coverage_key": make_keeper_typed_relation_group_coverage_key(
                coverage_kind="bucket",
                owner_key=bucket["bucket_key"],
            ),
            "coverage_kind": "bucket",
            "owner_key": bucket["bucket_key"],
            "typed_coverage_group_keys": list(bucket["typed_coverage_group_keys"]),
            "typed_coverage_group_count": len(bucket["typed_coverage_group_keys"]),
            "source_index_keys": list(bucket["source_index_keys"]),
            "relation_keys": list(bucket["relation_keys"]),
            "typed_relation_group_keys": list(bucket["typed_relation_group_keys"]),
            "typed_relation_group_coverage_keys": list(
                bucket["typed_relation_group_coverage_keys"]
            ),
            "bucket_key": bucket["bucket_key"],
            "membership_key": None,
            "edge_key": None,
        }
        for bucket in buckets
    ]
    coverages.extend(
        {
            "coverage_key": make_keeper_typed_relation_group_coverage_key(
                coverage_kind="membership",
                owner_key=membership["membership_key"],
            ),
            "owner_coverage_key": make_keeper_typed_relation_group_coverage_key(
                coverage_kind="membership",
                owner_key=membership["membership_key"],
            ),
            "coverage_kind": "membership",
            "owner_key": membership["membership_key"],
            "typed_coverage_group_keys": list(membership["typed_coverage_group_keys"]),
            "typed_coverage_group_count": len(
                membership["typed_coverage_group_keys"]
            ),
            "source_index_keys": list(membership["source_index_keys"]),
            "relation_keys": list(membership["relation_keys"]),
            "typed_relation_group_keys": list(membership["typed_relation_group_keys"]),
            "typed_relation_group_coverage_keys": list(
                membership["typed_relation_group_coverage_keys"]
            ),
            "bucket_key": None,
            "membership_key": membership["membership_key"],
            "edge_key": None,
        }
        for membership in sorted(
            memberships_by_key.values(),
            key=lambda item: item["membership_key"],
        )
    )
    coverages.extend(
        {
            "coverage_key": make_keeper_typed_relation_group_coverage_key(
                coverage_kind="edge",
                owner_key=edge["edge_key"],
            ),
            "owner_coverage_key": make_keeper_typed_relation_group_coverage_key(
                coverage_kind="edge",
                owner_key=edge["edge_key"],
            ),
            "coverage_kind": "edge",
            "owner_key": edge["edge_key"],
            "typed_coverage_group_keys": list(edge["typed_coverage_group_keys"]),
            "typed_coverage_group_count": len(edge["typed_coverage_group_keys"]),
            "source_index_keys": list(edge["source_index_keys"]),
            "relation_keys": list(edge["relation_keys"]),
            "typed_relation_group_keys": list(edge["typed_relation_group_keys"]),
            "typed_relation_group_coverage_keys": list(
                edge["typed_relation_group_coverage_keys"]
            ),
            "bucket_key": None,
            "membership_key": None,
            "edge_key": edge["edge_key"],
        }
        for edge in edges
    )
    coverages.sort(key=lambda item: (item["coverage_kind"], item["owner_key"]))
    return {"coverages": coverages}


def build_keeper_typed_coverage_group_owner_coverage_map(
    coverages: list[dict],
) -> dict:
    return {coverage["owner_coverage_key"]: coverage for coverage in coverages}


def keeper_source_entry_coverage_refs_are_consistent(
    *,
    entries: list[dict],
    entries_by_source_index_key: dict[str, dict],
    entries_by_entry_key: dict[str, dict],
    typed_relation_groups_by_key: dict[str, dict],
    coverages_by_key: dict[str, dict],
    typed_coverage_groups: list[dict] | None = None,
    typed_coverage_group_map: dict | None = None,
    owner_coverages_by_key: dict[str, dict] | None = None,
) -> bool:
    typed_coverage_groups_by_source_index_key: dict[str, dict] = {}
    if typed_coverage_groups is not None:
        expected_typed_coverage_groups = (
            build_keeper_source_entry_typed_coverage_group_projection(entries)["groups"]
        )
        if typed_coverage_groups != expected_typed_coverage_groups:
            return False
        typed_coverage_groups_by_source_index_key = {
            group["source_index_key"]: group for group in typed_coverage_groups
        }
    if typed_coverage_group_map is not None:
        expected_typed_coverage_group_map = (
            build_keeper_source_entry_typed_coverage_group_map_projection(
                typed_coverage_groups
                if typed_coverage_groups is not None
                else build_keeper_source_entry_typed_coverage_group_projection(entries)[
                    "groups"
                ]
            )
        )
        if typed_coverage_group_map != expected_typed_coverage_group_map:
            return False
        typed_coverage_groups_by_source_index_key = (
            typed_coverage_group_map["groups_by_key"]
        )
    for entry in entries:
        source_index_key = entry["source_index_key"]
        entry_key = entry["entry_key"]
        typed_coverage_group_key = entry["typed_coverage_group_key"]
        if typed_coverage_group_key != source_index_key:
            return False
        if (
            entries_by_source_index_key[source_index_key]["typed_coverage_group_key"]
            != typed_coverage_group_key
        ):
            return False
        if (
            entries_by_entry_key[entry_key]["typed_coverage_group_key"]
            != typed_coverage_group_key
        ):
            return False
        for alias_field in (
            "coverage_keys",
            "bucket_coverage_keys",
            "membership_coverage_keys",
            "edge_coverage_keys",
            "owner_coverage_keys",
            "bucket_owner_coverage_keys",
            "membership_owner_coverage_keys",
            "edge_owner_coverage_keys",
        ):
            if (
                entries_by_source_index_key[source_index_key][alias_field]
                != entry[alias_field]
            ):
                return False
            if entries_by_entry_key[entry_key][alias_field] != entry[alias_field]:
                return False
        typed_relation_group_key = entry["typed_relation_group_key"]
        typed_coverage_group = typed_coverage_groups_by_source_index_key.get(
            typed_coverage_group_key
        )
        if typed_coverage_groups is not None and typed_coverage_group is None:
            return False
        typed_relation_group = typed_relation_groups_by_key.get(
            typed_relation_group_key
        )
        if typed_relation_group is None:
            return False
        if typed_relation_group["coverage_keys"] != entry["coverage_keys"]:
            return False
        for alias_field in (
            "bucket_coverage_keys",
            "membership_coverage_keys",
            "edge_coverage_keys",
        ):
            if typed_relation_group[alias_field] != entry[alias_field]:
                return False
            if (
                typed_coverage_group is not None
                and typed_coverage_group[alias_field] != entry[alias_field]
            ):
                return False
        if typed_coverage_group is not None:
            for field_name in (
                "source_index_key",
                "typed_relation_group_key",
                "source_ref_id",
                "source_ref_kind",
                "coverage_keys",
            ):
                if typed_coverage_group[field_name] != entry[field_name]:
                    return False
            if typed_coverage_group["group_key"] != typed_coverage_group_key:
                return False
            if typed_coverage_group["group_key"] != source_index_key:
                return False
            if typed_coverage_group["owner_coverage_keys"] != entry["owner_coverage_keys"]:
                return False
            for alias_field in (
                "bucket_owner_coverage_keys",
                "membership_owner_coverage_keys",
                "edge_owner_coverage_keys",
            ):
                if typed_coverage_group[alias_field] != entry[alias_field]:
                    return False
            if (
                typed_coverage_group["bucket_coverage_count"]
                != len(entry["bucket_coverage_keys"])
            ):
                return False
            if (
                typed_coverage_group["membership_coverage_count"]
                != len(entry["membership_coverage_keys"])
            ):
                return False
            if (
                typed_coverage_group["edge_coverage_count"]
                != len(entry["edge_coverage_keys"])
            ):
                return False
        expected_coverage_keys = build_keeper_source_entry_coverage_keys(
            bucket_keys=entry["bucket_keys"],
            membership_keys=entry["membership_keys"],
            edge_keys=entry["edge_keys"],
        )
        if expected_coverage_keys != entry["coverage_keys"]:
            return False
        expected_typed_coverage_key_aliases = (
            build_keeper_source_entry_typed_coverage_key_aliases(
                bucket_keys=entry["bucket_keys"],
                membership_keys=entry["membership_keys"],
                edge_keys=entry["edge_keys"],
            )
        )
        for alias_field, coverage_kind in (
            ("bucket_coverage_keys", "bucket"),
            ("membership_coverage_keys", "membership"),
            ("edge_coverage_keys", "edge"),
        ):
            if expected_typed_coverage_key_aliases[alias_field] != entry[alias_field]:
                return False
            for coverage_key in entry[alias_field]:
                coverage = coverages_by_key.get(coverage_key)
                if coverage is None:
                    return False
                if coverage["coverage_kind"] != coverage_kind:
                    return False
                if typed_relation_group_key not in coverage["typed_relation_group_keys"]:
                    return False
        if (
            sorted(
                [
                    *entry["bucket_coverage_keys"],
                    *entry["membership_coverage_keys"],
                    *entry["edge_coverage_keys"],
                ]
            )
            != entry["coverage_keys"]
        ):
            return False
        for coverage_key in entry["coverage_keys"]:
            coverage = coverages_by_key.get(coverage_key)
            if coverage is None:
                return False
            if typed_relation_group_key not in coverage["typed_relation_group_keys"]:
                return False
        if owner_coverages_by_key is not None:
            for owner_coverage_key in entry["owner_coverage_keys"]:
                owner_coverage = owner_coverages_by_key.get(owner_coverage_key)
                if owner_coverage is None:
                    return False
                if (
                    typed_coverage_group_key
                    not in owner_coverage["typed_coverage_group_keys"]
                ):
                    return False
            for coverage_kind, alias_field in (
                ("bucket", "bucket_owner_coverage_keys"),
                ("membership", "membership_owner_coverage_keys"),
                ("edge", "edge_owner_coverage_keys"),
            ):
                for owner_coverage_key in entry[alias_field]:
                    owner_coverage = owner_coverages_by_key.get(owner_coverage_key)
                    if owner_coverage is None:
                        return False
                    if owner_coverage["coverage_kind"] != coverage_kind:
                        return False
                    if (
                        typed_coverage_group_key
                        not in owner_coverage["typed_coverage_group_keys"]
                    ):
                        return False
        if (
            sorted(
                [
                    *entry["bucket_owner_coverage_keys"],
                    *entry["membership_owner_coverage_keys"],
                    *entry["edge_owner_coverage_keys"],
                ]
            )
            != entry["owner_coverage_keys"]
        ):
            return False
    return True


def keeper_typed_coverage_group_owner_coverages_are_consistent(
    *,
    owner_coverages: list[dict],
    owner_coverage_map: dict[str, dict] | None = None,
    typed_coverage_groups_by_key: dict[str, dict],
    buckets_by_key: dict[str, dict],
    memberships_by_key: dict[str, dict],
    edges_by_key: dict[str, dict],
) -> bool:
    owner_maps = {
        "bucket": (buckets_by_key, "bucket_key"),
        "membership": (memberships_by_key, "membership_key"),
        "edge": (edges_by_key, "edge_key"),
    }
    expected_count = len(buckets_by_key) + len(memberships_by_key) + len(edges_by_key)
    if len(owner_coverages) != expected_count:
        return False

    expected_by_key = {
        coverage["owner_coverage_key"]: coverage for coverage in owner_coverages
    }
    if owner_coverage_map is not None and owner_coverage_map != expected_by_key:
        return False

    seen: set[tuple[str, str]] = set()
    seen_keys: set[str] = set()
    expected_owner_coverage_keys_by_group_key: dict[str, set[str]] = {}
    expected_bucket_owner_coverage_keys_by_group_key: dict[str, set[str]] = {}
    expected_membership_owner_coverage_keys_by_group_key: dict[str, set[str]] = {}
    expected_edge_owner_coverage_keys_by_group_key: dict[str, set[str]] = {}
    for coverage in owner_coverages:
        coverage_kind = coverage["coverage_kind"]
        owner_key = coverage["owner_key"]
        coverage_key = coverage["coverage_key"]
        owner_coverage_key = coverage["owner_coverage_key"]
        owner_map, owner_field = owner_maps[coverage_kind]
        owner = owner_map.get(owner_key)
        if owner is None:
            return False
        if owner_coverage_key != coverage_key:
            return False
        if owner_coverage_key in seen_keys:
            return False
        seen_keys.add(owner_coverage_key)
        if coverage_key != make_keeper_typed_relation_group_coverage_key(
            coverage_kind=coverage_kind,
            owner_key=owner_key,
        ):
            return False
        if (coverage_kind, owner_key) in seen:
            return False
        seen.add((coverage_kind, owner_key))
        if coverage[owner_field] != owner_key:
            return False
        if coverage["typed_coverage_group_keys"] != owner["typed_coverage_group_keys"]:
            return False
        if owner["typed_coverage_group_owner_coverage_keys"] != [owner_coverage_key]:
            return False
        if owner_coverage_map is not None:
            for owner_backref_key in owner["typed_coverage_group_owner_coverage_keys"]:
                if owner_backref_key not in owner_coverage_map:
                    return False
                if owner_coverage_map[owner_backref_key] != coverage:
                    return False
        if (
            coverage["typed_coverage_group_count"]
            != len(owner["typed_coverage_group_keys"])
        ):
            return False
        for field_name in (
            "source_index_keys",
            "relation_keys",
            "typed_relation_group_keys",
            "typed_relation_group_coverage_keys",
        ):
            if coverage[field_name] != owner[field_name]:
                return False
        expected_group_keys = build_keeper_typed_coverage_group_keys(
            source_index_keys=owner["source_index_keys"]
        )
        if coverage["typed_coverage_group_keys"] != expected_group_keys:
            return False
        for group_key in coverage["typed_coverage_group_keys"]:
            group = typed_coverage_groups_by_key.get(group_key)
            if group is None:
                return False
            if group["group_key"] != group_key:
                return False
            if group["source_index_key"] not in owner["source_index_keys"]:
                return False
            if owner_coverage_key not in group["owner_coverage_keys"]:
                return False
            expected_owner_coverage_keys_by_group_key.setdefault(group_key, set()).add(
                owner_coverage_key
            )
            alias_field = f"{coverage_kind}_owner_coverage_keys"
            if owner_coverage_key not in group[alias_field]:
                return False
            if coverage_kind == "bucket":
                expected_bucket_owner_coverage_keys_by_group_key.setdefault(
                    group_key,
                    set(),
                ).add(owner_coverage_key)
            elif coverage_kind == "membership":
                expected_membership_owner_coverage_keys_by_group_key.setdefault(
                    group_key,
                    set(),
                ).add(owner_coverage_key)
            elif coverage_kind == "edge":
                expected_edge_owner_coverage_keys_by_group_key.setdefault(
                    group_key,
                    set(),
                ).add(owner_coverage_key)
    for group_key, group in typed_coverage_groups_by_key.items():
        expected_owner_coverage_keys = sorted(
            expected_owner_coverage_keys_by_group_key.get(group_key, set())
        )
        if group["owner_coverage_keys"] != expected_owner_coverage_keys:
            return False
        expected_bucket_owner_coverage_keys = sorted(
            expected_bucket_owner_coverage_keys_by_group_key.get(group_key, set())
        )
        if group["bucket_owner_coverage_keys"] != expected_bucket_owner_coverage_keys:
            return False
        expected_membership_owner_coverage_keys = sorted(
            expected_membership_owner_coverage_keys_by_group_key.get(group_key, set())
        )
        if (
            group["membership_owner_coverage_keys"]
            != expected_membership_owner_coverage_keys
        ):
            return False
        expected_edge_owner_coverage_keys = sorted(
            expected_edge_owner_coverage_keys_by_group_key.get(group_key, set())
        )
        if group["edge_owner_coverage_keys"] != expected_edge_owner_coverage_keys:
            return False
        if (
            sorted(
                [
                    *group["bucket_owner_coverage_keys"],
                    *group["membership_owner_coverage_keys"],
                    *group["edge_owner_coverage_keys"],
                ]
            )
            != group["owner_coverage_keys"]
        ):
            return False
        if owner_coverage_map is not None:
            for coverage_kind, alias_field in (
                ("bucket", "bucket_owner_coverage_keys"),
                ("membership", "membership_owner_coverage_keys"),
                ("edge", "edge_owner_coverage_keys"),
            ):
                for owner_coverage_key in group[alias_field]:
                    owner_coverage = owner_coverage_map.get(owner_coverage_key)
                    if owner_coverage is None:
                        return False
                    if owner_coverage["coverage_kind"] != coverage_kind:
                        return False
                    if group_key not in owner_coverage["typed_coverage_group_keys"]:
                        return False
    return True


def keeper_typed_relation_group_coverage_owner_refs_are_consistent(
    *,
    coverages_by_key: dict[str, dict],
    typed_relation_groups_by_key: dict[str, dict],
    buckets_by_key: dict[str, dict],
    memberships_by_key: dict[str, dict],
    edges_by_key: dict[str, dict],
    typed_coverage_groups_by_key: dict[str, dict] | None = None,
) -> bool:
    owner_maps = {
        "bucket": (buckets_by_key, "bucket_key"),
        "membership": (memberships_by_key, "membership_key"),
        "edge": (edges_by_key, "edge_key"),
    }
    for coverage_key, coverage in coverages_by_key.items():
        coverage_kind = coverage["coverage_kind"]
        owner_key = coverage["owner_key"]
        owner_map, owner_field = owner_maps[coverage_kind]
        owner = owner_map.get(owner_key)
        if owner is None:
            return False
        if coverage_key != coverage["coverage_key"]:
            return False
        if coverage_key != make_keeper_typed_relation_group_coverage_key(
            coverage_kind=coverage_kind,
            owner_key=owner_key,
        ):
            return False
        if coverage[owner_field] != owner_key:
            return False
        if owner["typed_relation_group_coverage_keys"] != [coverage_key]:
            return False
        expected_typed_coverage_group_keys = build_keeper_typed_coverage_group_keys(
            source_index_keys=owner["source_index_keys"]
        )
        if owner["typed_coverage_group_keys"] != expected_typed_coverage_group_keys:
            return False
        if typed_coverage_groups_by_key is not None:
            for group_key in owner["typed_coverage_group_keys"]:
                typed_coverage_group = typed_coverage_groups_by_key.get(group_key)
                if typed_coverage_group is None:
                    return False
                if typed_coverage_group["group_key"] != group_key:
                    return False
                if typed_coverage_group["source_index_key"] not in owner["source_index_keys"]:
                    return False
        if any(
            key not in typed_relation_groups_by_key
            for key in coverage["typed_relation_group_keys"]
        ):
            return False
        for group_key in coverage["typed_relation_group_keys"]:
            group = typed_relation_groups_by_key[group_key]
            if coverage_key not in group["coverage_keys"]:
                return False
            alias_field = f"{coverage_kind}_coverage_keys"
            if coverage_key not in group[alias_field]:
                return False
        for field_name in (
            "typed_relation_group_keys",
            "source_index_keys",
            "relation_keys",
        ):
            if coverage[field_name] != owner[field_name]:
                return False
    expected_coverage_keys_by_group_key: dict[str, list[str]] = {
        group_key: build_keeper_typed_relation_group_row_coverage_keys(
            group_key=group_key,
            coverages_by_key=coverages_by_key,
        )
        for group_key in typed_relation_groups_by_key
    }
    expected_bucket_coverage_keys_by_group_key: dict[str, list[str]] = {
        group_key: build_keeper_typed_relation_group_row_coverage_keys(
            group_key=group_key,
            coverages_by_key=coverages_by_key,
            coverage_kind="bucket",
        )
        for group_key in typed_relation_groups_by_key
    }
    expected_membership_coverage_keys_by_group_key: dict[str, list[str]] = {
        group_key: build_keeper_typed_relation_group_row_coverage_keys(
            group_key=group_key,
            coverages_by_key=coverages_by_key,
            coverage_kind="membership",
        )
        for group_key in typed_relation_groups_by_key
    }
    expected_edge_coverage_keys_by_group_key: dict[str, list[str]] = {
        group_key: build_keeper_typed_relation_group_row_coverage_keys(
            group_key=group_key,
            coverages_by_key=coverages_by_key,
            coverage_kind="edge",
        )
        for group_key in typed_relation_groups_by_key
    }
    for group_key, group in typed_relation_groups_by_key.items():
        if group["coverage_keys"] != expected_coverage_keys_by_group_key[group_key]:
            return False
        if (
            group["bucket_coverage_keys"]
            != expected_bucket_coverage_keys_by_group_key[group_key]
        ):
            return False
        if (
            group["membership_coverage_keys"]
            != expected_membership_coverage_keys_by_group_key[group_key]
        ):
            return False
        if (
            group["edge_coverage_keys"]
            != expected_edge_coverage_keys_by_group_key[group_key]
        ):
            return False
        if (
            sorted(
                [
                    *group["bucket_coverage_keys"],
                    *group["membership_coverage_keys"],
                    *group["edge_coverage_keys"],
                ]
            )
            != group["coverage_keys"]
        ):
            return False
        if any(
            coverage_key not in coverages_by_key
            for coverage_key in group["coverage_keys"]
        ):
            return False
        if any(
            group_key not in coverages_by_key[coverage_key]["typed_relation_group_keys"]
            for coverage_key in group["coverage_keys"]
        ):
            return False
        for coverage_kind, alias_field in (
            ("bucket", "bucket_coverage_keys"),
            ("membership", "membership_coverage_keys"),
            ("edge", "edge_coverage_keys"),
        ):
            if any(
                coverages_by_key[coverage_key]["coverage_kind"] != coverage_kind
                for coverage_key in group[alias_field]
            ):
                return False
    return True


def build_keeper_owning_entity_membership_map(entries: list[dict]) -> dict:
    bucket_keys_by_entry_key: dict[str, str] = {}
    for entry in entries:
        bucket_key = make_keeper_source_bucket_key(
            source_ref_id=entry["source_ref_id"],
            source_ref_kind=entry["source_ref_kind"],
        )
        bucket_keys_by_entry_key[entry["entry_key"]] = bucket_key

    grouped: dict[str, list[dict]] = {}
    for entry in entries:
        membership_key = make_keeper_owning_entity_membership_key(
            owning_layer=entry["owning_layer"],
            owning_entity_id=entry["owning_entity_id"],
        )
        grouped.setdefault(membership_key, []).append(entry)

    memberships_by_key: dict[str, dict] = {}
    for membership_key, group_entries in sorted(grouped.items()):
        first = group_entries[0]
        memberships_by_key[membership_key] = {
            "membership_key": membership_key,
            "owning_layer": first["owning_layer"],
            "owning_entity_id": first["owning_entity_id"],
            "entry_keys": sorted(entry["entry_key"] for entry in group_entries),
            "source_index_keys": sorted(entry["source_index_key"] for entry in group_entries),
            "relation_keys": build_keeper_relation_keys(
                source_index_keys=sorted(
                    entry["source_index_key"] for entry in group_entries
                ),
                relation_kind="membership",
                related_key=membership_key,
            ),
            "typed_relation_group_keys": build_keeper_typed_relation_group_keys(
                source_index_keys=sorted(
                    entry.get("typed_relation_group_key", entry["source_index_key"])
                    for entry in group_entries
                )
            ),
            "typed_coverage_group_keys": build_keeper_typed_coverage_group_keys(
                source_index_keys=sorted(
                    entry.get("typed_coverage_group_key", entry["source_index_key"])
                    for entry in group_entries
                )
            ),
            "typed_coverage_group_owner_coverage_keys": (
                build_keeper_typed_coverage_group_owner_coverage_keys(
                    coverage_kind="membership",
                    owner_key=membership_key,
                )
            ),
            "typed_relation_group_coverage_keys": (
                build_keeper_typed_relation_group_coverage_keys(
                    coverage_kind="membership",
                    owner_key=membership_key,
                )
            ),
            "entry_count": len(group_entries),
            "source_ref_ids": sorted({entry["source_ref_id"] for entry in group_entries}),
            "source_ref_kinds": sorted({entry["source_ref_kind"] for entry in group_entries}),
            "applied_action_ids": sorted(
                {
                    entry["applied_by_action_id"]
                    for entry in group_entries
                    if entry["applied_by_action_id"] is not None
                }
            ),
            "applied_versions": sorted(
                {
                    entry["applied_at_version"]
                    for entry in group_entries
                    if entry["applied_at_version"] is not None
                }
            ),
            "source_bucket_keys": sorted(
                {bucket_keys_by_entry_key[entry["entry_key"]] for entry in group_entries}
            ),
        }

    return {"memberships_by_key": memberships_by_key}


def build_keeper_owning_entity_membership_lookup_map(entries: list[dict]) -> dict:
    return build_keeper_owning_entity_membership_map(entries)


def build_keeper_source_entity_edge_projection(
    *,
    buckets: list[dict],
    memberships_by_key: dict[str, dict],
    entries_by_key: dict[str, dict],
) -> dict:
    edges: list[dict] = []
    for bucket in buckets:
        bucket_entry_keys = set(bucket["flat_entry_keys"])
        for membership_key in bucket["owning_entity_membership_keys"]:
            membership = memberships_by_key[membership_key]
            shared_entry_keys = sorted(bucket_entry_keys.intersection(membership["entry_keys"]))
            shared_entries = [
                entries_by_key[entry_key]
                for entry_key in shared_entry_keys
                if entry_key in entries_by_key
            ]
            if not shared_entries:
                continue
            edge_key = "=>".join([bucket["bucket_key"], membership_key])
            source_index_keys = sorted(entry["source_index_key"] for entry in shared_entries)
            edges.append(
                {
                    "edge_key": edge_key,
                    "bucket_key": bucket["bucket_key"],
                    "membership_key": membership_key,
                    "source_ref_id": bucket["source_ref_id"],
                    "source_ref_kind": bucket["source_ref_kind"],
                    "owning_layer": membership["owning_layer"],
                    "owning_entity_id": membership["owning_entity_id"],
                    "entry_keys": shared_entry_keys,
                    "source_index_keys": source_index_keys,
                    "relation_keys": build_keeper_relation_keys(
                        source_index_keys=source_index_keys,
                        relation_kind="edge",
                        related_key=edge_key,
                    ),
                    "typed_relation_group_keys": build_keeper_typed_relation_group_keys(
                        source_index_keys=sorted(
                            entry.get(
                                "typed_relation_group_key",
                                entry["source_index_key"],
                            )
                            for entry in shared_entries
                        )
                    ),
                    "typed_coverage_group_keys": build_keeper_typed_coverage_group_keys(
                        source_index_keys=sorted(
                            entry.get(
                                "typed_coverage_group_key",
                                entry["source_index_key"],
                            )
                            for entry in shared_entries
                        )
                    ),
                    "typed_coverage_group_owner_coverage_keys": (
                        build_keeper_typed_coverage_group_owner_coverage_keys(
                            coverage_kind="edge",
                            owner_key=edge_key,
                        )
                    ),
                    "typed_relation_group_coverage_keys": (
                        build_keeper_typed_relation_group_coverage_keys(
                            coverage_kind="edge",
                            owner_key=edge_key,
                        )
                    ),
                    "entry_count": len(shared_entry_keys),
                    "applied_action_ids": sorted(
                        {
                            entry["applied_by_action_id"]
                            for entry in shared_entries
                            if entry["applied_by_action_id"] is not None
                        }
                    ),
                    "applied_versions": sorted(
                        {
                            entry["applied_at_version"]
                            for entry in shared_entries
                            if entry["applied_at_version"] is not None
                        }
                    ),
                }
            )

    edges.sort(key=lambda item: (item["bucket_key"], item["membership_key"]))
    return {"edges": edges}


def build_keeper_source_entity_edge_map(edges: list[dict]) -> dict:
    return {edge["edge_key"]: edge for edge in edges}


def make_keeper_source_entry_relation_key(
    *,
    source_index_key: str,
    relation_kind: str,
    related_key: str,
) -> str:
    return "=>".join([source_index_key, relation_kind, related_key])


def build_keeper_typed_relation_target_aliases(
    *,
    relation_kind: str,
    related_key: str,
) -> tuple[str | None, str | None, str | None]:
    if relation_kind == "bucket":
        return related_key, None, None
    if relation_kind == "membership":
        return None, related_key, None
    if relation_kind == "edge":
        return None, None, related_key
    return None, None, None


def build_keeper_source_entry_relation_projection(entries: list[dict]) -> dict:
    relations: list[dict] = []
    seen_relations: set[tuple[str, str, str]] = set()

    def _append_relations(*, entry: dict, relation_kind: str, related_keys: list[str]) -> None:
        for related_key in related_keys:
            bucket_key, membership_key, edge_key = build_keeper_typed_relation_target_aliases(
                relation_kind=relation_kind,
                related_key=related_key,
            )
            dedupe_key = (entry["source_index_key"], relation_kind, related_key)
            if dedupe_key in seen_relations:
                continue
            seen_relations.add(dedupe_key)
            relations.append(
                {
                    "relation_key": make_keeper_source_entry_relation_key(
                        source_index_key=entry["source_index_key"],
                        relation_kind=relation_kind,
                        related_key=related_key,
                    ),
                    "source_index_key": entry["source_index_key"],
                    "typed_relation_group_key": entry.get(
                        "typed_relation_group_key",
                        entry["source_index_key"],
                    ),
                    "typed_coverage_group_key": entry.get(
                        "typed_coverage_group_key",
                        entry["source_index_key"],
                    ),
                    "relation_kind": relation_kind,
                    "related_key": related_key,
                    "bucket_key": bucket_key,
                    "membership_key": membership_key,
                    "edge_key": edge_key,
                    "source_ref_id": entry["source_ref_id"],
                    "source_ref_kind": entry["source_ref_kind"],
                    "owning_layer": entry["owning_layer"],
                    "owning_entity_id": entry["owning_entity_id"],
                }
            )

    for entry in entries:
        _append_relations(
            entry=entry,
            relation_kind="bucket",
            related_keys=entry["bucket_keys"],
        )
        _append_relations(
            entry=entry,
            relation_kind="membership",
            related_keys=entry["membership_keys"],
        )
        _append_relations(
            entry=entry,
            relation_kind="edge",
            related_keys=entry["edge_keys"],
        )

    relations.sort(
        key=lambda item: (
            item["source_index_key"],
            item["relation_kind"],
            item["related_key"],
        )
    )
    return {"relations": relations}


def build_keeper_source_entry_relation_map(relations: list[dict]) -> dict:
    return {relation["relation_key"]: relation for relation in relations}
