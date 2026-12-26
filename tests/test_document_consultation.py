from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from html import escape
from pathlib import Path
from typing import Iterator
from urllib.parse import urlencode

from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError
import pytest

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.config import Settings
from coc_runner.domain.document_consultation import consultation_history
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_handouts import investigator_clue_handouts
from coc_runner.main import create_app
from tests.test_authored_npc_placement import move
from tests.test_authored_npc_schedule import state
from tests.test_document_pairing import root
from tests.test_document_reading import setup_case
from tests.test_handout_delivery import A, B, C, D, _create_follow_up, _form, conclude, give, start
from tests.test_investigator_live_workspace import _declaration_form
from tests.test_investigator_navigation_and_recap import _join
from tests.test_missing_rainfall_playable import discover, setup_table
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


LINE = "收电时间：十六点二十七分。"
QUESTION = "当时钟快了几分钟？"
REPLY = "我的表慢了五分钟。"
REMAINDER = "德语校准签"
PRIVATE = "留给自己查的回执号码"


def rainfall(client: TestClient, count: int = 4) -> SessionState:
    sid = setup_table(client, count)
    discover(client, sid, A, 1, "请核对收电章。")
    return state(client, sid)


@contextmanager
def seat(client: TestClient, sid: str, actor: str) -> Iterator[TestClient]:
    with _network_client(client.app) as person:
        _join(person, actor, sid)
        person.headers["origin"] = LOCAL_ORIGIN
        yield person


def path(sid: str, actor: str) -> str:
    return root(sid, actor) + "/consultations"


def ask_form(now: SessionState) -> dict[str, str]:
    return {"clue_id": now.scenario.clues[0].clue_id, "target": B, "choice": "ask", "line": LINE,
            "quote": "", "message": QUESTION, "expected_state_version": str(now.state_version), "confirmed": "true"}


def act(
    client: TestClient, now: SessionState, actor: str, choice: str, *, index: int = 0, **edits: str,
) -> Response:
    sid = now.session_id
    form = ask_form(now) if choice == "ask" else {
        "choice": choice, "thread": now.document_consultations[index].step_id,
        "expected_state_version": str(now.state_version), "confirmed": "true",
    }
    if actor == "keeper":
        return client.post(f"/app/sessions/{sid}/keeper/consultations", follow_redirects=False,
                           data=form | {"operator_id": now.keeper_id} | edits)
    with seat(client, sid, actor) as p:
        return p.post(path(sid, actor), data=form | edits, follow_redirects=False)


def advance(client: TestClient, now: SessionState, actor: str, choice: str, **edits: str) -> SessionState:
    response = act(client, now, actor, choice, **edits)
    assert response.status_code == 303
    updated = state(client, now.session_id)
    assert updated.state_version == now.state_version + 1
    return updated


def test_private_question_then_answer_requires_two_keeper_decisions_and_no_clue_transfer(client: TestClient) -> None:
    initial = rainfall(client)
    sid = initial.session_id
    pending = advance(client, initial, A, "ask")
    identity = pending.document_consultations[0].step_id
    with seat(client, sid, B) as p:
        for url in (path(sid, B), root(sid, B), root(sid, B) + "/recap"):
            page = p.get(url)
            assert page.status_code == 200
            assert not any(text in page.text for text in (identity, QUESTION, REMAINDER, LINE))
        assert p.post(f"/app/sessions/{sid}/keeper/consultations", data={}, follow_redirects=False).status_code == 403
    assert "出示摘句和问题" in client.get(f"/app/sessions/{sid}/keeper").text
    assert act(client, pending, B, "reply", message=REPLY).status_code == 400
    shown = advance(client, pending, "keeper", "show")
    assert not investigator_clue_handouts(shown, actor_id=B)
    with seat(client, sid, B) as p:
        assert "1 条等我答复" in p.get(root(sid, B)).text
        page = p.get(path(sid, B))
        assert page.headers["cache-control"] == "no-store"
        assert all(text in page.text for text in (identity, QUESTION, LINE, "提交答复"))
        assert not any(text in page.text for text in (REMAINDER, shown.scenario.clues[0].clue_id, "提前的交班记录"))
    drafted = advance(client, shown, B, "reply", message=PRIVATE)
    returned = advance(client, drafted, "keeper", "return")
    with seat(client, sid, B) as p:
        assert PRIVATE in p.get(path(sid, B)).text
    response = advance(client, returned, B, "reply", message=REPLY)
    with seat(client, sid, A) as p:
        for url in (root(sid, A), path(sid, A)):
            page = p.get(url).text
            assert REPLY not in page and PRIVATE not in page
    assert act(client, drafted, "keeper", "relay").status_code == 409
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert state(resumed, sid) == response
        assert act(resumed, response, "keeper", "relay").status_code == 403
        _join(resumed, "keeper", sid)
        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = list(pool.map(lambda _: act(resumed, response, "keeper", "relay").status_code, range(2)))
        assert sorted(codes) == [303, 409]
        done = state(resumed, sid)
        assert done.state_version == response.state_version + 1
        assert done.timeline == initial.timeline and done.authoritative_actions == initial.authoritative_actions
        assert done.canonical_state == initial.canonical_state
        assert not investigator_clue_handouts(done, actor_id=B)
        assert consultation_history(done)[identity].status == "answered"
        for who in (A, B, C, D):
            with seat(resumed, sid, who) as p:
                for url in (root(sid, who), path(sid, who)):
                    text = p.get(url).text
                    assert (REPLY in text) == (who in (A, B))
                    assert (QUESTION in text) == (who in (A, B))
                    assert PRIVATE not in text and (who == A or REMAINDER not in text)
                public = p.get(root(sid, who) + "/recap/export?scope=public&format=json")
                assert public.status_code == 200
                assert not any(s in public.text for s in (LINE, identity, QUESTION, REPLY, PRIVATE, REMAINDER))
        assert resumed.post(f"/sessions/{sid}/rollback", json={"target_version": pending.state_version}).status_code == 200
        back = state(resumed, sid)
        assert not back.notebook_communications and consultation_history(back)[identity].status == "pending"
        assert advance(resumed, back, "keeper", "reject").notebook_communications == {}


def test_only_personal_original_not_full_document_insert_or_guessed_text(client: TestClient) -> None:
    initial = rainfall(client, 3)
    sid = initial.session_id
    original = investigator_clue_handouts(initial, actor_id=A)[initial.scenario.clues[0].clue_id]
    with seat(client, sid, A) as p:
        assert path(sid, A) in p.get(root(sid, A) + "/recap").text
        for change in (
            {"line": original}, {"line": original.replace("\n", " ")}, {"line": "右针只穿留底纸"},
            {"line": "篡改时间"}, {"clue_id": initial.scenario.clues[2].clue_id},
            {"target": A}, {"target": D}, {"confirmed": "false"}, {"actor": C}, {"quote": LINE},
            {"line": ""}, {"message": " "}, {"message": "很" * 201}, {"step_id": "excerpt-" + "a" * 32},
        ):
            assert p.post(path(sid, A), data=ask_form(initial) | change).status_code == 400
        duplicate = urlencode(ask_form(initial)) + "&target=" + C
        assert p.post(path(sid, A), content=duplicate, headers={
            "content-type": "application/x-www-form-urlencoded",
        }).status_code == 400
        assert p.post(path(sid, B), data=ask_form(initial)).status_code == 403
    assert act(client, initial, C, "ask").status_code == 400
    assert state(client, sid) == initial
    attack = '<script>alert("hello")</script>'
    pending = advance(client, initial, A, "ask", line="", quote="十六点", message=attack)
    assert act(client, pending, A, "ask", line="", quote="十六点").status_code == 400
    assert act(client, pending, B, "withdraw").status_code == 400
    assert act(client, pending, A, "show").status_code == 403
    assert act(client, pending, "keeper", "show", message=PRIVATE).status_code == 400
    shown = advance(client, pending, "keeper", "show")
    with seat(client, sid, B) as p:
        html = p.get(path(sid, B)).text
        assert escape(attack) in html and attack not in html and LINE not in html
    assert act(client, shown, C, "reply", message=REPLY).status_code == 400
    reply = advance(client, shown, B, "reply", message=REPLY)
    retracted = advance(client, reply, B, "retract")
    assert act(client, retracted, "keeper", "relay").status_code == 400
    declined = advance(client, retracted, B, "decline")
    assert len(declined.notebook_communications[B]) == 1
    assert act(client, declined, B, "reply", message=REPLY).status_code == 400


def test_movement_rechecks_both_directions_and_tampered_save_fails_closed(client: TestClient) -> None:
    sid = setup_case(client)
    initial = state(client, sid)
    pending = advance(client, initial, A, "ask", line="封存单第八联")
    move(client, sid, [B], 2)
    away = state(client, sid)
    assert act(client, away, "keeper", "show").status_code == 400
    assert act(client, away, C, "ask", line="封存单第八联").status_code == 400
    back = advance(client, away, A, "withdraw")
    assert act(client, back, "keeper", "show").status_code == 400
    move(client, sid, [A], 2)
    again = advance(client, state(client, sid), A, "ask", line="封存单第八联")
    assert again.document_consultations[-1].step_id != pending.document_consultations[-1].step_id
    assert act(client, again, "keeper", "show").status_code == 400
    identity = again.document_consultations[-1].step_id
    shown = advance(client, again, "keeper", "show", thread=identity)
    waiting = advance(client, shown, B, "reply", message=REPLY, thread=identity)
    move(client, sid, [A], 1)
    assert act(client, state(client, sid), "keeper", "relay", thread=identity).status_code == 400
    renamed = waiting.model_dump(mode="json")
    renamed["participants"][0]["display_name"] = "新署名"
    restored = SessionState.model_validate(renamed)
    assert restored.notebook_communications[A][0].source_actor_name == initial.participants[0].display_name
    for tamper in ("quote", "extra", "missing", "spoof", "audit", "unapproved", "rename"):
        data = waiting.model_dump(mode="json")
        steps = data["document_consultations"]
        delivered = data["notebook_communications"]
        if tamper == "quote":
            steps[2]["passage"]["quote"] = "封存单"
        elif tamper == "extra":
            delivered[C] = delivered[B]
        elif tamper == "missing":
            del delivered[A]
        elif tamper == "spoof":
            steps[-1]["actor"] = D
        elif tamper == "audit":
            data["audit_log"].pop()
        elif tamper == "rename":
            for who in (A, B):
                delivered[who][0]["source_actor_name"] = "冒名"
        else:
            for who in (A, B):
                delivered[who][0]["text"] += REPLY
        with pytest.raises(ValidationError):
            SessionState.model_validate(data)


def test_follow_up_keeps_only_delivered_fragments_and_no_open_tasks(client: TestClient) -> None:
    sid = start(client)
    give(client, sid, 0, (A, C))
    waiting = advance(client, state(client, sid), A, "ask", line="封存单第八联")
    shown = advance(client, waiting, "keeper", "show")
    unanswered = advance(client, shown, B, "reply", message=PRIVATE)
    assert conclude(client, unanswered).status_code == 201
    child = _create_follow_up(client, sid, _form(client, sid))
    now = state(client, child)
    assert not now.document_consultations
    for actor in (A, B, C, D):
        with seat(client, child, actor) as p:
            text = p.get(root(child, actor)).text
            assert (QUESTION in text) == (actor in {A, B})
            assert PRIVATE not in text and "1 条等我答复" not in text


def test_single_player_keeps_personal_original_but_no_team_request(client: TestClient) -> None:
    now = rainfall(client, 1)
    with seat(client, now.session_id, A) as p:
        assert path(now.session_id, A) not in p.get(root(now.session_id, A)).text
        assert LINE in p.get(root(now.session_id, A) + "/recap").text
    assert act(client, now, A, "ask").status_code == 400


def test_unseen_exchange_does_not_interrupt_an_unrelated_declaration(client: TestClient) -> None:
    initial = rainfall(client)
    sid = initial.session_id
    with seat(client, sid, B) as recipient, seat(client, sid, C) as other:
        forms = {actor: _declaration_form(browser, sid, actor, demo=False)
                 for actor, browser in ((B, recipient), (C, other))}

        def poll(browser: TestClient, actor: str, revision: str) -> dict:
            return browser.get(root(sid, actor) + "/live", params={
                "since": initial.state_version, "since_view": revision,
            }).json()

        b = poll(recipient, B, "0" * 64)["visible_revision"]
        c = poll(other, C, "0" * 64)["visible_revision"]
        pending = advance(client, initial, A, "ask")
        assert not poll(recipient, B, b)["changed"]
        shown = advance(client, pending, "keeper", "show")
        assert QUESTION in poll(recipient, B, b)["html"]
        draft = advance(client, shown, B, "reply", message=PRIVATE)
        returned = advance(client, draft, "keeper", "return")
        answered = advance(client, returned, B, "reply", message=REPLY)
        done = advance(client, answered, "keeper", "relay")
        untouched = poll(other, C, c)
        assert untouched["changed"] is False and "html" not in untouched
        for actor, browser, code in ((B, recipient, 409), (C, other, 201), (C, other, 409)):
            response = browser.post(root(sid, actor) + "/action", headers={"X-CoC-Action-Receipt": "1"},
                                    data=forms[actor] | {"action_text": "我去问接报员。"}, follow_redirects=False)
            assert response.status_code == code
        assert state(client, sid).state_version == done.state_version + 1


def test_guest_can_answer_only_their_own_approved_excerpt(tmp_path: Path) -> None:
    db = tmp_path / "local-data" / "campaigns.sqlite"
    db.parent.mkdir()
    cfg = Settings(db_url="sqlite:///" + db.as_posix(), local_llm_enabled=False)
    with TestClient(create_app(cfg)) as host:
        initial = rainfall(host, 2)
        sid = initial.session_id
        pending = advance(host, initial, A, "ask")
        shown = advance(host, pending, "keeper", "show")
        access = LanInvestigatorAccess(sid, "192.168.24.8", 8443)
        origin = f"https://{access.authority}"
        with TestClient(create_app(cfg, investigator_guest=access), base_url=origin,
                        client=("192.168.24.15", 42000)) as guest:
            assert guest.get(access.join_path).status_code == 200
            code = host.app.state.session_role_access.code_for(sid, B)
            guest.headers["origin"] = origin
            assert guest.post(access.join_path, data={"code": code}, follow_redirects=False).status_code == 303
            page = guest.get(path(sid, B))
            assert QUESTION in page.text and REMAINDER not in page.text
            form = {"expected_state_version": str(shown.state_version), "choice": "reply", "message": REPLY,
                    "thread": pending.document_consultations[0].step_id, "confirmed": "true"}
            for url in (path(sid, A), path(sid, B) + "/approve", f"/app/sessions/{sid}/keeper/consultations"):
                assert guest.get(url, follow_redirects=False).status_code in {403, 404}
                assert guest.post(url, data=form, follow_redirects=False).status_code in {403, 404}
            assert guest.post(path(sid, B), data=form, follow_redirects=False).status_code == 303
        assert REPLY not in str(state(host, sid).notebook_communications)
        answered = advance(host, state(host, sid), "keeper", "relay")
        assert REPLY in answered.notebook_communications[A][-1].text
