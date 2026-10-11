from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.models import (
    ActorType, AuthoritativeAction, AuthoritativeActionSource,
    ClueProgressState, EventType, ScenarioScene, SessionEvent, ViewerRole, VisibilityScope,
)
from coc_runner.domain.secrets import filter_session_for_viewer, is_visible_to_viewer
from tests import test_investigator_clue_sharing as shares


SECRET = "redteam-stale-audience-secret"


@pytest.mark.parametrize("scope", [VisibilityScope.KP_ONLY, VisibilityScope.SYSTEM_INTERNAL])
@pytest.mark.parametrize("actor", ["investigator-1", "investigator-2"])
def test_private_scope_overrides_stale_audiences_for_all_session_content(
    client: TestClient, scope: VisibilityScope, actor: str,
) -> None:
    sid = shares._start_session(client)
    session = client.app.state.session_service.repository.get(sid)
    assert session is not None
    audience = ["investigator-1", "investigator-2"]
    clue = session.scenario.clues[0]
    clue.text = SECRET
    clue.visibility_scope = scope
    clue.visible_to = audience
    clue.status = ClueProgressState.DISCOVERED
    secret_scene = ScenarioScene(
        scene_id="scene.stale-audience", title=SECRET, summary=SECRET,
        revealed=True, visibility_scope=scope, visible_to=audience,
    )
    session.scenario.scenes.append(secret_scene)
    session.timeline.append(SessionEvent(
        event_type=EventType.MANUAL_ACTION, text=SECRET,
        visibility_scope=scope, visible_to=audience,
    ))
    session.authoritative_actions.append(AuthoritativeAction(
        source_type=AuthoritativeActionSource.MANUAL_OPERATOR,
        actor_id="keeper-1", actor_type=ActorType.KEEPER, text=SECRET,
        visibility_scope=scope, visible_to=audience,
    ))
    saved = session.model_dump(mode="json")
    assert not is_visible_to_viewer(
        visibility_scope=scope, visible_to=audience,
        viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
    )
    view = filter_session_for_viewer(session, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
    assert SECRET not in view.model_dump_json()
    keeper = filter_session_for_viewer(session, viewer_id="keeper-1", viewer_role=ViewerRole.KEEPER)
    keeper_can_read = scope == VisibilityScope.KP_ONLY
    assert any(item.text == SECRET for item in keeper.scenario.clues) is keeper_can_read
    assert any(item.text == SECRET for item in keeper.visible_events) is keeper_can_read
    assert any(item.text == SECRET for item in keeper.visible_authoritative_actions) is keeper_can_read
    assert session.model_dump(mode="json") == saved
