from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from html import unescape
import re

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.domain.models import (
    ActionEffects, ArchivedClueMemory, ClueProgressState, ClueStateEffect, ManualActionRequest,
    PlayerActionRequest, SessionState, SessionStatus, UpdateSessionLifecycleRequest, ViewerRole,
)
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.archived_clue_reference import ArchivedClueActionReference, archived_clue_sources, archived_clue_reference_payload
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.keeper_turn_draft import KeeperTurnDraftRequest
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.domain.secrets import filter_session_for_viewer
from coc_runner.domain.scenario_examples import midnight_archive_payload
from coc_runner.main import create_app
from tests.test_investigator_clue_references import ORIGINAL, _setup
from tests.test_fog_harbor_multi_investigator_round import _snapshot
from tests.test_keeper_local_turn_draft import Provider


def _continue(client: TestClient, sid: str, keeper: str) -> str:
    completed = client.post(f"/sessions/{sid}/keeper/scenario-resolution", json={
        "operator_id": keeper, "expected_state_version": _snapshot(client, sid)["state_version"],
        "conclusion_id": "conclusion.fog_harbor_resolved", "public_epilogue": "保留未核实的抄录，下一案继续核对。",
        "keeper_note": "KEEPER_ONLY_ARCHIVE_TRUTH", "override_reason": "主持人确认留待下一案调查。",
        "resolution_confirmed": True, "override_confirmed": True,
    })
    assert completed.status_code == 201, completed.text
    child = client.post(f"/sessions/{sid}/keeper/follow-up", json={
        "operator_id": keeper, "expected_state_version": _snapshot(client, sid)["state_version"],
        "scenario": midnight_archive_payload(), "carryover_confirmed": True,
    })
    assert child.status_code == 201, child.text
    child_id = child.json()["session_id"]
    client.app.state.session_service.update_keeper_session_lifecycle(child_id, UpdateSessionLifecycleRequest(
        operator_id=keeper, expected_state_version=_snapshot(client, child_id)["state_version"], target_status=SessionStatus.ACTIVE,
    ))
    return child_id


@pytest.mark.parametrize("players", [1, 2, 3, 4])
def test_follow_up_preserves_understanding_and_offers_archived_quote(client: TestClient, players: int) -> None:
    source, keeper, actors, _ = _setup(client, players)
    sid = _continue(client, source, keeper)
    clue = _snapshot(client, sid)["character_states"][actors[0]]["case_memory_history"][-1]["known_clues"][0]
    assert clue["status"] == "partially_understood"
    page = client.get(f"/app/sessions/{sid}/investigator/{actors[0]}")
    assert 'aria-label="引用往期线索"' in page.text
    archive = client.get(f"/app/sessions/{sid}/investigator/{actors[0]}/case-history")
    assert "引用归档材料发起行动" in archive.text
    before = _snapshot(client, sid)
    ref = _reference(client, sid, actors[0])
    response = _submit(client, sid, actors[0], ref.reference_key)
    assert response.status_code == 303
    state = client.app.state.session_service.repository.get(sid)
    action = inspect_player_turn(state).source_actions[0]
    assert action.structured_action["archived_clue_reference"] == ref.model_dump(mode="json")
    assert set(action.visible_to) == set(actors)
    assert not any(action.effects.model_dump().values())
    after = _snapshot(client, sid)
    for field in ("scenario", "canonical_state", "character_states", "behavior_memory", "draft_actions", "reviewed_actions"):
        assert before[field] == after[field], field
    assert "引用往期线索（归档副本" in client.get(f"/app/sessions/{sid}/keeper").text


def _reference(client: TestClient, sid: str, actor: str) -> ArchivedClueActionReference:
    state = client.app.state.session_service.repository.get(sid).character_states[actor]
    return archived_clue_sources(state.case_memory_history)[0]


def _submit(client: TestClient, sid: str, actor: str, key: str, **override: str) -> Response:
    return client.post(f"/app/sessions/{sid}/investigator/{actor}/action", data={
        "action_text": "我拿旧案材料核对这次的登记，不把旧结论当作本案事实。", "archived_clue_key": key,
        "expected_state_version": _snapshot(client, sid)["state_version"], **override,
    }, follow_redirects=False)


def test_unavailable_archive_key_cannot_silently_submit_an_unreferenced_action(client: TestClient) -> None:
    source, keeper, actors, _ = _setup(client, private=True)
    sid = _continue(client, source, keeper)
    before = _snapshot(client, sid)
    response = client.post(f"/app/sessions/{sid}/investigator/{actors[1]}/action", data={
        "action_text": "我引用自己并不知道的旧案材料。", "archived_clue_key": "f" * 64,
        "expected_state_version": before["state_version"],
    })
    assert response.status_code == 400 and "无法引用未获知的往期线索" in response.text
    assert ORIGINAL not in response.text and _snapshot(client, sid) == before


def test_private_archive_quote_is_not_shared_with_party_or_current_role_query(client: TestClient) -> None:
    source, keeper, actors, _ = _setup(client, private=True)
    sid = _continue(client, source, keeper)
    ref = _reference(client, sid, actors[0])
    assert _submit(client, sid, actors[0], ref.reference_key).status_code == 303
    action = inspect_player_turn(client.app.state.session_service.repository.get(sid)).source_actions[0]
    assert action.visible_to == [actors[0]]
    for actor in actors[1:]:
        for suffix in ("", "/recap", "/case-history"):
            page = client.get(f"/app/sessions/{sid}/investigator/{actor}{suffix}", params={"archived_clue_key": ref.reference_key})
            assert page.status_code == 200 and ORIGINAL not in page.text
        denied = _submit(client, sid, actor, ref.reference_key)
        assert denied.status_code == 400 and ORIGINAL not in denied.text


def test_archive_action_link_selects_exact_old_material_without_executing(client: TestClient) -> None:
    source, keeper, actors, _ = _setup(client)
    sid = _continue(client, source, keeper)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    memory = session.character_states[actors[0]].case_memory_history[-1]
    old = memory.known_clues[0]
    memory.known_clues.extend(old.model_copy(update={
        "title": f"额外材料{i}", "full_text": f"普通抄录{i}", "archive_ref": f"{i:032x}",
    }) for i in range(30))
    version = session.state_version
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="synthetic_large_case_archive")
    before = _snapshot(client, sid)
    page = client.get(f"/app/sessions/{sid}/investigator/{actors[0]}/case-history", params={"q": "待核对的夜班抄录"})
    href = unescape(re.search(r'href="([^"]+)">引用归档材料发起行动', page.text)[1])
    selected = client.get(href)
    key = _reference(client, sid, actors[0]).reference_key
    assert f'value="{key}" selected' in selected.text
    assert selected.text.count(f'value="{key}"') == 1
    assert 'aria-label="引用往期线索" data-live-retain="true"' in selected.text
    revision = re.search(r'data-visible-revision="([a-f0-9]{64})"', selected.text)[1]
    polled = client.get(f"/app/sessions/{sid}/investigator/{actors[0]}/live", params={
        "since": before["state_version"], "since_view": revision,
    }).json()
    assert polled["changed"] is False and "html" not in polled
    assert _snapshot(client, sid) == before


def test_legacy_summary_is_citable_without_source_db_lookup_or_invented_status(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    source, keeper, actors, _ = _setup(client, private=True)
    sid = _continue(client, source, keeper)
    service = client.app.state.session_service
    state = service.repository.get(sid)
    clue = state.character_states[actors[0]].case_memory_history[-1].known_clues[0]
    clue.status = None
    clue.full_text = None
    clue.archive_ref = None
    version = state.state_version
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason="synthetic_legacy_archive")
    original_get = service.repository.get
    def guarded_get(requested: str) -> SessionState | None:
        assert requested != source, "an archive reference must not reload the source campaign"
        return original_get(requested)
    monkeypatch.setattr(service.repository, "get", guarded_get)
    ref = _reference(client, sid, actors[0])
    assert ref.summary_only is True and ref.status is None
    assert _submit(client, sid, actors[0], ref.reference_key).status_code == 303
    page = client.get(f"/app/sessions/{sid}/investigator/{actors[0]}/recap")
    assert "旧档案仅保存摘要" in page.text and "旧档案未记录理解状态" in page.text


def test_equal_title_or_shared_flag_does_not_mean_same_archive_version(client: TestClient) -> None:
    source, keeper, actors, _ = _setup(client)
    sid = _continue(client, source, keeper)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    session.character_states[actors[1]].case_memory_history[-1].known_clues[0].full_text = "此人拿到的是另一版摘录，不知道完整的 ZX91 记录。"
    session.character_states[actors[2]].case_memory_history[-1].known_clues[0].status = ClueProgressState.DISCOVERED
    version = session.state_version
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="synthetic_divergent_archives")
    ref = _reference(client, sid, actors[0])
    assert _submit(client, sid, actors[0], ref.reference_key).status_code == 303
    source_action = inspect_player_turn(service.repository.get(sid)).source_actions[0]
    assert source_action.visible_to == [actors[0], actors[3]]
    for actor in actors[1:3]:
        view = filter_session_for_viewer(service.repository.get(sid), viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        assert source_action.action_id not in view.model_dump_json()


@pytest.mark.parametrize("override", [
    {"effects": ActionEffects()}, {"structured_action": {"type": "free_text_action", "archived_clue_reference": {"text": "伪造"}}},
    {"structured_action": {"type": "other_action"}}, {"visibility_scope": "system_internal"},
])
def test_archive_quote_refuses_forgery_and_effects_atomically(client: TestClient, override: dict) -> None:
    source, keeper, actors, _ = _setup(client)
    sid = _continue(client, source, keeper)
    key = _reference(client, sid, actors[0]).reference_key
    before = _snapshot(client, sid)
    with pytest.raises(ValueError):
        client.app.state.session_service.submit_player_action(sid, PlayerActionRequest(**{
            "actor_id": actors[0], "action_text": "我引用旧案材料。", "archived_clue_key": key,
            "expected_state_version": before["state_version"], **override,
        }))
    assert _snapshot(client, sid) == before


def test_archive_quote_restart_and_private_choice_preserve_source_case(client: TestClient) -> None:
    source, keeper, actors, _ = _setup(client)
    sid = _continue(client, source, keeper)
    source_before = _snapshot(client, source)
    ref = _reference(client, sid, actors[0])
    assert _submit(client, sid, actors[0], ref.reference_key, private_action="true").status_code == 303
    action = inspect_player_turn(client.app.state.session_service.repository.get(sid)).source_actions[0]
    assert action.visible_to == [actors[0]]
    with TestClient(create_app(client.app.state.settings)) as restarted:
        loaded = inspect_player_turn(restarted.app.state.session_service.repository.get(sid)).source_actions[0]
        assert loaded == action
        assert _snapshot(restarted, source) == source_before
        found = restarted.get(f"/app/sessions/{sid}/investigator/{actors[0]}/recap", params={"q": "ZX91"})
        assert "1 条匹配记录" in found.text and ORIGINAL in found.text


def test_local_draft_receives_only_selected_old_case_quote_as_distinct_context(client: TestClient) -> None:
    source, keeper, actors, _ = _setup(client, private=True)
    sid = _continue(client, source, keeper)
    ref = _reference(client, sid, actors[0])
    assert _submit(client, sid, actors[0], ref.reference_key).status_code == 303
    service = client.app.state.session_service
    state = service.repository.get(sid)
    action = inspect_player_turn(state).source_actions[0]
    provider = Provider()
    response = client.app.state.keeper_turn_draft_service.prepare(sid, KeeperTurnDraftRequest(
        operator_id=keeper, source_player_action_id=action.action_id,
        expected_state_version=state.state_version, authorize_local_generation=True,
    ), LocalLLMService(provider, enabled=True))
    prompt = provider.calls[0]["user_prompt"]
    context = json.JSONDecoder().raw_decode(prompt.split("上下文 JSON：", 1)[1].lstrip())[0]
    quote = context["source_action"]["archived_clue_reference"]
    assert quote["source_session_id"] == source and quote["text"] == ORIGINAL
    assert quote["status"] == "partially_understood"
    assert "KEEPER_ONLY_ARCHIVE_TRUTH" not in prompt
    assert not context["known_clues"]
    assert len(provider.calls) == 1 and response.draft_action.visible_to == [actors[0]]
    assert not any(response.draft_action.effects.model_dump().values())


def test_long_archive_quote_is_bounded_escaped_and_raw_metadata_dropped(client: TestClient) -> None:
    from coc_runner.domain.archived_clue_reference import archived_clue_source
    from coc_runner.api.web_archived_clue_reference import render_archived_clue_reference
    source, keeper, actors, _ = _setup(client)
    sid = _continue(client, source, keeper)
    history = _snapshot(client, sid)["character_states"][actors[0]]["case_memory_history"][-1]
    clue = {**history["known_clues"][0], "full_text": '<img src="https://bad.invalid">' + "长材料" * 4000,
            "private_notes": "KEEPER_ONLY_EXTRA"}
    ref = archived_clue_source(history, clue)
    assert len(ref.text) == 8192 and ref.text_is_excerpt
    payload = archived_clue_reference_payload({"archived_clue_reference": {**ref.model_dump(mode="json"), "private_notes": "KEEPER_ONLY_EXTRA"}})
    html = render_archived_clue_reference(payload)
    assert '<img src=' not in html and "&lt;img src=" in html and "节选" in html
    assert "KEEPER_ONLY_EXTRA" not in json.dumps(payload)
    assert archived_clue_reference_payload({"archived_clue_reference": {"text": "malformed"}}) == {}


def test_current_and_old_clue_reference_intersect_known_audiences(client: TestClient) -> None:
    source, keeper, actors, _ = _setup(client)
    sid = _continue(client, source, keeper)
    service = client.app.state.session_service
    current = service.repository.get(sid).scenario.clues[0]
    service.submit_manual_action(sid, ManualActionRequest(
        operator_id=keeper, expected_state_version=_snapshot(client, sid)["state_version"],
        action_text="主持人确认只有两人获得这次的材料，不核实其推论。", visibility_scope="kp_only",
        effects=ActionEffects(clue_state_effects=[ClueStateEffect(
            clue_id=current.clue_id, status="discovered", visibility_scope="shared_subset", visible_to=actors[:2],
        )]),
    ))
    key = _reference(client, sid, actors[0]).reference_key
    assert _submit(client, sid, actors[0], key, clue_id=current.clue_id).status_code == 303
    action = inspect_player_turn(service.repository.get(sid)).source_actions[0]
    assert action.visible_to == actors[:2]
    assert {"clue_reference", "archived_clue_reference"}.issubset(action.structured_action)


def test_archive_quote_stale_duplicate_and_racing_submissions_are_atomic(client: TestClient) -> None:
    source, keeper, actors, _ = _setup(client)
    sid = _continue(client, source, keeper)
    key = _reference(client, sid, actors[0]).reference_key
    before = _snapshot(client, sid)
    assert _submit(client, sid, actors[0], key, expected_state_version="1").status_code == 409
    assert before == _snapshot(client, sid)
    def submit() -> str:
        try:
            client.app.state.session_service.submit_player_action(sid, PlayerActionRequest(
                actor_id=actors[0], action_text="我核对旧案引用。", archived_clue_key=key,
                expected_state_version=before["state_version"],
            ))
        except ConflictError:
            return "conflict"
        return "saved"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: submit(), range(2))) == ["conflict", "saved"]
    after = _snapshot(client, sid)
    assert _submit(client, sid, actors[0], key).status_code == 409
    assert _snapshot(client, sid) == after


def test_archive_model_keeps_legacy_shape_and_rejects_undiscovered_records() -> None:
    legacy = ArchivedClueMemory(title="旧标题", summary="仅有摘要")
    assert "status" not in legacy.model_dump()
    with pytest.raises(ValueError):
        ArchivedClueMemory(title="未发现", summary="不能归档未知正文", status="undiscovered")
    assert "archived_clue_key" not in PlayerActionRequest(actor_id="investigator-1", action_text="普通行动").model_dump()


def test_archived_quote_projection_drops_extra_and_malformed_metadata(client: TestClient) -> None:
    source, keeper, actors, _ = _setup(client)
    sid = _continue(client, source, keeper)
    key = _reference(client, sid, actors[0]).reference_key
    assert _submit(client, sid, actors[0], key).status_code == 303
    state = client.app.state.session_service.repository.get(sid)
    action = inspect_player_turn(state).source_actions[0]
    event = next(event for event in state.timeline if event.structured_payload.get("authoritative_action_id") == action.action_id)
    for raw in (action.structured_action, event.structured_payload):
        raw["archived_clue_reference"]["private_notes"] = "KEEPER_ONLY_NESTED"
    view = filter_session_for_viewer(state, viewer_id=actors[0], viewer_role=ViewerRole.INVESTIGATOR)
    assert "KEEPER_ONLY_NESTED" not in view.model_dump_json()
    for raw in (action.structured_action, event.structured_payload):
        raw["archived_clue_reference"]["status"] = "undiscovered"
    view = filter_session_for_viewer(state, viewer_id=actors[0], viewer_role=ViewerRole.INVESTIGATOR)
    assert "archived_clue_reference" not in next(item for item in view.visible_authoritative_actions if item.action_id == action.action_id).structured_action
    assert "archived_clue_reference" not in next(item for item in view.visible_events if item.event_id == event.event_id).structured_payload


def test_full_document_fingerprint_distinguishes_equal_excerpt_prefixes(client: TestClient) -> None:
    from coc_runner.domain.archived_clue_reference import archived_clue_source
    source, keeper, actors, _ = _setup(client)
    sid = _continue(client, source, keeper)
    history = _snapshot(client, sid)["character_states"][actors[0]]["case_memory_history"][-1]
    clue = history["known_clues"][0]
    prefix = "同样的前半段" * 2000
    first = archived_clue_source(history, {**clue, "full_text": prefix + "不同的末页甲"})
    second = archived_clue_source(history, {**clue, "full_text": prefix + "不同的末页乙"})
    assert first.text == second.text and first.reference_key != second.reference_key


def test_network_role_and_origin_guards_protect_archive_citations(client: TestClient) -> None:
    from tests.test_web_session_role_access import _network_client, LOCAL_ORIGIN
    source, keeper, actors, _ = _setup(client, private=True)
    sid = _continue(client, source, keeper)
    key = _reference(client, sid, actors[0]).reference_key
    before = _snapshot(client, sid)
    with _network_client(client.app) as player:
        player.get(f"/app/sessions/{sid}/join")
        joined = player.post(f"/app/sessions/{sid}/join", data={
            "code": client.app.state.session_role_access.code_for(sid, actors[1]),
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert joined.status_code == 303
        player.headers["origin"] = LOCAL_ORIGIN
        assert _submit(player, sid, actors[0], key).status_code == 403
        assert _submit(player, sid, actors[1], key).status_code == 400
        player.headers["origin"] = "http://evil.invalid"
        assert _submit(player, sid, actors[1], key).status_code == 403
    assert _snapshot(client, sid) == before


def test_inline_picker_search_is_role_scoped_and_does_not_write(client: TestClient) -> None:
    from tests.test_web_session_role_access import _network_client, LOCAL_ORIGIN
    source, keeper, actors, _ = _setup(client, private=True)
    sid = _continue(client, source, keeper)
    paths = [f"/app/sessions/{sid}/investigator/{actor}/case-history" for actor in actors]
    before = _snapshot(client, sid)
    parent = _snapshot(client, source)
    ref = _reference(client, sid, actors[0])
    options = {"picker": "1", "q": ref.title}
    with _network_client(client.app) as owner, _network_client(client.app) as peer:
        for current, actor in ((owner, actors[0]), (peer, actors[1])):
            join = f"/app/sessions/{sid}/join"
            current.get(join)
            code = client.app.state.session_role_access.code_for(sid, actor)
            assert current.post(join, data={"code": code}, headers={"origin": LOCAL_ORIGIN},
                                follow_redirects=False).status_code == 303
        html = owner.get(paths[0].removesuffix("/case-history")).text
        assert "data-archived-clue-picker" in html and "选材不会提交行动" in html
        found = owner.get(paths[0], params=options)
        assert found.status_code == 200 and found.headers["cache-control"] == "no-store"
        assert found.headers["vary"] == "Cookie" and found.headers["referrer-policy"] == "no-referrer"
        data = found.json()
        assert data["session_id"] == sid and data["viewer_id"] == actors[0] and data["total"] == 1
        row, = data["items"]
        assert row["key"] == ref.reference_key and row["text"] == ref.text
        assert set(row) == {"key", "case", "title", "text", "status", "summary_only", "excerpt"}
        assert "KEEPER_ONLY_ARCHIVE_TRUTH" not in found.text
        exact = {"picker": "1", "q": "不作为版本检索依据", "reference_key": ref.reference_key}
        assert owner.get(paths[0], params=exact).json()["items"] == [row]
        assert owner.get(paths[0], params=exact | {"reference_key": "f" * 64}).json()["items"] == []
        assert owner.get(paths[0], params=exact | {"reference_key": "无效"}).status_code == 422
        other = peer.get(paths[1], params=options)
        assert other.status_code == 200 and other.json()["items"] == []
        assert ref.text not in other.text and ref.reference_key not in other.text
        assert peer.get(paths[1], params=exact).json()["items"] == []
        assert peer.get(paths[0], params=exact).status_code == 403
        assert peer.get(paths[0], params=options).status_code == 403
        assert owner.get(paths[0], params=options, headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert _snapshot(client, sid) == before and _snapshot(client, source) == parent


def test_inline_picker_paginates_and_searches_past_the_recent_options(client: TestClient) -> None:
    source, keeper, actors, _ = _setup(client)
    sid = _continue(client, source, keeper)
    ref = _reference(client, sid, actors[0])
    service = client.app.state.session_service
    state = service.repository.get(sid)
    memory = state.character_states[actors[0]].case_memory_history[-1]
    old = memory.known_clues[0]
    memory.known_clues.extend(old.model_copy(update={
        "title": f"另外一份材料 {i}", "full_text": f"普通抄录 {i}", "archive_ref": f"{i:032x}",
    })
                              for i in range(30))
    version = state.state_version
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason="synthetic_long_inline_archive")
    workspace = f"/app/sessions/{sid}/investigator/{actors[0]}"
    assert ref.reference_key not in client.get(workspace).text
    endpoint = workspace + "/case-history"
    last = client.get(endpoint, params={"picker": "1", "page": 1000}).json()
    assert (last["total"], last["page"], last["pages"], len(last["items"])) == (31, 6, 6, 1)
    old_result = client.get(endpoint, params={"picker": "1", "q": ref.title}).json()
    assert old_result["total"] == 1 and old_result["items"][0]["key"] == ref.reference_key
