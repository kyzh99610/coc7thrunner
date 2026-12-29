from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path

from fastapi.testclient import TestClient
from httpx import Response
import pytest
from pydantic import ValidationError

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft, read_missing_rainfall, render_run_sheet
from coc_runner.application.player_turn_resolution import build_player_turn_token
from coc_runner.config import Settings
from coc_runner.domain.document_consultation import personal_observations
from coc_runner.domain.field_visit import field_history
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_workcopy import ScenarioWorkCopy
from coc_runner.main import create_app
from tests.test_document_consultation import A, B, C, D, _join, act, advance, give, move, path, root, seat, state
from tests.test_handout_recovery import desk
from tests.test_long_scenario_authoring import EditorForm
from tests.test_missing_rainfall_playable import EXAMPLE, discover, reach, setup_table
from tests.test_observation_citation import cite


METHOD = "用<斜光>照墨迹，比对末笔。"
FIRST = "墨色很深。\n背面多了<针孔>。"
SECOND = "墨迹变浅。\n吸墨纸下露出一截蓝线。"
PROMPT = "上次见到的签名"
HINT = "问值班人借一双手套。"


def start(client: TestClient) -> SessionState:
    sid = setup_table(client, 4)
    move(client, sid, [A, B], 2)
    give(client, sid, 1, (A, B))
    return state(client, sid)


def fields(s: SessionState, actor: str, choice: str, text: str = METHOD) -> dict[str, str]:
    form = dict(confirmed="true", expected_state_version=str(s.state_version), choice=choice, text=text)
    if choice == "ask":
        form.update(clue_id=s.scenario.clues[1].clue_id, scene_id=s.scenario.scenes[1].scene_id)
    else:
        form.update(request_id=next(v.request.step_id for v in reversed(field_history(s)) if v.request.owner == actor))
        if choice != "withdraw":
            form.update(operator_id=s.keeper_id)
    return form


def send(
    client: TestClient, s: SessionState, actor: str, choice: str, text: str = METHOD, **changes: str,
) -> Response:
    data = fields(s, actor, choice, text) | changes
    if choice in {"ask", "withdraw"}:
        with seat(client, s.session_id, actor) as player:
            return player.post(root(s.session_id, actor) + "/field-visits", data=data, follow_redirects=False)
    return client.post(desk(s.session_id) + "/field-visits", data=data, follow_redirects=False)


def visit(client: TestClient, s: SessionState, actor: str, choice: str, text: str = METHOD) -> SessionState:
    r = send(client, s, actor, choice, text)
    assert r.status_code == 303 and "visit-updated" in r.headers["location"], r.text[:100]
    now = state(client, s.session_id)
    assert now.state_version == s.state_version + 1 and now.scenario == s.scenario
    assert now.timeline == s.timeline and now.canonical_state == s.canonical_state
    return now


def test_author_field_check_is_optional_safe_and_not_a_discovery_route(client: TestClient) -> None:
    new = client.get("/app/scenarios/new")
    empty = EditorForm(new.text).values
    assert "添加现场复核点" in new.text and "clue_1_revisit_scene" not in empty
    added = client.post("/app/scenarios/expand", data=empty | {"add_row": "revisit-1", "clue_1_title": "水洼"})
    assert added.status_code == 200 and 'id="revisit-1" open' in added.text
    expanded = EditorForm(added.text).values
    assert expanded["clue_1_title"] == "水洼" and expanded["clue_1_revisit_prompt"] == ""
    saved = client.post("/app/scenarios/workcopies/save", data=expanded | {"clue_1_revisit_prompt": "水还热吗？"})
    assert saved.status_code == 200 and EditorForm(saved.text).values["clue_1_revisit_prompt"] == "水还热吗？"
    draft = read_missing_rainfall()
    html = client.get(EXAMPLE).text
    assert "允许回现场核实" in html
    data = EditorForm(html).values
    assert parse_draft(data) == draft
    old = parse_draft({k: v for k, v in data.items() if "_revisit_" not in k})
    assert "revisit_scene" not in old.model_dump_json()
    prompt = "回声在<旧井>的哪边？"
    copy = ScenarioWorkCopy(fields=draft_form_values(old) | {"clue_4_revisit_scene": "4", "clue_4_revisit_prompt": prompt})
    working = parse_draft(copy.fields)
    assert parse_draft(draft_form_values(working)) == working
    assert working.clues[3].source_scene_keys == {1}
    compiled = working.compile("f" * 32)
    sheet = render_run_sheet(compiled)
    assert escape(prompt) in sheet and prompt not in sheet
    assert all(prompt not in clue.model_dump_json() for clue in compiled.clues)
    for edits in ({"revisit_prompt": " "}, {"revisit_scene": ""}, {"revisit_scene": "20"}, {"revisit_scene": "1.2"}):
        with pytest.raises(ValueError, match="复核"):
            parse_draft(copy.fields | {"clue_4_" + k: v for k, v in edits.items()})


def test_voice_requires_both_knowledge_and_introduced_location(client: TestClient) -> None:
    sid = setup_table(client, 2)
    discover(client, sid, A, 4, "请她模仿一次报时。")
    before = state(client, sid)
    assert "field_visits" not in before.model_dump()
    prompt = "留在灯下听一轮报时"
    with seat(client, sid, A) as p:
        assert prompt not in p.get(root(sid, A)).text
    assert send(client, before, A, "ask", clue_id=before.scenario.clues[3].clue_id,
                scene_id=before.scenario.scenes[3].scene_id).status_code == 409
    receipt = discover(client, sid, A, 1, "看看报纸背面。")
    reach(client, sid, A, 4, receipt)
    here = state(client, sid)
    with seat(client, sid, A) as p:
        assert prompt in p.get(root(sid, A)).text
    with seat(client, sid, B) as p:
        assert prompt not in p.get(root(sid, B)).text
    assert send(client, here, A, "ask", clue_id=here.scenario.clues[3].clue_id,
                scene_id=here.scenario.scenes[3].scene_id, text="站在灯下听一轮。").status_code == 303
    found = visit(client, state(client, sid), A, "uncertain", "风盖过最后两声，无法认人。")
    assert field_history(found)[0].observed_at.endswith("复核 1")
    assert found.scenario.clues == here.scenario.clues


def test_same_minute_revisits_remain_distinct_after_restart_and_rollback(client: TestClient) -> None:
    s = start(client)
    sid = s.session_id
    before = build_player_turn_token(s, actor_id=B)
    pending = visit(client, s, A, "ask")
    assert not personal_observations(pending, A)
    assert escape(METHOD) in client.get(desk(sid)).text
    assert send(client, pending, A, "ask").status_code == 409
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as h:
        assert state(h, sid) == pending
        assert send(h, pending, A, "same", FIRST).status_code == 403
        _join(h, "keeper", sid)
        first = visit(h, pending, A, "same", FIRST)
        again = visit(h, first, A, "ask", "再看一眼边缘。")
        assert send(h, again, A, "changed", SECOND, request_id=pending.field_visits[0].step_id).status_code == 400
        done = visit(h, again, A, "changed", SECOND)
        assert build_player_turn_token(done, actor_id=B) == before
        records = personal_observations(done, A)
        assert list(records.values()) == [FIRST, SECOND]
        times = [when for _, _, when in records]
        assert times[0] != times[1] and all("16:40" in value for value in times)
        with seat(h, sid, A) as p:
            for url in (root(sid, A), root(sid, A) + "/recap", path(sid, A)):
                html = p.get(url).text
                assert all(k in html for k in (*times, "墨色很深", "墨迹变浅", "&lt;针孔&gt;"))
                assert "<针孔>" not in html and METHOD not in html
        assert send(h, again, A, "changed", SECOND).status_code == 409
        assert h.post(f"/sessions/{sid}/rollback", json={"target_version": again.state_version}).status_code == 200
        back = state(h, sid)
        assert list(personal_observations(back, A).values()) == [FIRST]
        replaced = visit(h, back, A, "uncertain", "现在看不清。")
        assert list(personal_observations(replaced, A).values()) == [FIRST, "现在看不清。"]


def test_leave_withdraw_and_hint_never_forge_a_finding(client: TestClient) -> None:
    s = start(client)
    sid = s.session_id
    for bad in ({"scene_id": s.current_scene.scene_id}, {"clue_id": s.scenario.clues[0].clue_id},
                {"text": " "}, {"confirmed": "false"}, {"clock": "19:00"}, {"owner": B}):
        assert send(client, s, A, "ask", **bad).status_code == 400
    assert send(client, s, C, "ask").status_code == 400
    assert state(client, sid) == s
    asked = visit(client, s, A, "ask")
    withdrawn = visit(client, asked, A, "withdraw")
    assert send(client, withdrawn, A, "changed", SECOND).status_code == 400
    visit(client, withdrawn, A, "ask")
    move(client, sid, [A], 1)
    away = state(client, sid)
    assert send(client, away, A, "changed", SECOND).status_code == 409
    guided = visit(client, away, A, "guide", HINT)
    assert not personal_observations(guided, A)
    assert send(client, guided, A, "ask").status_code == 409
    with seat(client, sid, A) as p:
        assert HINT in p.get(root(sid, A)).text and HINT not in p.get(path(sid, A)).text
    move(client, sid, [A], 2)
    ask = visit(client, state(client, sid), A, "ask")
    done = visit(client, ask, A, "same", FIRST)
    assert list(personal_observations(done, A).values()) == [FIRST]


def test_compare_only_approved_fragments_then_cite_privately(client: TestClient) -> None:
    s = start(client)
    sid = s.session_id
    left = visit(client, s, A, "ask")
    both = visit(client, left, B, "ask", "我看背光的那一页。")
    first = visit(client, both, A, "same", FIRST)
    done = visit(client, first, B, "uncertain", SECOND)
    key = s.scenario.clues[1].clue_id
    when = field_history(done)[0].observed_at
    other = field_history(done)[1].observed_at
    assert "与先前相符" in when and "未能核实" in other
    assert act(client, done, A, "ask", clue_id=key, line="墨色很深。", observed_at=other).status_code == 400
    for wrong in ("墨迹变浅。", METHOD, FIRST):
        assert act(client, done, A, "ask", clue_id=key, line=wrong, observed_at=when).status_code == 400
    asked = advance(client, done, A, "ask", clue_id=key, line="墨色很深。", observed_at=when)
    with seat(client, sid, B) as p:
        assert "墨色很深" not in p.get(path(sid, B)).text
    shown = advance(client, asked, "keeper", "show")
    with seat(client, sid, B) as p:
        html = p.get(path(sid, B)).text
        assert "用我在 " + other in html and "针孔" not in html
    reply = advance(client, shown, B, "reply", line="墨迹变浅。", quote="", observed_at=other, message="不是一张纸？")
    with seat(client, sid, A) as p:
        assert "墨迹变浅" not in p.get(path(sid, A)).text
    delivered = advance(client, reply, "keeper", "relay")
    with seat(client, sid, A) as p:
        html = p.get(path(sid, A)).text
        assert "依据这组对照发起行动" in html and "墨迹变浅" in html and "蓝线" not in html
        assert other in html
        assert cite(p, delivered, A).status_code == 201
    for actor in (C, D):
        with seat(client, sid, actor) as p:
            for page in (root(sid, actor), root(sid, actor) + "/recap", path(sid, actor),
                         root(sid, actor) + "/investigation-map", root(sid, actor) + "/recap/export?scope=public&format=json"):
                output = p.get(page)
                assert output.status_code == 200
                assert not any(i in output.text for i in ("针孔", "墨迹变浅", "墨色很深", "蓝线", PROMPT, when, key))
    assert "本次依据 · 私下现场对照" in client.get(desk(sid)).text
    assert SessionState.model_validate_json(state(client, sid).model_dump_json()).observation_citations


def test_duplicate_adjudication_and_edited_save_fail_closed(client: TestClient) -> None:
    s = visit(client, start(client), A, "ask")
    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(lambda _: send(client, s, A, "same", FIRST).status_code, range(2)))
    assert sorted(codes) == [303, 409]
    done = state(client, s.session_id)
    assert len(done.field_visits) == 2
    for updates in ({"text": HINT}, {"owner": B}, {"clock": None}, {"choice": "changed"}, {"request_id": "1" * 32}):
        raw = done.model_dump(mode="json")
        raw["field_visits"][-1].update(updates)
        with pytest.raises(ValidationError, match="现场复核"):
            SessionState.model_validate(raw)
    with pytest.raises(ValueError, match="角色隔离"):
        client.app.state.session_service.import_session(done.model_dump(mode="json"))


def test_remote_guest_can_only_submit_and_withdraw_own_visit(tmp_path: Path) -> None:
    db = tmp_path / "local-data" / "campaigns.sqlite"
    db.parent.mkdir()
    config = Settings(db_url=f"sqlite:///{db.as_posix()}", local_llm_enabled=False)
    with TestClient(create_app(config)) as host:
        pending = visit(host, start(host), B, "ask")
        sid = pending.session_id
        access = LanInvestigatorAccess(sid, "192.168.24.8", 8443)
        with TestClient(create_app(config, investigator_guest=access), base_url=f"https://{access.authority}",
                        client=("192.168.24.15", 42000)) as p:
            p.get(access.join_path)
            p.headers["origin"] = f"https://{access.authority}"
            code = host.app.state.session_role_access.code_for(sid, A)
            assert p.post(access.join_path, data={"code": code}, follow_redirects=False).status_code == 303
            uri = root(sid, A) + "/field-visits"
            for url in (desk(sid), root(sid, B)):
                assert p.post(url + "/field-visits", data=fields(pending, A, "ask")).status_code in {403, 404}
            assert p.post(uri, data=fields(pending, B, "withdraw")).status_code == 400
            fake = fields(pending, B, "changed", FIRST)
            fake.pop("operator_id")
            assert p.post(uri, data=fake).status_code == 403
            assert p.post(uri, data=fields(pending, A, "ask"), follow_redirects=False).status_code == 303
            asked = state(host, sid)
            assert p.post(uri, data=fields(asked, A, "withdraw"), follow_redirects=False).status_code == 303
            assert [v.request.owner for v in field_history(state(host, sid)) if not v.response] == [B]
