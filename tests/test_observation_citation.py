from concurrent.futures import ThreadPoolExecutor
from html import escape
from urllib.parse import urlencode

from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError
import pytest

from coc_runner.application.ai_provider_contracts import AiTableRole
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import PlayerActionRequest, SessionState, VisibilityScope
from coc_runner.domain.scenario_handouts import received_pages
from coc_runner.main import create_app
from tests.test_document_consultation import A, B, C, D, QUESTION, REPLY, _join, advance, path, root, seat, state
from tests.test_handout_delivery import _advance, _resolve, endpoint, form, give
from tests.test_observation_comparison import EARLY, LATE, OTHER, QUOTE, ask, reply, snapshots
from tests.test_tide_ticket import EditorForm, activate, clock_form, create


INTENT = "我想避开柜员，侧光检查蓝圈下的压痕。"


def answered(client: TestClient) -> SessionState:
    shown = advance(client, ask(client, snapshots(client)), "keeper", "show")
    return advance(client, reply(client, shown), "keeper", "relay")


def fields(now: SessionState) -> dict[str, str]:
    return {
        "observation_thread": now.document_consultations[0].step_id, "private_action": "true",
        "expected_state_version": str(now.state_version), "action_text": INTENT, "confirm_comparison": "true",
    }


def cite(player: TestClient, now: SessionState, actor: str, **edits: str) -> Response:
    return player.post(root(now.session_id, actor) + "/action", data=fields(now) | edits,
                       follow_redirects=False, headers={"X-CoC-Action-Receipt": "1"})


@pytest.mark.parametrize("actor", [A, B])
def test_only_keeper_sees_comparison_beside_new_private_intent(client: TestClient, actor: str) -> None:
    now = answered(client)
    sid = now.session_id
    thread = now.document_consultations[0].step_id
    with seat(client, sid, actor) as player:
        page = player.get(path(sid, actor)).text
        assert "依据这组对照发起行动" in page and 'name="confirm_comparison"' in page
        saved = cite(player, now, actor)
        assert saved.status_code == 201, saved.text[:160]
        action_id = saved.json()["receipt_action_id"]
        assert thread not in saved.text
        pending = state(client, sid)
        assert pending.observation_citations == {action_id: thread}
        assert pending.canonical_state == now.canonical_state and pending.scenario == now.scenario
        assert pending.notebook_communications == now.notebook_communications
        action, = inspect_player_turn(pending).source_actions
        assert action.action_id == action_id and action.text == INTENT
        assert action.visibility_scope == VisibilityScope.INVESTIGATOR_PRIVATE and action.visible_to == [actor]
        assert len(pending.timeline) == len(now.timeline) + 1
        for record in (action, pending.timeline[-1]):
            assert all(value not in record.model_dump_json() for value in (thread, QUOTE, OTHER, QUESTION, REPLY))
        own = player.get(root(sid, actor)).text
        assert path(sid, actor) + "#" + thread in own and INTENT in own
        assert "已将这组对照交给守秘人" in player.get(path(sid, actor)).text
        assert cite(player, pending, actor).status_code == 409
    keeper = client.get(f"/app/sessions/{sid}/keeper").text
    assert INTENT in keeper and "本次依据 · 私下现场对照" in keeper
    evidence = keeper.split("本次依据 · 私下现场对照", 1)[1].split("</aside>", 1)[0]
    assert all(item in evidence for item in (EARLY, LATE, QUOTE, OTHER, QUESTION, REPLY))
    assert not any(text in evidence for text in ("墨迹已晕开", "潮位", "凌晨的水尺"))
    context = AiTurnContextBuilder(client.app.state.session_service).build_context(
        sid, role=AiTableRole.KEEPER).to_stable_json()
    assert all(item not in context for item in (thread, QUOTE, OTHER, QUESTION, REPLY))
    for viewer in (A, B, C, D):
        with seat(client, sid, viewer) as other:
            public = other.get(root(sid, viewer) + "/recap/export?scope=public&format=json")
            assert public.status_code == 200 and not any(x in public.text for x in (thread, INTENT, QUOTE, OTHER))
            if viewer == actor:
                continue
            for url in (root(sid, viewer), root(sid, viewer) + "/recap", path(sid, viewer)):
                page = other.get(url)
                assert page.status_code == 200 and INTENT not in page.text and "已私下引用" not in page.text
                if viewer in (C, D):
                    assert thread not in page.text and QUOTE not in page.text and OTHER not in page.text


def test_rejects_forged_public_unreviewed_or_mixed_actions_without_resubmission(client: TestClient) -> None:
    shown = advance(client, ask(client, snapshots(client)), "keeper", "show")
    sid = shown.session_id
    waiting = reply(client, shown)
    with seat(client, sid, A) as player:
        assert cite(player, waiting, A).status_code == 400
        assert "依据这组对照发起行动" not in player.get(path(sid, A)).text
        now = advance(client, waiting, "keeper", "relay")
        draft = "留下</textarea><script>私密内容</script>"
        stale = cite(player, waiting, A, action_text=draft)
        assert stale.status_code == 409 and stale.headers["cache-control"] == "no-store"
        assert draft not in stale.text and f"<textarea readonly>{escape(draft)}</textarea>" in stale.text
        assert cite(player, now, A, expected_state_version="").status_code == 409
        for edits in (
            {"confirm_comparison": "false"}, {"private_action": "false"},
            {"observation_thread": "excerpt-" + "f" * 32}, {"action_text": "  "},
            {"clue_id": now.scenario.clues[0].clue_id}, {"visible_to": B},
        ):
            assert cite(player, now, A, **edits).status_code == 400
        url = root(sid, A) + "/action"
        for key in fields(now):
            assert player.post(url, data={k: v for k, v in fields(now).items() if k != key},
                               follow_redirects=False).status_code == 400
        duplicate = urlencode(fields(now)) + "&private_action=false"
        assert player.post(url, content=duplicate, headers={
            "content-type": "application/x-www-form-urlencoded"}).status_code == 400
    with seat(client, sid, C) as stranger:
        assert cite(stranger, now, A).status_code == 403
        rejected = cite(stranger, now, C)
        assert rejected.status_code == 400 and QUOTE not in rejected.text and OTHER not in rejected.text
    assert state(client, sid) == now


def test_words_alone_are_not_a_pair_of_observations(client: TestClient) -> None:
    shown = advance(client, ask(client, snapshots(client)), "keeper", "show")
    verbal = advance(client, shown, B, "reply", message=OTHER)
    now = advance(client, verbal, "keeper", "relay")
    with seat(client, now.session_id, A) as player:
        assert "依据这组对照发起行动" not in player.get(path(now.session_id, A)).text
        assert cite(player, now, A).status_code == 400
    assert state(client, now.session_id) == now


def test_follow_a_difference_to_a_private_discovery_only_after_adjudication(client: TestClient) -> None:
    example = EditorForm(client.get("/app/scenarios/examples/three-minute-tide").text).values
    sid = create(client, example | {
        "keeper_name": "守秘人", "financial_reference": "modern",
        "campaign_era_review_confirmed": "true", "authoring_confirmed": "true",
        "investigator_1_name": "林青", "investigator_2_name": "阿海",
    })
    activate(client, sid)
    assert client.post(f"/app/sessions/{sid}/keeper/world-time/initialize",
                       data=clock_form(client, sid) | {"time_position_confirmed": "true"},
                       follow_redirects=False).status_code == 303
    give(client, sid, 1, (A, B))
    before = state(client, sid)
    sound, board = before.scenario.clues
    url = endpoint(before).replace(sound.clue_id, board.clue_id)
    for number, actor in enumerate((A, B), 1):
        data = form(state(client, sid), actor, edition=f"observation-{number}")
        assert client.post(url, data=data, follow_redirects=False).status_code == 303
        _advance(client, sid, 1)
    seen = state(client, sid)
    early, late = [received_pages(seen, actor_id=actor)[board.clue_id].observations[0].when for actor in (A, B)]
    assert early.endswith("18:50") and late.endswith("18:51")
    pending = advance(client, seen, A, "ask", clue_id=board.clue_id,
                      line="第一排　015　016　017", observed_at=early, message="最后一位动过吗？")
    shown = advance(client, pending, "keeper", "show")
    waiting = advance(client, shown, B, "reply", quote="", line="第一排　018　019　017",
                      observed_at=late, message="第三个号没动。")
    now = advance(client, waiting, "keeper", "relay")
    with seat(client, sid, A) as player:
        receipt = cite(player, now, A, action_text="盯住不动的号码，核对窗外的灯和两枚电平指针。")
        assert receipt.status_code == 201
    source = receipt.json()["receipt_action_id"]
    assert state(client, sid).scenario == now.scenario
    result = _resolve(client, sid, now.keeper_id, source, sound.clue_id, outcome="private_to_investigator")
    assert result.status_code == 303 and "demo_error" not in result.headers["location"]
    done = state(client, sid)
    assert not inspect_player_turn(done).source_actions
    assert done.scenario.clues[0].visible_to == [A]
    assert "本次依据 · 私下现场对照" not in client.get(f"/app/sessions/{sid}/keeper").text
    with seat(client, sid, B) as other:
        assert sound.title not in other.get(root(sid, B)).text


def test_only_authenticated_private_intent_is_supported(client: TestClient) -> None:
    now = answered(client)
    data = dict(actor_id=A, action_text=INTENT, expected_state_version=now.state_version,
                observation_thread=now.document_consultations[0].step_id,
                visibility_scope=VisibilityScope.INVESTIGATOR_PRIVATE, visible_to=[A])
    for edit in (
        {"visible_to": [B]}, {"visibility_scope": "public"}, {"rules_query_text": "查一条规则"},
        {"structured_action": {"type": "free_text_action", "observation_reference": {}}},
        {"effects": {}}, {"travel_destination_scene_id": "dock"}, {"expected_state_version": None},
    ):
        with pytest.raises(ValidationError):
            PlayerActionRequest.model_validate(data | edit)
    service = client.app.state.session_service
    with pytest.raises(PermissionError):
        service.submit_player_action(now.session_id, PlayerActionRequest.model_validate(data))
    with pytest.raises(ValueError):
        service.submit_player_action(now.session_id, PlayerActionRequest(
            actor_id=A, action_text=INTENT, expected_state_version=now.state_version,
            structured_action={"type": "free_text_action", "observation_thread": data["observation_thread"]},
        ), authenticated_investigator_id=A)
    assert state(client, now.session_id) == now


def test_racing_tabs_restart_withdraw_and_rollback_preserve_only_valid_links(client: TestClient) -> None:
    now = answered(client)
    sid = now.session_id
    with seat(client, sid, A) as first, seat(client, sid, A) as second:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda p: cite(p, now, A).status_code, (first, second)))
        assert sorted(results) == [201, 409]
    pending = state(client, sid)
    assert pending.state_version == now.state_version + 1 and len(pending.observation_citations) == 1
    action_id, = pending.observation_citations
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restored:
        _join(restored, "keeper", sid)
        assert state(restored, sid) == pending
        assert "本次依据 · 私下现场对照" in restored.get(f"/app/sessions/{sid}/keeper").text
        with seat(restored, sid, A) as player:
            response = player.post(root(sid, A) + "/action/withdraw", data={
                "source_player_action_id": action_id, "expected_state_version": str(pending.state_version),
                "reason": "我想先等柜员离开。", "withdrawal_confirmed": "true",
            }, follow_redirects=False)
            assert response.status_code == 303
            assert "依据这组对照发起行动" in player.get(path(sid, A)).text
        assert "本次依据 · 私下现场对照" not in restored.get(f"/app/sessions/{sid}/keeper").text
        assert restored.post(f"/sessions/{sid}/rollback", json={"target_version": now.state_version}).status_code == 200
        back = state(restored, sid)
        assert not back.observation_citations and not inspect_player_turn(back).source_actions
        with seat(restored, sid, B) as player:
            assert cite(player, back, B).status_code == 201
        assert action_id not in state(restored, sid).observation_citations


def test_restored_citations_require_consistent_delivery_and_private_event(client: TestClient) -> None:
    now = answered(client)
    with seat(client, now.session_id, A) as player:
        assert cite(player, now, A).status_code == 201
    saved = state(client, now.session_id)
    for corrupt in ("missing", "wrong", "actor", "order", "event", "proof"):
        data = saved.model_dump(mode="json")
        record = data["audit_log"][-1]
        assert record["action"] == "observation_cited"
        if corrupt == "missing":
            data.pop("observation_citations")
        elif corrupt == "wrong":
            data["observation_citations"][record["subject_id"]] = "excerpt-" + "f" * 32
        elif corrupt == "actor":
            record["actor_id"] = B
        elif corrupt == "order":
            data["audit_log"].insert(0, data["audit_log"].pop())
        elif corrupt == "event":
            data["timeline"][-1]["visible_to"] = [C]
        else:
            data["authoritative_actions"][-1]["structured_action"] = {"type": "free_text_action"}
        with pytest.raises(ValidationError):
            SessionState.model_validate(data)
