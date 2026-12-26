from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path

from fastapi.testclient import TestClient
from httpx import Response
import pytest
from pydantic import ValidationError

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.config import Settings
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_handouts import delivered_pages, investigator_inserts, page_offers
from coc_runner.main import create_app
from tests.test_authored_npc_placement import move
from tests.test_authored_npc_schedule import state
from tests.test_document_reading import deliver, setup_case, study
from tests.test_handout_delivery import A, B, C, D, FIRST, LAST, TITLE, endpoint, form, give
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_npc_schedule import _advance
from tests.test_missing_rainfall_playable import discover, setup_table
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def invite(client: TestClient, now: SessionState, **changes: str) -> Response:
    return client.post(endpoint(now) + "/pair", data=form(now) | {"reader": B, "translator": A} | changes,
                       follow_redirects=False)


def decide(client: TestClient, now: SessionState, identity: str, choice: str = "deliver") -> Response:
    return client.post(endpoint(now) + "/pair", data={
        "operator_id": now.keeper_id, "expected_state_version": str(now.state_version),
        "invitation_id": identity, "choice": choice, "confirmed": "true",
    }, follow_redirects=False)


def root(sid: str, actor: str) -> str:
    return f"/app/sessions/{sid}/investigator/{actor}"


def reply(client: TestClient, now: SessionState, actor: str, identity: str, choice: str = "accept",
          *, target: str = "", **changes: str) -> Response:
    with _network_client(client.app) as player:
        _join(player, actor, now.session_id)
        return player.post(root(now.session_id, target or actor) + f"/reading-pairs/{identity}", data={
            "expected_state_version": str(now.state_version), "choice": choice, "confirmed": "true",
        } | changes, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)


def test_pairing_needs_two_people_then_keeper_and_survives_restore_without_leak(client: TestClient) -> None:
    sid = setup_case(client, card=True)
    keeper = f"/app/sessions/{sid}/keeper"
    start = state(client, sid)
    key = start.scenario.clues[0].clue_id
    assert "邀请两人共读" in client.get(keeper).text
    assert invite(client, start).status_code == 303
    offered = state(client, sid)
    identity = offered.timeline[-1].event_id
    for actor in (A, B, C, D):
        with _network_client(client.app) as player:
            _join(player, actor, sid)
            page = player.get(root(sid, actor))
            assert page.status_code == 200
            assert ("当面共读邀请" in page.text) == (actor in (A, B))
            assert (identity in page.text) == (actor in (A, B))
            assert all(value not in page.text for value in (TITLE, escape(FIRST), LAST, "语言技能 45", "秘密译者"))
            if actor == A:
                assert decide(player, offered, identity).status_code == 403
    assert decide(client, offered, identity).status_code == 400
    assert deliver(client, offered, A, "self").status_code == 400
    assert study(client, offered, B, 1).status_code == 400
    assert reply(client, offered, B, identity).status_code == 303
    partial = state(client, sid)
    assert decide(client, partial, identity).status_code == 400
    assert reply(client, offered, A, identity).status_code == 409
    assert reply(client, partial, A, identity).status_code == 303
    waiting = state(client, sid)
    assert not delivered_pages(waiting)
    assert waiting.authoritative_actions == start.authoritative_actions
    assert waiting.canonical_state == start.canonical_state
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as reopened:
        assert state(reopened, sid) == waiting
        html = reopened.get(keeper).text
        assert "交付共读译文" in html and "1 组可交付" in html
        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = list(pool.map(lambda _: decide(reopened, waiting, identity).status_code, range(2)))
        assert sorted(codes) == [303, 409]
        done = state(reopened, sid)
        assert done.state_version == waiting.state_version + 1
        assert set(delivered_pages(done)) == {(key, A), (key, B)}
        assert delivered_pages(done)[key, B].reading.invitation_id == identity
        for actor in (A, B, C, D):
            with _network_client(reopened.app) as player:
                _join(player, actor, sid)
                recap = player.get(root(sid, actor) + "/recap").text
                assert (escape(FIRST) in recap) == (actor in (A, B))
                assert ("当面共读 · 原版" in recap) == (actor in (A, B))
                assert identity not in recap and LAST not in recap
        assert reopened.post(f"/sessions/{sid}/rollback", json={"target_version": partial.state_version}).status_code == 200
        back = state(reopened, sid)
        assert not delivered_pages(back) and page_offers(back)[key].invitations[0].accepted == {B}
        assert decide(reopened, back, identity).status_code == 400
        assert reply(reopened, back, A, identity, "decline").status_code == 303
        assert deliver(reopened, state(reopened, sid), A, "self").status_code == 303


def test_readers_cannot_force_consent_or_reuse_an_invitation(client: TestClient) -> None:
    sid = setup_case(client, card=True)
    start = state(client, sid)
    for change in ({"translator": B}, {"translator": C}, {"reader": A}, {"edition": "revised"},
                   {"confirmed": "false"}, {"score": "90"}, {"choice": "accept"}):
        assert invite(client, start, **change).status_code == 400
    assert invite(client, start).status_code == 303
    offered = state(client, sid)
    identity = offered.timeline[-1].event_id
    assert invite(client, offered, reader=D).status_code == 400
    assert reply(client, offered, C, identity).status_code == 400
    assert reply(client, offered, C, identity, target=A).status_code == 403
    assert reply(client, offered, "keeper", identity, target=B).status_code == 403
    for change in ({"choice": "deliver"}, {"confirmed": "no"}, {"actor_id": A}, {"choice": "withdraw"}):
        assert reply(client, offered, B, identity, **change).status_code == 400
    assert state(client, sid) == offered
    assert reply(client, offered, A, identity).status_code == 303
    first = state(client, sid)
    assert reply(client, first, A, identity).status_code == 400
    assert reply(client, first, B, identity).status_code == 303
    assert reply(client, state(client, sid), A, identity, "withdraw").status_code == 303
    empty = state(client, sid)
    assert decide(client, empty, identity).status_code == 400
    assert invite(client, empty).status_code == 303
    again = state(client, sid)
    assert reply(client, again, B, identity).status_code == 400
    assert decide(client, again, again.timeline[-1].event_id).status_code == 400
    assert decide(client, again, again.timeline[-1].event_id, "cancel").status_code == 303
    assert not delivered_pages(state(client, sid))


def test_holder_can_explain_only_same_edition_in_person(client: TestClient) -> None:
    sid = setup_case(client)
    assert deliver(client, state(client, sid), A, "ruling", reason="仅主持人知道的解读理由").status_code == 303
    with_copy = state(client, sid)
    assert invite(client, with_copy).status_code == 303
    now = state(client, sid)
    identity = now.timeline[-1].event_id
    for actor in (B, A):
        assert reply(client, state(client, sid), actor, identity).status_code == 303
    ready = state(client, sid)
    assert decide(client, ready, identity).status_code == 303
    done = state(client, sid)
    assert done.timeline[-1].handout_delivery.readers == (B,)
    assert investigator_inserts(done, actor_id=B) == investigator_inserts(done, actor_id=A)
    assert invite(client, done, reader=C).status_code == 303
    later = state(client, sid).timeline[-1].event_id
    for actor in (A, C):
        assert reply(client, state(client, sid), actor, later).status_code == 303
    _advance(client, sid, minutes=30)
    midnight = state(client, sid)
    assert decide(client, midnight, later).status_code == 400
    assert decide(client, midnight, later, "cancel").status_code == 303
    assert invite(client, state(client, sid), reader=C, edition="revised").status_code == 400
    assert not investigator_inserts(state(client, sid), actor_id=C)


def test_departure_blocks_release_and_archive_requires_intact_proof(client: TestClient) -> None:
    sid = setup_case(client, card=True)
    assert invite(client, state(client, sid)).status_code == 303
    identity = state(client, sid).timeline[-1].event_id
    for actor in (A, B):
        assert reply(client, state(client, sid), actor, identity).status_code == 303
    together = state(client, sid)
    move(client, sid, [A], 2)
    away = state(client, sid)
    assert decide(client, away, identity).status_code == 400
    assert not delivered_pages(state(client, sid))
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": together.state_version}).status_code == 200
    assert decide(client, state(client, sid), identity).status_code == 303
    done = state(client, sid)
    for change in ("recipient", "missing_reply", "public", "double", "minimum", "detached"):
        data = done.model_dump(mode="json")
        events = [e for e in data["timeline"] if e["structured_payload"].get("control_type") == "document_pairing"]
        records = {a["details"].get("event_id"): a for a in data["audit_log"]}
        opening, first, second = events
        receipt = data["timeline"][-1]
        if change == "recipient":
            records[receipt["event_id"]]["details"]["delivery"]["readers"] = [C, A]
            receipt["handout_delivery"]["readers"] = [C, A]
        elif change == "missing_reply":
            data["timeline"].remove(second)
        elif change == "public":
            first["visibility_scope"] = "public"
        elif change == "double":
            second["actor_id"] = records[second["event_id"]]["actor_id"] = A
        elif change == "minimum":
            opening["structured_payload"]["pair"]["score"] = 1
            records[opening["event_id"]]["details"]["pairing"]["pair"]["score"] = 1
        else:
            receipt["handout_delivery"]["reading"].pop("invitation_id")
        with pytest.raises(ValidationError):
            SessionState.model_validate(data)


def test_remote_player_can_answer_but_cannot_issue_or_decide(tmp_path: Path) -> None:
    db = tmp_path / "local-data" / "campaigns.sqlite"
    db.parent.mkdir()
    config = Settings(db_url="sqlite:///" + db.as_posix(), local_llm_enabled=False)
    with TestClient(create_app(config)) as host:
        sid = setup_case(host, card=True)
        assert invite(host, state(host, sid)).status_code == 303
        offered = state(host, sid)
        identity = offered.timeline[-1].event_id
        cfg = LanInvestigatorAccess(sid, "192.168.24.8", 8443)
        origin = "https://" + cfg.authority
        with TestClient(create_app(config, investigator_guest=cfg), base_url=origin,
                        client=("192.168.24.15", 42000)) as guest:
            code = host.app.state.session_role_access.code_for(sid, B)
            headers = {"origin": origin}
            assert guest.get(cfg.join_path).status_code == 200
            joined = guest.post(cfg.join_path, data={"code": code}, headers=headers, follow_redirects=False)
            assert joined.status_code == 303
            url = root(sid, B) + "/reading-pairs/" + identity
            assert url in guest.get(root(sid, B)).text
            payload = {"choice": "accept", "confirmed": "true", "expected_state_version": str(offered.state_version)}
            for path in (endpoint(offered) + "/pair", root(sid, A) + "/reading-pairs/" + identity, url + "/deliver"):
                assert guest.post(path, data=payload, headers=headers, follow_redirects=False).status_code in {403, 404}
            assert guest.post(url, data=payload, headers=headers, follow_redirects=False).status_code == 303
        now = state(host, sid)
        assert page_offers(now)[now.scenario.clues[0].clue_id].invitations[0].accepted == {B}


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_rainfall_sharing_does_not_confer_original_or_a_free_translation(client: TestClient, count: int) -> None:
    sid = setup_table(client, count)
    if count == 1:
        discover(client, sid, A, 1, "请核对送达时间与章。")
    else:
        give(client, sid, 0, (A, B))
    start = state(client, sid)
    assert deliver(client, start, A, "ruling", reason="主持人核对旧签").status_code == 303
    ready = state(client, sid)
    assert invite(client, ready, reader=C).status_code == 400
    if count == 1:
        assert invite(client, ready).status_code == 400
        assert "邀请两人共读" not in client.get(f"/app/sessions/{sid}/keeper").text
        return
    assert invite(client, ready).status_code == 303
    identity = state(client, sid).timeline[-1].event_id
    for actor in (A, B):
        assert reply(client, state(client, sid), actor, identity).status_code == 303
    assert decide(client, state(client, sid), identity).status_code == 303
    done = state(client, sid)
    assert done.canonical_state == ready.canonical_state
    for actor in (A, B, C, D)[:count]:
        with _network_client(client.app) as player:
            _join(player, actor, sid)
            recap = player.get(root(sid, actor) + "/recap").text
            assert ("右针只穿留底纸" in recap) == (actor in (A, B))
            assert ("当面共读 · 原版" in recap) == (actor in (A, B))
            assert "主持人核对旧签" not in recap


def test_two_pairs_on_same_document_do_not_share_consent_or_private_notes(client: TestClient) -> None:
    sid = setup_case(client)
    for translator in (A, C):
        assert deliver(client, state(client, sid), translator, "ruling", reason="核对旧档。").status_code == 303
    assert invite(client, state(client, sid)).status_code == 303
    first = state(client, sid).timeline[-1].event_id
    assert invite(client, state(client, sid), reader=D, translator=C).status_code == 303
    second = state(client, sid).timeline[-1].event_id
    for actor, invitation in ((A, first), (B, first), (D, second)):
        assert reply(client, state(client, sid), actor, invitation).status_code == 303
    both = state(client, sid)
    for actor, own, other in ((A, first, second), (C, second, first)):
        with _network_client(client.app) as player:
            _join(player, actor, sid)
            page = player.get(root(sid, actor)).text
            assert own in page and other not in page
    assert decide(client, both, second).status_code == 400
    assert reply(client, both, C, first).status_code == 400
    assert reply(client, both, D, second, "withdraw").status_code == 303
    ready = state(client, sid)
    assert decide(client, ready, first).status_code == 303
    after = state(client, sid)
    assert not investigator_inserts(after, actor_id=D)
    assert set(delivered_pages(after)) == {(after.scenario.clues[0].clue_id, actor) for actor in (A, B, C)}
    with _network_client(client.app) as player:
        _join(player, C, sid)
        recap = player.get(root(sid, C) + "/recap").text
        assert escape(FIRST) in recap and "当面共读 · 原版" not in recap
