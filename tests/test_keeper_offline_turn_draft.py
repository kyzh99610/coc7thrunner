from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import InvestigatorSkillCheckRequest
from coc_runner.main import create_app
from tests.test_authored_npc_schedule import state
from tests.test_keeper_local_turn_draft import Provider
from tests.test_keeper_ordinary_check_difficulty import _roll, _setup
from tests.test_keeper_supervised_clue_discovery_resolution import _use_rolls
from tests.test_original_scenario_authoring import create, form_payload
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


PLAYER_TEXT = "我暂时只向主持人说明，看见标记但没认出完整路线。"
OTHER_TEXT = "我询问前台职员是否愿意出示登记记录。"
FINAL_TEXT = "你辨认出一处模糊的标记，首先需要核对它的位置。"
REVIEW_NOTES = "此审阅理由仅供 Keeper 保存。"


def _start(client: TestClient) -> str:
    assert client.get("/app/scenarios/new").status_code == 200
    sid = create(client, form_payload(count=2))
    initial = state(client, sid)
    assert client.post(f"/app/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": initial.keeper_id, "expected_state_version": initial.state_version, "target_status": "active",
    }, follow_redirects=False).status_code == 303
    for i, text in enumerate((PLAYER_TEXT, OTHER_TEXT), 1):
        assert client.post(f"/app/sessions/{sid}/investigator/investigator-{i}/action", data={
            "expected_state_version": state(client, sid).state_version, "action_text": text, "private_action": "true",
        }, follow_redirects=False).status_code == 303
    return sid


def _payload(client: TestClient, sid: str) -> dict[str, str]:
    current = state(client, sid)
    source = next(item for item in inspect_player_turn(current).source_actions if item.actor_id == "investigator-1")
    return {"operator_id": current.keeper_id, "source_player_action_id": source.action_id,
            "expected_state_version": str(current.state_version), "prepare_confirmed": "true"}


def _review(client: TestClient, sid: str, draft_id: str, decision: str, final_text: str):
    current = state(client, sid)
    return client.post(f"/app/sessions/{sid}/draft-actions/{draft_id}/review", data={
        "reviewer_id": current.keeper_id, "expected_state_version": current.state_version,
        "decision": decision, "final_text": final_text, "editor_notes": REVIEW_NOTES,
        "review_context_confirmed": "true", "keep_review_draft": "true",
    }, follow_redirects=False)


def test_authored_offline_review_reject_edit_and_reload(client: TestClient) -> None:
    sid = _start(client)
    provider = Provider()
    client.app.state.local_llm_service = LocalLLMService(provider, enabled=True)
    route = f"/app/sessions/{sid}/keeper/offline-turn-draft"
    body = _payload(client, sid)
    src = body["source_player_action_id"]
    _use_rolls(client, [95])
    check = client.app.state.session_service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id="investigator-1", skill_name="侦查", source_player_action_id=src,
        expected_state_version=state(client, sid).state_version))
    before = state(client, sid)
    assert check.authoritative_action.structured_action["roll"]["outcome"] == "failure"
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert 'href="#keeper-offline-turn-draft"' in page and route in page
    refused = client.post(route, data=_payload(client, sid) | {"prepare_confirmed": "false"})
    assert refused.status_code == 400 and state(client, sid) == before

    def prepare():
        response = client.post(route, data=_payload(client, sid), follow_redirects=False)
        assert response.status_code == 303 and response.headers["location"].endswith("#keeper-draft-review")
        return state(client, sid).draft_actions[-1]

    first = prepare()
    pending = state(client, sid)
    card = client.get(f"/app/sessions/{sid}/keeper").text.split('class="list-card ai-draft-review-card"', 1)[1].split('</article>', 1)[0]
    assert "离线待审草稿" in card and "AI 生成草稿" not in card and "主持人审阅提示（不交付玩家）" in card
    assert first.review_status.value == "pending" and first.visible_to == ["investigator-1"]
    assert PLAYER_TEXT in first.draft_text and "95/" in first.draft_text and "失败" in first.draft_text
    assert OTHER_TEXT not in first.draft_text and not any(first.effects.model_dump().values())
    assert pending.authoritative_actions == before.authoritative_actions
    assert pending.character_states == before.character_states and pending.scenario == before.scenario
    assert pending.canonical_state == before.canonical_state
    assert len(inspect_player_turn(pending).source_actions) == 2
    assert client.post(route, data=_payload(client, sid)).status_code == 409
    for i in (1, 2):
        assert "的行动声明：" not in client.get(f"/app/sessions/{sid}/investigator/investigator-{i}/recap").text

    assert _review(client, sid, first.draft_id, "reject", first.draft_text).status_code == 303
    rejected = state(client, sid)
    assert rejected.draft_actions[-1].review_status.value == "rejected"
    assert rejected.authoritative_actions == before.authoritative_actions
    assert not rejected.reviewed_actions and len(inspect_player_turn(rejected).source_actions) == 2
    second = prepare()
    assert second.draft_id != first.draft_id
    assert _review(client, sid, second.draft_id, "edit", FINAL_TEXT).status_code == 303
    after = state(client, sid)
    approved, = after.reviewed_actions
    assert approved.final_text == FINAL_TEXT and approved.review_status.value == "edited"
    assert after.authoritative_actions[-1].text == FINAL_TEXT
    assert after.authoritative_actions[-1].visible_to == ["investigator-1"]
    assert inspect_player_turn(after).submitted_actor_ids == ("investigator-2",)
    assert not provider.calls and after.character_states == before.character_states and after.scenario == before.scenario
    assert after.authoritative_actions[:-1] == before.authoritative_actions
    assert client.post(route, data=body).status_code == 409
    assert state(client, sid) == after
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        for i in (1, 2):
            page = restarted.get(f"/app/sessions/{sid}/investigator/investigator-{i}/recap").text
            assert (FINAL_TEXT in page) == (i == 1)
            assert "的行动声明：" not in page and REVIEW_NOTES not in page
        assert state(restarted, sid) == after


def test_offline_form_rejects_player_role_and_keeps_pending_check(client: TestClient) -> None:
    sid = _start(client)
    url = f"/app/sessions/{sid}/keeper/offline-turn-draft"
    before = state(client, sid)
    with _network_client(client.app) as peer:
        assert peer.get(f"/app/sessions/{sid}/join").status_code == 200
        joined = peer.post(f"/app/sessions/{sid}/join", data={
            "code": client.app.state.session_role_access.code_for(sid, "investigator-1"),
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert joined.status_code == 303, joined.status_code
        assert peer.post(url, data=_payload(client, sid), headers={"origin": LOCAL_ORIGIN}).status_code == 403
    assert state(client, sid) == before
    body = _payload(client, sid)
    result = client.post(f"/app/sessions/{sid}/keeper/check-prompts", data={
        "operator_id": before.keeper_id, "expected_state_version": before.state_version,
        "target_actor_id": "investigator-1", "source_player_action_id": body["source_player_action_id"],
        "check_selection": "skill:侦查",
    }, follow_redirects=False)
    assert result.status_code == 303 and "check-requested" in result.headers["location"]
    waiting = state(client, sid)
    assert client.post(url, data=_payload(client, sid)).status_code == 409
    assert state(client, sid) == waiting


def test_offline_copy_distinguishes_roll_grade_from_required_difficulty(client: TestClient) -> None:
    sid, source, service, _, prompt = _setup(client, total=45, difficulty="hard")
    rolled = _roll(client, sid, source, service, prompt)
    assert rolled.roll.outcome.value == "success" and not rolled.success
    response = client.post(f"/app/sessions/{sid}/keeper/offline-turn-draft", data=_payload(client, sid),
                           follow_redirects=False)
    assert response.status_code == 303
    draft = state(client, sid).draft_actions[-1]
    assert "45/60，普通成功；要求困难 ≤ 30，未达到要求" in draft.draft_text
