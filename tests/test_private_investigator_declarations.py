from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.application.player_turn_resolution import build_player_turn_token, inspect_player_turn
from coc_runner.domain.investigator_location import player_declaration_audience, npc_interaction_audience
from coc_runner.domain.models import VisibilityScope, InvestigatorSkillCheckRequest
from coc_runner.domain.canonical_state import CanonicalVisibilityScope
from coc_runner.main import create_app
from coc_runner.config import Settings
from tests.test_keeper_supervised_player_turn import _session, _start_session
from tests.test_keeper_supervised_scene_transition import PUBLIC_ARCHIVE_ID, _start_session as _start_split_session
from tests.test_split_party_action_audience import _move
from tests.test_supervised_san_check_workflow import _create_active_session


PRIVATE_TEXT = "我避开同伴，向 Keeper 说明自己认出了信上的家徽。"


def _form(client: TestClient, sid: str, actor: str) -> dict[str, str]:
    page = client.get(f"/app/sessions/{sid}/investigator/{actor}")
    assert page.status_code == 200
    return {name: re.search(rf'name="{name}" value="([^"]+)"', page.text).group(1)
            for name in ("expected_state_version", "expected_player_turn_token")}


def _declare(client: TestClient, sid: str, actor: str, **overrides: str) -> Response:
    data = {**_form(client, sid, actor), "action_text": PRIVATE_TEXT,
            "private_action": "true", "keep_action_draft": "true"}
    data.update(overrides)
    return client.post(f"/app/sessions/{sid}/investigator/{actor}/action", data=data, follow_redirects=False)


def _visible(client: TestClient, sid: str, actor: str) -> str:
    response = client.get(f"/sessions/{sid}/state", params={"viewer_id": actor, "viewer_role": "investigator"})
    assert response.status_code == 200, response.text
    return json.dumps(response.json(), ensure_ascii=False)


@pytest.mark.parametrize("players", [1, 2, 3, 4])
@pytest.mark.parametrize("template", ["fog_harbor_bells", "whispering_guesthouse"])
def test_private_action_is_saved_for_self_and_keeper_without_changing_world(
    client: TestClient, players: int, template: str,
) -> None:
    sid, keeper, actors = _create_active_session(client, players, scenario_template=template)
    before = _session(client, sid).model_dump(mode="json")
    page = client.get(f"/app/sessions/{sid}/investigator/{actors[0]}")
    assert 'name="private_action"' in page.text and "仅我与 Keeper 可见" in page.text
    assert re.search(r'<label class="checkbox-line">\s*<input type="checkbox" name="private_action"', page.text)
    token = build_player_turn_token(_session(client, sid))
    response = _declare(client, sid, actors[0])
    assert response.status_code == 303, response.text
    after = _session(client, sid)
    source = inspect_player_turn(after).source_actions[0]
    assert source.visibility_scope == VisibilityScope.INVESTIGATOR_PRIVATE
    assert source.visible_to == [actors[0]]
    assert PRIVATE_TEXT in _visible(client, sid, actors[0])
    assert PRIVATE_TEXT in client.get(f"/app/sessions/{sid}/keeper").text
    assert "私密声明：默认只向该调查员本人裁定；公开前必须明确确认扩大可见范围。" in client.get(f"/app/sessions/{sid}/keeper").text
    assert PRIVATE_TEXT not in client.get(f"/app/sessions/{sid}").text
    for peer in actors[1:]:
        for path in (f"/app/sessions/{sid}/investigator/{peer}",
                     f"/app/sessions/{sid}/investigator/{peer}/recap",
                     f"/app/sessions/{sid}/investigator/{peer}/live"):
            assert PRIVATE_TEXT not in client.get(path).text
        assert PRIVATE_TEXT not in _visible(client, sid, peer)
    assert build_player_turn_token(after) == token
    for key in ("character_states", "scenario", "canonical_state", "current_scene", "draft_actions", "reviewed_actions"):
        assert after.model_dump(mode="json")[key] == before[key]
    saved = after.model_dump_json()
    assert _declare(client, sid, actors[0]).status_code == 409
    assert _session(client, sid).model_dump_json() == saved
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert _session(resumed, sid).model_dump_json() == saved
        assert PRIVATE_TEXT in _visible(resumed, sid, actors[0])
        for peer in actors[1:]:
            assert PRIVATE_TEXT not in _visible(resumed, sid, peer)


def test_private_action_and_its_rule_receipt_do_not_reach_colocated_peers(client: TestClient) -> None:
    sid = _start_split_session(client, participant_count=4)
    _move(client, sid, ["investigator-1", "investigator-3"], PUBLIC_ARCHIVE_ID)
    before = _session(client, sid)
    audience = player_declaration_audience(before, "investigator-1", private_to_keeper=True)
    assert audience == {"visibility_scope": VisibilityScope.INVESTIGATOR_PRIVATE, "visible_to": ["investigator-1"]}
    assert _declare(client, sid, "investigator-1", visibility_scope="public", visible_to="investigator-3").status_code == 303
    checked = client.post(f"/app/sessions/{sid}/investigator/investigator-1/skill-check", data={
        **_form(client, sid, "investigator-1"), "skill_name": "侦查", "dice_modifier": "normal",
    }, follow_redirects=False)
    assert checked.status_code == 303, checked.text
    receipt = inspect_player_turn(_session(client, sid)).rule_check_receipts[0]
    assert receipt.visibility_scope == VisibilityScope.INVESTIGATOR_PRIVATE
    assert receipt.visible_to == ["investigator-1"]
    for peer in ("investigator-2", "investigator-3", "investigator-4"):
        assert receipt.action_id not in _visible(client, sid, peer)
        assert PRIVATE_TEXT not in _visible(client, sid, peer)


@pytest.mark.parametrize("value", ["on", "TRUE", "1", "public", ""])
def test_invalid_private_option_fails_closed_and_keeps_private_draft(client: TestClient, value: str) -> None:
    sid = _start_session(client)
    before = _session(client, sid).model_dump_json()
    response = _declare(client, sid, "investigator-1", private_action=value)
    assert response.status_code == 400
    assert _session(client, sid).model_dump_json() == before
    assert PRIVATE_TEXT in response.text
    assert 'name="private_action" value="true" checked' in response.text
    assert 'data-live-draft-private="true"' in response.text


def test_stale_private_action_keeps_text_and_private_choice_without_retry(client: TestClient) -> None:
    sid = _start_session(client)
    old = _form(client, sid, "investigator-1")
    current = _session(client, sid)
    narrated = client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version,
        "narration_text": "Keeper 确认窗外传来了敲门声。", "visibility_scope": "public", "narration_confirmed": True,
    })
    assert narrated.status_code == 201
    before = _session(client, sid).model_dump_json()
    response = _declare(client, sid, "investigator-1", **old)
    assert response.status_code == 409
    assert _session(client, sid).model_dump_json() == before
    assert 'name="private_action" value="true" checked' in response.text
    assert 'data-live-draft-private="true"' in response.text and PRIVATE_TEXT in response.text


@pytest.mark.parametrize("explicitly_publish", [False, True])
def test_keeper_cannot_publish_private_source_without_separate_confirmation(
    client: TestClient, explicitly_publish: bool,
) -> None:
    sid = _start_session(client)
    assert _declare(client, sid, "investigator-1").status_code == 303
    source = inspect_player_turn(_session(client, sid)).source_actions[0]
    current = _session(client, sid)
    data = {"operator_id": current.keeper_id, "expected_state_version": current.state_version,
            "narration_text": "家徽来自你失踪亲属的旧宅。", "visibility_scope": "public",
            "source_player_action_ids": [source.action_id], "narration_confirmed": True}
    before = current.model_dump_json()
    assert client.post(f"/sessions/{sid}/keeper/narration", json=data).status_code == 400
    assert _session(client, sid).model_dump_json() == before
    result = ({"audience_expansion_confirmed": True} if explicitly_publish else
              {"visibility_scope": "investigator_private", "recipient_actor_id": "investigator-1"})
    approved = client.post(f"/sessions/{sid}/keeper/narration", json={**data, **result})
    assert approved.status_code == 201, approved.text
    assert not inspect_player_turn(_session(client, sid)).source_actions
    assert data["narration_text"] in _visible(client, sid, "investigator-1")
    assert (data["narration_text"] in _visible(client, sid, "investigator-2")) is explicitly_publish


def test_private_npc_question_reference_and_reply_stay_with_questioner(client: TestClient) -> None:
    from tests.test_keeper_supervised_npc_conversation_actions import _prepare, _question, SOURCE_ID
    from tests.test_keeper_supervised_npc_dialogue import _reply, ANSWER
    record = _prepare(client)
    assert _question(client, record, private_action="true").status_code == 200
    source = inspect_player_turn(_session(client, SOURCE_ID)).source_actions[0]
    assert source.visible_to == ["investigator-2"]
    for actor in ("investigator-1", "investigator-3", "investigator-4"):
        assert source.action_id not in _visible(client, SOURCE_ID, actor)
    npc = _session(client, SOURCE_ID).npc_conversations[0].npc_id
    assert _reply(client, npc, source.action_id).status_code == 200
    for actor in ("investigator-1", "investigator-3", "investigator-4"):
        assert ANSWER not in _visible(client, SOURCE_ID, actor)
    assert ANSWER in _visible(client, SOURCE_ID, "investigator-2")


def test_private_npc_social_reply_does_not_expand_to_all_who_know_npc(client: TestClient) -> None:
    from tests import test_keeper_supervised_npc_social_resolution as social
    sid = social._start_session(client, participant_count=4)
    service = client.app.state.session_service
    session = _session(client, sid)
    # The NPC is known to multiple players, but that does not make a private question public.
    runtime = session.canonical_state.npc_runtime[social.NPC_ID]
    runtime.visibility_scope = CanonicalVisibilityScope.SHARED_SUBSET
    runtime.visible_to = ["investigator-1", "investigator-2", "investigator-3"]
    previous_version = session.state_version
    session.state_version += 1
    service.repository.save(session, reason="seed scoped NPC fixture", expected_version=previous_version)
    assert _declare(client, sid, "investigator-1").status_code == 303
    source = inspect_player_turn(_session(client, sid)).source_actions[0]
    audience = npc_interaction_audience(_session(client, sid), source, runtime)
    assert audience == {"visibility_scope": VisibilityScope.INVESTIGATOR_PRIVATE, "visible_to": ["investigator-1"]}
    social._use_rolls(client, [20])
    receipt = service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id="investigator-1", skill_name="说服", expected_state_version=_session(client, sid).state_version,
        source_player_action_id=source.action_id,
    )).authoritative_action
    keeper_page = client.get(f"/app/sessions/{sid}/keeper").text
    social_controls = keeper_page.split('id="keeper-npc-social-resolution"', 1)[1].split('</article>', 1)[0]
    assert source.action_id in social_controls
    reply = "巡官低声确认，家徽的主人在午夜到过岗亭。"
    resolved = social._resolve(client, sid, source_action_id=source.action_id,
        receipt_action_id=receipt.action_id, public_response=reply)
    assert resolved.status_code == 201, resolved.text
    assert resolved.json()["authoritative_event"]["visible_to"] == ["investigator-1"]
    assert not inspect_player_turn(_session(client, sid)).source_actions
    assert reply in _visible(client, sid, "investigator-1")
    for peer in ("investigator-2", "investigator-3", "investigator-4"):
        assert reply not in _visible(client, sid, peer)
    assert reply not in client.get(f"/app/sessions/{sid}").text


def test_private_audience_builder_validates_actor_and_is_pure(client: TestClient) -> None:
    sid = _start_session(client)
    session = _session(client, sid)
    before = session.model_dump_json()
    with pytest.raises(ValueError, match="unknown_actor"):
        player_declaration_audience(session, "outsider", private_to_keeper=True)
    assert player_declaration_audience(session, "investigator-1", private_to_keeper=False) == {
        "visibility_scope": VisibilityScope.PUBLIC, "visible_to": [],
    }
    assert session.model_dump_json() == before


def test_private_declaration_role_identity_is_not_taken_from_form(tmp_path: Path) -> None:
    from tests.test_web_session_role_access import _network_client, _setup_payload, LOCAL_ORIGIN
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'private.sqlite').as_posix()}", local_llm_enabled=False))
    with _network_client(app) as keeper, _network_client(app) as owner, _network_client(app) as peer:
        keeper.get("/app/setup")
        created = keeper.post("/app/setup", data=_setup_payload(), headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert created.status_code == 303
        sid = created.headers["location"].removeprefix("/app/sessions/")
        assert keeper.get(f"/app/sessions/{sid}/keeper").status_code == 200
        session = _session(keeper, sid)
        activated = keeper.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
            "operator_id": session.keeper_id, "expected_state_version": session.state_version, "target_status": "active",
        }, headers={"origin": LOCAL_ORIGIN})
        assert activated.status_code == 200, activated.text
        access = keeper.get(f"/app/sessions/{sid}/access").text
        for client, actor in ((owner, "investigator-1"), (peer, "investigator-2")):
            code = re.search(rf'data-actor-id="{actor}">([0-9a-f]{{64}})</code>', access).group(1)
            client.get(f"/app/sessions/{sid}/join")
            assert client.post(f"/app/sessions/{sid}/join", data={"code": code},
                headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
            assert client.get(f"/app/sessions/{sid}/investigator/{actor}").status_code == 200
        submitted = owner.post(f"/app/sessions/{sid}/investigator/investigator-1/action", data={
            **_form(owner, sid, "investigator-1"), "action_text": PRIVATE_TEXT, "private_action": "true",
            "viewer_id": "investigator-2", "actor_id": "investigator-2", "visible_to": "investigator-2",
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert submitted.status_code == 303
        source = inspect_player_turn(_session(keeper, sid)).source_actions[0]
        assert source.actor_id == "investigator-1" and source.visible_to == ["investigator-1"]
        assert peer.get(f"/sessions/{sid}/state", params={"viewer_role": "investigator", "viewer_id": "investigator-2"}).status_code == 403
        for suffix in ("", "/live", "/recap"):
            response = peer.get(f"/app/sessions/{sid}/investigator/investigator-2{suffix}")
            assert response.status_code == 200 and PRIVATE_TEXT not in response.text
        before = _session(keeper, sid).model_dump_json()
        for path in (f"/app/sessions/{sid}/keeper", f"/app/sessions/{sid}/investigator/investigator-1",
                     f"/app/sessions/{sid}/investigator/investigator-1/live"):
            assert peer.get(path).status_code == 403
        denied = peer.post(f"/app/sessions/{sid}/investigator/investigator-1/action", data={
            **_form(peer, sid, "investigator-2"), "action_text": "冒充他人的私密行动", "private_action": "true",
        }, headers={"origin": LOCAL_ORIGIN})
        assert denied.status_code == 403
        assert _session(keeper, sid).model_dump_json() == before
