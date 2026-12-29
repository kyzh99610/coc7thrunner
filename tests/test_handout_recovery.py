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
from coc_runner.config import Settings
from coc_runner.domain.handout_recovery import loss_options, missing_copies
from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.domain.scenario_beat_outcome import keeper_confirmed_beat_ids
from coc_runner.domain.scenario_handouts import investigator_originals, page_offers
from coc_runner.main import create_app
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_authored_npc_placement import move
from tests.test_authored_outcome_evidence import keeper_option, payload, send, start
from tests.test_document_consultation import (
    A, B, C, D, LINE, act, advance, path, rainfall, root, seat, state,
)
from tests.test_handout_delivery import (
    FIRST, HANDOUT, give, send as deliver, start as start_pages,
)
from tests.test_investigator_navigation_and_recap import _join
from tests.test_missing_rainfall_playable import discover


LOSS = "口袋被雨淋透，<收电纸>成了纸浆。"
SEARCH = "我把底联对着灯，找同一只收电章。"
FOUND = "压在玻璃板下的底联还在。"


def desk(sid: str) -> str:
    return f"/app/sessions/{sid}/keeper"


def fields(s: SessionState, choice: str, site: int = 0, text: str = LOSS) -> dict[str, str]:
    form = dict(confirmed="true", expected_state_version=str(s.state_version), choice=choice,
                clue_id=s.scenario.clues[0].clue_id, site=s.scenario.scenes[site].scene_id, text=text)
    if choice not in {"search", "withdraw"}:
        form.update(operator_id=s.keeper_id, owner=A)
    return form


def post(
    client: TestClient, s: SessionState, choice: str, site: int = 0, text: str = LOSS, **changes: str,
) -> Response:
    data = fields(s, choice, site, text) | changes
    sid = s.session_id
    if choice not in {"search", "withdraw"}:
        return client.post(desk(sid) + "/retrace", data=data, follow_redirects=False)
    with seat(client, sid, A) as player:
        return player.post(root(sid, A) + "/retrace", data=data, follow_redirects=False)


def change(client: TestClient, s: SessionState, choice: str, site: int = 0, text: str = LOSS) -> SessionState:
    result = post(client, s, choice, site, text)
    assert result.status_code == 303 and "copy-updated" in result.headers["location"], result.text[:100]
    current = state(client, s.session_id)
    assert current.state_version == s.state_version + 1
    assert current.scenario.clues == s.scenario.clues
    return current


def test_retrace_at_selected_source_requires_owner_and_keeper_across_restarts(client: TestClient) -> None:
    before = rainfall(client)
    sid, key = before.session_id, before.scenario.clues[0].clue_id
    assert "登记一份遗失的原件" in client.get(desk(sid)).text
    assert "handout_changes" not in before.model_dump()
    lost = change(client, before, "lose", 1)
    assert post(client, lost, "search", 1, SEARCH).status_code == 409
    assert post(client, lost, "search", 0, SEARCH).status_code == 400
    assert post(client, lost, "recover", 1, FOUND).status_code == 400
    with seat(client, sid, A) as player:
        for page in (root(sid, A), root(sid, A) + "/recap"):
            html = player.get(page).text
            assert "重查地点：</strong>校准室" in html and escape(LOSS) in html
            assert "提交重查" not in html and LINE not in html and LOSS not in html
        assert LINE not in player.get(path(sid, A)).text
    assert state(client, sid) == lost
    move(client, sid, [A], 2)
    here = state(client, sid)
    assert not investigator_originals(here, A)
    pending = change(client, here, "search", 1, SEARCH)
    assert not investigator_originals(pending, A)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        _join(resumed, "keeper", sid)
        assert SEARCH in resumed.get(desk(sid)).text
        move(resumed, sid, [A], 1)
        assert post(resumed, state(resumed, sid), "recover", 1, FOUND).status_code == 409
        move(resumed, sid, [A], 2)
        ready = state(resumed, sid)
        assert post(resumed, pending, "recover", 1, FOUND).status_code == 409
        done = change(resumed, ready, "recover", 1, FOUND)
        assert LINE in investigator_originals(done, A)[key]
        assert not missing_copies(done)
        assert post(resumed, done, "recover", 1, FOUND).status_code == 400
        with seat(resumed, sid, A) as player:
            page = player.get(root(sid, A) + "/recap")
            assert page.status_code == 200 and FOUND in page.text and LINE in page.text
        assert resumed.post(f"/sessions/{sid}/rollback", json={"target_version": pending.state_version}).status_code == 200
        restored = state(resumed, sid)
        assert not investigator_originals(restored, A)
        assert missing_copies(restored)[A, key].request.text == SEARCH
        change(resumed, restored, "recover", 1, "复核后找回。")


def test_retry_withdraw_and_manual_replacement_do_not_expose_private_work(client: TestClient) -> None:
    initial = rainfall(client)
    sid = initial.session_id
    lost = change(client, initial, "lose")
    asked = change(client, lost, "search", text=SEARCH)
    withdrawn = change(client, asked, "withdraw", text="暂缓。")
    assert post(client, withdrawn, "recover", text=FOUND).status_code == 400
    asked = change(client, withdrawn, "search", text=SEARCH)
    hint = "别忘了桌角的木夹。"
    again = change(client, asked, "retry", text=hint)
    with seat(client, sid, A) as player:
        body = player.get(root(sid, A)).text
        assert hint in body and "提交重查" in body
    assert not investigator_originals(again, A)
    move(client, sid, [A], 2)
    away = state(client, sid)
    assert post(client, away, "replace", text=" ").status_code == 400
    done = change(client, away, "replace", text=FOUND)
    assert investigator_originals(done, A) == investigator_originals(initial, A)
    for actor in (B, C, D):
        with seat(client, sid, actor) as p:
            view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
            for rendered in (view.model_dump_json(), p.get(root(sid, actor)).text,
                             p.get(root(sid, actor) + "/recap").text, p.get(path(sid, actor)).text):
                assert not any(value in rendered for value in (escape(LOSS), LOSS, SEARCH, FOUND, hint, LINE, "handout_changes"))


def test_loss_requires_a_known_reachable_source_and_never_a_hidden_keeper_scene(client: TestClient) -> None:
    current = rainfall(client)
    key = current.scenario.clues[0].clue_id
    assert set(loss_options(current, A)[key].values()) == {"接报室", "山脚邮亭", "校准室"}
    assert post(client, current, "lose", site=3).status_code == 400
    assert post(client, current, "lose", owner=B).status_code == 400
    assert post(client, current, "lose", confirmed="false").status_code == 400
    assert post(client, current, "lose", extra="外加字段").status_code == 400
    assert post(client, current, "lose", clue_id=current.scenario.clues[1].clue_id).status_code == 400
    assert state(client, current.session_id) == current
    limited = current.model_copy(deep=True)
    for scene in limited.scenario.scenes:
        scene.known_to_actor_ids = [B]
    assert not loss_options(limited, A)


def test_no_reprinting_original_or_retroactive_erasure_of_shown_excerpts(client: TestClient) -> None:
    asked = advance(client, rainfall(client), A, "ask")
    lost = change(client, asked, "lose")
    assert act(client, lost, "keeper", "show").status_code == 400
    restored = change(client, lost, "replace", text=FOUND)
    shown = advance(client, restored, "keeper", "show")
    lost = change(client, shown, "lose")
    assert act(client, lost, A, "ask", target=C).status_code == 400
    with seat(client, lost.session_id, B) as other:
        assert LINE in other.get(path(lost.session_id, B)).text
    reply = advance(client, lost, B, "reply", message="这行我确实见过。")
    advance(client, reply, "keeper", "relay")


def test_other_copies_and_delivered_inserts_remain_available(client: TestClient) -> None:
    sid = start_pages(client, timed=False)
    give(client, sid, 0)
    give(client, sid, 1)
    before = state(client, sid)
    key = before.scenario.clues[0].clue_id
    lost = change(client, before, "lose")
    assert not investigator_originals(lost, A)
    assert investigator_originals(lost, B)[key] == HANDOUT
    assert set(page_offers(lost)[key].recipients) == {B, C}
    assert deliver(client, lost, A).status_code == 400
    restored = change(client, lost, "replace", text=FOUND)
    assert deliver(client, restored, A).status_code == 303
    again = change(client, state(client, sid), "lose")
    assert not investigator_originals(again, A)
    with seat(client, sid, A) as player:
        html = player.get(root(sid, A) + "/recap").text
        assert escape(FIRST) in html and escape(HANDOUT) not in html


def test_missing_original_blocks_old_and_new_full_share_but_not_rejection(client: TestClient) -> None:
    current = rainfall(client)
    sid = current.session_id
    form = {"clue_id": current.scenario.clues[0].clue_id, "expected_state_version": current.state_version,
            f"share_target__{B}": "true", "scene_requests_explicit": "true"}
    url = root(sid, A) + "/clue-share-requests"
    with seat(client, sid, A) as p:
        response = p.post(url, data=form, follow_redirects=False)
        assert "clue-share-requested" in response.headers["location"]
    pending = state(client, sid)
    ref = pending.authoritative_actions[-1].action_id
    lost = change(client, pending, "lose")
    query = urlencode({"source": "collaboration", "prompt": f"clue_share:{ref}"})
    for suffix in ("", "/prompts?" + query):
        assert "请先找回原件" in client.get(desk(sid) + suffix).text
    with seat(client, sid, A) as p:
        assert f'action="{url}"' not in p.get(root(sid, A)).text
        stale = p.post(url, data=form, follow_redirects=False)
        assert stale.status_code == 409 and "请先找回这份原件" in stale.text and f'action="{url}"' not in stale.text
        refused = p.post(url, data=form | {"expected_state_version": lost.state_version},
                         follow_redirects=False)
        assert refused.status_code == 303 and "demo_error=clue-share-original-missing" in refused.headers["location"]
    assert state(client, sid) == lost
    decision = f"/sessions/{sid}/keeper/clue-share-requests/{ref}/decision"
    args = {"operator_id": lost.keeper_id, "expected_state_version": lost.state_version}
    assert client.post(decision, json=args | {"decision": "approve"}).status_code == 409
    assert state(client, sid) == lost
    assert client.post(decision, json=args | {"decision": "reject"}).status_code == 201


def test_loss_blocks_new_evidence_not_a_satisfied_outcome(client: TestClient) -> None:
    data = payload()
    data["clues"][0]["player_handout"] = "已签收的通知书"
    sid = start(client, data=data, count=2)
    move(client, sid, [B], 2)
    discover(client, sid, A, 1, "取回第一份。")
    discover(client, sid, A, 2, "取回第二份。")
    lost = change(client, state(client, sid), "lose")
    source = submit_choice(client, sid, A, "拿出两份材料。")
    now = state(client, sid)
    assert "disabled" in keeper_option(client, now)
    assert send(client, now, 0, [source], [A]).status_code == 409
    recovered = change(client, now, "replace", text=FOUND)
    title = data["clues"][0]["title"]
    with seat(client, sid, A) as player:
        recap = player.get(root(sid, A) + "/recap").text
        assert escape(title) + " · 另行补发：" in recap
        assert title not in recap
    assert send(client, recovered, 0, [source], [A]).status_code == 201
    before = state(client, sid)
    again = change(client, before, "lose")
    assert keeper_confirmed_beat_ids(before) == keeper_confirmed_beat_ids(again) != set()


def test_duplicate_private_requests_and_save_edits_fail_closed(client: TestClient) -> None:
    lost = change(client, rainfall(client, 2), "lose")
    sid = lost.session_id
    with seat(client, sid, A) as p1, seat(client, sid, A) as p2:
        def request(player: TestClient) -> int:
            return player.post(root(sid, A) + "/retrace", data=fields(lost, "search", text=SEARCH),
                               follow_redirects=False).status_code
        with ThreadPoolExecutor(2) as pool:
            assert sorted(pool.map(request, (p1, p2))) == [303, 409]
    pending = state(client, sid)
    assert len(pending.handout_changes) == 2
    for change_set in ({"owner": B}, {"site": pending.scenario.scenes[1].scene_id}, {"text": "篡改"}, {"choice": "replace"}):
        data = pending.model_dump(mode="json")
        data["handout_changes"][-1].update(change_set)
        with pytest.raises(ValidationError, match="资料重查"):
            SessionState.model_validate(data)
    with pytest.raises(ValueError, match="角色隔离"):
        client.app.state.session_service.import_session(pending.model_dump(mode="json"))


def test_lan_seat_cannot_report_loss_recover_or_submit_as_another_player(tmp_path: Path) -> None:
    db = tmp_path / "local-data" / "campaigns.sqlite"
    db.parent.mkdir()
    config = Settings(db_url=f"sqlite:///{db.as_posix()}", local_llm_enabled=False)
    with TestClient(create_app(config)) as host:
        lost = change(host, rainfall(host, 2), "lose")
        sid = lost.session_id
        access = LanInvestigatorAccess(sid, "192.168.24.8", 8443)
        origin = f"https://{access.authority}"
        with TestClient(create_app(config, investigator_guest=access), base_url=origin,
                        client=("192.168.24.15", 42000)) as guest:
            assert guest.get(access.join_path).status_code == 200
            guest.headers["origin"] = origin
            code = host.app.state.session_role_access.code_for(sid, A)
            joined = guest.post(access.join_path, data={"code": code}, follow_redirects=False)
            assert joined.status_code == 303
            data = fields(lost, "search", text=SEARCH)
            for url in (root(sid, B), desk(sid)):
                assert guest.post(url + "/retrace", data=data, follow_redirects=False).status_code in {403, 404}
            endpoint = root(sid, A) + "/retrace"
            assert guest.post(endpoint, data=data | {"owner": B}, follow_redirects=False).status_code == 400
            for choice in ("lose", "replace", "recover"):
                assert guest.post(endpoint, data=data | {"choice": choice}, follow_redirects=False).status_code == 403
            assert guest.post(endpoint, data=data, follow_redirects=False).status_code == 303
        assert not investigator_originals(state(host, sid), A)
