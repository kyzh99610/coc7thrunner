from __future__ import annotations

from coc_runner.domain.investigator_notebook import draft_context_version_drift

from coc_runner.domain.canonical_state import (
    CanonicalBeatStatus,
    CanonicalBeatOwnedFallbackProjection,
    CanonicalBeatProjection,
    CanonicalClueProjection,
    CanonicalKeeperConsequenceSourceBucketEntry,
    CanonicalKeeperConsequenceSourceBucketMapProjection,
    CanonicalKeeperConsequenceSourceBucketProjection,
    CanonicalKeeperConsequenceSourceEntityEdge,
    CanonicalKeeperConsequenceSourceEntityEdgeMapProjection,
    CanonicalKeeperConsequenceSourceEntityEdgeProjection,
    CanonicalKeeperConsequenceSourceEntryRelation,
    CanonicalKeeperConsequenceSourceEntryRelationKind,
    CanonicalKeeperConsequenceSourceEntryRelationMapProjection,
    CanonicalKeeperConsequenceSourceEntryRelationProjection,
    CanonicalKeeperConsequenceSourceEntryTypedCoverageGroup,
    CanonicalKeeperConsequenceSourceEntryTypedCoverageGroupMapProjection,
    CanonicalKeeperConsequenceSourceEntryTypedCoverageGroupProjection,
    CanonicalKeeperConsequenceSourceEntryTypedRelationGroup,
    CanonicalKeeperConsequenceSourceEntryTypedRelationGroupMapProjection,
    CanonicalKeeperConsequenceSourceEntryTypedRelationGroupProjection,
    CanonicalKeeperConsequenceSourceEntryMapProjection,
    CanonicalKeeperConsequenceSourceIndexEntry,
    CanonicalKeeperConsequenceSourceIndexMapProjection,
    CanonicalKeeperConsequenceSourceIndexProjection,
    CanonicalKeeperConsequenceSourceOwningLayer,
    CanonicalKeeperOperatorTurnSnapshot,
    CanonicalKeeperOwningEntityConsequenceMembershipEntry,
    CanonicalKeeperOwningEntityConsequenceMembershipMapProjection,
    CanonicalKeeperOwningEntityConsequenceMembershipProjection,
    CanonicalKeeperConsequenceTypedCoverageGroupOwnerCoverage,
    CanonicalKeeperConsequenceTypedCoverageGroupOwnerCoverageMapProjection,
    CanonicalKeeperConsequenceTypedCoverageGroupOwnerCoverageProjection,
    CanonicalKeeperConsequenceTypedRelationGroupCoverage,
    CanonicalKeeperConsequenceTypedRelationGroupCoverageKind,
    CanonicalKeeperConsequenceTypedRelationGroupCoverageMapProjection,
    CanonicalKeeperConsequenceTypedRelationGroupCoverageProjection,
    CanonicalNpcProjection,
    CanonicalObjectiveStatus,
    CanonicalObjectiveProjection,
    CanonicalSceneGateProjection,
    CanonicalSceneGateSource,
    CanonicalSceneGateOwnedResidualProjection,
    CanonicalSceneProjection,
    CanonicalUnresolvedSourceRef,
    CanonicalUnresolvedSourceRefKind,
    CanonicalUnresolvedSourceRefOwnershipStatus,
    CanonicalUnresolvedSourceRefVisibilityHint,
    CanonicalUnresolvedResidualProjection,
    CanonicalWorldProjection,
    CanonicalWorldState,
)
from coc_runner.domain.models import (
    InvestigatorView,
    ReviewStatus,
    RiskLevel,
    SessionState,
    ViewerRole,
    VisibilityScope,
)
from coc_runner.domain.scenario_runtime import is_npc_known_to_investigator
from coc_runner.domain.scenario_beat_outcome import requires_keeper_outcome
from coc_runner.domain.secrets import (
    filter_session_for_viewer,
    is_visible_to_viewer,
    project_current_scene_for_viewer,
)


class SessionProjectionService:
    def _build_keeper_consequence_source_entity_edge_key(
        self,
        *,
        bucket_key: str,
        membership_key: str,
    ) -> str:
        return "=>".join([bucket_key, membership_key])

    def _build_keeper_consequence_source_bucket_key(
        self,
        *,
        source_ref_id: str,
        source_ref_kind: CanonicalUnresolvedSourceRefKind,
    ) -> str:
        return "|".join([source_ref_id, source_ref_kind.value])

    def _build_keeper_owning_entity_membership_key(
        self,
        *,
        owning_layer: CanonicalKeeperConsequenceSourceOwningLayer,
        owning_entity_id: str,
    ) -> str:
        return "|".join([owning_layer.value, owning_entity_id])

    def _build_keeper_consequence_source_entry_relation_key(
        self,
        *,
        source_index_key: str,
        relation_kind: CanonicalKeeperConsequenceSourceEntryRelationKind,
        related_key: str,
    ) -> str:
        return "=>".join([source_index_key, relation_kind.value, related_key])

    def _build_keeper_consequence_source_entry_typed_relation_group_key(
        self,
        *,
        source_index_key: str,
    ) -> str:
        return source_index_key

    def _build_keeper_consequence_typed_relation_group_coverage_key(
        self,
        *,
        coverage_kind: CanonicalKeeperConsequenceTypedRelationGroupCoverageKind,
        owner_key: str,
    ) -> str:
        return "=>".join([coverage_kind.value, owner_key])

    def _build_keeper_consequence_source_entry_relation_target_aliases(
        self,
        *,
        relation_kind: CanonicalKeeperConsequenceSourceEntryRelationKind,
        related_key: str,
    ) -> tuple[str | None, str | None, str | None]:
        if relation_kind == CanonicalKeeperConsequenceSourceEntryRelationKind.BUCKET:
            return related_key, None, None
        if relation_kind == CanonicalKeeperConsequenceSourceEntryRelationKind.MEMBERSHIP:
            return None, related_key, None
        if relation_kind == CanonicalKeeperConsequenceSourceEntryRelationKind.EDGE:
            return None, None, related_key
        return None, None, None

    def _build_keeper_consequence_source_entry_key(
        self,
        *,
        owning_layer: CanonicalKeeperConsequenceSourceOwningLayer,
        owning_entity_id: str,
        source_ref: CanonicalUnresolvedSourceRef,
        applied_by_action_id: str | None,
        applied_at_version: int | None,
    ) -> str:
        return "|".join(
            [
                owning_layer.value,
                owning_entity_id,
                source_ref.source_ref_id,
                source_ref.source_ref_kind.value,
                source_ref.source_ref_origin.value,
                source_ref.target_kind.value,
                source_ref.ownership_status.value,
                source_ref.visibility_hint.value,
                applied_by_action_id or "-",
                str(applied_at_version or 0),
            ]
        )

    def _build_keeper_consequence_source_index_key(
        self,
        *,
        owning_layer: CanonicalKeeperConsequenceSourceOwningLayer,
        owning_entity_id: str,
        source_ref: CanonicalUnresolvedSourceRef,
        applied_by_action_id: str | None,
        applied_at_version: int | None,
    ) -> str:
        return self._build_keeper_consequence_source_entry_key(
            owning_layer=owning_layer,
            owning_entity_id=owning_entity_id,
            source_ref=source_ref,
            applied_by_action_id=applied_by_action_id,
            applied_at_version=applied_at_version,
        )

    def build_view(
        self,
        *,
        session: SessionState,
        viewer_id: str | None,
        viewer_role: ViewerRole,
    ) -> InvestigatorView:
        base_view = filter_session_for_viewer(
            session,
            viewer_id=viewer_id,
            viewer_role=viewer_role,
        )
        canonical_projection = self.build_canonical_projection(
            session=session,
            viewer_id=viewer_id,
            viewer_role=viewer_role,
        )
        return base_view.model_copy(update={"canonical_projection": canonical_projection})

    def _sorted_unique_strings(self, values: list[str]) -> list[str]:
        return sorted({value for value in values if value})

    def _build_keeper_operator_turn_snapshot(
        self,
        *,
        session: SessionState,
        canonical_state: CanonicalWorldState,
        active_scene_title: str | None,
        beat_projections: list[CanonicalBeatProjection],
        objective_projections: list[CanonicalObjectiveProjection],
        unresolved_residual_projections: list[CanonicalUnresolvedResidualProjection],
        keeper_consequence_source_index: CanonicalKeeperConsequenceSourceIndexProjection
        | None,
        keeper_consequence_source_entry_relations: (
            CanonicalKeeperConsequenceSourceEntryRelationProjection | None
        ),
        keeper_consequence_typed_relation_group_coverages: (
            CanonicalKeeperConsequenceTypedRelationGroupCoverageProjection | None
        ),
        keeper_consequence_typed_coverage_group_owner_coverages: (
            CanonicalKeeperConsequenceTypedCoverageGroupOwnerCoverageProjection | None
        ),
    ) -> CanonicalKeeperOperatorTurnSnapshot:
        active_beat_title = next(
            (
                beat.title
                for beat in beat_projections
                if beat.beat_id == canonical_state.active_beat_id
            ),
            None,
        )
        open_objective_statuses = {
            CanonicalObjectiveStatus.AVAILABLE,
            CanonicalObjectiveStatus.ACTIVE,
        }
        current_objective_ids = self._sorted_unique_strings(
            [
                objective.objective_id
                for objective in objective_projections
                if objective.status in open_objective_statuses
            ]
        )
        source_entries = (
            keeper_consequence_source_index.entries
            if keeper_consequence_source_index is not None
            else []
        )
        unresolved_source_statuses = {
            CanonicalUnresolvedSourceRefOwnershipStatus.UNRESOLVED,
            CanonicalUnresolvedSourceRefOwnershipStatus.SHARED_UNRESOLVED,
        }
        keeper_only_visibility_hints = {
            CanonicalUnresolvedSourceRefVisibilityHint.TARGET_HIDDEN,
            CanonicalUnresolvedSourceRefVisibilityHint.TARGET_MIXED,
            CanonicalUnresolvedSourceRefVisibilityHint.TARGET_UNKNOWN,
        }
        unresolved_source_keys = [
            entry.source_index_key
            for entry in source_entries
            if entry.ownership_status in unresolved_source_statuses
        ]
        top_unresolved_consequence_keys = self._sorted_unique_strings(
            [
                *[residual.unresolved_id for residual in unresolved_residual_projections],
                *unresolved_source_keys,
            ]
        )[:5]
        hidden_or_keeper_only_consequence_count = sum(
            entry.visibility_hint in keeper_only_visibility_hints for entry in source_entries
        ) + sum(
            objective.status == CanonicalObjectiveStatus.HIDDEN
            for objective in objective_projections
        )

        pending_drafts = [
            draft
            for draft in session.draft_actions
            if draft.review_status == ReviewStatus.PENDING
        ]
        rejected_or_regenerate_count = sum(
            draft.review_status in {ReviewStatus.REJECTED, ReviewStatus.REGENERATED}
            for draft in session.draft_actions
        )
        needs_explicit_approval_count = sum(
            draft.review_status == ReviewStatus.PENDING
            and (
                draft.requires_explicit_approval
                or draft.risk_level in {RiskLevel.HIGH, RiskLevel.CRITICAL}
            )
            for draft in session.draft_actions
        )
        stale_draft_count = sum(
            draft.review_status == ReviewStatus.PENDING
            and draft_context_version_drift(session, draft.created_at_version) > 2
            for draft in session.draft_actions
        )
        latest_pending_draft_ids = [
            draft.draft_id
            for draft in sorted(
                pending_drafts,
                key=lambda item: (item.created_at, item.draft_id),
                reverse=True,
            )[:5]
        ]

        relation_rows = (
            keeper_consequence_source_entry_relations.relations
            if keeper_consequence_source_entry_relations is not None
            else []
        )
        typed_relation_group_coverages = (
            keeper_consequence_typed_relation_group_coverages.coverages
            if keeper_consequence_typed_relation_group_coverages is not None
            else []
        )
        owner_coverages = (
            keeper_consequence_typed_coverage_group_owner_coverages.coverages
            if keeper_consequence_typed_coverage_group_owner_coverages is not None
            else []
        )
        coverage_owner_kinds_present = self._sorted_unique_strings(
            [
                *[
                    coverage.coverage_kind.value
                    for coverage in typed_relation_group_coverages
                ],
                *[coverage.coverage_kind.value for coverage in owner_coverages],
            ]
        )
        coverage_keys = self._sorted_unique_strings(
            [
                *[coverage.coverage_key for coverage in typed_relation_group_coverages],
                *[coverage.owner_coverage_key for coverage in owner_coverages],
            ]
        )
        recent_events = session.timeline[-5:]
        audit_versions = [entry.session_version for entry in session.audit_log]
        rollback_target_version_candidates = [
            version
            for version in range(
                session.state_version - 1,
                max(0, session.state_version - 4),
                -1,
            )
            if version >= 1
        ]
        can_rollback = bool(rollback_target_version_candidates)

        suggested_actions: list[str] = []
        if pending_drafts:
            suggested_actions.append("review_pending_draft")
        if top_unresolved_consequence_keys:
            suggested_actions.append("inspect_unresolved_consequences")
        if coverage_keys:
            suggested_actions.append("inspect_keeper_coverage")
        if not pending_drafts and canonical_state.active_beat_id is not None:
            suggested_actions.append("advance_current_beat")
        if not pending_drafts:
            suggested_actions.append("request_ai_gm_draft")
        if session.state_version > 1:
            suggested_actions.append("create_checkpoint")
        if can_rollback:
            suggested_actions.append("rollback_available")
        if not suggested_actions:
            suggested_actions.append("no_immediate_action")

        return CanonicalKeeperOperatorTurnSnapshot(
            session_id=session.session_id,
            state_version=session.state_version,
            language=session.language_preference.value,
            projection_generated_from_version=session.state_version,
            active_scene_id=canonical_state.active_scene_id,
            active_beat_id=canonical_state.active_beat_id,
            active_gate_id=None,
            current_scene_title=active_scene_title,
            current_beat_title=active_beat_title,
            current_objective_ids=current_objective_ids,
            open_objective_count=len(current_objective_ids),
            unresolved_consequence_count=(
                len(unresolved_residual_projections) + len(unresolved_source_keys)
            ),
            hidden_or_keeper_only_consequence_count=(
                hidden_or_keeper_only_consequence_count
            ),
            pending_draft_action_count=len(pending_drafts),
            pending_review_count=len(pending_drafts),
            rejected_or_regenerate_count=rejected_or_regenerate_count,
            needs_explicit_approval_count=needs_explicit_approval_count,
            stale_draft_count=stale_draft_count,
            latest_pending_draft_ids=latest_pending_draft_ids,
            top_unresolved_consequence_keys=top_unresolved_consequence_keys,
            top_source_index_keys=self._sorted_unique_strings(
                [entry.source_index_key for entry in source_entries]
            )[:5],
            top_relation_keys=self._sorted_unique_strings(
                [relation.relation_key for relation in relation_rows]
            )[:5],
            top_coverage_keys=coverage_keys[:5],
            affected_owner_keys=self._sorted_unique_strings(
                [
                    *[coverage.owner_key for coverage in typed_relation_group_coverages],
                    *[coverage.owner_key for coverage in owner_coverages],
                ]
            )[:5],
            coverage_owner_kinds_present=coverage_owner_kinds_present,
            has_bucket_coverage="bucket" in coverage_owner_kinds_present,
            has_membership_coverage="membership" in coverage_owner_kinds_present,
            has_edge_coverage="edge" in coverage_owner_kinds_present,
            recent_event_count=len(recent_events),
            recent_event_ids=[event.event_id for event in recent_events],
            latest_event_summary=recent_events[-1].text if recent_events else None,
            latest_canonical_change_version=max(
                [session.state_version, *audit_versions]
            ),
            latest_checkpoint_id=None,
            latest_checkpoint_version=None,
            checkpoint_count=0,
            can_rollback=can_rollback,
            rollback_target_version_candidates=rollback_target_version_candidates,
            suggested_operator_next_actions=suggested_actions,
        )

    def _build_keeper_consequence_source_index(
        self,
        *,
        objective_projections: list[CanonicalObjectiveProjection],
        beat_owned_fallback_projections: list[CanonicalBeatOwnedFallbackProjection],
        scene_gate_owned_residual_projections: list[CanonicalSceneGateOwnedResidualProjection],
        unresolved_residual_projections: list[CanonicalUnresolvedResidualProjection],
    ) -> CanonicalKeeperConsequenceSourceIndexProjection:
        entries: list[CanonicalKeeperConsequenceSourceIndexEntry] = []
        seen_keys: set[str] = set()

        def _append_entries(
            *,
            owning_layer: CanonicalKeeperConsequenceSourceOwningLayer,
            owning_entity_id: str,
            normalized_source_refs: list[CanonicalUnresolvedSourceRef],
            applied_by_action_id: str | None,
            applied_at_version: int | None,
        ) -> None:
            for source_ref in normalized_source_refs:
                source_index_key = self._build_keeper_consequence_source_index_key(
                    owning_layer=owning_layer,
                    owning_entity_id=owning_entity_id,
                    source_ref=source_ref,
                    applied_by_action_id=applied_by_action_id,
                    applied_at_version=applied_at_version,
                )
                entry_key = source_index_key
                if source_index_key in seen_keys:
                    continue
                seen_keys.add(source_index_key)
                entries.append(
                    CanonicalKeeperConsequenceSourceIndexEntry(
                        source_ref_id=source_ref.source_ref_id,
                        source_ref_kind=source_ref.source_ref_kind,
                        source_ref_origin=source_ref.source_ref_origin,
                        target_kind=source_ref.target_kind,
                        ownership_status=source_ref.ownership_status,
                        visibility_hint=source_ref.visibility_hint,
                        owning_layer=owning_layer,
                        owning_entity_id=owning_entity_id,
                        applied_by_action_id=applied_by_action_id,
                        applied_at_version=applied_at_version,
                        source_index_key=source_index_key,
                        entry_key=entry_key,
                    )
                )

        for objective in objective_projections:
            _append_entries(
                owning_layer=CanonicalKeeperConsequenceSourceOwningLayer.OBJECTIVE_OWNED,
                owning_entity_id=objective.objective_id,
                normalized_source_refs=objective.normalized_source_refs,
                applied_by_action_id=objective.applied_by_action_id,
                applied_at_version=objective.applied_at_version,
            )
        for beat_owned in beat_owned_fallback_projections:
            _append_entries(
                owning_layer=CanonicalKeeperConsequenceSourceOwningLayer.BEAT_OWNED_FALLBACK,
                owning_entity_id=beat_owned.source_beat_id,
                normalized_source_refs=beat_owned.normalized_source_refs,
                applied_by_action_id=beat_owned.applied_by_action_id,
                applied_at_version=beat_owned.applied_at_version,
            )
        for scene_gate_owned in scene_gate_owned_residual_projections:
            _append_entries(
                owning_layer=CanonicalKeeperConsequenceSourceOwningLayer.SCENE_GATE_OWNED_RESIDUAL,
                owning_entity_id=scene_gate_owned.gate_id or scene_gate_owned.target_scene_id,
                normalized_source_refs=scene_gate_owned.normalized_source_refs,
                applied_by_action_id=scene_gate_owned.applied_by_action_id,
                applied_at_version=scene_gate_owned.applied_at_version,
            )
        for unresolved in unresolved_residual_projections:
            _append_entries(
                owning_layer=CanonicalKeeperConsequenceSourceOwningLayer.UNRESOLVED_RESIDUAL,
                owning_entity_id=unresolved.unresolved_id,
                normalized_source_refs=unresolved.normalized_source_refs,
                applied_by_action_id=unresolved.applied_by_action_id,
                applied_at_version=unresolved.applied_at_version,
            )

        entries.sort(key=lambda item: item.entry_key)
        return CanonicalKeeperConsequenceSourceIndexProjection(entries=entries)

    def _build_keeper_consequence_source_buckets(
        self,
        *,
        keeper_consequence_source_index: CanonicalKeeperConsequenceSourceIndexProjection,
    ) -> CanonicalKeeperConsequenceSourceBucketProjection:
        grouped_entries: dict[
            tuple[str, str],
            list[CanonicalKeeperConsequenceSourceIndexEntry],
        ] = {}
        for entry in keeper_consequence_source_index.entries:
            grouped_entries.setdefault(
                (entry.source_ref_id, entry.source_ref_kind.value),
                [],
            ).append(entry)

        buckets: list[CanonicalKeeperConsequenceSourceBucketEntry] = []
        for _, entries in sorted(grouped_entries.items(), key=lambda item: item[0]):
            first = entries[0]
            bucket_key = self._build_keeper_consequence_source_bucket_key(
                source_ref_id=first.source_ref_id,
                source_ref_kind=first.source_ref_kind,
            )
            source_ref_origins = sorted(
                {entry.source_ref_origin for entry in entries},
                key=lambda item: item.value,
            )
            target_kinds = sorted(
                {entry.target_kind for entry in entries},
                key=lambda item: item.value,
            )
            layer_memberships = sorted(
                {entry.owning_layer for entry in entries},
                key=lambda item: item.value,
            )
            owning_entity_refs = sorted({entry.owning_entity_id for entry in entries})
            ownership_statuses = sorted(
                {entry.ownership_status for entry in entries},
                key=lambda item: item.value,
            )
            visibility_hints = sorted(
                {entry.visibility_hint for entry in entries},
                key=lambda item: item.value,
            )
            applied_action_ids = sorted(
                {
                    entry.applied_by_action_id
                    for entry in entries
                    if entry.applied_by_action_id is not None
                }
            )
            applied_versions = sorted(
                {
                    entry.applied_at_version
                    for entry in entries
                    if entry.applied_at_version is not None
                }
            )
            flat_entry_keys = sorted(entry.entry_key for entry in entries)
            source_index_keys = sorted(entry.source_index_key for entry in entries)
            buckets.append(
                CanonicalKeeperConsequenceSourceBucketEntry(
                    bucket_key=bucket_key,
                    source_ref_id=first.source_ref_id,
                    source_ref_kind=first.source_ref_kind,
                    source_ref_origins=source_ref_origins,
                    target_kinds=target_kinds,
                    entry_count=len(entries),
                    layer_memberships=layer_memberships,
                    owning_entity_refs=owning_entity_refs,
                    ownership_statuses=ownership_statuses,
                    visibility_hints=visibility_hints,
                    applied_action_ids=applied_action_ids,
                    applied_versions=applied_versions,
                    flat_entry_keys=flat_entry_keys,
                    source_index_keys=source_index_keys,
                    relation_keys=[],
                    typed_relation_group_keys=[],
                    typed_coverage_group_keys=[],
                    typed_relation_group_coverage_keys=[],
                    owning_entity_membership_keys=[],
                )
            )

        return CanonicalKeeperConsequenceSourceBucketProjection(buckets=buckets)

    def _build_keeper_consequence_source_entry_map(
        self,
        *,
        keeper_consequence_source_index: CanonicalKeeperConsequenceSourceIndexProjection,
    ) -> CanonicalKeeperConsequenceSourceEntryMapProjection:
        return CanonicalKeeperConsequenceSourceEntryMapProjection(
            entries_by_key={
                entry.entry_key: entry.model_copy(deep=True)
                for entry in keeper_consequence_source_index.entries
            }
        )

    def _build_keeper_consequence_source_index_map(
        self,
        *,
        keeper_consequence_source_index: CanonicalKeeperConsequenceSourceIndexProjection,
    ) -> CanonicalKeeperConsequenceSourceIndexMapProjection:
        return CanonicalKeeperConsequenceSourceIndexMapProjection(
            entries_by_key={
                entry.source_index_key: entry.model_copy(deep=True)
                for entry in keeper_consequence_source_index.entries
            }
        )

    def _apply_keeper_consequence_source_index_coverage_backrefs(
        self,
        *,
        keeper_consequence_source_index: CanonicalKeeperConsequenceSourceIndexProjection,
        keeper_consequence_source_entry_typed_relation_group_map: CanonicalKeeperConsequenceSourceEntryTypedRelationGroupMapProjection,
    ) -> CanonicalKeeperConsequenceSourceIndexProjection:
        updated_entries: list[CanonicalKeeperConsequenceSourceIndexEntry] = []
        for entry in keeper_consequence_source_index.entries:
            typed_relation_group = None
            if entry.typed_relation_group_key is not None:
                typed_relation_group = (
                    keeper_consequence_source_entry_typed_relation_group_map.groups_by_key.get(
                        entry.typed_relation_group_key
                    )
                )
            updated_entries.append(
                entry.model_copy(
                    update={
                        "coverage_keys": (
                            list(typed_relation_group.coverage_keys)
                            if typed_relation_group is not None
                            else []
                        ),
                        "bucket_coverage_keys": (
                            list(typed_relation_group.bucket_coverage_keys)
                            if typed_relation_group is not None
                            else []
                        ),
                        "membership_coverage_keys": (
                            list(typed_relation_group.membership_coverage_keys)
                            if typed_relation_group is not None
                            else []
                        ),
                        "edge_coverage_keys": (
                            list(typed_relation_group.edge_coverage_keys)
                            if typed_relation_group is not None
                            else []
                        ),
                    },
                    deep=True,
                )
            )

        return CanonicalKeeperConsequenceSourceIndexProjection(entries=updated_entries)

    def _build_keeper_consequence_source_entry_typed_coverage_groups(
        self,
        *,
        keeper_consequence_source_index: CanonicalKeeperConsequenceSourceIndexProjection,
    ) -> CanonicalKeeperConsequenceSourceEntryTypedCoverageGroupProjection:
        groups = [
            CanonicalKeeperConsequenceSourceEntryTypedCoverageGroup(
                group_key=entry.source_index_key,
                source_index_key=entry.source_index_key,
                typed_relation_group_key=(
                    entry.typed_relation_group_key
                    or self._build_keeper_consequence_source_entry_typed_relation_group_key(
                        source_index_key=entry.source_index_key,
                    )
                ),
                source_ref_id=entry.source_ref_id,
                source_ref_kind=entry.source_ref_kind,
                coverage_keys=list(entry.coverage_keys),
                bucket_coverage_keys=list(entry.bucket_coverage_keys),
                membership_coverage_keys=list(entry.membership_coverage_keys),
                edge_coverage_keys=list(entry.edge_coverage_keys),
                bucket_coverage_count=len(entry.bucket_coverage_keys),
                membership_coverage_count=len(entry.membership_coverage_keys),
                edge_coverage_count=len(entry.edge_coverage_keys),
            )
            for entry in keeper_consequence_source_index.entries
        ]
        groups.sort(key=lambda item: item.source_index_key)
        return CanonicalKeeperConsequenceSourceEntryTypedCoverageGroupProjection(
            groups=groups
        )

    def _build_keeper_consequence_source_entry_typed_coverage_group_map(
        self,
        *,
        keeper_consequence_source_entry_typed_coverage_groups: CanonicalKeeperConsequenceSourceEntryTypedCoverageGroupProjection,
    ) -> CanonicalKeeperConsequenceSourceEntryTypedCoverageGroupMapProjection:
        return CanonicalKeeperConsequenceSourceEntryTypedCoverageGroupMapProjection(
            groups_by_key={
                group.group_key: group
                for group in keeper_consequence_source_entry_typed_coverage_groups.groups
            }
        )

    def _apply_keeper_consequence_source_index_typed_coverage_group_key_aliases(
        self,
        *,
        keeper_consequence_source_index: CanonicalKeeperConsequenceSourceIndexProjection,
        keeper_consequence_source_entry_typed_coverage_group_map: CanonicalKeeperConsequenceSourceEntryTypedCoverageGroupMapProjection,
    ) -> CanonicalKeeperConsequenceSourceIndexProjection:
        updated_entries: list[CanonicalKeeperConsequenceSourceIndexEntry] = []
        for entry in keeper_consequence_source_index.entries:
            typed_coverage_group = (
                keeper_consequence_source_entry_typed_coverage_group_map.groups_by_key.get(
                    entry.source_index_key
                )
            )
            typed_coverage_group_key = (
                typed_coverage_group.group_key
                if typed_coverage_group is not None
                else entry.source_index_key
            )
            updated_entries.append(
                entry.model_copy(
                    update={"typed_coverage_group_key": typed_coverage_group_key},
                    deep=True,
                )
            )
        return CanonicalKeeperConsequenceSourceIndexProjection(entries=updated_entries)

    def _apply_keeper_consequence_source_index_owner_coverage_backrefs(
        self,
        *,
        keeper_consequence_source_index: CanonicalKeeperConsequenceSourceIndexProjection,
        keeper_consequence_source_entry_typed_coverage_group_map: CanonicalKeeperConsequenceSourceEntryTypedCoverageGroupMapProjection,
    ) -> CanonicalKeeperConsequenceSourceIndexProjection:
        updated_entries: list[CanonicalKeeperConsequenceSourceIndexEntry] = []
        for entry in keeper_consequence_source_index.entries:
            typed_coverage_group_key = (
                entry.typed_coverage_group_key or entry.source_index_key
            )
            typed_coverage_group = (
                keeper_consequence_source_entry_typed_coverage_group_map.groups_by_key.get(
                    typed_coverage_group_key
                )
            )
            owner_coverage_keys = (
                list(typed_coverage_group.owner_coverage_keys)
                if typed_coverage_group is not None
                else []
            )
            bucket_owner_coverage_keys = (
                list(typed_coverage_group.bucket_owner_coverage_keys)
                if typed_coverage_group is not None
                else []
            )
            membership_owner_coverage_keys = (
                list(typed_coverage_group.membership_owner_coverage_keys)
                if typed_coverage_group is not None
                else []
            )
            edge_owner_coverage_keys = (
                list(typed_coverage_group.edge_owner_coverage_keys)
                if typed_coverage_group is not None
                else []
            )
            updated_entries.append(
                entry.model_copy(
                    update={
                        "owner_coverage_keys": owner_coverage_keys,
                        "bucket_owner_coverage_keys": bucket_owner_coverage_keys,
                        "membership_owner_coverage_keys": membership_owner_coverage_keys,
                        "edge_owner_coverage_keys": edge_owner_coverage_keys,
                    },
                    deep=True,
                )
            )
        return CanonicalKeeperConsequenceSourceIndexProjection(entries=updated_entries)

    def _apply_keeper_consequence_source_index_backrefs(
        self,
        *,
        keeper_consequence_source_index: CanonicalKeeperConsequenceSourceIndexProjection,
        keeper_consequence_source_buckets: CanonicalKeeperConsequenceSourceBucketProjection,
        keeper_owning_entity_consequence_memberships: CanonicalKeeperOwningEntityConsequenceMembershipProjection,
        keeper_consequence_source_entity_edges: CanonicalKeeperConsequenceSourceEntityEdgeProjection,
    ) -> CanonicalKeeperConsequenceSourceIndexProjection:
        bucket_keys_by_source_index_key: dict[str, set[str]] = {}
        for bucket in keeper_consequence_source_buckets.buckets:
            for source_index_key in bucket.source_index_keys:
                bucket_keys_by_source_index_key.setdefault(source_index_key, set()).add(
                    bucket.bucket_key
                )

        membership_keys_by_source_index_key: dict[str, set[str]] = {}
        for membership_key, membership in (
            keeper_owning_entity_consequence_memberships.memberships_by_key.items()
        ):
            for source_index_key in membership.source_index_keys:
                membership_keys_by_source_index_key.setdefault(source_index_key, set()).add(
                    membership_key
                )

        edge_keys_by_source_index_key: dict[str, set[str]] = {}
        for edge in keeper_consequence_source_entity_edges.edges:
            for source_index_key in edge.source_index_keys:
                edge_keys_by_source_index_key.setdefault(source_index_key, set()).add(
                    edge.edge_key
                )

        return CanonicalKeeperConsequenceSourceIndexProjection(
            entries=[
                entry.model_copy(
                    update={
                        "bucket_keys": sorted(
                            bucket_keys_by_source_index_key.get(entry.source_index_key, set())
                        ),
                        "membership_keys": sorted(
                            membership_keys_by_source_index_key.get(
                                entry.source_index_key,
                                set(),
                            )
                        ),
                        "edge_keys": sorted(
                            edge_keys_by_source_index_key.get(entry.source_index_key, set())
                        ),
                    },
                    deep=True,
                )
                for entry in keeper_consequence_source_index.entries
            ]
        )

    def _build_keeper_consequence_source_bucket_map(
        self,
        *,
        keeper_consequence_source_buckets: CanonicalKeeperConsequenceSourceBucketProjection,
    ) -> CanonicalKeeperConsequenceSourceBucketMapProjection:
        return CanonicalKeeperConsequenceSourceBucketMapProjection(
            buckets_by_key={
                bucket.bucket_key: bucket.model_copy(deep=True)
                for bucket in keeper_consequence_source_buckets.buckets
            }
        )

    def _build_keeper_owning_entity_consequence_memberships(
        self,
        *,
        keeper_consequence_source_index: CanonicalKeeperConsequenceSourceIndexProjection,
    ) -> CanonicalKeeperOwningEntityConsequenceMembershipProjection:
        grouped_entries: dict[
            str,
            list[CanonicalKeeperConsequenceSourceIndexEntry],
        ] = {}
        for entry in keeper_consequence_source_index.entries:
            membership_key = self._build_keeper_owning_entity_membership_key(
                owning_layer=entry.owning_layer,
                owning_entity_id=entry.owning_entity_id,
            )
            grouped_entries.setdefault(membership_key, []).append(entry)

        memberships_by_key: dict[str, CanonicalKeeperOwningEntityConsequenceMembershipEntry] = {}
        for membership_key, entries in sorted(grouped_entries.items()):
            first = entries[0]
            memberships_by_key[membership_key] = (
                CanonicalKeeperOwningEntityConsequenceMembershipEntry(
                    membership_key=membership_key,
                    owning_layer=first.owning_layer,
                    owning_entity_id=first.owning_entity_id,
                    entry_keys=sorted(entry.entry_key for entry in entries),
                    source_index_keys=sorted(entry.source_index_key for entry in entries),
                    relation_keys=[],
                    typed_relation_group_keys=[],
                    typed_coverage_group_keys=[],
                    typed_relation_group_coverage_keys=[],
                    entry_count=len(entries),
                    source_ref_ids=sorted({entry.source_ref_id for entry in entries}),
                    source_ref_kinds=sorted(
                        {entry.source_ref_kind for entry in entries},
                        key=lambda item: item.value,
                    ),
                    applied_action_ids=sorted(
                        {
                            entry.applied_by_action_id
                            for entry in entries
                            if entry.applied_by_action_id is not None
                        }
                    ),
                    applied_versions=sorted(
                        {
                            entry.applied_at_version
                            for entry in entries
                            if entry.applied_at_version is not None
                        }
                    ),
                    source_bucket_keys=[],
                )
            )

        return CanonicalKeeperOwningEntityConsequenceMembershipProjection(
            memberships_by_key=memberships_by_key
        )

    def _build_keeper_owning_entity_consequence_membership_map(
        self,
        *,
        keeper_owning_entity_consequence_memberships: CanonicalKeeperOwningEntityConsequenceMembershipProjection,
    ) -> CanonicalKeeperOwningEntityConsequenceMembershipMapProjection:
        return CanonicalKeeperOwningEntityConsequenceMembershipMapProjection(
            memberships_by_key={
                membership_key: membership.model_copy(deep=True)
                for membership_key, membership in (
                    keeper_owning_entity_consequence_memberships.memberships_by_key.items()
                )
            }
        )

    def _build_keeper_source_entity_cross_links(
        self,
        *,
        keeper_consequence_source_buckets: CanonicalKeeperConsequenceSourceBucketProjection,
        keeper_owning_entity_consequence_memberships: CanonicalKeeperOwningEntityConsequenceMembershipProjection,
    ) -> tuple[
        CanonicalKeeperConsequenceSourceBucketProjection,
        CanonicalKeeperOwningEntityConsequenceMembershipProjection,
    ]:
        membership_keys_by_entry_key: dict[str, set[str]] = {}
        for membership_key, membership in (
            keeper_owning_entity_consequence_memberships.memberships_by_key.items()
        ):
            for entry_key in membership.entry_keys:
                membership_keys_by_entry_key.setdefault(entry_key, set()).add(membership_key)

        bucket_keys_by_membership_key: dict[str, set[str]] = {
            membership_key: set()
            for membership_key in keeper_owning_entity_consequence_memberships.memberships_by_key
        }
        linked_buckets: list[CanonicalKeeperConsequenceSourceBucketEntry] = []
        for bucket in keeper_consequence_source_buckets.buckets:
            linked_membership_keys = sorted(
                {
                    membership_key
                    for entry_key in bucket.flat_entry_keys
                    for membership_key in membership_keys_by_entry_key.get(entry_key, set())
                }
            )
            for membership_key in linked_membership_keys:
                bucket_keys_by_membership_key.setdefault(membership_key, set()).add(bucket.bucket_key)
            linked_buckets.append(
                bucket.model_copy(
                    update={"owning_entity_membership_keys": linked_membership_keys},
                    deep=True,
                )
            )

        linked_memberships: dict[str, CanonicalKeeperOwningEntityConsequenceMembershipEntry] = {}
        for membership_key, membership in (
            keeper_owning_entity_consequence_memberships.memberships_by_key.items()
        ):
            linked_memberships[membership_key] = membership.model_copy(
                update={
                    "source_bucket_keys": sorted(bucket_keys_by_membership_key.get(membership_key, set()))
                },
                deep=True,
            )

        return (
            CanonicalKeeperConsequenceSourceBucketProjection(buckets=linked_buckets),
            CanonicalKeeperOwningEntityConsequenceMembershipProjection(
                memberships_by_key=linked_memberships
            ),
        )

    def _build_keeper_consequence_source_entity_edges(
        self,
        *,
        keeper_consequence_source_buckets: CanonicalKeeperConsequenceSourceBucketProjection,
        keeper_owning_entity_consequence_memberships: CanonicalKeeperOwningEntityConsequenceMembershipProjection,
        keeper_consequence_source_entry_map: CanonicalKeeperConsequenceSourceEntryMapProjection,
    ) -> CanonicalKeeperConsequenceSourceEntityEdgeProjection:
        edges: list[CanonicalKeeperConsequenceSourceEntityEdge] = []
        for bucket in keeper_consequence_source_buckets.buckets:
            bucket_entry_keys = set(bucket.flat_entry_keys)
            for membership_key in bucket.owning_entity_membership_keys:
                membership = keeper_owning_entity_consequence_memberships.memberships_by_key.get(
                    membership_key
                )
                if membership is None:
                    continue
                shared_entry_keys = sorted(bucket_entry_keys.intersection(membership.entry_keys))
                if not shared_entry_keys:
                    continue
                shared_entries = [
                    keeper_consequence_source_entry_map.entries_by_key[entry_key]
                    for entry_key in shared_entry_keys
                    if entry_key in keeper_consequence_source_entry_map.entries_by_key
                ]
                if not shared_entries:
                    continue
                applied_action_ids = sorted(
                    {
                        entry.applied_by_action_id
                        for entry in shared_entries
                        if entry.applied_by_action_id is not None
                    }
                )
                applied_versions = sorted(
                    {
                        entry.applied_at_version
                        for entry in shared_entries
                        if entry.applied_at_version is not None
                    }
                )
                source_index_keys = sorted(entry.source_index_key for entry in shared_entries)
                edges.append(
                    CanonicalKeeperConsequenceSourceEntityEdge(
                        edge_key=self._build_keeper_consequence_source_entity_edge_key(
                            bucket_key=bucket.bucket_key,
                            membership_key=membership.membership_key,
                        ),
                        bucket_key=bucket.bucket_key,
                        membership_key=membership.membership_key,
                        source_ref_id=bucket.source_ref_id,
                        source_ref_kind=bucket.source_ref_kind,
                        owning_layer=membership.owning_layer,
                        owning_entity_id=membership.owning_entity_id,
                        entry_keys=shared_entry_keys,
                        source_index_keys=source_index_keys,
                        relation_keys=[],
                        typed_relation_group_keys=[],
                        typed_coverage_group_keys=[],
                        typed_relation_group_coverage_keys=[],
                        entry_count=len(shared_entry_keys),
                        applied_action_ids=applied_action_ids,
                        applied_versions=applied_versions,
                    )
                )

        edges.sort(key=lambda item: (item.bucket_key, item.membership_key))
        return CanonicalKeeperConsequenceSourceEntityEdgeProjection(edges=edges)

    def _build_keeper_consequence_source_entity_edge_map(
        self,
        *,
        keeper_consequence_source_entity_edges: CanonicalKeeperConsequenceSourceEntityEdgeProjection,
    ) -> CanonicalKeeperConsequenceSourceEntityEdgeMapProjection:
        return CanonicalKeeperConsequenceSourceEntityEdgeMapProjection(
            edges_by_key={
                edge.edge_key: edge.model_copy(deep=True)
                for edge in keeper_consequence_source_entity_edges.edges
            }
        )

    def _build_keeper_consequence_source_entry_relations(
        self,
        *,
        keeper_consequence_source_index: CanonicalKeeperConsequenceSourceIndexProjection,
    ) -> CanonicalKeeperConsequenceSourceEntryRelationProjection:
        relations: list[CanonicalKeeperConsequenceSourceEntryRelation] = []
        seen_relations: set[tuple[str, str, str]] = set()

        def _append_relations(
            *,
            entry: CanonicalKeeperConsequenceSourceIndexEntry,
            relation_kind: CanonicalKeeperConsequenceSourceEntryRelationKind,
            related_keys: list[str],
        ) -> None:
            for related_key in related_keys:
                (
                    bucket_key,
                    membership_key,
                    edge_key,
                ) = self._build_keeper_consequence_source_entry_relation_target_aliases(
                    relation_kind=relation_kind,
                    related_key=related_key,
                )
                dedupe_key = (
                    entry.source_index_key,
                    relation_kind.value,
                    related_key,
                )
                if dedupe_key in seen_relations:
                    continue
                seen_relations.add(dedupe_key)
                relations.append(
                    CanonicalKeeperConsequenceSourceEntryRelation(
                        relation_key=(
                            self._build_keeper_consequence_source_entry_relation_key(
                                source_index_key=entry.source_index_key,
                                relation_kind=relation_kind,
                                related_key=related_key,
                            )
                        ),
                        source_index_key=entry.source_index_key,
                        typed_relation_group_key=(
                            entry.typed_relation_group_key
                            or self._build_keeper_consequence_source_entry_typed_relation_group_key(
                                source_index_key=entry.source_index_key,
                            )
                        ),
                        typed_coverage_group_key=(
                            entry.typed_coverage_group_key
                            or entry.source_index_key
                        ),
                        relation_kind=relation_kind,
                        related_key=related_key,
                        bucket_key=bucket_key,
                        membership_key=membership_key,
                        edge_key=edge_key,
                        source_ref_id=entry.source_ref_id,
                        source_ref_kind=entry.source_ref_kind,
                        owning_layer=entry.owning_layer,
                        owning_entity_id=entry.owning_entity_id,
                    )
                )

        for entry in keeper_consequence_source_index.entries:
            _append_relations(
                entry=entry,
                relation_kind=CanonicalKeeperConsequenceSourceEntryRelationKind.BUCKET,
                related_keys=entry.bucket_keys,
            )
            _append_relations(
                entry=entry,
                relation_kind=CanonicalKeeperConsequenceSourceEntryRelationKind.MEMBERSHIP,
                related_keys=entry.membership_keys,
            )
            _append_relations(
                entry=entry,
                relation_kind=CanonicalKeeperConsequenceSourceEntryRelationKind.EDGE,
                related_keys=entry.edge_keys,
            )

        relations.sort(
            key=lambda item: (
                item.source_index_key,
                item.relation_kind.value,
                item.related_key,
            )
        )
        return CanonicalKeeperConsequenceSourceEntryRelationProjection(relations=relations)

    def _build_keeper_consequence_source_entry_relation_map(
        self,
        *,
        keeper_consequence_source_entry_relations: (
            CanonicalKeeperConsequenceSourceEntryRelationProjection
        ),
    ) -> CanonicalKeeperConsequenceSourceEntryRelationMapProjection:
        return CanonicalKeeperConsequenceSourceEntryRelationMapProjection(
            relations_by_key={
                relation.relation_key: relation.model_copy(deep=True)
                for relation in keeper_consequence_source_entry_relations.relations
            }
        )

    def _build_keeper_consequence_source_entry_typed_relation_groups(
        self,
        *,
        keeper_consequence_source_index: CanonicalKeeperConsequenceSourceIndexProjection,
    ) -> CanonicalKeeperConsequenceSourceEntryTypedRelationGroupProjection:
        groups = [
            CanonicalKeeperConsequenceSourceEntryTypedRelationGroup(
                group_key=(
                    self._build_keeper_consequence_source_entry_typed_relation_group_key(
                        source_index_key=entry.source_index_key,
                    )
                ),
                source_index_key=entry.source_index_key,
                source_ref_id=entry.source_ref_id,
                source_ref_kind=entry.source_ref_kind,
                bucket_relation_keys=list(entry.bucket_relation_keys),
                membership_relation_keys=list(entry.membership_relation_keys),
                edge_relation_keys=list(entry.edge_relation_keys),
                coverage_keys=[],
                bucket_coverage_keys=[],
                membership_coverage_keys=[],
                edge_coverage_keys=[],
                bucket_relation_count=len(entry.bucket_relation_keys),
                membership_relation_count=len(entry.membership_relation_keys),
                edge_relation_count=len(entry.edge_relation_keys),
            )
            for entry in keeper_consequence_source_index.entries
        ]
        groups.sort(key=lambda item: item.source_index_key)
        return CanonicalKeeperConsequenceSourceEntryTypedRelationGroupProjection(
            groups=groups
        )

    def _build_keeper_consequence_source_entry_typed_relation_group_map(
        self,
        *,
        keeper_consequence_source_entry_typed_relation_groups: (
            CanonicalKeeperConsequenceSourceEntryTypedRelationGroupProjection
        ),
    ) -> CanonicalKeeperConsequenceSourceEntryTypedRelationGroupMapProjection:
        return CanonicalKeeperConsequenceSourceEntryTypedRelationGroupMapProjection(
            groups_by_key={
                group.group_key: group.model_copy(deep=True)
                for group in keeper_consequence_source_entry_typed_relation_groups.groups
            }
        )

    def _apply_keeper_consequence_source_entry_typed_relation_group_coverage_backrefs(
        self,
        *,
        keeper_consequence_source_entry_typed_relation_groups: (
            CanonicalKeeperConsequenceSourceEntryTypedRelationGroupProjection
        ),
        keeper_consequence_typed_relation_group_coverage_map: (
            CanonicalKeeperConsequenceTypedRelationGroupCoverageMapProjection
        ),
    ) -> CanonicalKeeperConsequenceSourceEntryTypedRelationGroupProjection:
        coverage_keys_by_group_key: dict[str, set[str]] = {}
        bucket_coverage_keys_by_group_key: dict[str, set[str]] = {}
        membership_coverage_keys_by_group_key: dict[str, set[str]] = {}
        edge_coverage_keys_by_group_key: dict[str, set[str]] = {}
        for coverage_key, coverage in (
            keeper_consequence_typed_relation_group_coverage_map.coverages_by_key.items()
        ):
            for group_key in coverage.typed_relation_group_keys:
                coverage_keys_by_group_key.setdefault(group_key, set()).add(
                    coverage_key
                )
                if (
                    coverage.coverage_kind
                    == CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.BUCKET
                ):
                    bucket_coverage_keys_by_group_key.setdefault(
                        group_key, set()
                    ).add(coverage_key)
                elif (
                    coverage.coverage_kind
                    == CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.MEMBERSHIP
                ):
                    membership_coverage_keys_by_group_key.setdefault(
                        group_key, set()
                    ).add(coverage_key)
                elif (
                    coverage.coverage_kind
                    == CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.EDGE
                ):
                    edge_coverage_keys_by_group_key.setdefault(group_key, set()).add(
                        coverage_key
                    )

        return CanonicalKeeperConsequenceSourceEntryTypedRelationGroupProjection(
            groups=[
                group.model_copy(
                    update={
                        "coverage_keys": sorted(
                            coverage_keys_by_group_key.get(group.group_key, set())
                        ),
                        "bucket_coverage_keys": sorted(
                            bucket_coverage_keys_by_group_key.get(
                                group.group_key,
                                set(),
                            )
                        ),
                        "membership_coverage_keys": sorted(
                            membership_coverage_keys_by_group_key.get(
                                group.group_key,
                                set(),
                            )
                        ),
                        "edge_coverage_keys": sorted(
                            edge_coverage_keys_by_group_key.get(
                                group.group_key,
                                set(),
                            )
                        ),
                    },
                    deep=True,
                )
                for group in keeper_consequence_source_entry_typed_relation_groups.groups
            ]
        )

    def _build_keeper_consequence_typed_relation_group_coverages(
        self,
        *,
        keeper_consequence_source_buckets: CanonicalKeeperConsequenceSourceBucketProjection,
        keeper_owning_entity_consequence_memberships: (
            CanonicalKeeperOwningEntityConsequenceMembershipProjection
        ),
        keeper_consequence_source_entity_edges: (
            CanonicalKeeperConsequenceSourceEntityEdgeProjection
        ),
    ) -> CanonicalKeeperConsequenceTypedRelationGroupCoverageProjection:
        coverages: list[CanonicalKeeperConsequenceTypedRelationGroupCoverage] = []

        coverages.extend(
            CanonicalKeeperConsequenceTypedRelationGroupCoverage(
                coverage_key=self._build_keeper_consequence_typed_relation_group_coverage_key(
                    coverage_kind=(
                        CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.BUCKET
                    ),
                    owner_key=bucket.bucket_key,
                ),
                coverage_kind=CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.BUCKET,
                owner_key=bucket.bucket_key,
                typed_relation_group_keys=list(bucket.typed_relation_group_keys),
                typed_relation_group_count=len(bucket.typed_relation_group_keys),
                source_index_keys=list(bucket.source_index_keys),
                relation_keys=list(bucket.relation_keys),
                bucket_key=bucket.bucket_key,
            )
            for bucket in keeper_consequence_source_buckets.buckets
        )
        coverages.extend(
            CanonicalKeeperConsequenceTypedRelationGroupCoverage(
                coverage_key=self._build_keeper_consequence_typed_relation_group_coverage_key(
                    coverage_kind=(
                        CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.MEMBERSHIP
                    ),
                    owner_key=membership.membership_key,
                ),
                coverage_kind=(
                    CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.MEMBERSHIP
                ),
                owner_key=membership.membership_key,
                typed_relation_group_keys=list(membership.typed_relation_group_keys),
                typed_relation_group_count=len(membership.typed_relation_group_keys),
                source_index_keys=list(membership.source_index_keys),
                relation_keys=list(membership.relation_keys),
                membership_key=membership.membership_key,
            )
            for membership in sorted(
                keeper_owning_entity_consequence_memberships.memberships_by_key.values(),
                key=lambda item: item.membership_key,
            )
        )
        coverages.extend(
            CanonicalKeeperConsequenceTypedRelationGroupCoverage(
                coverage_key=self._build_keeper_consequence_typed_relation_group_coverage_key(
                    coverage_kind=(
                        CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.EDGE
                    ),
                    owner_key=edge.edge_key,
                ),
                coverage_kind=CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.EDGE,
                owner_key=edge.edge_key,
                typed_relation_group_keys=list(edge.typed_relation_group_keys),
                typed_relation_group_count=len(edge.typed_relation_group_keys),
                source_index_keys=list(edge.source_index_keys),
                relation_keys=list(edge.relation_keys),
                edge_key=edge.edge_key,
            )
            for edge in keeper_consequence_source_entity_edges.edges
        )
        coverages.sort(key=lambda item: (item.coverage_kind.value, item.owner_key))
        return CanonicalKeeperConsequenceTypedRelationGroupCoverageProjection(
            coverages=coverages
        )

    def _build_keeper_consequence_typed_relation_group_coverage_map(
        self,
        *,
        keeper_consequence_typed_relation_group_coverages: (
            CanonicalKeeperConsequenceTypedRelationGroupCoverageProjection
        ),
    ) -> CanonicalKeeperConsequenceTypedRelationGroupCoverageMapProjection:
        return CanonicalKeeperConsequenceTypedRelationGroupCoverageMapProjection(
            coverages_by_key={
                coverage.coverage_key: coverage.model_copy(deep=True)
                for coverage in keeper_consequence_typed_relation_group_coverages.coverages
            }
        )

    def _apply_keeper_consequence_typed_relation_group_coverage_backrefs(
        self,
        *,
        keeper_consequence_source_buckets: CanonicalKeeperConsequenceSourceBucketProjection,
        keeper_owning_entity_consequence_memberships: (
            CanonicalKeeperOwningEntityConsequenceMembershipProjection
        ),
        keeper_consequence_source_entity_edges: (
            CanonicalKeeperConsequenceSourceEntityEdgeProjection
        ),
        keeper_consequence_typed_relation_group_coverage_map: (
            CanonicalKeeperConsequenceTypedRelationGroupCoverageMapProjection
        ),
    ) -> tuple[
        CanonicalKeeperConsequenceSourceBucketProjection,
        CanonicalKeeperOwningEntityConsequenceMembershipProjection,
        CanonicalKeeperConsequenceSourceEntityEdgeProjection,
    ]:
        bucket_coverage_keys_by_bucket_key: dict[str, set[str]] = {}
        membership_coverage_keys_by_membership_key: dict[str, set[str]] = {}
        edge_coverage_keys_by_edge_key: dict[str, set[str]] = {}

        for coverage_key, coverage in (
            keeper_consequence_typed_relation_group_coverage_map.coverages_by_key.items()
        ):
            if (
                coverage.coverage_kind
                == CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.BUCKET
            ):
                bucket_coverage_keys_by_bucket_key.setdefault(
                    coverage.owner_key,
                    set(),
                ).add(coverage_key)
            elif (
                coverage.coverage_kind
                == CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.MEMBERSHIP
            ):
                membership_coverage_keys_by_membership_key.setdefault(
                    coverage.owner_key,
                    set(),
                ).add(coverage_key)
            elif (
                coverage.coverage_kind
                == CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.EDGE
            ):
                edge_coverage_keys_by_edge_key.setdefault(
                    coverage.owner_key,
                    set(),
                ).add(coverage_key)

        return (
            CanonicalKeeperConsequenceSourceBucketProjection(
                buckets=[
                    bucket.model_copy(
                        update={
                            "typed_relation_group_coverage_keys": sorted(
                                bucket_coverage_keys_by_bucket_key.get(
                                    bucket.bucket_key,
                                    set(),
                                )
                            )
                        },
                        deep=True,
                    )
                    for bucket in keeper_consequence_source_buckets.buckets
                ]
            ),
            CanonicalKeeperOwningEntityConsequenceMembershipProjection(
                memberships_by_key={
                    membership_key: membership.model_copy(
                        update={
                            "typed_relation_group_coverage_keys": sorted(
                                membership_coverage_keys_by_membership_key.get(
                                    membership_key,
                                    set(),
                                )
                            )
                        },
                        deep=True,
                    )
                    for membership_key, membership in (
                        keeper_owning_entity_consequence_memberships.memberships_by_key.items()
                    )
                }
            ),
            CanonicalKeeperConsequenceSourceEntityEdgeProjection(
                edges=[
                    edge.model_copy(
                        update={
                            "typed_relation_group_coverage_keys": sorted(
                                edge_coverage_keys_by_edge_key.get(edge.edge_key, set())
                            )
                        },
                        deep=True,
                    )
                    for edge in keeper_consequence_source_entity_edges.edges
                ]
            ),
        )

    def _apply_keeper_consequence_source_entry_typed_coverage_group_backrefs(
        self,
        *,
        keeper_consequence_source_buckets: CanonicalKeeperConsequenceSourceBucketProjection,
        keeper_owning_entity_consequence_memberships: (
            CanonicalKeeperOwningEntityConsequenceMembershipProjection
        ),
        keeper_consequence_source_entity_edges: (
            CanonicalKeeperConsequenceSourceEntityEdgeProjection
        ),
        keeper_consequence_source_entry_typed_coverage_group_map: (
            CanonicalKeeperConsequenceSourceEntryTypedCoverageGroupMapProjection
        ),
    ) -> tuple[
        CanonicalKeeperConsequenceSourceBucketProjection,
        CanonicalKeeperOwningEntityConsequenceMembershipProjection,
        CanonicalKeeperConsequenceSourceEntityEdgeProjection,
    ]:
        def _typed_coverage_group_keys(source_index_keys: list[str]) -> list[str]:
            group_keys: set[str] = set()
            for source_index_key in source_index_keys:
                typed_coverage_group = (
                    keeper_consequence_source_entry_typed_coverage_group_map.groups_by_key.get(
                        source_index_key
                    )
                )
                if typed_coverage_group is not None:
                    group_keys.add(typed_coverage_group.group_key)
            return sorted(group_keys)

        return (
            CanonicalKeeperConsequenceSourceBucketProjection(
                buckets=[
                    bucket.model_copy(
                        update={
                            "typed_coverage_group_keys": _typed_coverage_group_keys(
                                bucket.source_index_keys
                            )
                        },
                        deep=True,
                    )
                    for bucket in keeper_consequence_source_buckets.buckets
                ]
            ),
            CanonicalKeeperOwningEntityConsequenceMembershipProjection(
                memberships_by_key={
                    membership_key: membership.model_copy(
                        update={
                            "typed_coverage_group_keys": _typed_coverage_group_keys(
                                membership.source_index_keys
                            )
                        },
                        deep=True,
                    )
                    for membership_key, membership in (
                        keeper_owning_entity_consequence_memberships.memberships_by_key.items()
                    )
                }
            ),
            CanonicalKeeperConsequenceSourceEntityEdgeProjection(
                edges=[
                    edge.model_copy(
                        update={
                            "typed_coverage_group_keys": _typed_coverage_group_keys(
                                edge.source_index_keys
                            )
                        },
                        deep=True,
                    )
                    for edge in keeper_consequence_source_entity_edges.edges
                ]
            ),
        )

    def _build_keeper_consequence_typed_coverage_group_owner_coverages(
        self,
        *,
        keeper_consequence_source_buckets: CanonicalKeeperConsequenceSourceBucketProjection,
        keeper_owning_entity_consequence_memberships: (
            CanonicalKeeperOwningEntityConsequenceMembershipProjection
        ),
        keeper_consequence_source_entity_edges: (
            CanonicalKeeperConsequenceSourceEntityEdgeProjection
        ),
    ) -> CanonicalKeeperConsequenceTypedCoverageGroupOwnerCoverageProjection:
        coverages: list[CanonicalKeeperConsequenceTypedCoverageGroupOwnerCoverage] = []

        coverages.extend(
            CanonicalKeeperConsequenceTypedCoverageGroupOwnerCoverage(
                coverage_key=self._build_keeper_consequence_typed_relation_group_coverage_key(
                    coverage_kind=(
                        CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.BUCKET
                    ),
                    owner_key=bucket.bucket_key,
                ),
                owner_coverage_key=self._build_keeper_consequence_typed_relation_group_coverage_key(
                    coverage_kind=(
                        CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.BUCKET
                    ),
                    owner_key=bucket.bucket_key,
                ),
                coverage_kind=CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.BUCKET,
                owner_key=bucket.bucket_key,
                typed_coverage_group_keys=list(bucket.typed_coverage_group_keys),
                typed_coverage_group_count=len(bucket.typed_coverage_group_keys),
                source_index_keys=list(bucket.source_index_keys),
                relation_keys=list(bucket.relation_keys),
                typed_relation_group_keys=list(bucket.typed_relation_group_keys),
                typed_relation_group_coverage_keys=list(
                    bucket.typed_relation_group_coverage_keys
                ),
                bucket_key=bucket.bucket_key,
            )
            for bucket in keeper_consequence_source_buckets.buckets
        )
        coverages.extend(
            CanonicalKeeperConsequenceTypedCoverageGroupOwnerCoverage(
                coverage_key=self._build_keeper_consequence_typed_relation_group_coverage_key(
                    coverage_kind=(
                        CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.MEMBERSHIP
                    ),
                    owner_key=membership.membership_key,
                ),
                owner_coverage_key=self._build_keeper_consequence_typed_relation_group_coverage_key(
                    coverage_kind=(
                        CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.MEMBERSHIP
                    ),
                    owner_key=membership.membership_key,
                ),
                coverage_kind=(
                    CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.MEMBERSHIP
                ),
                owner_key=membership.membership_key,
                typed_coverage_group_keys=list(membership.typed_coverage_group_keys),
                typed_coverage_group_count=len(membership.typed_coverage_group_keys),
                source_index_keys=list(membership.source_index_keys),
                relation_keys=list(membership.relation_keys),
                typed_relation_group_keys=list(membership.typed_relation_group_keys),
                typed_relation_group_coverage_keys=list(
                    membership.typed_relation_group_coverage_keys
                ),
                membership_key=membership.membership_key,
            )
            for membership in sorted(
                keeper_owning_entity_consequence_memberships.memberships_by_key.values(),
                key=lambda item: item.membership_key,
            )
        )
        coverages.extend(
            CanonicalKeeperConsequenceTypedCoverageGroupOwnerCoverage(
                coverage_key=self._build_keeper_consequence_typed_relation_group_coverage_key(
                    coverage_kind=(
                        CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.EDGE
                    ),
                    owner_key=edge.edge_key,
                ),
                owner_coverage_key=self._build_keeper_consequence_typed_relation_group_coverage_key(
                    coverage_kind=(
                        CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.EDGE
                    ),
                    owner_key=edge.edge_key,
                ),
                coverage_kind=CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.EDGE,
                owner_key=edge.edge_key,
                typed_coverage_group_keys=list(edge.typed_coverage_group_keys),
                typed_coverage_group_count=len(edge.typed_coverage_group_keys),
                source_index_keys=list(edge.source_index_keys),
                relation_keys=list(edge.relation_keys),
                typed_relation_group_keys=list(edge.typed_relation_group_keys),
                typed_relation_group_coverage_keys=list(
                    edge.typed_relation_group_coverage_keys
                ),
                edge_key=edge.edge_key,
            )
            for edge in keeper_consequence_source_entity_edges.edges
        )
        coverages.sort(key=lambda item: (item.coverage_kind.value, item.owner_key))
        return CanonicalKeeperConsequenceTypedCoverageGroupOwnerCoverageProjection(
            coverages=coverages
        )

    def _build_keeper_consequence_typed_coverage_group_owner_coverage_map(
        self,
        *,
        keeper_consequence_typed_coverage_group_owner_coverages: (
            CanonicalKeeperConsequenceTypedCoverageGroupOwnerCoverageProjection
        ),
    ) -> CanonicalKeeperConsequenceTypedCoverageGroupOwnerCoverageMapProjection:
        return CanonicalKeeperConsequenceTypedCoverageGroupOwnerCoverageMapProjection(
            coverages_by_key={
                coverage.owner_coverage_key: coverage.model_copy(deep=True)
                for coverage in keeper_consequence_typed_coverage_group_owner_coverages.coverages
            }
        )

    def _apply_keeper_consequence_typed_coverage_group_owner_coverage_backrefs(
        self,
        *,
        keeper_consequence_source_buckets: CanonicalKeeperConsequenceSourceBucketProjection,
        keeper_owning_entity_consequence_memberships: (
            CanonicalKeeperOwningEntityConsequenceMembershipProjection
        ),
        keeper_consequence_source_entity_edges: (
            CanonicalKeeperConsequenceSourceEntityEdgeProjection
        ),
        keeper_consequence_typed_coverage_group_owner_coverage_map: (
            CanonicalKeeperConsequenceTypedCoverageGroupOwnerCoverageMapProjection
        ),
    ) -> tuple[
        CanonicalKeeperConsequenceSourceBucketProjection,
        CanonicalKeeperOwningEntityConsequenceMembershipProjection,
        CanonicalKeeperConsequenceSourceEntityEdgeProjection,
    ]:
        def _owner_coverage_keys(
            *,
            coverage_kind: CanonicalKeeperConsequenceTypedRelationGroupCoverageKind,
            owner_key: str,
        ) -> list[str]:
            coverage_key = self._build_keeper_consequence_typed_relation_group_coverage_key(
                coverage_kind=coverage_kind,
                owner_key=owner_key,
            )
            owner_coverage = (
                keeper_consequence_typed_coverage_group_owner_coverage_map.coverages_by_key.get(
                    coverage_key
                )
            )
            if owner_coverage is None:
                return []
            return [owner_coverage.owner_coverage_key]

        return (
            CanonicalKeeperConsequenceSourceBucketProjection(
                buckets=[
                    bucket.model_copy(
                        update={
                            "typed_coverage_group_owner_coverage_keys": _owner_coverage_keys(
                                coverage_kind=(
                                    CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.BUCKET
                                ),
                                owner_key=bucket.bucket_key,
                            )
                        },
                        deep=True,
                    )
                    for bucket in keeper_consequence_source_buckets.buckets
                ]
            ),
            CanonicalKeeperOwningEntityConsequenceMembershipProjection(
                memberships_by_key={
                    membership_key: membership.model_copy(
                        update={
                            "typed_coverage_group_owner_coverage_keys": _owner_coverage_keys(
                                coverage_kind=(
                                    CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.MEMBERSHIP
                                ),
                                owner_key=membership.membership_key,
                            )
                        },
                        deep=True,
                    )
                    for membership_key, membership in (
                        keeper_owning_entity_consequence_memberships.memberships_by_key.items()
                    )
                }
            ),
            CanonicalKeeperConsequenceSourceEntityEdgeProjection(
                edges=[
                    edge.model_copy(
                        update={
                            "typed_coverage_group_owner_coverage_keys": _owner_coverage_keys(
                                coverage_kind=(
                                    CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.EDGE
                                ),
                                owner_key=edge.edge_key,
                            )
                        },
                        deep=True,
                    )
                    for edge in keeper_consequence_source_entity_edges.edges
                ]
            ),
        )

    def _apply_keeper_consequence_source_entry_typed_coverage_group_owner_coverage_backrefs(
        self,
        *,
        keeper_consequence_source_entry_typed_coverage_groups: (
            CanonicalKeeperConsequenceSourceEntryTypedCoverageGroupProjection
        ),
        keeper_consequence_typed_coverage_group_owner_coverage_map: (
            CanonicalKeeperConsequenceTypedCoverageGroupOwnerCoverageMapProjection
        ),
    ) -> CanonicalKeeperConsequenceSourceEntryTypedCoverageGroupProjection:
        owner_coverage_keys_by_group_key: dict[str, set[str]] = {}
        bucket_owner_coverage_keys_by_group_key: dict[str, set[str]] = {}
        membership_owner_coverage_keys_by_group_key: dict[str, set[str]] = {}
        edge_owner_coverage_keys_by_group_key: dict[str, set[str]] = {}
        for owner_coverage in (
            keeper_consequence_typed_coverage_group_owner_coverage_map.coverages_by_key.values()
        ):
            for group_key in owner_coverage.typed_coverage_group_keys:
                owner_coverage_keys_by_group_key.setdefault(group_key, set()).add(
                    owner_coverage.owner_coverage_key
                )
                if (
                    owner_coverage.coverage_kind
                    == CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.BUCKET
                ):
                    bucket_owner_coverage_keys_by_group_key.setdefault(
                        group_key,
                        set(),
                    ).add(owner_coverage.owner_coverage_key)
                elif (
                    owner_coverage.coverage_kind
                    == CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.MEMBERSHIP
                ):
                    membership_owner_coverage_keys_by_group_key.setdefault(
                        group_key,
                        set(),
                    ).add(owner_coverage.owner_coverage_key)
                elif (
                    owner_coverage.coverage_kind
                    == CanonicalKeeperConsequenceTypedRelationGroupCoverageKind.EDGE
                ):
                    edge_owner_coverage_keys_by_group_key.setdefault(
                        group_key,
                        set(),
                    ).add(owner_coverage.owner_coverage_key)

        return CanonicalKeeperConsequenceSourceEntryTypedCoverageGroupProjection(
            groups=[
                group.model_copy(
                    update={
                        "owner_coverage_keys": sorted(
                            owner_coverage_keys_by_group_key.get(group.group_key, set())
                        ),
                        "bucket_owner_coverage_keys": sorted(
                            bucket_owner_coverage_keys_by_group_key.get(
                                group.group_key,
                                set(),
                            )
                        ),
                        "membership_owner_coverage_keys": sorted(
                            membership_owner_coverage_keys_by_group_key.get(
                                group.group_key,
                                set(),
                            )
                        ),
                        "edge_owner_coverage_keys": sorted(
                            edge_owner_coverage_keys_by_group_key.get(
                                group.group_key,
                                set(),
                            )
                        ),
                    },
                    deep=True,
                )
                for group in keeper_consequence_source_entry_typed_coverage_groups.groups
            ]
        )

    def _apply_keeper_consequence_source_entry_relation_backrefs(
        self,
        *,
        keeper_consequence_source_buckets: CanonicalKeeperConsequenceSourceBucketProjection,
        keeper_owning_entity_consequence_memberships: (
            CanonicalKeeperOwningEntityConsequenceMembershipProjection
        ),
        keeper_consequence_source_entity_edges: (
            CanonicalKeeperConsequenceSourceEntityEdgeProjection
        ),
        keeper_consequence_source_entry_relation_map: (
            CanonicalKeeperConsequenceSourceEntryRelationMapProjection
        ),
    ) -> tuple[
        CanonicalKeeperConsequenceSourceBucketProjection,
        CanonicalKeeperOwningEntityConsequenceMembershipProjection,
        CanonicalKeeperConsequenceSourceEntityEdgeProjection,
    ]:
        bucket_relation_keys_by_bucket_key: dict[str, set[str]] = {}
        membership_relation_keys_by_membership_key: dict[str, set[str]] = {}
        edge_relation_keys_by_edge_key: dict[str, set[str]] = {}

        for relation_key, relation in (
            keeper_consequence_source_entry_relation_map.relations_by_key.items()
        ):
            if relation.relation_kind == CanonicalKeeperConsequenceSourceEntryRelationKind.BUCKET:
                bucket_relation_keys_by_bucket_key.setdefault(relation.related_key, set()).add(
                    relation_key
                )
            elif (
                relation.relation_kind
                == CanonicalKeeperConsequenceSourceEntryRelationKind.MEMBERSHIP
            ):
                membership_relation_keys_by_membership_key.setdefault(
                    relation.related_key,
                    set(),
                ).add(relation_key)
            elif relation.relation_kind == CanonicalKeeperConsequenceSourceEntryRelationKind.EDGE:
                edge_relation_keys_by_edge_key.setdefault(relation.related_key, set()).add(
                    relation_key
                )

        return (
            CanonicalKeeperConsequenceSourceBucketProjection(
                buckets=[
                    bucket.model_copy(
                        update={
                            "relation_keys": sorted(
                                bucket_relation_keys_by_bucket_key.get(
                                    bucket.bucket_key,
                                    set(),
                                )
                            )
                        },
                        deep=True,
                    )
                    for bucket in keeper_consequence_source_buckets.buckets
                ]
            ),
            CanonicalKeeperOwningEntityConsequenceMembershipProjection(
                memberships_by_key={
                    membership_key: membership.model_copy(
                        update={
                            "relation_keys": sorted(
                                membership_relation_keys_by_membership_key.get(
                                    membership_key,
                                    set(),
                                )
                            )
                        },
                        deep=True,
                    )
                    for membership_key, membership in (
                        keeper_owning_entity_consequence_memberships.memberships_by_key.items()
                    )
                }
            ),
            CanonicalKeeperConsequenceSourceEntityEdgeProjection(
                edges=[
                    edge.model_copy(
                        update={
                            "relation_keys": sorted(
                                edge_relation_keys_by_edge_key.get(edge.edge_key, set())
                            )
                        },
                        deep=True,
                    )
                    for edge in keeper_consequence_source_entity_edges.edges
                ]
            ),
        )

    def _apply_keeper_consequence_source_index_relation_backrefs(
        self,
        *,
        keeper_consequence_source_index: CanonicalKeeperConsequenceSourceIndexProjection,
        keeper_consequence_source_entry_relation_map: (
            CanonicalKeeperConsequenceSourceEntryRelationMapProjection
        ),
    ) -> CanonicalKeeperConsequenceSourceIndexProjection:
        relation_keys_by_source_index_key: dict[str, set[str]] = {}
        bucket_relation_keys_by_source_index_key: dict[str, set[str]] = {}
        membership_relation_keys_by_source_index_key: dict[str, set[str]] = {}
        edge_relation_keys_by_source_index_key: dict[str, set[str]] = {}
        for relation_key, relation in (
            keeper_consequence_source_entry_relation_map.relations_by_key.items()
        ):
            relation_keys_by_source_index_key.setdefault(
                relation.source_index_key,
                set(),
            ).add(relation_key)
            if relation.relation_kind == CanonicalKeeperConsequenceSourceEntryRelationKind.BUCKET:
                bucket_relation_keys_by_source_index_key.setdefault(
                    relation.source_index_key,
                    set(),
                ).add(relation_key)
            elif (
                relation.relation_kind
                == CanonicalKeeperConsequenceSourceEntryRelationKind.MEMBERSHIP
            ):
                membership_relation_keys_by_source_index_key.setdefault(
                    relation.source_index_key,
                    set(),
                ).add(relation_key)
            elif relation.relation_kind == CanonicalKeeperConsequenceSourceEntryRelationKind.EDGE:
                edge_relation_keys_by_source_index_key.setdefault(
                    relation.source_index_key,
                    set(),
                ).add(relation_key)

        return CanonicalKeeperConsequenceSourceIndexProjection(
            entries=[
                entry.model_copy(
                    update={
                        "relation_keys": sorted(
                            relation_keys_by_source_index_key.get(
                                entry.source_index_key,
                                set(),
                            )
                        ),
                        "bucket_relation_keys": sorted(
                            bucket_relation_keys_by_source_index_key.get(
                                entry.source_index_key,
                                set(),
                            )
                        ),
                        "membership_relation_keys": sorted(
                            membership_relation_keys_by_source_index_key.get(
                                entry.source_index_key,
                                set(),
                            )
                        ),
                        "edge_relation_keys": sorted(
                            edge_relation_keys_by_source_index_key.get(
                                entry.source_index_key,
                                set(),
                            )
                        ),
                    },
                    deep=True,
                )
                for entry in keeper_consequence_source_index.entries
            ]
        )

    def _apply_keeper_consequence_source_index_typed_relation_group_key_aliases(
        self,
        *,
        keeper_consequence_source_index: CanonicalKeeperConsequenceSourceIndexProjection,
        keeper_consequence_source_entry_typed_relation_group_map: (
            CanonicalKeeperConsequenceSourceEntryTypedRelationGroupMapProjection
        ),
    ) -> CanonicalKeeperConsequenceSourceIndexProjection:
        group_keys_by_source_index_key = {
            group.source_index_key: group.group_key
            for group in (
                keeper_consequence_source_entry_typed_relation_group_map.groups_by_key.values()
            )
        }
        return CanonicalKeeperConsequenceSourceIndexProjection(
            entries=[
                entry.model_copy(
                    update={
                        "typed_relation_group_key": group_keys_by_source_index_key.get(
                            entry.source_index_key
                        )
                    },
                    deep=True,
                )
                for entry in keeper_consequence_source_index.entries
            ]
        )

    def _apply_keeper_consequence_source_entry_typed_relation_group_backrefs(
        self,
        *,
        keeper_consequence_source_buckets: CanonicalKeeperConsequenceSourceBucketProjection,
        keeper_owning_entity_consequence_memberships: (
            CanonicalKeeperOwningEntityConsequenceMembershipProjection
        ),
        keeper_consequence_source_entity_edges: (
            CanonicalKeeperConsequenceSourceEntityEdgeProjection
        ),
        keeper_consequence_source_entry_typed_relation_group_map: (
            CanonicalKeeperConsequenceSourceEntryTypedRelationGroupMapProjection
        ),
    ) -> tuple[
        CanonicalKeeperConsequenceSourceBucketProjection,
        CanonicalKeeperOwningEntityConsequenceMembershipProjection,
        CanonicalKeeperConsequenceSourceEntityEdgeProjection,
    ]:
        group_keys_by_source_index_key = {
            group.source_index_key: group.group_key
            for group in (
                keeper_consequence_source_entry_typed_relation_group_map.groups_by_key.values()
            )
        }

        def _group_keys_for_source_index_keys(source_index_keys: list[str]) -> list[str]:
            return sorted(
                {
                    group_keys_by_source_index_key[source_index_key]
                    for source_index_key in source_index_keys
                    if source_index_key in group_keys_by_source_index_key
                }
            )

        return (
            CanonicalKeeperConsequenceSourceBucketProjection(
                buckets=[
                    bucket.model_copy(
                        update={
                            "typed_relation_group_keys": _group_keys_for_source_index_keys(
                                bucket.source_index_keys
                            )
                        },
                        deep=True,
                    )
                    for bucket in keeper_consequence_source_buckets.buckets
                ]
            ),
            CanonicalKeeperOwningEntityConsequenceMembershipProjection(
                memberships_by_key={
                    membership_key: membership.model_copy(
                        update={
                            "typed_relation_group_keys": _group_keys_for_source_index_keys(
                                membership.source_index_keys
                            )
                        },
                        deep=True,
                    )
                    for membership_key, membership in (
                        keeper_owning_entity_consequence_memberships.memberships_by_key.items()
                    )
                }
            ),
            CanonicalKeeperConsequenceSourceEntityEdgeProjection(
                edges=[
                    edge.model_copy(
                        update={
                            "typed_relation_group_keys": _group_keys_for_source_index_keys(
                                edge.source_index_keys
                            )
                        },
                        deep=True,
                    )
                    for edge in keeper_consequence_source_entity_edges.edges
                ]
            ),
        )

    def build_canonical_projection(
        self,
        *,
        session: SessionState,
        viewer_id: str | None,
        viewer_role: ViewerRole,
    ) -> CanonicalWorldProjection | None:
        canonical_state = session.canonical_state
        if canonical_state is None:
            return None
        if viewer_role != ViewerRole.KEEPER and viewer_id in session.investigator_scenes:
            # Viewer-local focus is not a mutation of the Keeper's canonical focus.
            own_scene_id = session.investigator_scenes[viewer_id].scene_id
            canonical_state = canonical_state.model_copy(
                update={"active_scene_id": own_scene_id, "current_location_ref": own_scene_id}
            )
        scene_by_id = {scene.scene_id: scene for scene in session.scenario.scenes}
        beat_by_id = {beat.beat_id: beat for beat in session.scenario.beats}
        clue_by_id = {clue.clue_id: clue for clue in session.scenario.clues}
        npc_by_id = {npc.npc_id: npc for npc in session.scenario.npcs}
        projected_current_scene = project_current_scene_for_viewer(
            session,
            viewer_id=viewer_id,
            viewer_role=viewer_role,
        )
        visible_scene_ids = {
            scene.scene_id
            for scene in session.scenario.scenes
            if viewer_role == ViewerRole.KEEPER
            or (
                scene.revealed
                and is_visible_to_viewer(
                    visibility_scope=scene.visibility_scope,
                    visible_to=scene.visible_to,
                    viewer_id=viewer_id,
                    viewer_role=viewer_role,
                )
            )
        }
        hidden_scene_ids = set(scene_by_id) - visible_scene_ids

        def project_scene_ref(scene_ref: str | None) -> str | None:
            if scene_ref is None or viewer_role == ViewerRole.KEEPER:
                return scene_ref
            if scene_ref in visible_scene_ids:
                return scene_ref
            if scene_ref == canonical_state.active_scene_id:
                return projected_current_scene.scene_id
            return None

        def reference_is_public_safe(reference: str) -> bool:
            return not any(scene_id in reference for scene_id in hidden_scene_ids)

        scene_projections: list[CanonicalSceneProjection] = []
        for scene_id, runtime in canonical_state.scene_runtime.items():
            scene = scene_by_id.get(scene_id)
            if viewer_role != ViewerRole.KEEPER:
                if scene is None or not scene.revealed:
                    continue
                if not is_visible_to_viewer(
                    visibility_scope=scene.visibility_scope,
                    visible_to=scene.visible_to,
                    viewer_id=viewer_id,
                    viewer_role=viewer_role,
                ):
                    continue
            scene_projections.append(
                CanonicalSceneProjection(
                    scene_id=scene_id,
                    title=scene.title if scene is not None else scene_id,
                    phase=scene.phase if scene is not None else None,
                    status=runtime.status,
                    entry_count=runtime.entry_count,
                    is_active=scene_id == canonical_state.active_scene_id,
                    available_transitions=(
                        list(runtime.available_transitions)
                        if viewer_role == ViewerRole.KEEPER
                        else [
                            scene_id
                            for scene_id in runtime.available_transitions
                            if scene_id in visible_scene_ids
                        ]
                    ),
                    flags=list(runtime.flags),
                )
            )
        if (
            viewer_role != ViewerRole.KEEPER
            and canonical_state.active_scene_id in hidden_scene_ids
            and (
                active_runtime := canonical_state.scene_runtime.get(
                    canonical_state.active_scene_id
                )
            )
            is not None
        ):
            scene_projections.append(
                CanonicalSceneProjection(
                    scene_id=projected_current_scene.scene_id,
                    title=projected_current_scene.title,
                    phase=projected_current_scene.phase,
                    status=active_runtime.status,
                    entry_count=active_runtime.entry_count,
                    is_active=True,
                    available_transitions=[
                        scene_id
                        for scene_id in active_runtime.available_transitions
                        if scene_id in visible_scene_ids
                    ],
                    flags=[],
                )
            )

        beat_projections: list[CanonicalBeatProjection] = []
        for beat in session.scenario.beats:
            runtime = canonical_state.beat_runtime.get(beat.beat_id)
            if runtime is None:
                continue
            if viewer_role != ViewerRole.KEEPER and requires_keeper_outcome(session, beat):
                # Outcome attestations may be Keeper-only or scoped to a group.
                # The public narration, not internal beat status, conveys them.
                continue
            if viewer_role != ViewerRole.KEEPER and runtime.status not in {
                CanonicalBeatStatus.CURRENT,
                CanonicalBeatStatus.COMPLETED,
            }:
                continue
            bound_scene_ids = list(runtime.bound_scene_ids)
            if viewer_role != ViewerRole.KEEPER:
                bound_scene_ids = [
                    scene_id
                    for scene_id in bound_scene_ids
                    if (scene := scene_by_id.get(scene_id)) is not None
                    and scene.revealed
                    and is_visible_to_viewer(
                        visibility_scope=scene.visibility_scope,
                        visible_to=scene.visible_to,
                        viewer_id=viewer_id,
                        viewer_role=viewer_role,
                    )
                ]
                if not bound_scene_ids:
                    continue
            beat_projections.append(
                CanonicalBeatProjection(
                    beat_id=beat.beat_id,
                    title=beat.title,
                    status=runtime.status,
                    bound_scene_ids=bound_scene_ids,
                    entry_count=runtime.entry_count,
                    flags=list(runtime.flags),
                )
                )

        visible_beat_ids = {beat.beat_id for beat in beat_projections}
        beat_owned_fallback_projections: list[CanonicalBeatOwnedFallbackProjection] = []
        if viewer_role == ViewerRole.KEEPER:
            for source_beat_id, runtime in canonical_state.beat_owned_fallback_runtime.items():
                source_beat = beat_by_id.get(source_beat_id)
                beat_owned_fallback_projections.append(
                    CanonicalBeatOwnedFallbackProjection(
                        source_beat_id=source_beat_id,
                        source_beat_title=source_beat.title if source_beat is not None else source_beat_id,
                        follow_up_beat_refs=list(runtime.follow_up_beat_refs),
                        normalized_source_refs=[
                            item.model_copy(deep=True) for item in runtime.normalized_source_refs
                        ],
                        ownership_mode=runtime.ownership_mode,
                        applied_by_action_id=runtime.applied_by_action_id,
                        applied_at_version=runtime.applied_at_version,
                    )
                )

        scene_gate_owned_residual_projections: list[
            CanonicalSceneGateOwnedResidualProjection
        ] = []
        if viewer_role == ViewerRole.KEEPER:
            for target_scene_id, runtime in canonical_state.scene_gate_owned_residual_runtime.items():
                target_scene = scene_by_id.get(target_scene_id)
                scene_gate_owned_residual_projections.append(
                    CanonicalSceneGateOwnedResidualProjection(
                        target_scene_id=target_scene_id,
                        target_scene_title=(
                            target_scene.title if target_scene is not None else target_scene_id
                        ),
                        gate_id=runtime.gate_id,
                        residual_beat_refs=list(runtime.residual_beat_refs),
                        residual_gate_refs=list(runtime.residual_gate_refs),
                        normalized_source_refs=[
                            item.model_copy(deep=True) for item in runtime.normalized_source_refs
                        ],
                        ownership_mode=runtime.ownership_mode,
                        residual_source=runtime.residual_source,
                        applied_by_action_id=runtime.applied_by_action_id,
                        applied_at_version=runtime.applied_at_version,
                    )
                )

        unresolved_residual_projections: list[CanonicalUnresolvedResidualProjection] = []
        if viewer_role == ViewerRole.KEEPER:
            for unresolved_id, runtime in canonical_state.unresolved_residual_runtime.items():
                unresolved_residual_projections.append(
                    CanonicalUnresolvedResidualProjection(
                        unresolved_id=unresolved_id,
                        source_beat_ids=list(runtime.source_beat_ids),
                        residual_scene_refs=list(runtime.residual_scene_refs),
                        residual_beat_refs=list(runtime.residual_beat_refs),
                        residual_gate_refs=list(runtime.residual_gate_refs),
                        normalized_source_refs=[
                            item.model_copy(deep=True) for item in runtime.normalized_source_refs
                        ],
                        unresolved_scope=runtime.unresolved_scope,
                        unresolved_mode=runtime.unresolved_mode,
                        unresolved_source_kind=runtime.unresolved_source_kind,
                        applied_by_action_id=runtime.applied_by_action_id,
                        applied_at_version=runtime.applied_at_version,
                    )
                )

        gate_projections: list[CanonicalSceneGateProjection] = []
        for target_scene_id, runtime in canonical_state.scene_gate_runtime.items():
            target_scene = scene_by_id.get(target_scene_id)
            if target_scene is None:
                continue
            if viewer_role != ViewerRole.KEEPER:
                if not target_scene.revealed:
                    continue
                if not is_visible_to_viewer(
                    visibility_scope=target_scene.visibility_scope,
                    visible_to=target_scene.visible_to,
                    viewer_id=viewer_id,
                    viewer_role=viewer_role,
                ):
                    continue
            gate_projections.append(
                CanonicalSceneGateProjection(
                    gate_id=(
                        runtime.gate_id
                        if viewer_role == ViewerRole.KEEPER
                        or reference_is_public_safe(runtime.gate_id)
                        else f"gate.public-current-to.{target_scene_id}"
                    ),
                    target_scene_id=target_scene_id,
                    target_scene_title=target_scene.title,
                    source_scene_id=project_scene_ref(runtime.source_scene_id),
                    status=runtime.status,
                    source_kind=(CanonicalSceneGateSource.UNKNOWN
                                 if viewer_role != ViewerRole.KEEPER and runtime.source_kind == CanonicalSceneGateSource.CLUE_DISCOVERY
                                 else runtime.source_kind),
                    source_refs=(
                        list(runtime.source_refs)
                        if viewer_role == ViewerRole.KEEPER
                        else [
                            reference
                            for reference in runtime.source_refs
                            if runtime.source_kind != CanonicalSceneGateSource.CLUE_DISCOVERY and reference_is_public_safe(reference)
                        ]
                    ),
                    available_from_scene_ids=[
                        projected
                        for scene_id in runtime.available_from_scene_ids
                        if (projected := project_scene_ref(scene_id)) is not None
                    ],
                )
            )

        objective_projections: list[CanonicalObjectiveProjection] = []
        visible_gate_refs = {gate.target_scene_id for gate in gate_projections}
        for objective_id, runtime in canonical_state.objective_runtime.items():
            if viewer_role != ViewerRole.KEEPER:
                if runtime.status != CanonicalObjectiveStatus.ACTIVE:
                    continue
                if not is_visible_to_viewer(
                    visibility_scope=VisibilityScope(runtime.visibility_scope.value),
                    visible_to=runtime.visible_to,
                    viewer_id=viewer_id,
                    viewer_role=viewer_role,
                ):
                    continue
                visible_bound_scene_ids = [
                    scene_id
                    for scene_id in runtime.bound_scene_ids
                    if (scene := scene_by_id.get(scene_id)) is not None
                    and scene.revealed
                    and is_visible_to_viewer(
                        visibility_scope=scene.visibility_scope,
                        visible_to=scene.visible_to,
                        viewer_id=viewer_id,
                        viewer_role=viewer_role,
                    )
                ]
                if runtime.bound_scene_ids and not visible_bound_scene_ids:
                    continue
            target_scene = scene_by_id.get(runtime.scene_id or "")
            objective_projections.append(
                CanonicalObjectiveProjection(
                    objective_id=objective_id,
                    text=runtime.text,
                    scene_id=runtime.scene_id,
                    scene_title=target_scene.title if target_scene is not None else None,
                    beat_id=runtime.beat_id,
                    status=runtime.status,
                    activation_source=runtime.activation_source,
                    completion_source=runtime.completion_source,
                    consequence_source=(
                        runtime.consequence_source
                        if viewer_role == ViewerRole.KEEPER
                        else None
                    ),
                    attribution_mode=(
                        runtime.attribution_mode
                        if viewer_role == ViewerRole.KEEPER
                        else None
                    ),
                    triggered_gate_refs=(
                        list(runtime.triggered_gate_refs)
                        if viewer_role == ViewerRole.KEEPER
                        else [
                            gate_ref
                            for gate_ref in runtime.triggered_gate_refs
                            if gate_ref in visible_gate_refs
                        ]
                    ),
                    triggered_beat_refs=list(runtime.triggered_beat_refs)
                    if viewer_role == ViewerRole.KEEPER
                    else [
                        beat_ref
                        for beat_ref in runtime.triggered_beat_refs
                        if beat_ref in visible_beat_ids
                    ],
                    normalized_source_refs=(
                        [item.model_copy(deep=True) for item in runtime.normalized_source_refs]
                        if viewer_role == ViewerRole.KEEPER
                        else []
                    ),
                    linked_next_beat_refs=list(runtime.linked_next_beat_refs)
                    if viewer_role == ViewerRole.KEEPER
                    else [
                        beat_ref
                        for beat_ref in runtime.linked_next_beat_refs
                        if beat_ref in visible_beat_ids
                    ],
                    next_beat_attribution_mode=(
                        runtime.next_beat_attribution_mode
                        if viewer_role == ViewerRole.KEEPER
                        else None
                    ),
                    applied_by_action_id=(
                        runtime.applied_by_action_id
                        if viewer_role == ViewerRole.KEEPER
                        else None
                    ),
                    applied_at_version=(
                        runtime.applied_at_version
                        if viewer_role == ViewerRole.KEEPER
                        else None
                    ),
                )
            )

        clue_projections: list[CanonicalClueProjection] = []
        for clue_id, runtime in canonical_state.clue_runtime.items():
            clue = clue_by_id.get(clue_id)
            if clue is None:
                continue
            if not is_visible_to_viewer(
                visibility_scope=VisibilityScope(runtime.visibility_scope.value),
                visible_to=runtime.visible_to,
                viewer_id=viewer_id,
                viewer_role=viewer_role,
            ):
                continue
            owner_actor_ids = list(runtime.owner_actor_ids)
            visible_to = list(runtime.visible_to)
            if viewer_role != ViewerRole.KEEPER:
                owner_actor_ids = [actor_id for actor_id in owner_actor_ids if actor_id == viewer_id]
                visible_to = [actor_id for actor_id in visible_to if actor_id == viewer_id]
            clue_projections.append(
                CanonicalClueProjection(
                    clue_id=clue_id,
                    title=clue.title,
                    status=clue.status.value,
                    discovered=runtime.discovered,
                    revealed=runtime.revealed,
                    reveal_source=runtime.reveal_source,
                    fail_forward_revealed=runtime.fail_forward_revealed,
                    owner_actor_ids=owner_actor_ids,
                    visible_to=visible_to,
                )
            )

        npc_projections: list[CanonicalNpcProjection] = []
        for npc_id, runtime in canonical_state.npc_runtime.items():
            npc = npc_by_id.get(npc_id)
            if npc is None:
                continue
            if viewer_role != ViewerRole.KEEPER and not is_npc_known_to_investigator(runtime, viewer_id):
                continue
            remote_npc = viewer_role != ViewerRole.KEEPER and (
                not runtime.present_in_scene
                or runtime.active_scene_id != canonical_state.active_scene_id
            )
            last_seen = canonical_state.npc_last_seen_by_actor.get(viewer_id or "", {}).get(npc_id)
            npc_projections.append(
                CanonicalNpcProjection(
                    npc_id=npc_id,
                    name=npc.name,
                    role=npc.role,
                    known_to_investigators=runtime.known_to_investigators,
                    present_in_scene=runtime.present_in_scene and not remote_npc,
                    active_scene_id=None if remote_npc else project_scene_ref(runtime.active_scene_id),
                    last_seen_scene_title=last_seen.scene_title if last_seen is not None else None,
                    last_seen_at=last_seen.observed_at if last_seen is not None else None,
                    stance="当前地点尚未确认" if remote_npc else runtime.stance,
                    state_tags=(
                        list(runtime.state_tags)
                        if viewer_role == ViewerRole.KEEPER
                        else []
                    ),
                    combat_capable=runtime.combat_capable and not remote_npc,
                    max_hit_points=(
                        runtime.max_hit_points
                        if viewer_role == ViewerRole.KEEPER
                        else None
                    ),
                    current_hit_points=(
                        runtime.current_hit_points
                        if viewer_role == ViewerRole.KEEPER
                        else None
                    ),
                    combat_status=None if remote_npc else runtime.combat_status,
                    fighting_maneuver_effects=list(
                        runtime.fighting_maneuver_effects
                    ) if not remote_npc else [],
                )
            )

        active_scene = scene_by_id.get(canonical_state.active_scene_id or "")
        visible_beat_id_list = [beat.beat_id for beat in beat_projections]
        keeper_consequence_source_index = (
            self._build_keeper_consequence_source_index(
                objective_projections=objective_projections,
                beat_owned_fallback_projections=beat_owned_fallback_projections,
                scene_gate_owned_residual_projections=scene_gate_owned_residual_projections,
                unresolved_residual_projections=unresolved_residual_projections,
            )
            if viewer_role == ViewerRole.KEEPER
            else None
        )
        keeper_consequence_source_buckets = (
            self._build_keeper_consequence_source_buckets(
                keeper_consequence_source_index=keeper_consequence_source_index,
            )
            if keeper_consequence_source_index is not None
            else None
        )
        keeper_owning_entity_consequence_memberships = (
            self._build_keeper_owning_entity_consequence_memberships(
                keeper_consequence_source_index=keeper_consequence_source_index,
            )
            if keeper_consequence_source_index is not None
            else None
        )
        if (
            keeper_consequence_source_buckets is not None
            and keeper_owning_entity_consequence_memberships is not None
        ):
            (
                keeper_consequence_source_buckets,
                keeper_owning_entity_consequence_memberships,
            ) = self._build_keeper_source_entity_cross_links(
                keeper_consequence_source_buckets=keeper_consequence_source_buckets,
                keeper_owning_entity_consequence_memberships=(
                    keeper_owning_entity_consequence_memberships
                ),
            )
        keeper_consequence_source_bucket_map = (
            self._build_keeper_consequence_source_bucket_map(
                keeper_consequence_source_buckets=keeper_consequence_source_buckets,
            )
            if keeper_consequence_source_buckets is not None
            else None
        )
        keeper_consequence_source_entry_map = (
            self._build_keeper_consequence_source_entry_map(
                keeper_consequence_source_index=keeper_consequence_source_index,
            )
            if keeper_consequence_source_index is not None
            else None
        )
        keeper_consequence_source_entity_edges = (
            self._build_keeper_consequence_source_entity_edges(
                keeper_consequence_source_buckets=keeper_consequence_source_buckets,
                keeper_owning_entity_consequence_memberships=(
                    keeper_owning_entity_consequence_memberships
                ),
                keeper_consequence_source_entry_map=keeper_consequence_source_entry_map,
            )
            if (
                keeper_consequence_source_buckets is not None
                and keeper_owning_entity_consequence_memberships is not None
                and keeper_consequence_source_entry_map is not None
            )
            else None
        )
        keeper_consequence_source_entity_edge_map = (
            self._build_keeper_consequence_source_entity_edge_map(
                keeper_consequence_source_entity_edges=keeper_consequence_source_entity_edges,
            )
            if keeper_consequence_source_entity_edges is not None
            else None
        )
        keeper_owning_entity_consequence_membership_map = (
            self._build_keeper_owning_entity_consequence_membership_map(
                keeper_owning_entity_consequence_memberships=(
                    keeper_owning_entity_consequence_memberships
                ),
            )
            if keeper_owning_entity_consequence_memberships is not None
            else None
        )
        if (
            keeper_consequence_source_index is not None
            and keeper_consequence_source_buckets is not None
            and keeper_owning_entity_consequence_memberships is not None
            and keeper_consequence_source_entity_edges is not None
        ):
            keeper_consequence_source_index = (
                self._apply_keeper_consequence_source_index_backrefs(
                    keeper_consequence_source_index=keeper_consequence_source_index,
                    keeper_consequence_source_buckets=keeper_consequence_source_buckets,
                    keeper_owning_entity_consequence_memberships=(
                        keeper_owning_entity_consequence_memberships
                    ),
                    keeper_consequence_source_entity_edges=keeper_consequence_source_entity_edges,
                )
            )
            keeper_consequence_source_entry_map = self._build_keeper_consequence_source_entry_map(
                keeper_consequence_source_index=keeper_consequence_source_index,
            )
        keeper_consequence_source_index_map = (
            self._build_keeper_consequence_source_index_map(
                keeper_consequence_source_index=keeper_consequence_source_index,
            )
            if keeper_consequence_source_index is not None
            else None
        )
        keeper_consequence_source_entry_relations = (
            self._build_keeper_consequence_source_entry_relations(
                keeper_consequence_source_index=keeper_consequence_source_index,
            )
            if keeper_consequence_source_index is not None
            else None
        )
        keeper_consequence_source_entry_relation_map = (
            self._build_keeper_consequence_source_entry_relation_map(
                keeper_consequence_source_entry_relations=(
                    keeper_consequence_source_entry_relations
                ),
            )
            if keeper_consequence_source_entry_relations is not None
            else None
        )
        keeper_consequence_source_entry_typed_relation_groups = None
        keeper_consequence_source_entry_typed_relation_group_map = None
        keeper_consequence_typed_relation_group_coverages = None
        keeper_consequence_typed_relation_group_coverage_map = None
        keeper_consequence_source_entry_typed_coverage_groups = None
        keeper_consequence_source_entry_typed_coverage_group_map = None
        keeper_consequence_typed_coverage_group_owner_coverages = None
        keeper_consequence_typed_coverage_group_owner_coverage_map = None
        if (
            keeper_consequence_source_buckets is not None
            and keeper_owning_entity_consequence_memberships is not None
            and keeper_consequence_source_entity_edges is not None
            and keeper_consequence_source_entry_relation_map is not None
        ):
            (
                keeper_consequence_source_buckets,
                keeper_owning_entity_consequence_memberships,
                keeper_consequence_source_entity_edges,
            ) = self._apply_keeper_consequence_source_entry_relation_backrefs(
                keeper_consequence_source_buckets=keeper_consequence_source_buckets,
                keeper_owning_entity_consequence_memberships=(
                    keeper_owning_entity_consequence_memberships
                ),
                keeper_consequence_source_entity_edges=(
                    keeper_consequence_source_entity_edges
                ),
                keeper_consequence_source_entry_relation_map=(
                    keeper_consequence_source_entry_relation_map
                ),
            )
            keeper_consequence_source_bucket_map = (
                self._build_keeper_consequence_source_bucket_map(
                    keeper_consequence_source_buckets=keeper_consequence_source_buckets,
                )
            )
            keeper_owning_entity_consequence_membership_map = (
                self._build_keeper_owning_entity_consequence_membership_map(
                    keeper_owning_entity_consequence_memberships=(
                        keeper_owning_entity_consequence_memberships
                    ),
                )
            )
            keeper_consequence_source_entity_edge_map = (
                self._build_keeper_consequence_source_entity_edge_map(
                    keeper_consequence_source_entity_edges=(
                        keeper_consequence_source_entity_edges
                    ),
                )
            )
        if (
            keeper_consequence_source_index is not None
            and keeper_consequence_source_entry_relation_map is not None
        ):
            keeper_consequence_source_index = (
                self._apply_keeper_consequence_source_index_relation_backrefs(
                    keeper_consequence_source_index=keeper_consequence_source_index,
                    keeper_consequence_source_entry_relation_map=(
                        keeper_consequence_source_entry_relation_map
                    ),
                )
            )
            keeper_consequence_source_entry_map = self._build_keeper_consequence_source_entry_map(
                keeper_consequence_source_index=keeper_consequence_source_index,
            )
            keeper_consequence_source_index_map = self._build_keeper_consequence_source_index_map(
                keeper_consequence_source_index=keeper_consequence_source_index,
            )
            keeper_consequence_source_entry_typed_relation_groups = (
                self._build_keeper_consequence_source_entry_typed_relation_groups(
                    keeper_consequence_source_index=keeper_consequence_source_index,
                )
            )
            keeper_consequence_source_entry_typed_relation_group_map = (
                self._build_keeper_consequence_source_entry_typed_relation_group_map(
                    keeper_consequence_source_entry_typed_relation_groups=(
                        keeper_consequence_source_entry_typed_relation_groups
                    ),
                )
            )
            keeper_consequence_source_index = (
                self._apply_keeper_consequence_source_index_typed_relation_group_key_aliases(
                    keeper_consequence_source_index=keeper_consequence_source_index,
                    keeper_consequence_source_entry_typed_relation_group_map=(
                        keeper_consequence_source_entry_typed_relation_group_map
                    ),
                )
            )
            keeper_consequence_source_entry_map = self._build_keeper_consequence_source_entry_map(
                keeper_consequence_source_index=keeper_consequence_source_index,
            )
            keeper_consequence_source_index_map = self._build_keeper_consequence_source_index_map(
                keeper_consequence_source_index=keeper_consequence_source_index,
            )
            keeper_consequence_source_entry_relations = (
                self._build_keeper_consequence_source_entry_relations(
                    keeper_consequence_source_index=keeper_consequence_source_index,
                )
            )
            keeper_consequence_source_entry_relation_map = (
                self._build_keeper_consequence_source_entry_relation_map(
                    keeper_consequence_source_entry_relations=(
                        keeper_consequence_source_entry_relations
                    ),
                )
            )
            if (
                keeper_consequence_source_buckets is not None
                and keeper_owning_entity_consequence_memberships is not None
                and keeper_consequence_source_entity_edges is not None
            ):
                (
                    keeper_consequence_source_buckets,
                    keeper_owning_entity_consequence_memberships,
                    keeper_consequence_source_entity_edges,
                ) = self._apply_keeper_consequence_source_entry_typed_relation_group_backrefs(
                    keeper_consequence_source_buckets=keeper_consequence_source_buckets,
                    keeper_owning_entity_consequence_memberships=(
                        keeper_owning_entity_consequence_memberships
                    ),
                    keeper_consequence_source_entity_edges=(
                        keeper_consequence_source_entity_edges
                    ),
                    keeper_consequence_source_entry_typed_relation_group_map=(
                        keeper_consequence_source_entry_typed_relation_group_map
                    ),
                )
                keeper_consequence_source_bucket_map = (
                    self._build_keeper_consequence_source_bucket_map(
                        keeper_consequence_source_buckets=keeper_consequence_source_buckets,
                    )
                )
                keeper_owning_entity_consequence_membership_map = (
                    self._build_keeper_owning_entity_consequence_membership_map(
                        keeper_owning_entity_consequence_memberships=(
                            keeper_owning_entity_consequence_memberships
                        ),
                    )
                )
                keeper_consequence_source_entity_edge_map = (
                    self._build_keeper_consequence_source_entity_edge_map(
                        keeper_consequence_source_entity_edges=(
                            keeper_consequence_source_entity_edges
                        ),
                    )
                )
                keeper_consequence_typed_relation_group_coverages = (
                    self._build_keeper_consequence_typed_relation_group_coverages(
                        keeper_consequence_source_buckets=(
                            keeper_consequence_source_buckets
                        ),
                        keeper_owning_entity_consequence_memberships=(
                            keeper_owning_entity_consequence_memberships
                        ),
                        keeper_consequence_source_entity_edges=(
                            keeper_consequence_source_entity_edges
                        ),
                    )
                )
                keeper_consequence_typed_relation_group_coverage_map = (
                    self._build_keeper_consequence_typed_relation_group_coverage_map(
                        keeper_consequence_typed_relation_group_coverages=(
                            keeper_consequence_typed_relation_group_coverages
                        ),
                    )
                )
                keeper_consequence_source_entry_typed_relation_groups = (
                    self._apply_keeper_consequence_source_entry_typed_relation_group_coverage_backrefs(
                        keeper_consequence_source_entry_typed_relation_groups=(
                            keeper_consequence_source_entry_typed_relation_groups
                        ),
                        keeper_consequence_typed_relation_group_coverage_map=(
                            keeper_consequence_typed_relation_group_coverage_map
                        ),
                    )
                )
                keeper_consequence_source_entry_typed_relation_group_map = (
                    self._build_keeper_consequence_source_entry_typed_relation_group_map(
                        keeper_consequence_source_entry_typed_relation_groups=(
                            keeper_consequence_source_entry_typed_relation_groups
                        ),
                    )
                )
                keeper_consequence_source_index = (
                    self._apply_keeper_consequence_source_index_coverage_backrefs(
                        keeper_consequence_source_index=keeper_consequence_source_index,
                        keeper_consequence_source_entry_typed_relation_group_map=(
                            keeper_consequence_source_entry_typed_relation_group_map
                        ),
                    )
                )
                keeper_consequence_source_entry_map = (
                    self._build_keeper_consequence_source_entry_map(
                        keeper_consequence_source_index=keeper_consequence_source_index,
                    )
                )
                keeper_consequence_source_index_map = (
                    self._build_keeper_consequence_source_index_map(
                        keeper_consequence_source_index=keeper_consequence_source_index,
                    )
                )
                keeper_consequence_source_entry_typed_coverage_groups = (
                    self._build_keeper_consequence_source_entry_typed_coverage_groups(
                        keeper_consequence_source_index=keeper_consequence_source_index,
                    )
                )
                keeper_consequence_source_entry_typed_coverage_group_map = (
                    self._build_keeper_consequence_source_entry_typed_coverage_group_map(
                        keeper_consequence_source_entry_typed_coverage_groups=(
                            keeper_consequence_source_entry_typed_coverage_groups
                        ),
                    )
                )
                keeper_consequence_source_index = (
                    self._apply_keeper_consequence_source_index_typed_coverage_group_key_aliases(
                        keeper_consequence_source_index=keeper_consequence_source_index,
                        keeper_consequence_source_entry_typed_coverage_group_map=(
                            keeper_consequence_source_entry_typed_coverage_group_map
                        ),
                    )
                )
                keeper_consequence_source_entry_map = (
                    self._build_keeper_consequence_source_entry_map(
                        keeper_consequence_source_index=keeper_consequence_source_index,
                    )
                )
                keeper_consequence_source_index_map = (
                    self._build_keeper_consequence_source_index_map(
                        keeper_consequence_source_index=keeper_consequence_source_index,
                    )
                )
                (
                    keeper_consequence_source_buckets,
                    keeper_owning_entity_consequence_memberships,
                    keeper_consequence_source_entity_edges,
                ) = self._apply_keeper_consequence_typed_relation_group_coverage_backrefs(
                    keeper_consequence_source_buckets=keeper_consequence_source_buckets,
                    keeper_owning_entity_consequence_memberships=(
                        keeper_owning_entity_consequence_memberships
                    ),
                    keeper_consequence_source_entity_edges=(
                        keeper_consequence_source_entity_edges
                    ),
                    keeper_consequence_typed_relation_group_coverage_map=(
                        keeper_consequence_typed_relation_group_coverage_map
                    ),
                )
                (
                    keeper_consequence_source_buckets,
                    keeper_owning_entity_consequence_memberships,
                    keeper_consequence_source_entity_edges,
                ) = self._apply_keeper_consequence_source_entry_typed_coverage_group_backrefs(
                    keeper_consequence_source_buckets=keeper_consequence_source_buckets,
                    keeper_owning_entity_consequence_memberships=(
                        keeper_owning_entity_consequence_memberships
                    ),
                    keeper_consequence_source_entity_edges=(
                        keeper_consequence_source_entity_edges
                    ),
                    keeper_consequence_source_entry_typed_coverage_group_map=(
                        keeper_consequence_source_entry_typed_coverage_group_map
                    ),
                )
                keeper_consequence_source_bucket_map = (
                    self._build_keeper_consequence_source_bucket_map(
                        keeper_consequence_source_buckets=keeper_consequence_source_buckets,
                    )
                )
                keeper_owning_entity_consequence_membership_map = (
                    self._build_keeper_owning_entity_consequence_membership_map(
                        keeper_owning_entity_consequence_memberships=(
                            keeper_owning_entity_consequence_memberships
                        ),
                    )
                )
                keeper_consequence_source_entity_edge_map = (
                    self._build_keeper_consequence_source_entity_edge_map(
                        keeper_consequence_source_entity_edges=(
                            keeper_consequence_source_entity_edges
                        ),
                    )
                )
                keeper_consequence_typed_coverage_group_owner_coverages = (
                    self._build_keeper_consequence_typed_coverage_group_owner_coverages(
                        keeper_consequence_source_buckets=keeper_consequence_source_buckets,
                        keeper_owning_entity_consequence_memberships=(
                            keeper_owning_entity_consequence_memberships
                        ),
                        keeper_consequence_source_entity_edges=(
                            keeper_consequence_source_entity_edges
                        ),
                    )
                )
                keeper_consequence_typed_coverage_group_owner_coverage_map = (
                    self._build_keeper_consequence_typed_coverage_group_owner_coverage_map(
                        keeper_consequence_typed_coverage_group_owner_coverages=(
                            keeper_consequence_typed_coverage_group_owner_coverages
                        ),
                    )
                )
                (
                    keeper_consequence_source_buckets,
                    keeper_owning_entity_consequence_memberships,
                    keeper_consequence_source_entity_edges,
                ) = self._apply_keeper_consequence_typed_coverage_group_owner_coverage_backrefs(
                    keeper_consequence_source_buckets=keeper_consequence_source_buckets,
                    keeper_owning_entity_consequence_memberships=(
                        keeper_owning_entity_consequence_memberships
                    ),
                    keeper_consequence_source_entity_edges=(
                        keeper_consequence_source_entity_edges
                    ),
                    keeper_consequence_typed_coverage_group_owner_coverage_map=(
                        keeper_consequence_typed_coverage_group_owner_coverage_map
                    ),
                )
                keeper_consequence_source_bucket_map = (
                    self._build_keeper_consequence_source_bucket_map(
                        keeper_consequence_source_buckets=keeper_consequence_source_buckets,
                    )
                )
                keeper_owning_entity_consequence_membership_map = (
                    self._build_keeper_owning_entity_consequence_membership_map(
                        keeper_owning_entity_consequence_memberships=(
                            keeper_owning_entity_consequence_memberships
                        ),
                    )
                )
                keeper_consequence_source_entity_edge_map = (
                    self._build_keeper_consequence_source_entity_edge_map(
                        keeper_consequence_source_entity_edges=(
                            keeper_consequence_source_entity_edges
                        ),
                    )
                )
                keeper_consequence_source_entry_typed_coverage_groups = (
                    self._apply_keeper_consequence_source_entry_typed_coverage_group_owner_coverage_backrefs(
                        keeper_consequence_source_entry_typed_coverage_groups=(
                            keeper_consequence_source_entry_typed_coverage_groups
                        ),
                        keeper_consequence_typed_coverage_group_owner_coverage_map=(
                            keeper_consequence_typed_coverage_group_owner_coverage_map
                        ),
                    )
                )
                keeper_consequence_source_entry_typed_coverage_group_map = (
                    self._build_keeper_consequence_source_entry_typed_coverage_group_map(
                        keeper_consequence_source_entry_typed_coverage_groups=(
                            keeper_consequence_source_entry_typed_coverage_groups
                        ),
                    )
                )
                keeper_consequence_source_index = (
                    self._apply_keeper_consequence_source_index_owner_coverage_backrefs(
                        keeper_consequence_source_index=keeper_consequence_source_index,
                        keeper_consequence_source_entry_typed_coverage_group_map=(
                            keeper_consequence_source_entry_typed_coverage_group_map
                        ),
                    )
                )
                keeper_consequence_source_index_map = (
                    self._build_keeper_consequence_source_index_map(
                        keeper_consequence_source_index=keeper_consequence_source_index,
                    )
                )
                keeper_consequence_source_entry_map = (
                    self._build_keeper_consequence_source_entry_map(
                        keeper_consequence_source_index=keeper_consequence_source_index,
                    )
                )
        active_scene_is_visible = (
            viewer_role == ViewerRole.KEEPER
            or active_scene is None
            or active_scene.scene_id in visible_scene_ids
        )
        active_scene_title = (
            active_scene.title
            if active_scene is not None and active_scene_is_visible
            else projected_current_scene.title
        )
        projected_world_time_state = canonical_state.world_time_state.model_copy(deep=True)
        if not active_scene_is_visible:
            projected_world_time_state.current_phase = projected_current_scene.phase
        keeper_operator_turn_snapshot = (
            self._build_keeper_operator_turn_snapshot(
                session=session,
                canonical_state=canonical_state,
                active_scene_title=active_scene_title,
                beat_projections=beat_projections,
                objective_projections=objective_projections,
                unresolved_residual_projections=unresolved_residual_projections,
                keeper_consequence_source_index=keeper_consequence_source_index,
                keeper_consequence_source_entry_relations=(
                    keeper_consequence_source_entry_relations
                ),
                keeper_consequence_typed_relation_group_coverages=(
                    keeper_consequence_typed_relation_group_coverages
                ),
                keeper_consequence_typed_coverage_group_owner_coverages=(
                    keeper_consequence_typed_coverage_group_owner_coverages
                ),
            )
            if viewer_role == ViewerRole.KEEPER
            else None
        )
        return CanonicalWorldProjection(
            active_scene_id=project_scene_ref(canonical_state.active_scene_id),
            active_scene_title=active_scene_title,
            active_beat_id=(
                canonical_state.active_beat_id
                if viewer_role == ViewerRole.KEEPER or canonical_state.active_beat_id in visible_beat_id_list
                else None
            ),
            completed_beat_ids=(
                list(canonical_state.completed_beat_ids)
                if viewer_role == ViewerRole.KEEPER
                else [beat_id for beat_id in canonical_state.completed_beat_ids if beat_id in visible_beat_id_list]
            ),
            current_location_ref=project_scene_ref(canonical_state.current_location_ref),
            world_time_state=projected_world_time_state,
            threat_clock_state=canonical_state.threat_clock_state.model_copy(deep=True),
            available_scene_gate_refs=(
                list(canonical_state.available_scene_gate_refs)
                if viewer_role == ViewerRole.KEEPER
                else [
                    gate_ref
                    for gate_ref in canonical_state.available_scene_gate_refs
                    if gate_ref in visible_gate_refs
                ]
            ),
            scenes=scene_projections,
            beats=beat_projections,
            beat_owned_fallbacks=beat_owned_fallback_projections,
            scene_gate_owned_residuals=scene_gate_owned_residual_projections,
            unresolved_residuals=unresolved_residual_projections,
            scene_gates=gate_projections,
            objectives=objective_projections,
            clues=clue_projections,
            npcs=npc_projections,
            keeper_consequence_source_index=keeper_consequence_source_index,
            keeper_consequence_source_index_map=keeper_consequence_source_index_map,
            keeper_consequence_source_buckets=keeper_consequence_source_buckets,
            keeper_consequence_source_bucket_map=keeper_consequence_source_bucket_map,
            keeper_consequence_source_entry_map=keeper_consequence_source_entry_map,
            keeper_owning_entity_consequence_memberships=keeper_owning_entity_consequence_memberships,
            keeper_owning_entity_consequence_membership_map=(
                keeper_owning_entity_consequence_membership_map
            ),
            keeper_consequence_source_entity_edges=keeper_consequence_source_entity_edges,
            keeper_consequence_source_entity_edge_map=keeper_consequence_source_entity_edge_map,
            keeper_consequence_source_entry_relations=keeper_consequence_source_entry_relations,
            keeper_consequence_source_entry_relation_map=(
                keeper_consequence_source_entry_relation_map
            ),
            keeper_consequence_source_entry_typed_relation_groups=(
                keeper_consequence_source_entry_typed_relation_groups
            ),
            keeper_consequence_source_entry_typed_relation_group_map=(
                keeper_consequence_source_entry_typed_relation_group_map
            ),
            keeper_consequence_typed_relation_group_coverages=(
                keeper_consequence_typed_relation_group_coverages
            ),
            keeper_consequence_typed_relation_group_coverage_map=(
                keeper_consequence_typed_relation_group_coverage_map
            ),
            keeper_consequence_source_entry_typed_coverage_groups=(
                keeper_consequence_source_entry_typed_coverage_groups
            ),
            keeper_consequence_source_entry_typed_coverage_group_map=(
                keeper_consequence_source_entry_typed_coverage_group_map
            ),
            keeper_consequence_typed_coverage_group_owner_coverages=(
                keeper_consequence_typed_coverage_group_owner_coverages
            ),
            keeper_consequence_typed_coverage_group_owner_coverage_map=(
                keeper_consequence_typed_coverage_group_owner_coverage_map
            ),
            keeper_operator_turn_snapshot=keeper_operator_turn_snapshot,
        )
