from __future__ import annotations

from datetime import datetime, timezone

from coc_runner.application.effect_resolution_service import EffectResolutionService
from coc_runner.application.scenario_runtime_service import ScenarioRuntimeService
from coc_runner.domain.models import AuthoritativeAction, SessionState


class CanonicalStateService:
    def __init__(
        self,
        *,
        effect_resolution_service: EffectResolutionService | None = None,
        scenario_runtime_service: ScenarioRuntimeService | None = None,
    ) -> None:
        self.effect_resolution_service = effect_resolution_service or EffectResolutionService()
        self.scenario_runtime_service = scenario_runtime_service or ScenarioRuntimeService()

    def initialize_for_session(
        self,
        *,
        session: SessionState,
        current_time: datetime | None = None,
    ) -> None:
        effective_time = current_time or datetime.now(timezone.utc)
        session.canonical_state = self.scenario_runtime_service.initialize_state(
            session=session,
            current_time=effective_time,
        )

    def ensure_initialized(
        self,
        *,
        session: SessionState,
        current_time: datetime | None = None,
    ) -> None:
        if session.canonical_state is not None:
            return
        self.initialize_for_session(session=session, current_time=current_time)

    def synchronize_session_state(
        self,
        *,
        session: SessionState,
        current_time: datetime | None = None,
    ) -> None:
        effective_time = current_time or datetime.now(timezone.utc)
        self.ensure_initialized(session=session, current_time=effective_time)
        self.scenario_runtime_service.synchronize_with_session(
            canonical_state=session.canonical_state,
            session=session,
            current_time=effective_time,
        )

    def apply_authoritative_action(
        self,
        *,
        session: SessionState,
        authoritative_action: AuthoritativeAction,
        current_time: datetime,
    ) -> None:
        self.ensure_initialized(session=session, current_time=current_time)
        previous_active_scene_id = session.canonical_state.active_scene_id if session.canonical_state else None
        canonical_effects = self.effect_resolution_service.resolve_authoritative_action(
            session=session,
            authoritative_action=authoritative_action,
            current_time=current_time,
            previous_active_scene_id=previous_active_scene_id,
        )
        self.scenario_runtime_service.apply_canonical_effects(
            canonical_state=session.canonical_state,
            effects=canonical_effects,
        )
        self.scenario_runtime_service.synchronize_with_session(
            canonical_state=session.canonical_state,
            session=session,
            current_time=current_time,
        )
