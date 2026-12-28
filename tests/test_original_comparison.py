from concurrent.futures import ThreadPoolExecutor
from html import escape
from urllib.parse import urlencode

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from coc_runner.application.ai_provider_contracts import AiTableRole
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.domain.document_consultation import consultation_history, may_pass
from coc_runner.domain.investigation_map import map_node_id
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_handouts import investigator_originals
from coc_runner.main import create_app
from tests.test_document_consultation import A, B, C, D, act, advance, move, path, root, seat, state
from tests.test_handout_delivery import _resolve, _source, _submit
from tests.test_investigator_navigation_and_recap import _join
from tests.test_observation_citation import cite
from tests.test_observation_comparison import ask, snapshots
from tests.test_simultaneous_endings import gates


SIGN = "签退：秦小满（代）"
BELL = "两头齐，换便衣。"
QUESTION = "代签和铃声有什么关系？"
ANSWER = "得同时试铃，先别断定她已经下班。"
INTENT = "我接通两部分机，请两边的值班人一起拉绳。"


def separated_evidence(client: TestClient, count: int) -> SessionState:
    sid = gates(client, count)

    def discover(actor: str, index: int) -> None:
        _submit(client, sid, actor, "我试着看清纸上的内容。")
        now = state(client, sid)
        result = _resolve(client, sid, now.keeper_id, _source(client, sid, actor),
                          now.scenario.clues[index].clue_id, outcome="private_to_investigator")
        assert "keeper-clue-discovery-recorded" in result.headers["location"]

    discover(A, 0)
    move(client, sid, [B, D] if count == 4 else [B], 3)
    discover(B, 1)
    move(client, sid, [B], 1)
    return state(client, sid)


def shown_question(client: TestClient, count: int = 2) -> SessionState:
    now = separated_evidence(client, count)
    pending = advance(client, now, A, "ask", line=SIGN, message=QUESTION)
    with seat(client, now.session_id, B) as player:
        assert SIGN not in player.get(path(now.session_id, B)).text
    return advance(client, pending, "keeper", "show")


def answer_fields(now: SessionState) -> dict[str, str]:
    return {"reply_clue_id": now.scenario.clues[1].clue_id, "line": BELL, "quote": "", "message": ANSWER}


def test_exchange_only_two_lines_then_pursue_private_discovery(client: TestClient) -> None:
    now = shown_question(client, 4)
    sid = now.session_id
    thread = now.document_consultations[0].step_id
    with seat(client, sid, B) as player:
        page = player.get(path(sid, B)).text
        assert "提交原件对照" in page and SIGN in page and "我会写自己的名字" not in page
    draft = advance(client, now, B, "reply", **answer_fields(now))
    with seat(client, sid, A) as player:
        assert cite(player, draft, A).status_code == 400
        for url in (path(sid, A), root(sid, A) + "/investigation-map.json"):
            page = player.get(url)
            assert page.status_code == 200 and BELL not in page.text and ANSWER not in page.text
    assert BELL in client.get(f"/app/sessions/{sid}/keeper").text
    sent = advance(client, draft, "keeper", "relay")
    assert sent.scenario == now.scenario and sent.canonical_state == now.canonical_state
    assert [len(investigator_originals(sent, x)) for x in (A, B, C, D)] == [1, 1, 0, 0]
    for actor in (A, B, C, D):
        with seat(client, sid, actor) as player:
            base = root(sid, actor)
            export = player.get(base + "/recap/export?scope=public&format=json")
            assert export.status_code == 200
            assert not any(x in export.text for x in (SIGN, BELL, ANSWER, QUESTION, thread))
            graph = player.get(base + "/investigation-map.json")
            map_page = player.get(base + "/investigation-map")
            page = player.get(path(sid, actor))
            assert graph.status_code == map_page.status_code == page.status_code == 200
            assert graph.headers["cache-control"] == "no-store"
            combined = graph.text + page.text + map_page.text
            if actor in (C, D):
                assert cite(player, sent, actor).status_code == 400
                assert not any(x in combined for x in (SIGN, BELL, ANSWER, QUESTION, thread, "双方原件对照"))
                continue
            mine, hidden, rest = (0, 1, "一头响，回机旁") if actor == A else (1, 0, "我会写自己的名字")
            other = sent.scenario.clues[hidden]
            assert not any(x in combined for x in (rest, other.clue_id, other.title, map_node_id("clue", other.clue_id)))
            pair, = (n for n in graph.json()["nodes"] if n["kind"] == "comparison")
            assert all(x in pair["text"] for x in (SIGN, BELL, ANSWER))
            edge, = (e for e in graph.json()["edges"] if e["relation"] == "quoted_from")
            assert edge["source"] == pair["node_id"]
            assert edge["target"] == map_node_id("clue", sent.scenario.clues[mine].clue_id)
            assert path(sid, actor) + "#" + pair["node_id"] in map_page.text
            assert f'id="{pair["node_id"]}"' in page.text
    with seat(client, sid, A) as player:
        assert cite(player, sent, A, private_action="false").status_code == 400
        assert cite(player, sent, A, action_text=INTENT).status_code == 201
    pending = state(client, sid)
    assert pending.scenario == sent.scenario and pending.canonical_state == sent.canonical_state
    keeper = client.get(f"/app/sessions/{sid}/keeper").text
    panel = keeper.split("本次依据 · 私下原件对照", 1)[1].split("</aside>", 1)[0]
    assert all(x in panel for x in (SIGN, BELL, QUESTION, ANSWER))
    context = AiTurnContextBuilder(client.app.state.session_service).build_context(
        sid, role=AiTableRole.KEEPER).to_stable_json()
    for text in (context, pending.timeline[-1].model_dump_json()):
        assert not any(x in text for x in (SIGN, BELL, QUESTION, ANSWER, thread))
    with seat(client, sid, B) as player:
        assert INTENT not in player.get(root(sid, B)).text
    result = _resolve(client, sid, pending.keeper_id, _source(client, sid, A),
                      pending.scenario.clues[1].clue_id, outcome="private_to_investigator")
    assert "keeper-clue-discovery-recorded" in result.headers["location"]
    final = state(client, sid)
    assert [len(investigator_originals(final, x)) for x in (A, B, C, D)] == [2, 1, 0, 0]
    with seat(client, sid, A) as player:
        edges = player.get(root(sid, A) + "/investigation-map.json").json()["edges"]
        link, = (e for e in edges if e["relation"] == "quoted_from")
        assert link["target"] == map_node_id("clue", sent.scenario.clues[0].clue_id)


def test_original_rejects_forged_or_mixed_sources_and_return_does_not_attach_again(client: TestClient) -> None:
    now = shown_question(client, 3)
    sid = now.session_id
    fields = answer_fields(now)
    for edits in (
        {"reply_clue_id": now.scenario.clues[0].clue_id, "line": SIGN},
        {"reply_clue_id": "unknown"}, {"observed_at": "09:00"},
        {"line": next(iter(investigator_originals(now, B).values()))},
        {"line": "一头响，两头齐。"}, {"quote": "两头齐"}, {"line": ""},
        {"line": "夜班口诀\n一头响，回机旁。"}, {"confirmed": "false"},
    ):
        assert act(client, now, B, "reply", **(fields | edits)).status_code == 400
    assert act(client, now, C, "reply", **fields).status_code == 400
    with seat(client, sid, B) as player:
        data = fields | {"thread": now.document_consultations[0].step_id, "choice": "reply",
                         "expected_state_version": str(now.state_version), "confirmed": "true"}
        duplicate = urlencode(data) + "&reply_clue_id=bad"
        assert player.post(path(sid, B), content=duplicate,
                           headers={"content-type": "application/x-www-form-urlencoded"}).status_code == 400
    assert state(client, sid).state_version == now.state_version
    waiting = advance(client, now, B, "reply", **fields)
    returned = advance(client, waiting, "keeper", "return")
    assert act(client, returned, "keeper", "relay").status_code == 400
    retracted = advance(client, advance(client, returned, B, "reply", **fields), B, "retract")
    sent = advance(client, advance(client, retracted, B, "reply", message="我还不确定。"), "keeper", "relay")
    with seat(client, sid, A) as player:
        assert cite(player, sent, A).status_code == 400
        page = player.get(path(sid, A)).text
        assert "我还不确定。" in page and BELL not in page and ANSWER not in page
        assert "双方原件对照" not in player.get(root(sid, A) + "/investigation-map").text


def test_observation_cannot_be_answered_with_an_original(client: TestClient) -> None:
    now = advance(client, ask(client, snapshots(client)), "keeper", "show")
    clue, original = next(iter(investigator_originals(now, B).items()))
    assert act(client, now, B, "reply", message=ANSWER, reply_clue_id=clue,
               line=original[:2], quote="").status_code == 400
    with seat(client, now.session_id, B) as player:
        assert "提交原件对照" not in player.get(path(now.session_id, B)).text


def test_review_rechecks_presence_possession_and_one_delivery_across_restart(client: TestClient) -> None:
    shown = shown_question(client)
    sid = shown.session_id
    answer = "</p><script>不执行</script>"
    pending = advance(client, shown, B, "reply", **(answer_fields(shown) | {
        "quote": "两头齐", "line": "", "message": answer,
    }))
    thread, = consultation_history(pending).values()
    assert may_pass(pending, thread)
    without_source = pending.model_copy(deep=True)
    without_source.scenario.clues[1].visible_to = [A]
    assert not may_pass(without_source, thread)
    move(client, sid, [B], 3)
    assert act(client, state(client, sid), "keeper", "relay").status_code == 400
    move(client, sid, [B], 1)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as reopened:
        now = state(reopened, sid)
        assert act(reopened, now, "keeper", "relay").status_code == 403
        _join(reopened, "keeper", sid)
        with ThreadPoolExecutor(2) as pool:
            attempts = list(pool.map(lambda _: act(reopened, now, "keeper", "relay"), range(2)))
        assert sorted(r.status_code for r in attempts) == [303, 409]
        sent = state(reopened, sid)
        assert len(sent.notebook_communications[A]) == len(sent.notebook_communications[B]) == 2
        with seat(reopened, sid, B) as player:
            page = player.get(root(sid, B) + "/investigation-map").text
            assert answer not in page and escape(answer) in page
            assert cite(player, sent, B, action_text=INTENT).status_code == 201
    data = sent.model_dump(mode="json")
    data["document_consultations"][2]["counterquote"]["quote"] = "一头响"
    with pytest.raises(ValidationError):
        SessionState.model_validate(data)
    data = sent.model_dump(mode="json")
    data["notebook_communications"][B][-1]["text"] = "另一句"
    with pytest.raises(ValidationError):
        SessionState.model_validate(data)
