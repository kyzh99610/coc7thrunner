from concurrent.futures import ThreadPoolExecutor
from html import escape

from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError

from coc_runner.application.player_turn_resolution import build_player_turn_token
from coc_runner.domain.document_consultation import consultation_history
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_handouts import investigator_clue_handouts, received_pages
from coc_runner.domain.world_time import shown_stamp
from coc_runner.main import create_app
from tests.test_document_consultation import (
    A, B, C, D, PRIVATE, QUESTION, REPLY, _create_follow_up, _form, _join, act, advance, conclude,
    move, path, root, seat, state,
)
from tests.test_handout_observations import FIRST, LAST, THIRD, _advance, _start, endpoint, form, send
from tests.test_tide_ticket import opening_tickets


EARLY = "第 5 日 23:30"
LATE = "第 6 日 00:00"
LATEST = "第 6 日 00:10"
SHOWN_EARLY, SHOWN_LATE = shown_stamp(EARLY), shown_stamp(LATE)
QUOTE = "铅笔字仍可辨认。"
OTHER = "只剩一个蓝圈。"


def snapshots(client: TestClient) -> SessionState:
    sid = _start(client)
    assert send(client, state(client, sid), A, edition="observation-1").status_code == 303
    _advance(client, sid, 30)
    assert send(client, state(client, sid), B, edition="observation-2").status_code == 303
    _advance(client, sid, 10)
    assert send(client, state(client, sid), A, C, edition="observation-3").status_code == 303
    return state(client, sid)


def ask(client: TestClient, now: SessionState, target: str = B) -> SessionState:
    return advance(client, now, A, "ask", line=QUOTE, observed_at=EARLY, target=target)


def reply(client: TestClient, now: SessionState, message: str = REPLY) -> SessionState:
    return advance(client, now, B, "reply", line=OTHER, quote="", observed_at=LATE, message=message)


def test_compare_visits_shows_only_selected_observations_after_each_review(client: TestClient) -> None:
    before = snapshots(client)
    sid = before.session_id
    with seat(client, sid, A) as p:
        assert path(sid, A) + "#compare-visits" in p.get(root(sid, A) + "/recap").text
        html = p.get(path(sid, A)).text
        assert all(f'value="{when}"' in html for when in (EARLY, LATEST))
        assert OTHER not in html and escape("<潮汐标记>青线") in html
    pending = ask(client, before)
    with seat(client, sid, B) as p:
        assert QUOTE not in p.get(path(sid, B)).text
    shown = advance(client, pending, "keeper", "show")
    with seat(client, sid, B) as p:
        html = p.get(path(sid, B)).text
        assert SHOWN_EARLY in html and QUOTE in html and "用我在 " + SHOWN_LATE in html
        assert "凌晨的水尺" not in html
        assert "只说看法" in html
    drafted = reply(client, shown, PRIVATE)
    returned = advance(client, drafted, "keeper", "return")
    waiting = reply(client, returned)
    for snapshot in (drafted, returned, waiting):
        assert build_player_turn_token(snapshot, actor_id=A) == build_player_turn_token(shown, actor_id=A)
    with seat(client, sid, A) as p:
        html = p.get(path(sid, A)).text
        assert all(secret not in html for secret in (PRIVATE, REPLY, OTHER, LATE, SHOWN_LATE))
    keeper = client.get(f"/app/sessions/{sid}/keeper").text.split('id="keeper-consultations"', 1)[1].split('</section>', 1)[0]
    assert all(item in keeper for item in (SHOWN_EARLY, SHOWN_LATE, QUOTE, OTHER, REPLY))
    assert "墨迹" not in keeper and PRIVATE not in keeper
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert state(resumed, sid) == waiting
        _join(resumed, "keeper", sid)
        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = list(pool.map(lambda _: act(resumed, waiting, "keeper", "relay").status_code, range(2)))
        assert sorted(codes) == [303, 409]
        done = state(resumed, sid)
        assert done.canonical_state == before.canonical_state and done.timeline == before.timeline
        assert done.state_version == waiting.state_version + 1
        for actor in (A, B, C, D):
            assert received_pages(done, actor_id=actor) == received_pages(before, actor_id=actor)
            assert investigator_clue_handouts(done, actor_id=actor) == investigator_clue_handouts(before, actor_id=actor)
            with seat(resumed, sid, actor) as p:
                for url in (root(sid, actor), path(sid, actor)):
                    page = p.get(url)
                    assert page.status_code == 200 and PRIVATE not in page.text
                    for item in (QUOTE, OTHER, REPLY, QUESTION):
                        assert (item in page.text) == (actor in (A, B))
                    if actor == A:
                        assert "墨迹已晕开" not in page.text
                    if actor == B:
                        assert "凌晨的水尺" not in page.text
                public = p.get(root(sid, actor) + "/recap/export?scope=public&format=json")
                assert public.status_code == 200 and all(t not in public.text for t in (QUOTE, OTHER, REPLY, QUESTION))
        assert resumed.post(f"/sessions/{sid}/rollback", json={"target_version": shown.state_version}).status_code == 200
        back = state(resumed, sid)
        assert len(back.notebook_communications[A]) == 1
        assert advance(resumed, back, B, "decline").notebook_communications == shown.notebook_communications


def test_cannot_mix_clues_visits_or_disclose_unobserved_text(client: TestClient) -> None:
    now = snapshots(client)
    for edits in (
        {"observed_at": LATE, "line": OTHER}, {"line": "凌晨的水尺"}, {"line": FIRST}, {"line": LAST},
        {"line": "封存单第八联"}, {"clue_id": now.scenario.clues[1].clue_id}, {"observed_at": ""},
        {"quote": OTHER}, {"observed_at": "第 5 日 23:31"},
    ):
        assert act(client, now, A, "ask", **({"observed_at": EARLY, "line": QUOTE} | edits)).status_code == 400
    assert act(client, now, B, "ask", observed_at=EARLY, line=QUOTE).status_code == 400
    assert state(client, now.session_id) == now
    pending = ask(client, now)
    assert act(client, pending, "keeper", "show", observed_at=EARLY).status_code == 400
    shown = advance(client, pending, "keeper", "show")
    for edits in (
        {"observed_at": LATEST, "line": "凌晨的水尺"}, {"line": QUOTE}, {"line": THIRD}, {"line": LAST},
        {"line": ""}, {"quote": OTHER}, {"observed_at": EARLY}, {"target": D},
    ):
        fields = {"line": OTHER, "quote": "", "observed_at": LATE, "message": REPLY} | edits
        assert act(client, shown, B, "reply", **fields).status_code == 400
    assert state(client, now.session_id) == shown
    waiting = reply(client, shown)
    retracted = advance(client, waiting, B, "retract")
    assert act(client, waiting, "keeper", "relay").status_code == 409
    verbal = advance(client, retracted, B, "reply", message="没有印象。")
    answered = advance(client, verbal, "keeper", "relay")
    assert OTHER not in answered.notebook_communications[A][-1].text
    with seat(client, now.session_id, A) as p:
        html = p.get(path(now.session_id, A)).text
        assert "没有印象。" in html and OTHER not in html


def test_no_record_required_to_receive_one_excerpt_and_no_resharing(client: TestClient) -> None:
    start = snapshots(client)
    shown = advance(client, ask(client, start, D), "keeper", "show")
    with seat(client, start.session_id, D) as p:
        html = p.get(path(start.session_id, D)).text
        assert QUOTE in html and "用我在" not in html and "只说看法" in html
        assert start.scenario.clues[0].clue_id not in html
    assert act(client, shown, D, "ask", observed_at=EARLY, line=QUOTE).status_code == 400
    assert act(client, shown, D, "reply", observed_at=EARLY, line=QUOTE, quote="", message=REPLY).status_code == 400
    assert not investigator_clue_handouts(shown, actor_id=D)
    assert act(client, shown, D, "decline").status_code == 303


def test_ordinary_excerpt_cannot_solicit_an_attached_observation(client: TestClient) -> None:
    now = snapshots(client)
    pending = advance(client, now, A, "ask", line="封存单第八联")
    shown = advance(client, pending, "keeper", "show")
    assert act(client, shown, B, "reply", observed_at=LATE, line=OTHER, quote="", message=REPLY).status_code == 400
    with seat(client, now.session_id, B) as p:
        assert "用我在" not in p.get(path(now.session_id, B)).text
    assert state(client, now.session_id) == shown


def test_single_visit_selection_survives_newer_sightings_and_escapes_markup(client: TestClient) -> None:
    now = snapshots(client)
    pending = advance(client, now, A, "ask", line="", observed_at=LATEST, quote="<潮汐标记>")
    shown = advance(client, pending, "keeper", "show")
    with seat(client, now.session_id, B) as p:
        page = p.get(path(now.session_id, B)).text
        assert escape("<潮汐标记>") in page and "<潮汐标记>" not in page and "青线" not in page
        assert QUOTE not in page
    assert send(client, shown, B, edition="observation-3").status_code == 303
    updated = state(client, now.session_id)
    assert act(client, shown, B, "reply", observed_at=LATE, line=OTHER, quote="", message=REPLY).status_code == 409
    done = advance(client, reply(client, updated), "keeper", "relay")
    assert LATE in done.notebook_communications[A][-1].text
    assert "青线" not in done.notebook_communications[A][-1].text


def test_matching_quotation_required_even_when_restoring_reviewed_data(client: TestClient) -> None:
    now = snapshots(client)
    shown = advance(client, ask(client, now), "keeper", "show")
    waiting = reply(client, shown)
    for target in ("earlier", "other", "order"):
        data = waiting.model_dump(mode="json")
        steps = data["document_consultations"]
        if target == "earlier":
            steps[-1]["counterquote"]["observed_at"] = EARLY
        elif target == "other":
            steps[0]["passage"]["quote"] = "凌晨的水尺"
        else:
            log = data["audit_log"]
            log.insert(next(i for i, entry in enumerate(log) if entry["details"].get("delivery")), log.pop(-3))
        with pytest.raises(ValidationError):
            SessionState.model_validate(data)


def test_can_compare_away_from_exhibit_but_not_after_splitting_up(client: TestClient) -> None:
    sid = opening_tickets(client)
    now = state(client, sid)
    first, board = now.scenario.clues
    url = endpoint(now).replace(first.clue_id, board.clue_id)
    for i, actor in enumerate((A, B), 1):
        data = form(state(client, sid), actor, edition=f"observation-{i}")
        assert client.post(url, data=data, follow_redirects=False).status_code == 303
        _advance(client, sid, 1)
    move(client, sid, [A, B], 2)
    together = state(client, sid)
    a, b = [received_pages(together, actor_id=actor)[board.clue_id].observations[0] for actor in (A, B)]
    pending = advance(client, together, A, "ask", observed_at=a.when, clue_id=board.clue_id, line="踮起脚尖")
    shown = advance(client, pending, "keeper", "show")
    advance(client, shown, B, "reply", observed_at=b.when, quote="倒退了一排", line="", message=REPLY)
    move(client, sid, [A], 1)
    assert act(client, state(client, sid), "keeper", "relay").status_code == 400


def test_only_approved_dated_excerpts_survive_follow_up(client: TestClient) -> None:
    now = snapshots(client)
    shown = advance(client, ask(client, now), "keeper", "show")
    answered = advance(client, reply(client, shown), "keeper", "relay")
    assert consultation_history(answered)[answered.document_consultations[0].step_id].status == "answered"
    assert conclude(client, answered).status_code == 201
    child = _create_follow_up(client, now.session_id, _form(client, now.session_id))
    assert not state(client, child).document_consultations
    for actor in (A, B, C, D):
        with seat(client, child, actor) as p:
            html = p.get(root(child, actor)).text
            assert ("双方现场对照" in html) == (actor in (A, B))
            if actor in (A, B):
                assert all(text in html for text in (EARLY, LATE, QUOTE, OTHER))
