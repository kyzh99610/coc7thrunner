from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.config import Settings
from coc_runner.domain.models import SessionState
from coc_runner.domain.npc_investigation import MidwayReceipt
from coc_runner.domain.npc_midway import REPLY_KIND
from coc_runner.main import create_app
from tests.test_document_consultation import root, seat
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_npc_investigation import REPORT, SECRET, _fix_roll, _introduce, _post, _start
from tests.test_keeper_timed_plot import move, setup
from tests.test_npc_midway import FIRST, SECOND, PRIVATE, _advance, begin, clock, notify, state

WORDS = "请邮差带话：对光看邮戳。</textarea><script>bad()</script>"
FEEDBACK = "邮差拦住了他，他认出了反面的铅印。"
OTHER = "只核对柜台上的取件簿。"


def letter(s: SessionState) -> MidwayReceipt:
    received = s.npc_investigations[0].midway_receipt
    assert received
    return received


def send(p: TestClient, s: SessionState, actor: str = FIRST, words: str | None = WORDS, **extra: str) -> Response:
    orig = letter(s)
    reply = orig.replies.get(actor)
    fields = {"expected_state_version": str(s.state_version), "confirmed": "true", "letter_id": orig.event_id,
              "revision": reply.revision if reply else "", "choice": "withdraw" if words is None else "write"}
    if words is not None:
        fields["words"] = words
    return p.post(root(s.session_id, actor) + "/midway-reply", data=fields | extra, follow_redirects=False)


def decide(c: TestClient, s: SessionState, actor: str = FIRST, result: str = "helped", **extra: str) -> Response:
    fields = {"revision": letter(s).replies[actor].revision, "decision": result, "feedback": FEEDBACK}
    return _post(c, s, "reply", **(fields | extra))


def receive(c: TestClient, sid: str, *, both: bool = False) -> SessionState:
    _advance(c, sid, 16)
    options = {"recipient__investigator-2": "true"} if both else {}
    assert notify(c, state(c, sid), **options).status_code == 303
    return state(c, sid)


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_private_help_on_a_split_search_survives_restart_and_only_affects_its_roll(
    client: TestClient, count: int, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _fix_roll(monkeypatch, total_at_most=30)
    sid = begin(client, count)
    move(client, state(client, sid), FIRST, 1)
    before = receive(client, sid, both=count > 1)
    keeper = f"/app/sessions/{sid}/keeper"
    with seat(client, sid, FIRST) as p:
        assert "私下回信" in p.get(root(sid, FIRST)).text
        response = send(p, before)
        assert response.status_code == 303 and response.headers["location"].endswith("#midway-letters")
        pending = state(client, sid)
        assert pending.timeline == before.timeline and pending.authoritative_actions == before.authoritative_actions
        assert pending.canonical_state == before.canonical_state and pending.scenario == before.scenario
        assert pending.npc_investigations[0].effective_modifier == 1 and not calls
        html = client.get(keeper).text
        assert escape(WORDS) in html and WORDS not in html and "data-review-midway" in html
        assert "还有调查员的回信待裁定" in html and "净奖惩 +1 → +2" in html
        assert "等待守秘人裁定" in p.get(root(sid, FIRST)).text
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as host:
        assert state(host, sid) == pending
        assert decide(host, pending).status_code == 403
        _join(host, "keeper", sid)
        assert decide(host, pending).status_code == 303
        judged = state(host, sid)
        assert judged.scenario == before.scenario and judged.canonical_state == before.canonical_state
        assert judged.timeline[-1].visible_to == [FIRST] and not calls
        assert judged.timeline[-1].structured_payload == {"type": REPLY_KIND}
        assert judged.npc_investigations[0].effective_modifier == 2
        shown = host.get(keeper).text
        assert f'id="{judged.npc_investigations[0].task_id}" open' in shown
        assert "采纳回信，奖励一骰" in shown and "还有调查员的回信待裁定" not in shown
        assert decide(host, judged).status_code == 409
        for i in range(1, count + 1):
            actor = f"investigator-{i}"
            with seat(host, sid, actor) as p:
                url = root(sid, actor)
                html = p.get(url).text
                assert (escape(WORDS) in html) is (actor == FIRST)
                assert (FEEDBACK in html) is (actor == FIRST)
                assert ("私下回信" in html) is (actor == SECOND)
                assert WORDS not in html and SECRET not in html and escape(PRIVATE) not in html
                assert judged.npc_investigations[0].task_id not in html
                assert (FEEDBACK in p.get(url + "/recap").text) is (actor == FIRST)
                public = p.get(url + "/recap/export?scope=public&format=json")
                assert public.status_code == 200
                assert not any(v in public.text for v in ("请邮差", FEEDBACK, REPLY_KIND, "midway_receipt"))
        _advance(host, sid, 15)
        due = state(host, sid)
        assert _post(host, due, "roll").status_code == 303
        result = state(host, sid)
        task = result.npc_investigations[0]
        assert task.dice_modifier == 1 and task.roll and task.roll.bonus_dice == 2 and calls == [60]
        recipient = SECOND if count > 1 else FIRST
        assert _post(host, result, "report", narration=REPORT, delivery="remote", share_linked_clue="true",
                     **{f"recipient__{recipient}": "true"}).status_code == 303
        final = state(host, sid)
        assert final.scenario.clues[0].owner_actor_ids == [recipient]
        assert letter(final) == letter(judged)
        with seat(host, sid, recipient) as p:
            html = p.get(root(sid, recipient)).text
            assert REPORT in html and (FEEDBACK in html) is (recipient == FIRST)


def test_distinct_addressees_can_help_only_once_and_cannot_make_decisions(client: TestClient) -> None:
    sid = begin(client, 3)
    s = receive(client, sid, both=True)
    with seat(client, sid, FIRST) as a, seat(client, sid, SECOND) as b, seat(client, sid, "investigator-3") as third:
        assert send(a, s, SECOND).status_code == 403
        assert send(third, s, "investigator-3").status_code == 403
        for invalid in ({"confirmed": ""}, {"decision": "helped"}, {"words": " "}, {"words": "x" * 241}):
            assert send(a, s, **invalid).status_code == 400
        assert s == state(client, sid)
        assert send(a, s).status_code == 303
        first = state(client, sid)
        stale = send(b, s, SECOND, OTHER)
        assert stale.status_code == 409 and OTHER in stale.text and "no-store" in stale.headers["cache-control"]
        assert "请邮差" not in stale.text and "请邮差" not in b.get(root(sid, SECOND)).text
        assert decide(a, first).status_code == 403
        assert send(b, first, SECOND, OTHER, revision=letter(first).replies[FIRST].revision).status_code == 409
        assert send(b, first, SECOND, OTHER).status_code == 303
        two = state(client, sid)
        for invalid in ({"confirmed": ""}, {"feedback": " "}, {"decision": "reroll"}, {"dice_modifier": "2"}):
            assert decide(client, two, **invalid).status_code == 400
        assert state(client, sid) == two
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = sorted(pool.map(lambda _: decide(client, two).status_code, range(2)))
        assert results == [303, 409]
        one = state(client, sid)
        assert send(a, one, words=None).status_code == 409
        assert decide(client, one, SECOND).status_code == 409
        assert decide(client, one, SECOND, "delivered", feedback="老陈也收到了这张纸条。").status_code == 303
        done = state(client, sid)
        assert done.npc_investigations[0].effective_modifier == 2
        assert FEEDBACK not in b.get(root(sid, SECOND)).text
        assert OTHER not in a.get(root(sid, FIRST)).text
        assert "老陈也收到了" not in a.get(root(sid, FIRST)).text
        assert [e.visible_to for e in done.timeline if e.structured_payload.get("type") == REPLY_KIND] == [[FIRST], [SECOND]]


@pytest.mark.parametrize("base,net", [(-2, -1), (-1, 0), (0, 1), (2, 2)])
def test_cancel_penalties_and_respect_cap(client: TestClient, base: int, net: int) -> None:
    sid = setup(client, 1)
    _introduce(client, sid)
    assert clock(client, sid).status_code == 201
    assert _start(client, state(client, sid), midway_message=PRIVATE, dice_modifier=str(base)).status_code == 303
    s = receive(client, sid)
    with seat(client, sid, FIRST) as p:
        assert send(p, s).status_code == 303
    pending = state(client, sid)
    if base == 2:
        assert decide(client, pending).status_code == 409
        assert decide(client, pending, result="delivered").status_code == 303
    else:
        assert decide(client, pending).status_code == 303
    _advance(client, sid, 14)
    assert _post(client, state(client, sid), "roll").status_code == 303
    task = state(client, sid).npc_investigations[0]
    assert task.roll and task.roll.bonus_dice == max(0, net) and task.roll.penalty_dice == max(0, -net)


def test_pause_and_resume_or_too_late_no_retroactive_delivery(client: TestClient) -> None:
    sid = begin(client, 2)
    s = receive(client, sid, both=True)
    for who in (FIRST, SECOND):
        with seat(client, sid, who) as p:
            assert send(p, state(client, sid), who).status_code == 303
    assert _post(client, state(client, sid), "suspend", reason="避开巡警。").status_code == 303
    _advance(client, sid, 50)
    paused = state(client, sid)
    assert decide(client, paused).status_code == 409
    assert _post(client, paused, "resume").status_code == 303
    assert decide(client, state(client, sid), result="delivered").status_code == 303
    _advance(client, sid, 15)
    due = state(client, sid)
    assert decide(client, due, SECOND).status_code == 409
    assert _post(client, due, "roll").status_code == 303
    rolled = state(client, sid)
    assert decide(client, rolled, SECOND, result="delivered").status_code == 409
    assert decide(client, rolled, SECOND, result="missed", feedback="船已经开了。").status_code == 303
    final = state(client, sid)
    assert rolled.npc_investigations[0].roll == final.npc_investigations[0].roll
    assert final.npc_investigations[0].effective_modifier == 1 and not letter(final).has_pending


def test_a_rollback_cannot_resurrect_an_obsolete_proposal(client: TestClient) -> None:
    sid = begin(client, 1)
    initial = receive(client, sid)
    with seat(client, sid, FIRST) as p:
        assert send(p, initial).status_code == 303
        original = state(client, sid)
        assert send(p, original, words=OTHER).status_code == 303
        edited = state(client, sid)
        assert decide(client, edited, revision=letter(original).replies[FIRST].revision).status_code == 409
        assert send(p, edited, words=None).status_code == 303
        url = f"/sessions/{sid}/rollback"
        for obsolete in (edited, original):
            assert client.post(url, json={"target_version": obsolete.state_version}).status_code == 200
            assert not letter(state(client, sid)).replies
        assert send(p, state(client, sid)).status_code == 303
        pending = state(client, sid)
        assert decide(client, pending).status_code == 303
        judged = state(client, sid)
        assert client.post(url, json={"target_version": pending.state_version}).status_code == 200
        assert not letter(state(client, sid)).replies
        assert send(p, state(client, sid), words=OTHER).status_code == 303
        assert client.post(url, json={"target_version": judged.state_version}).status_code == 200
        assert letter(state(client, sid)) == letter(judged)


def test_tampered_receipts_and_private_audience_fail_closed(client: TestClient) -> None:
    sid = begin(client, 2)
    s = receive(client, sid)
    with seat(client, sid, FIRST) as p:
        assert send(p, s).status_code == 303
    assert decide(client, state(client, sid)).status_code == 303
    valid = state(client, sid)
    for defect in ("edited", "decision", "reassigned", "scope", "public", "extra", "forged", "no-proof", "stamp"):
        data = valid.model_dump(mode="json")
        replies = data["npc_investigations"][0]["midway_receipt"]["replies"]
        event = data["timeline"][-1]
        if defect == "edited":
            replies[FIRST]["words"] = OTHER
        elif defect == "decision":
            replies[FIRST]["decision"] = "delivered"
        elif defect == "reassigned":
            replies[SECOND] = replies.pop(FIRST)
        elif defect == "scope":
            event["visible_to"] = [SECOND]
        elif defect == "public":
            event["visibility_scope"] = "public"
        elif defect == "extra":
            event["structured_payload"]["words"] = WORDS
        elif defect == "forged":
            event["text"] = "提前公布结果"
        elif defect == "no-proof":
            data["audit_log"] = [a for a in data["audit_log"] if a["subject_id"] != replies[FIRST]["revision"]]
        else:
            event["recorded_world_time"]["minute_of_day"] -= 1
        with pytest.raises(ValidationError):
            SessionState.model_validate(data)


def test_isolated_guest_can_send_but_not_judge_or_impersonate(tmp_path: Path) -> None:
    db = tmp_path / "local-data" / "campaigns.sqlite"
    db.parent.mkdir()
    cfg = Settings(db_url="sqlite:///" + db.as_posix(), local_llm_enabled=False)
    with TestClient(create_app(cfg)) as host:
        sid = begin(host, 2)
        s = receive(host, sid, both=True)
        access = LanInvestigatorAccess(sid, "192.168.24.8", 8443)
        origin = f"https://{access.authority}"
        with TestClient(create_app(cfg, investigator_guest=access), base_url=origin,
                        client=("192.168.24.15", 42100)) as guest:
            assert guest.get(access.join_path).status_code == 200
            code = host.app.state.session_role_access.code_for(sid, SECOND)
            guest.headers["origin"] = origin
            assert guest.post(access.join_path, data={"code": code}, follow_redirects=False).status_code == 303
            assert send(guest, s).status_code in {403, 404}
            guest.headers["origin"] = "https://foreign.invalid"
            assert send(guest, s, SECOND).status_code == 403
            guest.headers["origin"] = origin
            assert send(guest, s, SECOND).status_code == 303
            pending = state(host, sid)
            assert decide(guest, pending, SECOND).status_code in {403, 404}
            assert decide(host, pending, SECOND).status_code == 303
            page = guest.get(root(sid, SECOND))
            assert FEEDBACK in page.text and SECRET not in page.text


def test_review_write_failure_leaves_no_authority_or_bonus(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = begin(client, 1)
    initial = receive(client, sid)
    with seat(client, sid, FIRST) as p:
        assert send(p, initial).status_code == 303
    pending = state(client, sid)

    def fail(*args: object, **kwargs: object) -> None:
        raise RuntimeError("interrupted save")

    with monkeypatch.context() as patch:
        patch.setattr(client.app.state.session_service.repository, "save", fail)
        with pytest.raises(RuntimeError, match="interrupted save"):
            decide(client, pending)
    assert state(client, sid) == pending
    assert decide(client, pending).status_code == 303
    assert state(client, sid).npc_investigations[0].effective_modifier == 2
