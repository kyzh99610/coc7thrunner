from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.main import create_app
from tests.test_authored_npc_investigation import payload, prepared_path, start
from tests.test_authored_npc_schedule import clock, state
from tests.test_fog_harbor_multi_investigator_round import _create_session, _start
from tests.test_fog_harbor_npc_assist import INN, LEDGER, MESSAGE, _move_party, _read_evidence
from tests.test_investigator_travel_request import view
from tests.test_keeper_npc_investigation import _fix_roll, _post, _start as improvise
from tests.test_keeper_npc_schedule import _advance
from tests.test_long_scenario_authoring import EditorForm
from tests.test_npc_clue_briefing import ALAN, SHEN, meet, reply, show


SHIFT = "fog_harbor.search.alan_shift"


def shift_case(client: TestClient) -> str:
    sid, keeper, actors = _create_session(client, "宋溪", "徐翎", "宁乔", "杜青")
    _start(client, sid, keeper)
    _move_party(client, sid, keeper, INN)
    _read_evidence(client, sid, keeper, actors[0], MESSAGE, "我想看看柜台留下的短信。")
    meet(client, sid)
    assert clock(client, sid).status_code == 201
    return sid


def test_editor_preserves_prerequisite_separately_from_reward(client: TestClient) -> None:
    data = payload()
    data["npc_investigation_plans"][1]["briefing_clue"] = 1
    authored = ScenarioAuthoringDraft.model_validate(data)
    compiled = authored.compile("b" * 32)
    spec = compiled.npc_investigation_plans[1]
    assert not spec.clue_id and spec.required_briefing_clue_id == compiled.clues[0].clue_id
    assert export_authored_draft(compiled) == authored
    fields = draft_form_values(authored)
    assert parse_draft(fields) == authored
    loaded = client.post("/app/scenarios/import", files={
        "scenario_file": ("shift.json", authored.model_dump_json().encode(), "application/json"),
    })
    assert loaded.status_code == 200 and "出发前须向此人出示" in loaded.text
    rendered = EditorForm(loaded.text).values
    assert parse_draft(rendered) == authored
    assert "当面出示「" in client.post("/app/scenarios/preview", data=rendered).text
    assert client.post("/app/scenarios/workcopies/save", data=rendered).status_code == 200
    for invalid in ["9", "x"]:
        failed = client.post("/app/scenarios/preview", data=rendered | {"search_8_briefing_clue": invalid})
        assert failed.status_code == 400 and "当面出示" in failed.text


def test_a_promise_or_showing_someone_else_does_not_qualify(client: TestClient) -> None:
    sid = shift_case(client)
    meet(client, sid, SHEN)
    assert show(client, state(client, sid), MESSAGE, npc=SHEN) == 303
    assert reply(client, state(client, sid), npc_id=SHEN) == 303
    assert show(client, state(client, sid), MESSAGE) == 303
    assert reply(client, state(client, sid), kind="promise", investigation_plan_id=SHIFT, clue_seen="false") == 303
    current = state(client, sid)
    keeper = f"/app/sessions/{sid}/keeper"
    page = client.get(keeper).text
    assert "等待当面出示材料" in page and prepared_path(current, -1) not in page
    assert start(client, current, -1).status_code == 400
    assert improvise(client, current, npc_id=ALAN, clue_id=LEDGER).status_code == 400
    assert state(client, sid) == current
    assert show(client, current, MESSAGE) == 303
    assert reply(client, state(client, sid)) == 303
    assert start(client, state(client, sid), -1).status_code == 303


@pytest.mark.parametrize("success", [True, False])
def test_inn_shift_after_private_briefing_requires_consent_roll_and_report(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, success: bool,
) -> None:
    calls = _fix_roll(monkeypatch, total_at_most=30 if success else None)
    sid = shift_case(client)
    assert show(client, state(client, sid), MESSAGE) == 303
    assert reply(client, state(client, sid)) == 303
    seen = state(client, sid)
    assert start(client, seen, -1).status_code == 400
    assert state(client, sid) == seen
    assert show(client, seen, MESSAGE, npc="", private_action="true") == 303
    assert reply(client, state(client, sid), kind="promise", investigation_plan_id=SHIFT,
                 text="我只查交接时间。", clue_seen="false") == 303
    with TestClient(create_app(client.app.state.settings)) as resumed:
        ready = state(resumed, sid)
        page = resumed.get(f"/app/sessions/{sid}/keeper").text
        assert "已看过材料 · 核对当面问答" in page and prepared_path(ready, -1) in page
        assert not ready.npc_investigations and calls == []
        assert start(resumed, ready, -1).status_code == 303
        assert start(resumed, ready, -1).status_code == 409
        saved = state(resumed, sid)
        assert _post(resumed, saved, "roll").status_code == 400
        assert calls == []
        for broken in ("missing", "late", "different"):
            bad = saved.model_dump(mode="json")
            timeline = bad["timeline"]
            if broken == "missing":
                timeline.pop()
            elif broken == "late":
                timeline.insert(0, timeline.pop())
            else:
                timeline[-1]["structured_payload"]["briefing_record_id"] = saved.npc_conversations[-1].record_id
            with pytest.raises(ValidationError, match="出示"):
                SessionState.model_validate(bad)
        _advance(resumed, sid, minutes=15)
        assert _post(resumed, state(resumed, sid), "roll").status_code == 303
        rolled = state(resumed, sid)
        assert calls == [55] and rolled.npc_investigations[0].succeeded is success
        assert rolled.scenario == ready.scenario
        fields = {"delivery": "in_person", "recipient__investigator-1": "true",
                  "narration": "纸背压着第二道印。" if success else "原册就在抽屉底下，你们可以自己找。"}
        if not success:
            assert _post(resumed, rolled, "report", share_linked_clue="true", **fields).status_code == 400
        assert _post(resumed, rolled, "report", share_linked_clue=str(success).lower(), **fields).status_code == 303
        received = view(resumed, sid, "investigator-1")
        assert fields["narration"] in received and ("第三夜账册缺页" in received) is success
        outsider = view(resumed, sid, "investigator-2")
        for private in [SHIFT, "阿岚比对换班签条", fields["narration"], "我只查交接时间。", "briefing_record_id"]:
            assert private not in outsider
