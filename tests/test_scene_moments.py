from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape

from fastapi.testclient import TestClient
from httpx import Response
import pytest
from pydantic import ValidationError

from coc_runner.api.scenario_form import draft_form_values, parse_draft
from coc_runner.api.setup_scenarios import read_bundled_draft
from coc_runner.api.web_scenario_manual import render_run_sheet
from coc_runner.application.player_turn_resolution import build_player_turn_token
from coc_runner.domain.document_consultation import comparison_sources
from coc_runner.domain.models import SessionState
from coc_runner.domain.scene_moments import moment_offers
from coc_runner.main import create_app
from tests.helpers import story
from tests.test_authored_opening_time import activate, clock_form
from tests.test_document_consultation import A, B, C, D, _join, act, advance, move, path, root, seat, state
from tests.test_field_visit import start
from tests.test_handout_recovery import desk
from tests.test_keeper_npc_schedule import _advance
from tests.test_long_scenario_authoring import EditorForm
from tests.test_missing_rainfall_playable import EXAMPLE, clock_event
from tests.test_observation_citation import cite
from tests.test_original_scenario_authoring import create


FIRST = "水汽在<炉边>打转，玻璃上画了一只猫。"
SECOND = "猫的胡须被水珠冲掉了。"
THIRD = "纸在窗缝中轻响。"
ORIGINAL = "一滴蓝墨从布边渗出来"
LATER = "掌印只剩拇指那一弯"


def begin(client: TestClient) -> SessionState:
    sid = start(client).session_id
    _advance(client, sid, 2)
    return state(client, sid)


def packet(s: SessionState, *actors: str, text: str = FIRST, minute: int = 1002) -> dict[str, str]:
    return {"operator_id": s.keeper_id, "expected_state_version": str(s.state_version),
            "scene_id": s.scenario.scenes[1].scene_id, "starts_at": str(minute),
            "description": text, "confirmed": "true",
            **{f"witness_{i}": actor for i, actor in enumerate(actors)}}


def send(client: TestClient, s: SessionState, data: dict[str, str]) -> Response:
    return client.post(desk(s.session_id) + "/sightings", data=data, follow_redirects=False)


def issue(client: TestClient, s: SessionState, *actors: str, text: str = FIRST, minute: int = 1002) -> SessionState:
    response = send(client, s, packet(s, *actors, text=text, minute=minute))
    assert response.status_code == 303 and response.headers["location"].endswith("#keeper-sightings")
    updated = state(client, s.session_id)
    assert updated.state_version == s.state_version + 1
    assert updated.authoritative_actions == s.authoritative_actions and updated.timeline == s.timeline
    assert updated.location_states == s.location_states and updated.scenario == s.scenario
    return updated


def test_authoring_scene_clock_is_optional_and_uses_case_days(client: TestClient) -> None:
    new = client.get("/app/scenarios/new").text
    empty = EditorForm(new).values
    key = "scene_1_moments"
    assert not empty.get(key)
    fields = empty | {"add_row": "moments-1", "scene_1_title": "月台"}
    expanded = EditorForm(client.post("/app/scenarios/expand", data=story(fields)).text).values
    assert expanded[key] == "" and expanded["scene_1_title"] == "月台"
    lines = "1｜23:59｜灯亮了\n2|00:00|<远处>只剩一盏灯。"
    saved = client.post("/app/scenarios/workcopies/save", data=story(expanded | {key: lines}))
    assert saved.status_code == 200 and EditorForm(saved.text).values[key] == lines
    data = EditorForm(client.get(EXAMPLE).text).values
    assert parse_draft(data) == read_bundled_draft("missing-rainfall.json")
    old = parse_draft({k: v for k, v in data.items() if not k.endswith("_moments")})
    assert "moments" not in old.model_dump_json()
    draft = parse_draft(data | {key: lines})
    for case in (draft, read_bundled_draft("last-empty-car.json"), old):
        assert parse_draft(draft_form_values(case)) == case
    sheet = render_run_sheet(draft.compile("c" * 32))
    assert "第 2 天 00:00 起" in sheet and "&lt;远处&gt;" in sheet and "<远处>" not in sheet
    for bad in ("0|16:02|天黑", "1|24:00|天黑", "1|16:20| ", "1|12:00|天黑\n1|11:00|积水",
                lines + "\n2|00:00|重复", "1|16:20|" + "雨"*241, "16:30|天气有变"):
        with pytest.raises(ValueError, match="随时间的变化|按时间先后写"):
            parse_draft(data | {key: bad})


def test_current_window_requires_confirmation_and_is_not_broadcast(client: TestClient) -> None:
    s = start(client)
    sid = s.session_id
    assert not moment_offers(s)
    assert send(client, s, packet(s, A)).status_code == 409
    _advance(client, sid, 2)
    s = state(client, sid)
    assert moment_offers(s)[0].eligible == (A, B)
    html = client.get(desk(sid)).text
    assert 'id="keeper-sightings"' in html and ORIGINAL in html
    with seat(client, sid, A) as p:
        assert send(p, s, packet(s, A)).status_code == 403
        assert ORIGINAL not in p.get(root(sid, A)).text
    for actors in ((C,), (D, A), (A, A), ("keeper",), ("other",)):
        assert send(client, s, packet(s, *actors)).status_code == 409
    for change in ({"confirmed": ""}, {"description": " "}, {"operator_id": A}, {"witness_20": B},
                   {"description": "雨" * 241}, {"visibility_scope": "public"}, {"starts_at": "1010"}):
        assert send(client, s, packet(s, A) | change).status_code in {400, 403, 409}
    assert send(client, s, packet(s)).status_code == 400
    assert state(client, sid) == s
    done = issue(client, s, A)
    assert build_player_turn_token(done, actor_id=B) == build_player_turn_token(s, actor_id=B)
    assert build_player_turn_token(done, actor_id=A) != build_player_turn_token(s, actor_id=A)
    assert moment_offers(done)[0].eligible == (B,)
    for actor in (A, B, C):
        with seat(client, sid, actor) as p:
            for path in ("", "/recap"):
                page = p.get(root(sid, actor) + path)
                assert page.status_code == 200 and (escape(FIRST) in page.text) == (actor == A)
                assert not any(t in page.text for t in (ORIGINAL, LATER, FIRST, "starts_at", "witness_0"))
    assert send(client, done, packet(done, B, text=SECOND)).status_code == 409
    assert send(client, done, packet(done, A)).status_code == 409
    same = issue(client, done, B)
    assert not moment_offers(same)


def test_late_arrival_clock_skip_and_personal_contrast_survive_recovery(client: TestClient) -> None:
    initial = begin(client)
    sid = initial.session_id
    first = issue(client, initial, A)
    move(client, sid, [A, B], 1)
    _advance(client, sid, 8)
    assert not moment_offers(state(client, sid))
    move(client, sid, [A, C], 2)
    now = state(client, sid)
    assert send(client, first, packet(first, B)).status_code == 409
    assert send(client, now, packet(now, C)).status_code == 409
    second = issue(client, now, A, C, minute=1010, text=SECOND)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as h:
        assert state(h, sid) == second
        _join(h, "keeper", sid)
        _advance(h, sid, 10)
        for i in range(2):
            clock_event(h, sid, i, "留待后续核实。", skip=True)
        _advance(h, sid, 10)
        move(h, sid, [D], 2)
        ready = state(h, sid)
        assert moment_offers(ready)[0].moment.description.endswith("往桌沿爬。")
        issue(h, ready, A, D, text=THIRD, minute=1030)
        move(h, sid, [A], 1)
        for actor, expected in ((A, [THIRD, SECOND, escape(FIRST)]), (B, []), (C, [SECOND]), (D, [THIRD])):
            with seat(h, sid, actor) as p:
                recap = p.get(root(sid, actor) + "/recap").text
                assert [t for t in (THIRD, SECOND, escape(FIRST)) if t in recap] == expected
                assert ORIGINAL not in recap and LATER not in recap
                if actor == A:
                    assert recap.index(THIRD) < recap.index(SECOND) < recap.index(escape(FIRST))
                    assert "更早的见闻" in recap
                    assert THIRD not in p.get(root(sid, actor)).text
        assert h.post(f"/sessions/{sid}/rollback", json={"target_version": now.state_version}).status_code == 200
        back = state(h, sid)
        assert back.sightings == first.sightings
        issue(h, back, C, minute=1010, text="这次传来一阵水声。")


def test_sighting_race_and_tampered_restore(client: TestClient) -> None:
    s = begin(client)
    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(lambda actor: send(client, s, packet(s, actor)).status_code, (A, B)))
    assert sorted(codes) == [303, 409]
    done = state(client, s.session_id)
    assert len(done.sightings) == 1
    for change in ({"witnesses": [C]}, {"description": SECOND}, {"starts_at": 1010},
                   {"scene_id": done.scenario.scenes[2].scene_id}):
        raw = done.model_dump(mode="json")
        raw["sightings"][0].update(change)
        with pytest.raises(ValidationError, match="现场见闻"):
            SessionState.model_validate(raw)
    with pytest.raises(ValueError, match="加入码"):
        client.app.state.session_service.import_session(done.model_dump(mode="json"))


def test_scene_observations_can_be_compared_without_granting_any_clue(client: TestClient) -> None:
    early = issue(client, begin(client), A)
    sid = early.session_id
    scene = early.scenario.scenes[1].scene_id
    _advance(client, sid, 8)
    both = issue(client, state(client, sid), B, minute=1010, text=SECOND)
    a, b = (s.observed_at for s in both.sightings)
    with seat(client, sid, A) as p:
        assert "和队友对照现场记录" in p.get(root(sid, A)).text
        assert "16:42 · 现场见闻" in p.get(path(sid, A)).text
    for actor, line, stamp in ((A, "猫的胡须", b), (B, "玻璃上画", a), (A, FIRST, a)):
        assert act(client, both, actor, "ask", target=A if actor == B else B, clue_id=scene,
                   line=line, observed_at=stamp).status_code == 400
    ask = advance(client, both, A, "ask", clue_id=scene, line="玻璃上画", observed_at=a)
    with seat(client, sid, B) as p:
        assert "玻璃上画" not in p.get(path(sid, B)).text
    shown = advance(client, ask, "keeper", "show")
    with seat(client, sid, B) as p:
        html = p.get(path(sid, B)).text
        assert "玻璃上画" in html and "水汽在" not in html and "用我在 " + b in html
    reply = advance(client, shown, B, "reply", line="猫的胡须", quote="", observed_at=b, message="痕迹变浅了吗？")
    with seat(client, sid, A) as p:
        assert "猫的胡须" not in p.get(path(sid, A)).text
    delivered = advance(client, reply, "keeper", "relay")
    assert delivered.scenario == both.scenario
    for actor in (A, B, C, D):
        with seat(client, sid, actor) as p:
            graph = p.get(root(sid, actor) + "/investigation-map")
            assert graph.status_code == 200
            assert ("猫的胡须" in graph.text) == (actor in (A, B))
            assert "水汽在" not in graph.text and "被水珠冲掉" not in graph.text
            public = p.get(root(sid, actor) + "/recap/export?scope=public&format=json")
            assert public.status_code == 200 and "猫的胡须" not in public.text and "玻璃上画" not in public.text
            if actor in (A, B):
                ref, = comparison_sources(delivered, actor).values()
                assert (ref.source_kind, ref.source_id) == ("scene", scene)
    with seat(client, sid, A) as p:
        assert cite(p, delivered, A).status_code == 303
    assert SessionState.model_validate_json(state(client, sid).model_dump_json()).observation_citations


def test_no_clock_no_offer_skip_intervening_windows_and_cross_midnight(client: TestClient) -> None:
    fields = EditorForm(client.get(EXAMPLE).text).values
    sid = create(client, fields | {
        "keeper_name": "守夜人", "investigator_1_name": "店员", "financial_reference": "1920s",
        "campaign_era_review_confirmed": "true",
        "scene_1_moments": "1|16:40|桌面有一片叶子。\n1|16:43|叶子干了。\n2|00:00|窗格上多了半张脸。",
    })
    activate(client, sid)
    assert not moment_offers(state(client, sid))
    form = clock_form(client, sid) | {"time_position_confirmed": "true"}
    assert client.post(desk(sid) + "/world-time/initialize", data=form, follow_redirects=False).status_code == 303
    first = state(client, sid)
    assert moment_offers(first)[0].moment.description == "桌面有一片叶子。"
    _advance(client, sid, 20)
    for i in range(2):
        clock_event(client, sid, i, "留待后续核实。", skip=True)
    _advance(client, sid, 20)
    clock_event(client, sid, 2, "交班了。", skip=True)
    _advance(client, sid, 400)
    midnight = state(client, sid)
    offer, = moment_offers(midnight)
    assert offer.moment.starts.case_minute == 1440 and offer.clock.minute_of_day == 0
    data = packet(midnight, A, text=offer.moment.description, minute=1440) | {"scene_id": offer.scene_id}
    assert send(client, midnight, data).status_code == 303
    with seat(client, sid, A) as p:
        page = p.get(root(sid, A) + "/recap").text
        assert "窗格上多了半张脸" in page and "第 2 天 00:00" in page and "叶子" not in page
