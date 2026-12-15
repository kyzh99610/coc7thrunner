from __future__ import annotations

from html import escape
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.keeper_turn_draft import KeeperTurnDraftRequest, _prepare_context
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.clue_action_reference import clue_reference_payload
from coc_runner.domain.models import (
    ActionEffects, ClueStateEffect, ManualActionRequest, PlayerActionRequest, SessionState, ViewerRole,
)
from coc_runner.domain.secrets import filter_session_for_viewer
from coc_runner.main import create_app
from tests.test_investigator_clue_references import ORIGINAL, _move, _setup, _submit
from tests.test_session_record_references import ReadingMarkup, _download


SHEET = "旅店交接编号 B27。<img src=x onerror=bad()>"
QUESTION = "我对照抄录和班表，向当班人核对缺页的位置。"


def _state(client: TestClient, sid: str) -> SessionState:
    return client.app.state.session_service.repository.get(sid)


def _add(client: TestClient, sid: str, audience: list[str], text: str) -> str:
    game = _state(client, sid)
    result = client.post(f"/app/sessions/{sid}/keeper/clues", data={
        "operator_id": game.keeper_id, "expected_state_version": game.state_version,
        "title": f"值班表 {len(game.scenario.clues)}", "text": text, "registration_confirmed": "true",
    })
    assert result.status_code == 200
    game = _state(client, sid)
    key = game.scenario.clues[-1].clue_id
    client.app.state.session_service.submit_manual_action(sid, ManualActionRequest(
        operator_id=game.keeper_id, expected_state_version=game.state_version,
        action_text="仅向当事人交付材料。", visibility_scope="kp_only",
        effects=ActionEffects(clue_state_effects=[ClueStateEffect(
            clue_id=key, status="discovered", visibility_scope="shared_subset", visible_to=audience,
        )]),
    ))
    return key


def test_remote_handoff_allows_comparison_but_not_rebroadcast_or_history_rewrites(client: TestClient) -> None:
    sid, keeper, actors, primary = _setup(client)
    a, b, c, d = actors
    _move(client, sid, keeper, [c, d], "scene.fog_harbor_inn")
    second = _add(client, sid, [c, d], SHEET)
    path = f"/app/sessions/{sid}/investigator/{a}"
    request = client.post(f"/sessions/{sid}/investigator/clue-share-requests", json={
        "actor_id": c, "clue_id": second, "target_actor_ids": [a],
        "expected_state_version": _state(client, sid).state_version,
    })
    assert request.status_code == 201
    pending = _state(client, sid)
    assert second not in client.get(path).text
    denied = _submit(client, sid, a, primary, comparison_clue_2=second, action_text=QUESTION)
    assert denied.status_code == 400 and "B27" not in denied.text
    assert 'data-live-draft-private="true"' in denied.text
    assert _state(client, sid) == pending
    source_id = request.json()["clue_share_request_action_id"]
    delivered = client.post(f"/sessions/{sid}/keeper/clue-share-requests/{source_id}/decision", json={
        "operator_id": keeper, "expected_state_version": pending.state_version,
        "decision": "approve", "remote_contact_channel": "phone", "remote_contact_confirmed": True,
        "keeper_note": "只有一人听清了完整内容。",
    })
    assert delivered.status_code == 201
    page = client.get(path).text
    assert "交叉核对" in page and 'name="comparison_clue_2"' in page and "<img src=x" not in page
    before = _state(client, sid)
    assert _submit(client, sid, a, primary, comparison_clue_2=second, action_text=QUESTION).status_code == 303
    after = _state(client, sid)
    source, = inspect_player_turn(after).source_actions
    assert source.visible_to == [a]
    assert after.state_version == before.state_version + 1 and after.scenario == before.scenario
    quote = source.structured_action["clue_reference"]
    assert quote["text"] == ORIGINAL and quote["comparison_clues"][0]["text"] == SHEET
    assert client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": keeper, "expected_state_version": after.state_version,
        "source_player_action_ids": [source.action_id], "narration_text": "不可默认转述。",
        "visibility_scope": "public", "narration_confirmed": True,
    }).status_code == 400
    assert _state(client, sid) == after
    assert client.post(f"/app/sessions/{sid}/keeper/clues/{second}/correction", data={
        "operator_id": keeper, "expected_state_version": after.state_version,
        "text": "复核后改为 B72。", "reason": "原抄录颠倒", "correction_confirmed": "true",
    }).status_code == 200
    with TestClient(create_app(client.app.state.settings)) as restarted:
        host = restarted.get(f"/app/sessions/{sid}/keeper").text
        assert "交叉核对 · 2 份本案材料" in host and escape(SHEET) in host and ORIGINAL in host
        panel = host.split('id="keeper-manual-narration"', 1)[1].split("</form>", 1)[0]
        assert "原声明可见：主持人、林越。" in panel
        assert "提交后有变动：值班表" in panel and "复核后改为 B72。" in panel
        assert "提交后有变动：待核对的夜班抄录" not in panel
        history = restarted.get(path + "/recap", params={"q": "B27"}).text
        assert "1 条匹配记录" in history and escape(SHEET) in history and "B72" in history
        assert "提交后有变动" not in history and "原声明可见" not in history
        record = _download(restarted, sid, a).json()
        entry, = [entry for entry in record["entries"] if entry["text"] == QUESTION]
        assert entry["clue_reference"] == quote
        for fmt in ("html", "txt"):
            body = _download(restarted, sid, a, fmt).text
            assert "B27" in body and "B72" in body and ORIGINAL in body
            if fmt == "html":
                ReadingMarkup().feed(body)
        for actor in (b, c, d, None):
            body = _download(restarted, sid, actor).text
            assert QUESTION not in body
            if actor == b:
                assert "B27" not in body and "B72" not in body
        assert _state(restarted, sid).scenario.clues[-1].text == "复核后改为 B72。"


def test_four_way_intersection_order_context_limits_and_metadata_filter(client: TestClient) -> None:
    sid, keeper, actors, primary = _setup(client)
    a, b, c, d = actors
    keys = [_add(client, sid, group, f"BC12 · 第{i}份")
            for i, group in enumerate(([a, b, c], [a, b, d], actors))]
    service = client.app.state.session_service
    game = _state(client, sid)
    # Imported documents may exceed the manual clue editor's short text limit.
    for clue in game.scenario.clues:
        if clue.clue_id in keys:
            clue.text = "原文" * 600 + clue.text
    version = game.state_version
    game.state_version += 1
    service.repository.save(game, expected_version=version, reason="synthetic_long_handouts")
    result = service.submit_player_action(sid, PlayerActionRequest(
        actor_id=a, expected_state_version=game.state_version, action_text="我比对 BC12。",
        clue_id=primary, comparison_clue_ids=keys,
    ))
    action = result.authoritative_action
    assert action.visible_to == [a, b]
    game = _state(client, sid)
    context, _, recipients = _prepare_context(game, KeeperTurnDraftRequest(
        operator_id=keeper, source_player_action_id=action.action_id, expected_state_version=game.state_version,
        authorize_local_generation=True,
    ))
    assert recipients == [a, b]
    assert [item["clue_id"] for item in context["known_clues"][:4]] == [primary, *keys]
    comparisons = context["source_action"]["clue_reference"]["comparison_clues"]
    assert [item["clue_id"] for item in comparisons] == keys
    assert all(len(item["text"]) <= 600 and "BC12" in item["text"] and item["text_is_excerpt"] for item in comparisons)
    source, = inspect_player_turn(game).source_actions
    assert len(source.structured_action["clue_reference"]["comparison_clues"][0]["text"]) > 600
    event = next(e for e in game.timeline if e.structured_payload.get("authoritative_action_id") == action.action_id)
    for payload in (source.structured_action, event.structured_payload):
        payload["clue_reference"]["comparison_clues"][0]["keeper_note"] = "NOT_VISIBLE"
    view = filter_session_for_viewer(game, viewer_role=ViewerRole.INVESTIGATOR, viewer_id=a)
    assert "NOT_VISIBLE" not in view.model_dump_json()
    source.structured_action["clue_reference"]["comparison_clues"][0]["status"] = "undiscovered"
    assert clue_reference_payload(source.structured_action) == {}


def test_invalid_comparison_never_falls_back_to_a_more_public_declaration(client: TestClient) -> None:
    sid, _, actors, first = _setup(client)
    a = actors[0]
    other = _add(client, sid, actors, SHEET)
    before = _state(client, sid)
    for fields in (
        {"comparison_clue_2": first}, {"comparison_clue_2": other, "comparison_clue_4": other},
        {"comparison_clue_5": other}, {"comparison_clue_2": other, "comparison_clue_3": "unknown"},
    ):
        assert _submit(client, sid, a, first, **fields).status_code == 400
    assert _submit(client, sid, a, "", comparison_clue_2=other).status_code == 400
    assert _submit(client, sid, a, first, comparison_clue_2=other,
                   travel_destination_scene_id="scene.fog_harbor_inn").status_code == 403
    with pytest.raises(ValueError, match="请求前往地点不能同时附带线索引用"):
        client.app.state.session_service.submit_player_action(sid, PlayerActionRequest(
            actor_id=a, expected_state_version=before.state_version, action_text=QUESTION, clue_id=first,
            comparison_clue_ids=[other], travel_destination_scene_id="scene.fog_harbor_inn",
        ))
    duplicate = urlencode({"expected_state_version": before.state_version, "action_text": QUESTION,
                           "clue_id": first, "comparison_clue_2": [other, ""]}, doseq=True)
    assert client.post(f"/app/sessions/{sid}/investigator/{a}/action", content=duplicate).status_code == 400
    for extras in ([first], [other, other], [other, "2", "3", "4"]):
        with pytest.raises(ValidationError):
            PlayerActionRequest(actor_id=a, action_text=QUESTION, expected_state_version=before.state_version,
                                clue_id=first, comparison_clue_ids=extras)
    assert _state(client, sid) == before
    assert _submit(client, sid, a, first, comparison_clue_2=other, private_action="true").status_code == 303
    assert inspect_player_turn(_state(client, sid)).source_actions[0].visible_to == [a]


def test_shared_comparison_requires_colocation_and_reunion_does_not_reopen_audience(client: TestClient) -> None:
    sid, keeper, actors, first = _setup(client)
    second = _add(client, sid, actors, SHEET)
    _move(client, sid, keeper, actors[2:], "scene.fog_harbor_inn")
    assert _submit(client, sid, actors[0], first, comparison_clue_2=second, action_text=QUESTION).status_code == 303
    source, = inspect_player_turn(_state(client, sid)).source_actions
    assert set(source.visible_to) == set(actors[:2])
    _move(client, sid, keeper, actors[2:], "scene.fog_harbor_dock")
    for actor in actors:
        assert (QUESTION in _download(client, sid, actor).text) == (actor in actors[:2])
