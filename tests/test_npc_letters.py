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
from coc_runner.domain.npc_letter import can_open
from coc_runner.main import create_app
from tests.test_document_consultation import A, B, C, D, _join, move, root, seat, setup_table, state
from tests.test_handout_recovery import desk
from tests.test_keeper_npc_investigation import _fields, _fix_roll, _post, _start
from tests.test_keeper_npc_schedule import _advance


MESSAGE = "看回执的背面，钟慢了 <七分钟>。"
PRIVATE = "查访底稿：比对笔迹和换班日期。"


def ready(client: TestClient, count: int = 4, *, delay: int = 0, private: bool = False) -> SessionState:
    sid = setup_table(client, count)
    s = state(client, sid)
    scope = {"visibility_scope": "investigator_private", "recipient_actor_id": A} if private else {}
    result = client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": s.keeper_id, "expected_state_version": s.state_version,
        "narration_text": "林霜在接报室答应核对旧回执。", "narration_confirmed": True,
        "npc_outcome": {"npc_id": s.scenario.npcs[0].npc_id, "stance": "愿意帮忙",
                        "present_in_current_scene": True, "update_confirmed": True}, **scope,
    })
    assert result.status_code == 201
    assert _start(client, state(client, sid), assignment=PRIVATE, duration_minutes="6",
                  reply_delay_minutes=str(delay)).status_code == 303
    _advance(client, sid, 6)
    assert _post(client, state(client, sid), "roll").status_code == 303
    return state(client, sid)


def seal(client: TestClient, s: SessionState, **edits: str) -> Response:
    data = {"scene_id": s.scenario.scenes[0].scene_id, "recipient": A, "message": MESSAGE}
    return _post(client, s, "seal", **(data | edits))


def collect(player: TestClient, s: SessionState, actor: str = A, **edits: str) -> Response:
    data = {"expected_state_version": str(s.state_version), "confirmed": "true",
            "letter_id": s.npc_investigations[0].letter.letter_id}
    return player.post(root(s.session_id, actor) + "/open-letter", data=data | edits, follow_redirects=False)


def test_party_splits_sender_leaves_and_only_recipient_opens_after_restart(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _fix_roll(monkeypatch, total_at_most=30)
    s = ready(client)
    sid = s.session_id
    move(client, sid, [A, C], 2)
    s = state(client, sid)
    assert "封好留信" in client.get(desk(sid)).text
    assert seal(client, s, enclose_clue="true").status_code == 303
    waiting = state(client, sid)
    task = waiting.npc_investigations[0]
    assert waiting.scenario == s.scenario and waiting.canonical_state == s.canonical_state
    assert waiting.timeline == s.timeline and waiting.authoritative_actions == s.authoritative_actions
    assert task.status == "rolled" and task.letter.enclosure
    assert "撤回留信" in client.get(desk(sid)).text
    assert _post(client, waiting, "withhold", reason="不便发送").status_code == 409
    assert _post(client, waiting, "report", delivery="remote", narration="其他说法",
                 **{f"recipient__{B}": "true"}).status_code == 409
    for actor in (A, B):
        with seat(client, sid, actor) as p:
            assert collect(p, waiting, actor).status_code == 409
            if actor == B:
                assert collect(p, waiting, A).status_code == 403
            html = p.get(root(sid, actor)).text
            assert not any(t in html for t in ("拆开留信", task.letter.letter_id, escape(MESSAGE), PRIVATE))
    assert state(client, sid) == waiting
    target = s.scenario.scenes[1].scene_id
    response = client.post(f"/sessions/{sid}/keeper/npcs/{task.npc_id}/location", json={
        "operator_id": s.keeper_id, "expected_state_version": waiting.state_version,
        "target_scene_id": target, "reason": "林霜留信后去校准室。", "relocation_confirmed": True,
    })
    assert response.status_code == 201
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as host:
        _join(host, "keeper", sid)
        move(host, sid, [A], 1)
        arrived = state(host, sid)
        with seat(host, sid, A) as p:
            url = root(sid, A)
            html = p.get(url).text
            assert "拆开留信" in html and task.letter.letter_id in html
            assert all(t not in html for t in (task.task_id, PRIVATE, escape(MESSAGE), task.letter.enclosure, "查看随信线索"))
            assert collect(p, waiting).status_code == 409
            assert state(host, sid) == arrived
            posted = collect(p, arrived)
            assert posted.status_code == 303 and posted.headers["location"].endswith("#my-letters")
            assert collect(p, arrived).status_code == 409
        done = state(host, sid)
        assert done.npc_investigations[0].status == "reported"
        assert done.scenario.clues[0].owner_actor_ids == [A]
        assert done.canonical_state.npc_runtime[task.npc_id].active_scene_id == target
        assert done.timeline[-1].visible_to == [A] and done.timeline[-1].text.endswith(MESSAGE)
        assert done.npc_conversations == arrived.npc_conversations and calls == [60]
        assert "留信已签收" in host.get(desk(sid)).text
        assert _post(host, done, "recall").status_code == 400
        for actor in (A, B, C, D):
            with seat(host, sid, actor) as p:
                for path in ("", "/recap"):
                    page = p.get(root(sid, actor) + path)
                    assert page.status_code == 200 and (escape(MESSAGE) in page.text) == (actor == A)
                    assert (("查看随信线索：" + escape(done.scenario.clues[0].title)) in page.text) == (actor == A)
                    assert not any(t in page.text for t in (MESSAGE, PRIVATE, task.letter.letter_id, "拆开留信"))
        public = host.get(f"/app/sessions/{sid}/recap/export?scope=public&format=json")
        assert public.status_code == 200 and MESSAGE not in str(public.json())


def test_delayed_failed_search_only_allows_a_lead_for_known_recipient(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fix_roll(monkeypatch)
    s = ready(client, 2, private=True, delay=4)
    sid = s.session_id
    assert seal(client, s).status_code == 400
    assert "封好留信" not in client.get(desk(sid)).text
    _advance(client, sid, 4)
    s = state(client, sid)
    for change in ({"confirmed": "false"}, {"recipient": B}, {"recipient": s.keeper_id},
                   {"scene_id": s.scenario.scenes[1].scene_id}, {"message": " "}, {"message": "字" * 601},
                   {"enclose_clue": "true"}, {"delivery": "remote"}):
        assert seal(client, s, **change).status_code == 400
    assert state(client, sid) == s
    assert seal(client, s, message="没查到回执，去问问上一班的人。").status_code == 303
    sealed = state(client, sid)
    with seat(client, sid, A) as p:
        assert _post(p, sealed, "recall").status_code == 403
        for change in ({"confirmed": "false"}, {"recipient": B}, {"message": "改写"}, {"enclose_clue": "true"}):
            assert collect(p, sealed, **change).status_code == 400
        assert collect(p, sealed, letter_id="nonexistent").status_code == 409
        assert state(client, sid) == sealed
        assert collect(p, sealed).status_code == 303
    assert state(client, sid).scenario == s.scenario


def test_recall_replacement_and_rollback_do_not_restore_permission(client: TestClient) -> None:
    s = ready(client, 1)
    sid = s.session_id
    assert seal(client, s).status_code == 303
    old = state(client, sid)
    assert _post(client, old, "recall").status_code == 303
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": old.state_version}).status_code == 200
    restored = state(client, sid)
    assert restored.npc_investigations[0].letter is None
    assert seal(client, restored, message="请改查北门。").status_code == 303
    current = state(client, sid)
    with seat(client, sid, A) as p:
        assert collect(p, current, letter_id=old.npc_investigations[0].letter.letter_id).status_code == 409
        assert collect(p, current).status_code == 303
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": current.state_version}).status_code == 200
    undone = state(client, sid)
    assert undone.npc_investigations == s.npc_investigations
    with seat(client, sid, A) as p:
        assert collect(p, current, expected_state_version=str(undone.state_version)).status_code == 409
        assert "请改查北门" not in p.get(root(sid, A)).text


def test_only_one_open_wins_and_sealed_receipts_resist_edits(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fix_roll(monkeypatch, total_at_most=30)
    s = ready(client, 3)
    assert seal(client, s, enclose_clue="true").status_code == 303
    sid = s.session_id
    pending = state(client, sid)
    for patch in ({"recipient": B}, {"message": "另一个版本"}, {"enclosure": None},
                  {"scene_id": s.scenario.scenes[1].scene_id}):
        data = pending.model_dump()
        data["npc_investigations"][0]["letter"].update(patch)
        with pytest.raises(ValidationError):
            SessionState.model_validate(data)
    changed = pending.model_copy(deep=True)
    changed.scenario.clues[0].text = "新版原件"
    assert not can_open(changed, changed.npc_investigations[0], A)
    with seat(client, sid, A) as one, seat(client, sid, A) as two, ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(lambda player: collect(player, pending), (one, two)))
    assert sorted(r.status_code for r in responses) == [303, 409]
    final = state(client, sid)
    assert final.state_version == pending.state_version + 1
    assert sum(e.structured_payload.get("delivery") == "letter" for e in final.timeline) == 1
    for edit in ({"text": "伪造回执"}, {"visible_to": [B]}):
        data = final.model_dump()
        data["timeline"][-1].update(edit)
        with pytest.raises(ValidationError):
            SessionState.model_validate(data)


def test_same_minute_receipts_follow_opening_order_not_dispatch_order(client: TestClient) -> None:
    first = ready(client, 1)
    sid = first.session_id
    assert seal(client, first, message="先封好的信。").status_code == 303
    assert _start(client, state(client, sid), duration_minutes="2", assignment="再对照一次挂钟。").status_code == 303
    _advance(client, sid, 2)
    now = state(client, sid)
    path = desk(sid) + "/npc-investigation/" + now.npc_investigations[-1].task_id
    assert client.post(path + "/roll", data=_fields(now), follow_redirects=False).status_code == 303
    now = state(client, sid)
    form = _fields(now, scene_id=now.scenario.scenes[0].scene_id, recipient=A, message="后封好的信。")
    assert client.post(path + "/seal", data=form, follow_redirects=False).status_code == 303
    now = state(client, sid)
    with seat(client, sid, A) as p:
        assert collect(p, now, letter_id=now.npc_investigations[-1].letter.letter_id).status_code == 303
        assert collect(p, state(client, sid)).status_code == 303
        workspace = p.get(root(sid, A)).text.split('id="my-letters"', 1)[1].split("</section>", 1)[0]
        assert "先封好的信" in workspace and "后封好的信" not in workspace
        recap = p.get(root(sid, A) + "/recap").text.split('id="my-letters"', 1)[1]
        assert recap.index("先封好的信") < recap.index("后封好的信")


def test_guest_collects_only_personal_letter(tmp_path: Path) -> None:
    db = tmp_path / "local-data" / "campaigns.sqlite"
    db.parent.mkdir()
    cfg = Settings(db_url="sqlite:///" + db.as_posix(), local_llm_enabled=False)
    with TestClient(create_app(cfg)) as host:
        s = ready(host, 2)
        sid = s.session_id
        assert seal(host, s).status_code == 303
        pending = state(host, sid)
        access = LanInvestigatorAccess(sid, "192.168.24.8", 8443)
        origin = f"https://{access.authority}"
        with TestClient(create_app(cfg, investigator_guest=access), base_url=origin,
                        client=("192.168.24.15", 42000)) as guest:
            assert guest.get(access.join_path).status_code == 200
            guest.headers["origin"] = origin
            code = host.app.state.session_role_access.code_for(sid, A)
            joined = guest.post(access.join_path, data={"code": code}, follow_redirects=False)
            assert joined.status_code == 303
            assert collect(guest, pending, B).status_code in {403, 404}
            assert "拆开留信" in guest.get(root(sid, A)).text
            assert collect(guest, pending).status_code == 303
            assert escape(MESSAGE) in guest.get(root(sid, A) + "/recap").text
