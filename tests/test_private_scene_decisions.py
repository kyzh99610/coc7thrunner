from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError
import pytest

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.api.scenario_form import draft_form_values, parse_draft
from coc_runner.api.setup_scenarios import read_bundled_draft
from coc_runner.config import Settings
from coc_runner.domain.models import ScenarioScaffold, SessionState
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_beat_outcome import investigator_personal_ending_choices, keeper_confirmed_beat_ids
from coc_runner.domain.scenario_resolution import keeper_afterword_suggestions
from coc_runner.main import create_app
from tests.helpers import story, submitted_action_id
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_authored_keeper_outcome import record
from tests.test_authored_npc_schedule import clock
from tests.test_authored_timed_plot_ending import conclude
from tests.test_document_consultation import A, B, C, D, root, seat, state
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_npc_schedule import _advance
from tests.test_keeper_timed_plot import event_path, move, request_data
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_follow_up import _create_follow_up
from tests.test_simultaneous_endings import gates


GROUP = "最后一把钥匙"
QUESTIONS = ("钥匙上还缠着你弟弟的绿毛线。你想交给谁？", "钥匙上刻着你的学徒号。你想留下吗？")
REPLIES = ("我带回家，和弟弟的旧作业放在一起。", "我想交还，我已经出师了。")
TAILS = ("你在袋口打了个结。", "门房郑重地接过去。")


def open_desk(client: TestClient, count: int) -> SessionState:
    sid = gates(client, count)
    assert clock(client, sid, 1).status_code == 201
    return state(client, sid)


def test_decisions_follow_the_case_opening_day_across_midnight_and_follow_up(client: TestClient) -> None:
    sid = gates(client, 2)
    assert clock(client, sid, 5).status_code == 201
    assert state(client, sid).timed_plot[0].game_day == 5
    _advance(client, sid, minutes=60)
    today = state(client, sid)
    assert today.canonical_state.world_time_state.game_day == 6
    assert today.timed_plot[0].game_day == 5
    tampered = today.model_dump(mode="json")
    tampered["timed_plot"][0]["game_day"] = 6
    with pytest.raises(ValidationError, match="个人抉择或私人伏笔"):
        SessionState.model_validate(tampered)
    assert conclude(client, today, 2).status_code == 201
    fields = draft_form_values(read_bundled_draft("last-goodnight.json")) | {
        "carryover_confirmed": "true",
        "expected_state_version": str(state(client, sid).state_version),
    }
    child = state(client, _create_follow_up(client, sid, fields))
    assert child.timed_plot[0].game_day == 6


def ask(client: TestClient, current: SessionState, actor: str, question: str) -> SessionState:
    sent = client.post(event_path(current, 0), json=request_data(current, recipient_actor_id=actor, text=question))
    assert sent.status_code == 201, sent.text
    return state(client, current.session_id)


def form(current: SessionState, actor: str, text: str) -> dict[str, str]:
    return {"action_text": text, "personal_answer_to": current.timed_plot[0].personal_receipts[actor],
            "private_action": "true", "confirm_answer": "true", "expected_state_version": str(current.state_version)}


def send(player: TestClient, current: SessionState, actor: str, **fields: str) -> Response:
    return player.post(root(current.session_id, actor) + "/action", data=fields,
                       follow_redirects=False)


def answer(client: TestClient, current: SessionState, actor: str, text: str) -> str:
    with seat(client, current.session_id, actor) as player:
        response = send(player, current, actor, **form(current, actor, text))
        assert response.status_code == 303, response.text[:180]
        return submitted_action_id(response)


def settle(client: TestClient, now: SessionState, actor: str, source: str, key: int, **edits: Any) -> Response:
    fields = dict(
        confirmed_beat_id=f"{now.scenario.scenario_id}.outcome.{key}", source_player_action_ids=[source],
        visibility_scope="investigator_private", recipient_actor_id=actor, recipient_actor_ids=[],
        narration_text=TAILS[int(actor == B)],
    )
    return record(client, now, **(fields | edits))


def test_authoring_binds_real_scene_private_delivery_and_keeps_existing_modules_optional(client: TestClient) -> None:
    draft = read_bundled_draft("last-goodnight.json")
    assert draft.timed_plot[0].decision_group == GROUP
    assert parse_draft(draft_form_values(draft)) == draft
    restored = client.post("/app/scenarios/import", files={"scenario_file": ("private.json", draft.portable_json())})
    assert restored.status_code == 200
    fields = EditorForm(restored.text).values
    assert fields["timed_1_decision_group"] == GROUP
    saved = client.post("/app/scenarios/workcopies/save", data=story(fields))
    assert parse_draft(EditorForm(saved.text).values) == draft
    for edits in ({"decision_group": "未登记"}, {"individual_narration": False}, {"scene": 3}, {"scene": None}):
        data = draft.model_dump(mode="json")
        data["timed_plot"][0].update(edits)
        with pytest.raises(ValidationError, match="抉择|分头行动的地点有重复"):
            ScenarioAuthoringDraft.model_validate(data)
    data = draft.model_dump(mode="json")
    data["timed_plot"].append(data["timed_plot"][0] | {"key": 2, "memory_question": ""})
    with pytest.raises(ValidationError, match="同一组个人结局只能问一次"):
        ScenarioAuthoringDraft.model_validate(data)
    data["timed_plot"].pop()
    data["keeper_outcomes"][-1]["deadline_timed_event"] = 1
    with pytest.raises(ValidationError, match="早于那组结局的期限"):
        ScenarioAuthoringDraft.model_validate(data)
    compiled = draft.compile("b" * 32).model_dump(mode="json")
    compiled["timed_plot"][0]["decision_group"] = "其他组"
    with pytest.raises(ValidationError, match="私下问的抉择"):
        ScenarioScaffold.model_validate(compiled)


def test_only_private_events_offer_a_choice_and_unchecking_keeps_written_text(client: TestClient) -> None:
    fields = EditorForm(client.get("/app/scenarios/new").text).values
    assert "timed_1_decision_group" not in fields
    fields.update(timed_1_individual_narration="true", timed_1_title="等待回答")
    saved = client.post("/app/scenarios/workcopies/save", data=story(fields))
    assert saved.status_code == 200
    private = EditorForm(saved.text).values
    assert private["timed_1_decision_group"] == ""
    private.pop("timed_1_individual_narration")
    private["timed_1_decision_group"] = GROUP
    edited = client.post("/app/scenarios/workcopies/save", data=story(private))
    assert edited.status_code == 200
    assert EditorForm(edited.text).values["timed_1_decision_group"] == GROUP


def test_different_answers_survive_reopening_without_closing_the_group(client: TestClient) -> None:
    first = ask(client, open_desk(client, 4), A, QUESTIONS[0])
    sid = first.session_id
    with pytest.raises(ValueError, match="只给个人看的内容"):
        client.app.state.session_service.import_session(first.model_dump(mode="json"))
    with seat(client, sid, B) as player:
        assert "personal-decisions" not in player.get(root(sid, B)).text
        assert player.get(root(sid, A) + "/personal-decisions").status_code == 403
        assert send(player, first, B, **form(first, A, REPLIES[1])).status_code == 400
    both = ask(client, first, B, QUESTIONS[1])
    refs = []
    for i, actor in enumerate((A, B)):
        refs.append(answer(client, state(client, sid), actor, REPLIES[i]))
    pending = state(client, sid)
    assert not investigator_personal_ending_choices(pending)
    assert pending.canonical_state == both.canonical_state and pending.progress_state == both.progress_state
    assert settle(client, pending, A, refs[0], 3).status_code == 400
    assert settle(client, pending, B, refs[0], 6).status_code == 400
    assert settle(client, pending, A, refs[0], 6, recipient_actor_id=None, visibility_scope="shared_subset",
                  recipient_actor_ids=[A, B], audience_expansion_confirmed=True).status_code == 400
    assert state(client, sid) == pending
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        _join(resumed, "keeper", sid)
        html = resumed.get(f"/app/sessions/{sid}/keeper").text
        assert html.count("他私下的决定 · " + GROUP) == 2
        for i, actor in enumerate((A, B)):
            result = settle(resumed, state(resumed, sid), actor, refs[i], 6 + i)
            assert result.status_code == 201, result.text
        now = state(resumed, sid)
        choices = investigator_personal_ending_choices(now)
        assert {actor: row.narration for (actor, _), row in choices.items()} == {A: TAILS[0], B: TAILS[1]}
        assert not keeper_confirmed_beat_ids(now) and now.progress_state == both.progress_state
        suggestions = keeper_afterword_suggestions(now, now.scenario.conclusions[0])
        assert set(suggestions) == {A, B} and suggestions[A][0].text != suggestions[B][0].text
        with seat(resumed, sid, A) as player:
            assert send(player, now, A, **form(now, A, "我改主意了")).status_code == 409
        skipped = resumed.post(event_path(now, 0), json=request_data(now, decision="skip", text="其余人不必作答。"))
        assert skipped.status_code == 201
        done = conclude(resumed, state(resumed, sid), 2)
        assert done.status_code == 201, done.text
        for index, actor in enumerate((A, B, C, D)):
            with seat(resumed, sid, actor) as player:
                url = root(sid, actor)
                page = player.get(url + "/personal-decisions")
                assert page.status_code == 200 and page.headers["cache-control"] == "no-store"
                assert "这样做</button>" not in page.text and GROUP not in page.text
                public = player.get(url + "/recap/export?scope=public&format=json")
                assert public.status_code == 200
                for i in range(2):
                    for value in (QUESTIONS[i], REPLIES[i], TAILS[i]):
                        assert (value in page.text) == (i == index)
                    assert all(x not in public.text for x in (QUESTIONS[i], REPLIES[i], TAILS[i]))


def test_only_explicit_reply_can_settle_not_generic_action_before_or_after_delivery(client: TestClient) -> None:
    sid = gates(client, 1)
    for i in range(2):
        if i:
            assert clock(client, sid, 1).status_code == 201
            ask(client, state(client, sid), A, QUESTIONS[0])
        source = submit_choice(client, sid, A, "我想看看桌上的报纸。")
        now = state(client, sid)
        invalid = settle(client, now, A, source, 6)
        assert invalid.status_code == 400 and "本人" in invalid.text
        assert state(client, sid) == now
        assert settle(client, now, A, source, 6, confirmed_beat_id=None,
                      beat_outcome_confirmed=False, narration_text="今天的晚报。").status_code == 201
    before = state(client, sid)
    move(client, before, A, 1)
    away = state(client, sid)
    with seat(client, sid, A) as player:
        page = player.get(root(sid, A) + "/personal-decisions")
        assert "回到收到这段话的地点" in page.text
        assert send(player, away, A, **form(away, A, REPLIES[0])).status_code == 409
    move(client, away, A, 0)
    back = state(client, sid)
    source = answer(client, back, A, REPLIES[0])
    assert settle(client, state(client, sid), A, source, 6).status_code == 201


def test_stale_multi_tab_withdrawal_and_rollback_reopen_only_own_question(client: TestClient) -> None:
    now = ask(client, open_desk(client, 2), A, QUESTIONS[0])
    sid = now.session_id
    text = "</textarea><script>未发送的想法</script>"
    fields = form(now, A, text)
    with seat(client, sid, A) as first, seat(client, sid, A) as second:
        for edits in ({"confirm_answer": "false"}, {"private_action": "false"}, {"expected_state_version": ""},
                      {"observation_thread": "some"}, {"personal_answer_to": "event-" + "f" * 32}):
            assert send(first, now, A, **(fields | edits)).status_code in {400, 409}
        duplicate = urlencode(fields) + "&confirm_answer=true"
        assert first.post(root(sid, A) + "/action", content=duplicate,
                          headers={"content-type": "application/x-www-form-urlencoded"}).status_code == 400
        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = list(pool.map(lambda p: send(p, now, A, **fields).status_code, (first, second)))
        assert sorted(codes) == [303, 409]
        stale = send(first, now, A, **fields)
        assert stale.status_code == 409 and text not in stale.text and escape(text) in stale.text
        current = state(client, sid)
        aid = current.authoritative_actions[-1].action_id
        assert first.post(root(sid, A) + "/action/withdraw", data={
            "source_player_action_id": aid, "expected_state_version": str(current.state_version),
            "reason": "我还想再问一件事。", "withdrawal_confirmed": "true",
        }, follow_redirects=False).status_code == 303
        assert "这样做</button>" in first.get(root(sid, A) + "/personal-decisions").text
        assert settle(client, state(client, sid), A, aid, 6).status_code == 400
    updated = state(client, sid)
    second_id = answer(client, updated, A, REPLIES[0])
    assert settle(client, state(client, sid), A, second_id, 6).status_code == 201
    with seat(client, sid, A) as player:
        review = player.get(root(sid, A) + "/personal-decisions").text
        assert "我当时的回答" in review and REPLIES[0] in review and "未发送的想法" not in review
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": now.state_version}).status_code == 200
    current = state(client, sid)
    assert not investigator_personal_ending_choices(current)
    assert answer(client, current, A, REPLIES[0]) != second_id


def test_guest_can_use_only_their_own_question_and_cannot_issue_results(tmp_path: Path) -> None:
    db = tmp_path / "local-data" / "campaigns.sqlite"
    db.parent.mkdir()
    config = Settings(db_url="sqlite:///" + db.as_posix(), local_llm_enabled=False)
    with TestClient(create_app(config)) as host:
        first = ask(host, open_desk(host, 2), A, QUESTIONS[0])
        both = ask(host, first, B, QUESTIONS[1])
        sid = both.session_id
        access = LanInvestigatorAccess(sid, "192.168.24.8", 8443)
        origin = f"https://{access.authority}"
        with TestClient(create_app(config, investigator_guest=access), base_url=origin,
                        client=("192.168.24.15", 42000)) as guest:
            assert guest.get(access.join_path).status_code == 200
            code = host.app.state.session_role_access.code_for(sid, B)
            guest.headers["origin"] = origin
            assert guest.post(access.join_path, data={"code": code}, follow_redirects=False).status_code == 303
            url = root(sid, B) + "/personal-decisions"
            page = guest.get(url)
            assert page.status_code == 200 and QUESTIONS[1] in page.text
            assert QUESTIONS[0] not in page.text and GROUP not in page.text
            assert guest.get(root(sid, A) + "/personal-decisions").status_code in (403, 404)
            assert guest.post(url, data={}).status_code in (403, 404)
            assert guest.post(event_path(both, 0, web=True), data={}).status_code in (403, 404)
            assert send(guest, both, B, **form(both, B, REPLIES[1])).status_code == 303
        assert not investigator_personal_ending_choices(state(host, sid))


def test_tampered_receipts_and_answers_cannot_be_reassigned_in_a_save(client: TestClient) -> None:
    start = ask(client, open_desk(client, 3), A, QUESTIONS[0])
    both = ask(client, start, B, QUESTIONS[1])
    sid = both.session_id
    source = answer(client, both, A, REPLIES[0])
    assert settle(client, state(client, sid), A, source, 6).status_code == 201
    final = state(client, sid)
    for case in ("destination", "prompt", "printed", "sequence", "approval", "actor", "group"):
        data = final.model_dump(mode="json")
        answer_action = data["authoritative_actions"][-2]
        if case == "destination":
            answer_action["visible_to"] = [C]
        elif case == "prompt":
            answer_action["structured_action"]["personal_answer_to"] = both.timed_plot[0].personal_receipts[B]
        elif case == "printed":
            data["timeline"][-2]["text"] = "另一个回答"
        elif case == "sequence":
            data["timeline"].insert(0, data["timeline"].pop(-2))
        elif case == "approval":
            data["authoritative_actions"][-1]["structured_action"]["source_player_action_ids"] = []
        elif case == "actor":
            data["timeline"][-3]["visible_to"] = [D]
        else:
            data["timed_plot"][0]["decision_group"] = ""
        with pytest.raises(ValidationError):
            SessionState.model_validate(data)
