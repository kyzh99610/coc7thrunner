from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.keeper_turn_draft import KeeperTurnDraftRequest
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    ActionEffects, ClueStateEffect, KeeperInvestigatorSceneRequest, KeeperNpcConversationRequest, KeeperNpcStateRequest,
    ManualActionRequest, PlayerActionRequest, ViewerRole,
)
from coc_runner.domain.clue_action_reference import clue_action_reference, clue_reference_payload
from coc_runner.domain.secrets import filter_session_for_viewer
from coc_runner.main import create_app
from tests.test_fog_harbor_multi_investigator_round import _create_session, _snapshot, _start
from tests.test_keeper_local_turn_draft import Provider


ORIGINAL = "抄录里出现编号 ZX91，但墨迹中断，尚不能确认对应的船只。"
NEWER = "后来才补入的更正：编号实际应为 ZX19；旧声明仍应保留当时的原文。"


def _setup(client: TestClient, players: int = 4, *, private: bool = False):
    sid, keeper, actors = _create_session(client, *["林越", "宋安", "许宁", "顾舟"][:players])
    _start(client, sid, keeper)
    before = _snapshot(client, sid)
    registered = client.post(f"/app/sessions/{sid}/keeper/clues", data={
        "operator_id": keeper, "expected_state_version": before["state_version"],
        "title": "待核对的夜班抄录", "text": ORIGINAL, "registration_confirmed": "true",
    })
    assert registered.status_code == 200
    clue = _snapshot(client, sid)["scenario"]["clues"][-1]
    client.app.state.session_service.submit_manual_action(sid, ManualActionRequest(
        operator_id=keeper, expected_state_version=_snapshot(client, sid)["state_version"],
        action_text="主持人确认取得部分抄录，不代表已经核验内容。", visibility_scope="kp_only",
        effects=ActionEffects(clue_state_effects=[ClueStateEffect(
            clue_id=clue["clue_id"], status="partially_understood",
            visibility_scope="investigator_private" if private else "public",
            visible_to=[actors[0]] if private else [],
        )]),
    ))
    return sid, keeper, actors, clue["clue_id"]


def _submit(client: TestClient, sid: str, actor: str, clue_id: str, **overrides):
    return client.post(f"/app/sessions/{sid}/investigator/{actor}/action", data={
        "action_text": "我核对这份抄录的缺口，想先确定应该向谁询问。",
        "clue_id": clue_id, "expected_state_version": _snapshot(client, sid)["state_version"],
        **overrides,
    }, follow_redirects=False)


@pytest.mark.parametrize("players", [1, 2, 3, 4])
def test_known_clue_can_be_cited_as_a_frozen_pending_declaration(client: TestClient, players: int) -> None:
    sid, _, actors, clue_id = _setup(client, players)
    before = _snapshot(client, sid)
    assert 'aria-label="引用已知线索"' in client.get(f"/app/sessions/{sid}/investigator/{actors[0]}").text
    assert _submit(client, sid, actors[0], clue_id).status_code == 303
    session = client.app.state.session_service.repository.get(sid)
    action = inspect_player_turn(session).source_actions[0]
    reference = action.structured_action["clue_reference"]
    assert reference["clue_id"] == clue_id and reference["text"] == ORIGINAL
    assert reference["status"] == "partially_understood"
    assert action.visibility_scope.value == "shared_subset" and set(action.visible_to) == set(actors)
    assert not any(action.effects.model_dump().values())
    after = _snapshot(client, sid)
    for field in ("scenario", "canonical_state", "character_states", "progress_state", "draft_actions", "reviewed_actions", "behavior_memory"):
        assert after[field] == before[field], field
    assert "引用线索（提交时记录" in client.get(f"/app/sessions/{sid}/keeper").text
    assert "引用线索（提交时记录" in client.get(f"/app/sessions/{sid}/investigator/{actors[0]}/recap").text


def test_private_clue_citation_does_not_share_it_with_colocated_party(client: TestClient) -> None:
    sid, _, actors, clue_id = _setup(client, private=True)
    assert _submit(client, sid, actors[0], clue_id).status_code == 303
    action = inspect_player_turn(client.app.state.session_service.repository.get(sid)).source_actions[0]
    assert action.visible_to == [actors[0]]
    for actor in actors[1:]:
        for suffix in ("", "/recap"):
            page = client.get(f"/app/sessions/{sid}/investigator/{actor}{suffix}")
            assert page.status_code == 200 and ORIGINAL not in page.text
            assert clue_id not in page.text


@pytest.mark.parametrize("kind", ["private", "unknown", "undiscovered"])
def test_unknown_clue_citations_fail_without_guessing_or_mutating(client: TestClient, kind: str) -> None:
    sid, _, actors, private_id = _setup(client, private=True)
    before = _snapshot(client, sid)
    target = private_id if kind == "private" else "clue-does-not-exist" if kind == "unknown" else before["scenario"]["clues"][0]["clue_id"]
    response = _submit(client, sid, actors[1], target)
    assert response.status_code == 400
    assert "无法引用未获知的线索" in response.text and ORIGINAL not in response.text
    assert _snapshot(client, sid) == before


def test_client_cannot_supply_its_own_quote_or_attach_effects(client: TestClient) -> None:
    sid, _, actors, clue_id = _setup(client)
    service = client.app.state.session_service
    before = _snapshot(client, sid)
    with pytest.raises(ValueError):
        service.submit_player_action(sid, PlayerActionRequest(
            actor_id=actors[0], action_text="伪造引用", expected_state_version=before["state_version"],
            structured_action={"type": "free_text_action", "clue_reference": {"text": "伪造的已核验结论"}},
        ))
    assert _snapshot(client, sid) == before


@pytest.mark.parametrize("override", [
    {"effects": ActionEffects()}, {"structured_action": {"type": "free_text_action", "effects": {}}},
    {"structured_action": {"type": "other_action"}}, {"visibility_scope": "kp_only"},
    {"action_text": "  "},
])
def test_citation_rejects_effects_or_non_declarations_atomically(client: TestClient, override: dict) -> None:
    sid, _, actors, clue_id = _setup(client)
    before = _snapshot(client, sid)
    with pytest.raises(ValueError):
        client.app.state.session_service.submit_player_action(sid, PlayerActionRequest(**{
            "actor_id": actors[0], "clue_id": clue_id, "action_text": "我核对原文。",
            "expected_state_version": before["state_version"], **override,
        }))
    assert _snapshot(client, sid) == before


def test_correction_does_not_rewrite_submitted_quote_and_survives_restart(client: TestClient) -> None:
    sid, keeper, actors, clue_id = _setup(client)
    assert _submit(client, sid, actors[0], clue_id).status_code == 303
    service = client.app.state.session_service
    source = inspect_player_turn(service.repository.get(sid)).source_actions[0]
    frozen = source.structured_action["clue_reference"]
    corrected = client.post(f"/app/sessions/{sid}/keeper/clues/{clue_id}/correction", data={
        "operator_id": keeper, "expected_state_version": _snapshot(client, sid)["state_version"],
        "text": NEWER, "reason": "主持人核对后更正，不追溯改写玩家旧理解。", "correction_confirmed": "true",
    })
    assert corrected.status_code == 200
    assert next(clue for clue in _snapshot(client, sid)["scenario"]["clues"] if clue["clue_id"] == clue_id)["text"] == NEWER
    with TestClient(create_app(client.app.state.settings)) as restarted:
        loaded = inspect_player_turn(restarted.app.state.session_service.repository.get(sid)).source_actions[0]
        assert loaded.structured_action["clue_reference"] == frozen
        assert ORIGINAL in restarted.get(f"/app/sessions/{sid}/keeper").text
        recap = restarted.get(f"/app/sessions/{sid}/investigator/{actors[0]}/recap").text
        assert ORIGINAL in recap and NEWER in recap
        searched = restarted.get(f"/app/sessions/{sid}/investigator/{actors[0]}/recap", params={"q": "ZX91"}).text
        assert "1 条匹配记录" in searched and ORIGINAL in searched
        response = restarted.post(f"/sessions/{sid}/keeper/narration", json={
            "operator_id": keeper, "expected_state_version": _snapshot(restarted, sid)["state_version"],
            "narration_text": "主持人提醒：先核对新旧编号，不视为已经确认船只。", "visibility_scope": "shared_subset",
            "recipient_actor_ids": actors, "source_player_action_ids": [source.action_id], "narration_confirmed": True,
        })
        assert response.status_code == 201, response.text
        assert not inspect_player_turn(restarted.app.state.session_service.repository.get(sid)).source_actions
        historical = next(action for action in restarted.app.state.session_service.repository.get(sid).authoritative_actions
                          if action.action_id == source.action_id)
        assert historical.structured_action["clue_reference"] == frozen


def _move(client: TestClient, sid: str, keeper: str, actors: list[str], scene_id: str) -> None:
    client.app.state.session_service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=keeper, expected_state_version=_snapshot(client, sid)["state_version"],
        actor_ids=actors, target_scene_id=scene_id, reason="线索核对分队", transition_confirmed=True,
        keeper_override_confirmed=True,
    ))


def test_dual_citation_intersects_knowledge_and_never_rebroadcasts_after_reunion(client: TestClient) -> None:
    sid, keeper, actors, clue_id = _setup(client)
    service = client.app.state.session_service
    _move(client, sid, keeper, [actors[3]], "scene.fog_harbor_inn")
    npc_id = service.repository.get(sid).scenario.npcs[0].npc_id
    service.update_keeper_npc_state(sid, npc_id, KeeperNpcStateRequest(
        operator_id=keeper, expected_state_version=_snapshot(client, sid)["state_version"],
        stance="谨慎配合", known_to_investigators=True, present_in_current_scene=True, public_note="柜员在码头与在场成员见面。",
        update_confirmed=True,
    ))
    service.record_keeper_npc_conversation(sid, npc_id, KeeperNpcConversationRequest(
        operator_id=keeper, expected_state_version=_snapshot(client, sid)["state_version"],
        kind="statement", text="柜员说抄录缺失的半页需要另外核对。",
        publish_to_witnesses=True, record_confirmed=True,
    ))
    record_id = service.repository.get(sid).npc_conversations[-1].record_id
    service.submit_manual_action(sid, ManualActionRequest(
        operator_id=keeper, expected_state_version=_snapshot(client, sid)["state_version"], action_text="此份材料仅两人知情。",
        visibility_scope="kp_only", effects=ActionEffects(clue_state_effects=[ClueStateEffect(
            clue_id=clue_id, status="partially_understood", visibility_scope="shared_subset", visible_to=actors[:2],
        )]),
    ))
    _move(client, sid, keeper, [actors[3]], "scene.fog_harbor_dock")
    result = service.submit_player_action(sid, PlayerActionRequest(
        actor_id=actors[0], action_text="我拿这份抄录追问柜员，但不替他说出结论。", clue_id=clue_id,
        npc_conversation_record_id=record_id, expected_state_version=_snapshot(client, sid)["state_version"],
    ))
    source = result.authoritative_action
    assert source.visible_to == actors[:2]
    assert "npc_conversation_reference" in source.structured_action and "clue_reference" in source.structured_action
    for actor in actors[2:]:
        projected = filter_session_for_viewer(service.repository.get(sid), viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        assert source.text not in projected.model_dump_json()
    service.submit_manual_action(sid, ManualActionRequest(
        operator_id=keeper, expected_state_version=_snapshot(client, sid)["state_version"], action_text="之后才公开这份材料。",
        visibility_scope="kp_only", effects=ActionEffects(clue_state_effects=[ClueStateEffect(
            clue_id=clue_id, visibility_scope="public",
        )]),
    ))
    for actor in actors[2:]:
        assert source.text not in client.get(f"/app/sessions/{sid}/investigator/{actor}/recap").text


def test_private_checkbox_and_split_party_both_narrow_citation(client: TestClient) -> None:
    sid, keeper, actors, clue_id = _setup(client)
    _move(client, sid, keeper, actors[2:], "scene.fog_harbor_inn")
    assert _submit(client, sid, actors[0], clue_id).status_code == 303
    assert _submit(client, sid, actors[1], clue_id, private_action="true").status_code == 303
    actions = inspect_player_turn(client.app.state.session_service.repository.get(sid)).source_actions
    assert actions[0].visible_to == actors[:2]
    assert actions[1].visible_to == [actors[1]]


def test_stale_duplicate_and_concurrent_submissions_keep_only_one_quote(client: TestClient) -> None:
    sid, _, actors, clue_id = _setup(client)
    service = client.app.state.session_service
    before = _snapshot(client, sid)
    assert _submit(client, sid, actors[0], clue_id, expected_state_version=1).status_code == 409
    assert _snapshot(client, sid) == before
    def submit() -> str:
        try:
            service.submit_player_action(sid, PlayerActionRequest(
                actor_id=actors[0], action_text="我核对原文。", clue_id=clue_id,
                expected_state_version=before["state_version"],
            ))
        except ConflictError:
            return "conflict"
        return "saved"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: submit(), range(2))) == ["conflict", "saved"]
    assert len(inspect_player_turn(service.repository.get(sid)).source_actions) == 1
    after = _snapshot(client, sid)
    assert _submit(client, sid, actors[0], clue_id).status_code == 409
    assert _snapshot(client, sid) == after


def test_long_quote_is_bounded_escaped_and_drops_hidden_configuration(client: TestClient) -> None:
    sid, _, actors, clue_id = _setup(client)
    clue = next(item for item in client.app.state.session_service.repository.get(sid).scenario.clues if item.clue_id == clue_id)
    clue.text = '<img src="https://bad.invalid/x" onerror="bad()">' + "公开原文。" * 3000
    clue.alternate_paths = ["KEEPER_ONLY_PATH"]
    clue.fail_forward_text = "KEEPER_ONLY_FAIL_FORWARD"
    quote, audience = clue_action_reference([clue], clue_id=clue_id, actor_id=actors[0], candidate_witness_ids=actors)
    assert len(quote.text) == 8192 and quote.text_is_excerpt and audience == actors
    payload = clue_reference_payload({"clue_reference": {**quote.model_dump(mode="json"), "private_notes": "KEEPER_ONLY_NOTE"}})
    from coc_runner.api.web_clue_reference import render_clue_action_reference
    html = render_clue_action_reference(payload)
    assert "&lt;img" in html and '<img src=' not in html and "节选" in html
    assert "KEEPER_ONLY" not in json.dumps(payload) and "KEEPER_ONLY" not in html
    assert clue_reference_payload({"clue_reference": {"text": "untrusted", "status": "undiscovered"}}) == {}


def test_imported_metadata_is_reprojected_or_dropped_in_actions_and_timeline(client: TestClient) -> None:
    sid, _, actors, clue_id = _setup(client)
    assert _submit(client, sid, actors[0], clue_id).status_code == 303
    session = client.app.state.session_service.repository.get(sid)
    action = inspect_player_turn(session).source_actions[0]
    event = next(event for event in session.timeline if event.structured_payload.get("authoritative_action_id") == action.action_id)
    action.structured_action["clue_reference"]["private_notes"] = "KEEPER_ONLY_METADATA"
    event.structured_payload["clue_reference"]["private_notes"] = "KEEPER_ONLY_METADATA"
    view = filter_session_for_viewer(session, viewer_id=actors[0], viewer_role=ViewerRole.INVESTIGATOR)
    assert "KEEPER_ONLY_METADATA" not in view.model_dump_json()
    action.structured_action["clue_reference"]["status"] = "undiscovered"
    event.structured_payload["clue_reference"]["status"] = "undiscovered"
    view = filter_session_for_viewer(session, viewer_id=actors[0], viewer_role=ViewerRole.INVESTIGATOR)
    visible_action = next(item for item in view.visible_authoritative_actions if item.action_id == action.action_id)
    assert "clue_reference" not in visible_action.structured_action
    assert "clue_reference" not in next(item for item in view.visible_events if item.event_id == event.event_id).structured_payload


def test_local_draft_distinguishes_frozen_quote_from_corrected_current_material(client: TestClient) -> None:
    sid, keeper, actors, clue_id = _setup(client, private=True)
    assert _submit(client, sid, actors[0], clue_id).status_code == 303
    service = client.app.state.session_service
    source = inspect_player_turn(service.repository.get(sid)).source_actions[0]
    response = client.post(f"/app/sessions/{sid}/keeper/clues/{clue_id}/correction", data={
        "operator_id": keeper, "expected_state_version": _snapshot(client, sid)["state_version"],
        "text": NEWER, "reason": "保留引用时的理解并核对更正", "correction_confirmed": "true",
    })
    assert response.status_code == 200
    provider = Provider()
    result = client.app.state.keeper_turn_draft_service.prepare(sid, KeeperTurnDraftRequest(
        operator_id=keeper, source_player_action_id=source.action_id,
        expected_state_version=_snapshot(client, sid)["state_version"], authorize_local_generation=True,
    ), LocalLLMService(provider, enabled=True))
    assert len(provider.calls) == 1
    prompt = provider.calls[0]["user_prompt"]
    context = json.JSONDecoder().raw_decode(prompt.split("上下文 JSON：", 1)[1].lstrip())[0]
    assert context["source_action"]["clue_reference"]["text"] == ORIGINAL
    assert context["known_clues"][0]["text"] == NEWER
    assert result.draft_action.visible_to == [actors[0]]
    assert not any(result.draft_action.effects.model_dump().values())


def test_cited_material_wins_context_budget_even_without_title_in_declaration(client: TestClient) -> None:
    from coc_runner.application.keeper_turn_memory import build_turn_clue_memory, build_turn_clue_reference_memory
    sid, _, actors, clue_id = _setup(client)
    assert _submit(client, sid, actors[0], clue_id, action_text="我先核对这份材料。").status_code == 303
    session = client.app.state.session_service.repository.get(sid)
    source = inspect_player_turn(session).source_actions[0]
    original = next(clue for clue in session.scenario.clues if clue.clue_id == clue_id)
    session.scenario.clues.extend(original.model_copy(update={
        "clue_id": f"other-{i}", "title": f"这份材料{i}", "text": "核对材料" * 500,
    }, deep=True) for i in range(9))
    selected = build_turn_clue_memory(session, source, actors)
    assert len(selected) == 6 and selected[0]["clue_id"] == clue_id
    source.structured_action["clue_reference"]["text"] = "原文" * 1000 + "ZX91 尚待核对。"
    source.text = "我先核对 ZX91。"
    prompt_quote = build_turn_clue_reference_memory(source)["clue_reference"]
    assert len(prompt_quote["text"]) <= 600 and "ZX91" in prompt_quote["text"]
    assert prompt_quote["text_is_excerpt"] is True


def test_network_role_and_origin_guards_apply_to_clue_citations(client: TestClient) -> None:
    from tests.test_web_session_role_access import _network_client, LOCAL_ORIGIN
    sid, _, actors, clue_id = _setup(client, private=True)
    before = _snapshot(client, sid)
    with _network_client(client.app) as player:
        player.get(f"/app/sessions/{sid}/join")
        response = player.post(f"/app/sessions/{sid}/join", data={
            "code": client.app.state.session_role_access.code_for(sid, actors[1]),
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert response.status_code == 303
        player.headers["origin"] = LOCAL_ORIGIN
        assert _submit(player, sid, actors[0], clue_id).status_code == 403
        assert _submit(player, sid, actors[1], clue_id).status_code == 400
        player.headers["origin"] = "http://evil.invalid"
        assert _submit(player, sid, actors[1], clue_id).status_code == 403
    assert _snapshot(client, sid) == before


def test_ai_investigator_citation_still_requires_review(client: TestClient) -> None:
    from coc_runner.domain.models import ParticipantKind
    sid, _, actors, clue_id = _setup(client)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    session.participants[0].kind = ParticipantKind.AI
    session.participant_attendance.pop(actors[0], None)
    expected = session.state_version
    session.state_version += 1
    service.repository.save(session, expected_version=expected, reason="synthetic_ai_actor")
    before = _snapshot(client, sid)
    response = service.submit_player_action(sid, PlayerActionRequest(
        actor_id=actors[0], clue_id=clue_id, action_text="我核对这份材料。",
        expected_state_version=before["state_version"],
    ))
    assert response.authoritative_action is None and response.draft_action.review_status.value == "pending"
    assert response.draft_action.structured_action["clue_reference"]["text"] == ORIGINAL
    after = _snapshot(client, sid)
    for key in ("scenario", "canonical_state", "authoritative_actions", "reviewed_actions", "behavior_memory"):
        assert before[key] == after[key]
