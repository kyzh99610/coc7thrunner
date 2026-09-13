from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.demo_play_loop import inspect_fog_harbor_demo_round
from coc_runner.domain.models import ViewerRole
from coc_runner.main import create_app
from tests.test_fog_harbor_multi_investigator_round import (
    _approve, _clue, _create_session, _post, _prepare, _session,
    _snapshot, _start, _submit,
)


@pytest.mark.parametrize("recipient_count", [1, 2])
def test_reviewed_private_result_survives_restart_without_peer_disclosure(
    client: TestClient, recipient_count: int,
) -> None:
    sid, keeper, actors = _create_session(client, "林舟", "周岚", "沈砚", "许墨")
    _start(client, sid, keeper)
    _submit(client, sid, actors[0], "我检查码头脚印。")
    _approve(client, sid, keeper, _prepare(client, sid))
    for actor in actors[:recipient_count]:
        _submit(client, sid, actor, "我询问阿岚。")
    for actor in actors[recipient_count:]:
        _submit(client, sid, actor, "我留在码头等候。")
    batch = inspect_fog_harbor_demo_round(_session(client, sid))
    source_ids = list(batch.source_action_ids)
    before = _snapshot(client, sid)
    keeper_page = client.get(f"/app/sessions/{sid}/keeper").text
    assert 'name="draft_result_visibility"' in keeper_page
    assert "仅勾选声明的调查员可见" in keeper_page
    response = _post(
        client, f"/app/sessions/{sid}/keeper/demo-turn-draft", session_id=sid,
        data={
            "select_draft_sources": "true", "draft_result_visibility": "shared_subset",
            **{f"draft_source__{source}": "true" for source in source_ids[:recipient_count]},
            # Caller-supplied recipients must not expand the server-derived audience.
            "visible_to": actors[-1],
        },
    )
    assert "demo_result=draft-prepared" in response.headers["location"]
    draft = next(item for item in _snapshot(client, sid)["draft_actions"] if item["review_status"] == "pending")
    assert draft["visible_to"] == actors[:recipient_count]
    assert draft["visibility_scope"] == ("investigator_private" if recipient_count == 1 else "shared_subset")
    assert draft["effects"]["scene_transitions"] == []
    review_page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "Keeper 最终限定可见文本" in review_page
    assert "批准后的正文可见范围：" in review_page
    assert "Keeper 与指定接收者：" in review_page
    clue_id = "clue.fog_harbor_unsent_message"
    clue_text = _clue(before, clue_id)["text"]
    for actor in actors:
        view = client.app.state.session_service.get_session_view(
            sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
        ).model_dump_json()
        assert clue_text not in view
        assert draft["draft_text"] not in view
    _approve(client, sid, keeper, draft)
    after = _snapshot(client, sid)
    clue = _clue(after, clue_id)
    assert clue["status"] == "private_to_actor"
    assert clue["visible_to"] == actors[:recipient_count]
    assert after["current_scene"] == before["current_scene"]

    def verify(app_client: TestClient) -> None:
        recap = app_client.get(f"/app/sessions/{sid}/recap").text
        public_recap = recap.split('id="session-public-recap"', 1)[1].split("</section>", 1)[0]
        assert clue_text not in public_recap
        assert clue["title"] not in public_recap
        assert "她承认自己保管过相关材料" not in public_recap
        for index, actor in enumerate(actors):
            view = app_client.app.state.session_service.get_session_view(
                sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
            ).model_dump_json()
            page = app_client.get(f"/app/sessions/{sid}/investigator/{actor}").text
            if index < recipient_count:
                assert clue_text in view
                assert draft["draft_text"] in view
            else:
                assert clue_text not in view
                assert clue["title"] not in view
                assert draft["draft_text"] not in view
                assert clue_text not in page
                assert clue["title"] not in page
                assert "她承认自己保管过相关材料" not in page
        remaining = inspect_fog_harbor_demo_round(_session(app_client, sid))
        assert list(remaining.source_action_ids) == source_ids[recipient_count:]

    verify(client)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        verify(resumed)


def test_rejected_private_draft_never_reveals_clue_or_closes_source(client: TestClient) -> None:
    sid, keeper, actors = _create_session(client, "林舟", "周岚")
    _start(client, sid, keeper)
    _submit(client, sid, actors[0], "我询问阿岚。")
    sources = inspect_fog_harbor_demo_round(_session(client, sid)).source_action_ids
    response = _post(
        client, f"/app/sessions/{sid}/keeper/demo-turn-draft", session_id=sid,
        data={"draft_result_visibility": "shared_subset"},
    )
    assert "demo_result=draft-prepared" in response.headers["location"]
    draft = next(item for item in _snapshot(client, sid)["draft_actions"] if item["review_status"] == "pending")
    response = _post(
        client, f"/app/sessions/{sid}/draft-actions/{draft['draft_id']}/review",
        session_id=sid, data={"reviewer_id": keeper, "decision": "reject"},
    )
    assert "demo_result=review-rejected" in response.headers["location"]
    assert inspect_fog_harbor_demo_round(_session(client, sid)).source_action_ids == sources
    assert _clue(_snapshot(client, sid), "clue.fog_harbor_unsent_message")["status"] == "undiscovered"
    for actor in actors:
        view = client.app.state.session_service.get_session_view(
            sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
        ).model_dump_json()
        assert "她承认自己保管过相关材料" not in view


def test_edited_private_result_can_share_clue_without_sharing_original_whisper(
    client: TestClient,
) -> None:
    sid, keeper, actors = _create_session(client, "林舟", "周岚", "沈砚")
    _start(client, sid, keeper)
    _submit(client, sid, actors[0], "我询问阿岚。")
    _post(
        client, f"/app/sessions/{sid}/keeper/demo-turn-draft", session_id=sid,
        data={"draft_result_visibility": "shared_subset"},
    )
    draft = next(item for item in _snapshot(client, sid)["draft_actions"] if item["review_status"] == "pending")
    final_text = "阿岚把短信单独交给你，并轻声提醒不要在柜台前朗读。"
    _post(
        client, f"/app/sessions/{sid}/draft-actions/{draft['draft_id']}/review",
        session_id=sid,
        data={"reviewer_id": keeper, "decision": "edit", "final_text": final_text},
    )
    clue_id = "clue.fog_harbor_unsent_message"
    clue_text = _clue(_snapshot(client, sid), clue_id)["text"]

    def view(actor: str) -> str:
        return client.app.state.session_service.get_session_view(
            sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
        ).model_dump_json()

    assert final_text in view(actors[0])
    assert draft["draft_text"] not in view(actors[0])
    requested = client.post(
        f"/sessions/{sid}/investigator/clue-share-requests",
        json={
            "actor_id": actors[0], "clue_id": clue_id,
            "target_actor_ids": [actors[1]],
            "expected_state_version": _session(client, sid).state_version,
        },
    )
    assert requested.status_code == 201
    assert clue_text not in view(actors[1])
    request_id = requested.json()["clue_share_request_action_id"]
    approved = client.post(
        f"/sessions/{sid}/keeper/clue-share-requests/{request_id}/decision",
        json={
            "operator_id": keeper, "decision": "approve",
            "expected_state_version": _session(client, sid).state_version,
        },
    )
    assert approved.status_code == 201
    assert clue_text in view(actors[1])
    assert final_text not in view(actors[1])
    assert clue_text not in view(actors[2])
    assert final_text not in view(actors[2])


@pytest.mark.parametrize("scope", ["kp_only", "investigator_private", "typo", ""])
def test_invalid_private_draft_scope_does_not_write(client: TestClient, scope: str) -> None:
    sid, keeper, actors = _create_session(client, "林舟")
    _start(client, sid, keeper)
    _submit(client, sid, actors[0], "我询问阿岚。")
    before = _snapshot(client, sid)
    response = _post(
        client, f"/app/sessions/{sid}/keeper/demo-turn-draft", session_id=sid,
        data={"draft_result_visibility": scope},
    )
    assert "demo_error=invalid-result-visibility" in response.headers["location"]
    assert _snapshot(client, sid) == before
