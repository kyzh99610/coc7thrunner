from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path
from urllib.parse import urlencode

from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError
import pytest

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.config import Settings
from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.main import create_app
from tests.test_authored_npc_schedule import clock, state
from tests.test_document_consultation import A, B, C, D, root, seat
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_timed_plot import event_path
from tests.test_private_scene_decisions import answer, settle
from tests.test_simultaneous_endings import activate, create, EditorForm


ASK = "你还记得收到的第一枚纽扣吗？"
SUBJECT = "外婆的针线盒"
DETAIL = "盖上刻着一只鸽子。"
OTHER = "只有我认得那朵山茶花。"
SCENE = "抽屉打开，盒盖和钥匙碰了一下。"


def start(host: TestClient, count: int = 2) -> str:
    fields = EditorForm(host.get("/app/scenarios/examples/last-goodnight").text).values
    return create(host, fields | {
        "keeper_name": "守秘人", "financial_reference": "modern", "campaign_era_review_confirmed": "true",
        "authoring_confirmed": "true", **{f"investigator_{i}_name": f"学徒{i}" for i in range(1, count + 1)},
    })


def desk(sid: str) -> str:
    return f"/app/sessions/{sid}/keeper/memories"


def card(sid: str, actor: str = A) -> str:
    return root(sid, actor) + "/memories"


def keeper(now: SessionState, actor: str = A, *, recall: bool = False) -> dict[str, str]:
    fields = {"operator_id": now.keeper_id, "owner": actor,
              "expected_state_version": str(now.state_version), "confirmed": "true"}
    if recall:
        return fields | {"choice": "recall", "revision": now.personal_memories[actor].revision, "narration": SCENE}
    return fields | {"choice": "ask", "question": ASK}


def response(now: SessionState, actor: str = A, detail: str = DETAIL) -> dict[str, str]:
    fields = {"revision": now.personal_memories[actor].revision, "confirmed": "true",
              "expected_state_version": str(now.state_version)}
    return fields | ({"choice": "offer", "subject": SUBJECT, "detail": detail} if detail else {"choice": "decline"})


def post(client: TestClient, url: str, fields: dict[str, str]) -> Response:
    return client.post(url, data=fields, follow_redirects=False)


def offer(client: TestClient, sid: str, actor: str = A, detail: str = DETAIL) -> SessionState:
    assert post(client, desk(sid), keeper(state(client, sid), actor)).status_code == 303
    with seat(client, sid, actor) as player:
        assert post(player, card(sid, actor), response(state(client, sid), actor, detail)).status_code == 303
    return state(client, sid)


def test_four_seats_separate_after_restart_during_decision_and_in_public_recap(client: TestClient) -> None:
    sid = start(client, 4)
    first = state(client, sid)
    assert desk(sid) in client.get(desk(sid).removesuffix("/memories")).text
    a = offer(client, sid)
    assert post(client, desk(sid), keeper(a, recall=True)).status_code == 400
    b = offer(client, sid, B, OTHER)
    assert b.canonical_state == first.canonical_state and b.timeline == first.timeline
    assert not inspect_player_turn(b).source_actions
    assert post(client, desk(sid), keeper(b, C)).status_code == 303
    with seat(client, sid, C) as third:
        assert post(third, card(sid, C), response(state(client, sid), C, "")).status_code == 303
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as host:
        _join(host, "keeper", sid)
        page = host.get(desk(sid))
        assert DETAIL in page.text and OTHER in page.text and "本次不提供" in page.text
        assert page.headers["cache-control"] == "no-store"
        activate(host, sid)
        assert clock(host, sid, 7).status_code == 201
        before = state(host, sid)
        url = event_path(before, 0, web=True)
        revision = before.personal_memories[A].revision
        html = host.get(desk(sid).removesuffix("/memories")).text
        assert f'name="recall_revision" value="{revision}"' in html
        fields = {"operator_id": before.keeper_id, "expected_state_version": str(before.state_version),
                  "decision": "narrate", "text": SCENE, "recipient_actor_id": A,
                  "confirmed": "true", "recall_revision": revision}
        assert post(host, url, fields | {"recipient_actor_id": B}).status_code == 409
        assert post(host, url, fields | {"decision": "skip", "recipient_actor_id": ""}).status_code == 400
        assert state(host, sid) == before
        assert post(host, url, fields).status_code == 303
        delivered = state(host, sid)
        assert delivered.personal_memories[A].event_id == delivered.timed_plot[0].personal_receipts[A]
        assert post(host, desk(sid), keeper(delivered, recall=True)).status_code == 409
        assert delivered.personal_memories[B].status == "offered"
        assert post(host, desk(sid), keeper(delivered, B, recall=True) | {"narration": "那边有人在唱歌。"}).status_code == 303
        after = state(host, sid)
        assert not inspect_player_turn(after).source_actions
        service = host.app.state.session_service
        for actor in (A, B, C, D):
            view = service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
            assert not any(s in view for s in (ASK, SUBJECT, DETAIL, OTHER, revision))
            with seat(host, sid, actor) as player:
                main = player.get(root(sid, actor)).text
                assert (card(sid, actor) in main) == (actor != D)
                private = player.get(card(sid, actor))
                assert private.status_code == 200 and private.headers["cache-control"] == "no-store"
                assert (DETAIL in private.text) == (actor == A) and (OTHER in private.text) == (actor == B)
                decision = player.get(root(sid, actor) + "/personal-decisions").text
                assert (DETAIL in decision) == (actor == A) and OTHER not in decision
                assert (SCENE in private.text + main + decision) == (actor == A)
                public = player.get(root(sid, actor) + "/recap/export?scope=public&format=json")
                assert public.status_code == 200
                assert not any(t in public.text for t in (ASK, DETAIL, OTHER, SUBJECT, SCENE, revision))
        ref = answer(host, after, A, "我把钥匙放进口袋。")
        assert settle(host, state(host, sid), A, ref, 6).status_code == 201


def test_withdrawal_stale_revision_and_rollback_do_not_resurrect_consent(client: TestClient) -> None:
    sid = start(client, 1)
    offer(client, sid)
    activate(client, sid)
    before = state(client, sid)
    original = keeper(before, recall=True)
    with seat(client, sid, A) as player:
        assert post(player, card(sid), response(before, detail="")).status_code == 303
        withdrawn = state(client, sid)
        assert post(client, desk(sid), original).status_code == 409
        assert post(client, desk(sid), keeper(withdrawn, recall=True)).status_code == 409
        assert DETAIL not in client.get(desk(sid)).text
        assert state(client, sid) == withdrawn
        assert client.post(f"/sessions/{sid}/rollback", json={"target_version": before.state_version}).status_code == 200
        reset = state(client, sid)
        assert reset.personal_memories[A].status == "asked" and DETAIL not in client.get(desk(sid)).text
        assert post(player, card(sid), response(reset, detail=OTHER)).status_code == 303
        changed = state(client, sid)
        original["expected_state_version"] = str(changed.state_version)
        assert post(client, desk(sid), original).status_code == 409
        assert post(client, desk(sid), keeper(changed, recall=True)).status_code == 303
        used = state(client, sid)
        assert post(player, card(sid), response(used, detail="")).status_code == 400
        assert OTHER in player.get(card(sid)).text
        assert client.post(f"/sessions/{sid}/rollback", json={"target_version": changed.state_version}).status_code == 200
        assert state(client, sid).personal_memories[A].status == "asked"


def test_membership_tampering_duplicate_fields_and_cross_origin_fail_closed(client: TestClient) -> None:
    sid = start(client)
    now = offer(client, sid)
    with seat(client, sid, B) as visitor:
        assert visitor.get(card(sid)).status_code == 403
        assert visitor.get(desk(sid)).status_code == 403
        assert post(visitor, desk(sid), keeper(now, B)).status_code == 403
        assert post(visitor, card(sid, B), response(now)).status_code in {400, 409}
        assert post(visitor, card(sid), response(now)).status_code == 403
    with seat(client, sid, A) as player:
        data = response(now)
        for edit in ({"confirmed": "false"}, {"owner": B}, {"choice": "recall"}, {"detail": "   "},
                     {"event_id": "x"}, {"expected_state_version": "0"}, {"detail": "字" * 241}):
            assert post(player, card(sid), data | edit).status_code == 400
        assert player.post(card(sid), data=data, headers={"origin": "http://elsewhere.invalid"}).status_code == 403
        assert player.post(card(sid), content=urlencode(data) + "&confirmed=true",
                           headers={"content-type": "application/x-www-form-urlencoded"}).status_code == 400
    assert state(client, sid) == now
    with pytest.raises(ValueError, match="角色隔离"):
        client.app.state.session_service.import_session(now.model_dump(mode="json"))


def test_concurrent_answers_are_escaped_and_save_rejects_changed_ownership(client: TestClient) -> None:
    sid = start(client, 3)
    assert post(client, desk(sid), keeper(state(client, sid))).status_code == 303
    now = state(client, sid)
    hostile = "</textarea><script>藏在布里</script>"
    with seat(client, sid, A) as p, seat(client, sid, A) as q:
        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = list(pool.map(lambda who: post(who, card(sid), response(now, detail=hostile)).status_code, (p, q)))
        assert sorted(codes) == [303, 409]
        unsent = "换了个主意</textarea><script>别自动发出</script>"
        stale = post(p, card(sid), response(now, detail=unsent))
        assert stale.status_code == 409 and escape(unsent) in stale.text and unsent not in stale.text
        assert "换了个主意" not in client.get(desk(sid)).text
        for page in (p.get(card(sid)), client.get(desk(sid))):
            assert escape(hostile) in page.text and hostile not in page.text
    activate(client, sid)
    assert post(client, desk(sid), keeper(state(client, sid), recall=True)).status_code == 303
    final = state(client, sid)
    for mutation in ("owner", "detail", "audience", "receipt", "consent"):
        data = final.model_dump(mode="json")
        memory = data["personal_memories"][A]
        if mutation == "owner":
            data["personal_memories"][B] = data["personal_memories"].pop(A)
        elif mutation == "detail":
            memory["detail"] = "另一段记忆"
        elif mutation == "audience":
            data["timeline"][-1]["visible_to"] = [B]
        elif mutation == "receipt":
            memory["event_id"] = "event-" + "0" * 32
        else:
            data["audit_log"] = [a for a in data["audit_log"] if a["actor_id"] != A]
        with pytest.raises(ValidationError):
            SessionState.model_validate(data)


def test_guest_can_answer_only_for_self_and_not_act_as_keeper(tmp_path: Path) -> None:
    settings = Settings(db_url="sqlite:///" + (tmp_path / "local-data" / "campaigns.sqlite").as_posix(),
                        local_llm_enabled=False)
    (tmp_path / "local-data").mkdir()
    with TestClient(create_app(settings)) as host:
        sid = start(host)
        offer(host, sid)
        assert post(host, desk(sid), keeper(state(host, sid), B)).status_code == 303
        access = LanInvestigatorAccess(sid, "192.168.24.8", 8443)
        with TestClient(create_app(settings, investigator_guest=access), base_url=f"https://{access.authority}",
                        client=("192.168.24.15", 42000)) as guest:
            guest.headers["origin"] = f"https://{access.authority}"
            assert guest.get(access.join_path).status_code == 200
            code = host.app.state.session_role_access.code_for(sid, B)
            assert guest.post(access.join_path, data={"code": code}, follow_redirects=False).status_code == 303
            assert guest.get(card(sid)).status_code in {403, 404}
            page = guest.get(card(sid, B))
            assert page.status_code == 200 and ASK in page.text and DETAIL not in page.text
            assert post(guest, card(sid, B), response(state(host, sid), B, OTHER)).status_code == 303
            assert post(guest, desk(sid), keeper(state(host, sid), B, recall=True)).status_code in {403, 404}
        assert state(host, sid).personal_memories[B].detail == OTHER
