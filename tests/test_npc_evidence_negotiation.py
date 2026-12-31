from __future__ import annotations

from html import escape

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.scenario_form import draft_form_values, parse_draft
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.main import create_app
from tests.helpers import story
from tests.test_authored_npc_investigation import payload, prepared_path, start
from tests.test_authored_npc_schedule import clock, state
from tests.test_fog_harbor_multi_investigator_round import _create_session, _start
from tests.test_fog_harbor_npc_assist import INN, LEDGER, MECHANISM, MESSAGE, _move_party, _read_evidence
from tests.test_fog_harbor_opening_routes import FOOTPRINTS
from tests.test_investigator_travel_request import view
from tests.test_keeper_npc_investigation import _fix_roll, _post
from tests.test_keeper_npc_schedule import _advance
from tests.test_long_scenario_authoring import EditorForm
from tests.test_npc_clue_briefing import ALAN, meet, reply, show

ZHOU = "npc.fog_harbor.zhou"
DIAL = "fog_harbor.search.zhou_dial"
ANSWER = "等你们把灯拿来，我就帮忙对旧刻度。"


def dial_case(client: TestClient, *, footprints: bool = False) -> str:
    sid, keeper, actors = _create_session(client, "施音", "林莘", "明远", "戴青")
    _start(client, sid, keeper)
    if footprints:
        _read_evidence(client, sid, keeper, actors[1], FOOTPRINTS, "我到码头辨认鞋印。")
    _move_party(client, sid, keeper, INN)
    _read_evidence(client, sid, keeper, actors[0], MESSAGE, "我从柜台取下短信。")
    _read_evidence(client, sid, keeper, actors[0], LEDGER, "我们一起仔细比对账册。")
    _move_party(client, sid, keeper, MECHANISM)
    meet(client, sid, ZHOU)
    assert clock(client, sid).status_code == 201
    return sid


def _hint(client: TestClient, sid: str) -> str:
    return client.get(f"/app/sessions/{sid}/keeper").text.split("data-briefing-hint>", 1)[1].split("</aside>", 1)[0]


@pytest.mark.parametrize("together", [True, False])
def test_two_ways_to_convince_zhou_survive_restart_and_require_real_proof(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, together: bool,
) -> None:
    sid = dial_case(client, footprints=not together)
    calls = _fix_roll(monkeypatch, total_at_most=60)
    current = state(client, sid)
    index = next(i for i, row in enumerate(current.scenario.npc_investigation_plans) if row.plan_id == DIAL)
    plan = current.scenario.npc_investigation_plans[index]
    keeper = f"/app/sessions/{sid}/keeper"
    if together:
        assert show(client, current, LEDGER, npc=ZHOU, comparison_clue_2=MESSAGE, show_comparisons="true") == 303
        assert plan.ready_reply in _hint(client, sid)
        assert reply(client, state(client, sid), npc_id=ZHOU, text=ANSWER, kind="promise", investigation_plan_id=DIAL) == 303
    else:
        meet(client, sid, ALAN)
        assert show(client, state(client, sid), LEDGER) == 303
        assert reply(client, state(client, sid)) == 303
        assert show(client, state(client, sid), MESSAGE, npc=ZHOU) == 303
        hint = _hint(client, sid)
        assert plan.guarded_reply in hint and plan.ready_reply not in hint
        assert "看过的话，还差：" in hint and "半串潮湿脚印" in hint and "第三夜账册缺页" in hint
        assert reply(client, state(client, sid), npc_id=ZHOU, text=ANSWER, kind="promise", investigation_plan_id=DIAL) == 303
        half = state(client, sid)
        assert prepared_path(half, index) not in client.get(keeper).text
        assert start(client, half, index).status_code == 400
        assert state(client, sid) == half
        assert show(client, half, FOOTPRINTS, npc=ZHOU, actor="investigator-2") == 303
        assert plan.ready_reply in _hint(client, sid) and plan.guarded_reply not in _hint(client, sid)
        assert reply(client, state(client, sid), npc_id=ZHOU, text="好，我认得这个花纹。") == 303
    with TestClient(create_app(client.app.state.settings)) as resumed:
        ready = state(resumed, sid)
        assert not ready.npc_investigations and not calls
        assert prepared_path(ready, index) in resumed.get(keeper).text
        assert start(resumed, ready, index).status_code == 303
        assert start(resumed, ready, index).status_code == 409
        saved = state(resumed, sid)
        ids = [row.record_id for row in saved.npc_conversations if row.npc_id == ZHOU]
        departure = saved.timeline[-1].structured_payload
        if together:
            assert departure["briefing_record_id"] == ids[0] and "briefing_record_ids" not in departure
        else:
            assert departure["briefing_record_ids"] == ids and "briefing_record_id" not in departure
            for corrupt in [ids[:1], ids[::-1], [ids[0], saved.npc_conversations[0].record_id]]:
                broken = saved.model_dump(mode="json")
                broken["timeline"][-1]["structured_payload"]["briefing_record_ids"] = corrupt
                with pytest.raises(ValidationError, match="出示"):
                    SessionState.model_validate(broken)
        _advance(resumed, sid, minutes=10)
        assert _post(resumed, state(resumed, sid), "roll").status_code == 303
        assert calls == [60]
        assert _post(resumed, state(resumed, sid), "report", share_linked_clue="true", delivery="in_person",
                     narration="我认得盘上新换的铜销。", **{"recipient__investigator-1": "true"}).status_code == 303
        for actor in range(1, 5):
            output = view(resumed, sid, f"investigator-{actor}")
            for private in (DIAL, plan.title, plan.ready_reply, plan.guarded_reply, "briefing_record_ids", "briefing_routes"):
                assert private not in output
            assert (ANSWER in output) is (actor == 1)
            assert ("钟锤下的退潮刻度" in output) is (actor == 1)


def test_author_can_save_alternative_evidence_and_private_dialogue(client: TestClient) -> None:
    data = payload()
    for key in (2, 3, 4):
        data["clues"].append(dict(data["clues"][0], key=key, title=f"凭条 {key}"))
    line = "收据有第二联。<img src=x onerror=alert(1)>"
    data["npc_investigation_plans"][1].update(
        briefing_clue=1, briefing_routes=[[2, 3], [4]], guarded_reply="得有别的凭据。", ready_reply=line,
    )
    authored = ScenarioAuthoringDraft.model_validate(data)
    compiled = authored.compile("b" * 32)
    ids = [item.clue_id for item in compiled.clues]
    assert compiled.npc_investigation_plans[1].briefing_paths == ((ids[0], ids[1], ids[2]), (ids[0], ids[3]))
    assert export_authored_draft(compiled) == authored
    imported = client.post("/app/scenarios/import", files={
        "scenario_file": ("clerk.json", authored.model_dump_json().encode(), "application/json"),
    })
    assert imported.status_code == 200 and line not in imported.text
    values = EditorForm(imported.text).values
    assert parse_draft(values) == authored
    assert client.post("/app/scenarios/workcopies/save", data=story(values)).status_code == 200
    page = client.post("/app/scenarios/preview", data=story(values))
    assert page.status_code == 200 and escape(line) in page.text and line not in page.text
    raw = draft_form_values(authored)
    assert parse_draft(raw | {"search_8_briefing_routes": "2、3；4"}) == authored
    for routes in ("1,2", "2;2,3", "3,3", "2;2", "2;;4", "99"):
        with pytest.raises(ValueError):
            parse_draft(raw | {"search_8_briefing_routes": routes})
    for invalid in ({"search_8_guarded_reply": ""}, {"search_8_briefing_clue": "", "search_8_briefing_routes": ""}):
        with pytest.raises(ValueError, match="材料够和不够时他怎么说"):
            parse_draft(raw | invalid)
