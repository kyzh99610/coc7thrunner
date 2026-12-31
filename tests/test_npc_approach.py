from __future__ import annotations

from html import escape

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.scenario_form import draft_form_values, parse_draft
from coc_runner.domain.models import SessionState
from coc_runner.domain.npc_approach import approach_cues
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.main import create_app
from tests.helpers import story
from tests.test_authored_npc_investigation import payload, start
from tests.test_authored_npc_schedule import state
from tests.test_fog_harbor_npc_assist import LEDGER, MESSAGE
from tests.test_investigator_travel_request import view
from tests.test_keeper_npc_schedule import _advance
from tests.test_long_scenario_authoring import EditorForm
from tests.test_npc_briefing_investigation import SHIFT, shift_case
from tests.test_npc_clue_briefing import reply, show
from tests.test_npc_evidence_negotiation import DIAL, ZHOU, dial_case
from tests.test_npc_private_address import FIRST, SECOND, address, respond
from tests.test_personal_npc_attitude import _adjust


def _shown(client: TestClient) -> str:
    sid = shift_case(client)
    assert show(client, state(client, sid), MESSAGE) == 303
    assert not approach_cues(state(client, sid))
    assert reply(client, state(client, sid)) == 303
    return sid


def test_one_private_opening_after_confirmed_wait_is_not_permission_to_depart(client: TestClient) -> None:
    sid = _shown(client)
    keeper = f"/app/sessions/{sid}/keeper"
    _advance(client, sid, 14)
    early = state(client, sid)
    assert address(client, early, approach_plan_id=SHIFT) == 400
    page = client.get(keeper).text
    assert "还要等 1 个游戏分钟" in page and "data-npc-approach" not in page
    assert not early.npc_investigations and state(client, sid) == early
    _advance(client, sid, 1)
    edited = "我刚才只敢说一半，你看见交接簿上的红章了吗？"
    with TestClient(create_app(client.app.state.settings)) as resumed:
        ready = state(resumed, sid)
        cue, = approach_cues(ready)
        assert cue.ready and cue.listener_id == FIRST and cue.plan.plan_id == SHIFT
        proposed = cue.plan.approach.line
        page = resumed.get(keeper).text
        assert proposed in page and "data-npc-approach" in page and "单独对 宋溪 说" in page
        assert proposed not in view(resumed, sid, FIRST)
        for bad in ({"private_listener_id": SECOND}, {"private_listener_id": ""}, {"npc_id": ZHOU},
                    {"publish_to_witnesses": "true"}, {"kind": "promise"}, {"investigation_plan_id": SHIFT}):
            assert address(resumed, ready, approach_plan_id=SHIFT, **bad) == 400
        assert state(resumed, sid) == ready
        assert address(resumed, ready, approach_plan_id=SHIFT, text=edited) == 303
        assert address(resumed, ready, approach_plan_id=SHIFT) == 409
        saved = state(resumed, sid)
        assert not approach_cues(saved) and "data-npc-approach" not in resumed.get(keeper).text
        assert address(resumed, saved, approach_plan_id=SHIFT) == 400
        assert start(resumed, saved, -1).status_code == 400
        sent = saved.npc_conversations[-1]
        assert sent.text == edited and sent.approach_plan_id == SHIFT and sent.private_address
        assert not sent.investigation_plan_id and not saved.npc_investigations
        for i in range(1, 5):
            visible = view(resumed, sid, f"investigator-{i}")
            assert (edited in visible) is (i == 1)
            for secret in (SHIFT, proposed, "approach_plan_id", "personal_stance"):
                assert secret not in visible
        assert respond(resumed, saved, sent.record_id, SECOND) == 400
        assert respond(resumed, saved, sent.record_id) == 303
        assert reply(resumed, state(resumed, sid), clue_seen="false", kind="promise",
                     investigation_plan_id=SHIFT, text="我答应你，只对一下那一班的记录。") == 303
        assert start(resumed, state(resumed, sid), -1).status_code == 303
        assert state(resumed, sid).npc_investigations[-1].status == "pending"


def test_only_actual_contributors_with_personal_trust_after_last_required_piece(client: TestClient) -> None:
    sid = dial_case(client)
    assert show(client, state(client, sid), MESSAGE, npc=ZHOU) == 303
    assert reply(client, state(client, sid), npc_id=ZHOU) == 303
    _advance(client, sid, 25)
    assert not approach_cues(state(client, sid))
    trust = "愿意私下交底"
    assert _adjust(client, sid, ZHOU, stance=trust, investigator_id=SECOND) == 303
    assert show(client, state(client, sid), LEDGER, npc=ZHOU) == 303
    assert reply(client, state(client, sid), npc_id=ZHOU) == 303
    cue, = approach_cues(state(client, sid))
    assert cue.needs_stance and cue.listener_id == FIRST and cue.waiting_minutes == 10
    legacy = state(client, sid).model_dump(mode="json")
    legacy["timeline"][-1].pop("recorded_world_time")
    assert approach_cues(SessionState.model_validate(legacy)) == [cue]
    _advance(client, sid, 10)
    current = state(client, sid)
    cue, = approach_cues(current)
    assert not cue.ready and not cue.waiting_minutes
    for actor in (FIRST, SECOND):
        assert address(client, current, npc_id=ZHOU, approach_plan_id=DIAL, private_listener_id=actor) == 400
    assert _adjust(client, sid, ZHOU, stance=trust) == 303
    ready = state(client, sid)
    assert approach_cues(ready)[0].ready
    assert address(client, ready, npc_id=ZHOU, approach_plan_id=DIAL) == 303
    assert _adjust(client, sid, ZHOU, stance="又有些迟疑") == 303
    saved = state(client, sid)
    assert SessionState.model_validate_json(saved.model_dump_json()) == saved
    assert not approach_cues(saved)
    invalid = saved.model_dump(mode="json")
    events = invalid["timeline"]
    invite = next(i for i, e in enumerate(events) if e["event_id"] == saved.npc_conversations[-1].source_event_id)
    events.insert(invite - 1, events.pop(invite))
    with pytest.raises(ValidationError, match="主动搭话"):
        SessionState.model_validate(invalid)


def test_repeat_showing_does_not_defer_and_corrupt_receipts_cannot_restore(client: TestClient) -> None:
    sid = _shown(client)
    _advance(client, sid, 12)
    assert show(client, state(client, sid), MESSAGE) == 303
    assert reply(client, state(client, sid)) == 303
    assert approach_cues(state(client, sid))[0].waiting_minutes == 3
    _advance(client, sid, 3)
    assert address(client, state(client, sid), approach_plan_id=SHIFT) == 303
    saved = state(client, sid)
    for defect in ("early", "missing", "ordinary", "demoted", "quote"):
        broken = saved.model_dump(mode="json")
        event = broken["timeline"][-1]
        if defect == "early":
            event["recorded_world_time"]["minute_of_day"] -= 1
        elif defect == "missing":
            broken["npc_conversations"].pop()
        elif defect == "ordinary":
            broken["npc_conversations"][-1].pop("approach_plan_id")
        elif defect == "demoted":
            broken["npc_conversations"][-1].pop("approach_plan_id")
            broken["npc_conversations"][-1].pop("private_address")
        else:
            event["text"] = "未曾说过的话"
        with pytest.raises(ValidationError, match="单独交谈|主动搭话"):
            SessionState.model_validate(broken)


def test_author_preserves_private_opening_and_zero_wait_but_not_half_rules(client: TestClient) -> None:
    data = payload()
    line = "私下谈谈？</textarea><script>alert(1)</script>"
    data["npc_investigation_plans"][1].update(
        requires_witnessed_promise=True, briefing_clue=1,
        approach={"line": line, "wait_minutes": 0, "personal_stance": "愿意帮忙"},
    )
    authored = ScenarioAuthoringDraft.model_validate(data)
    compiled = authored.compile("b" * 32)
    assert compiled.npc_investigation_plans[1].approach == authored.npc_investigation_plans[1].approach
    assert export_authored_draft(compiled) == authored
    page = client.post("/app/scenarios/import", files={
        "scenario_file": ("clerk.json", authored.model_dump_json().encode(), "application/json"),
    })
    assert page.status_code == 200 and line not in page.text and escape(line) in page.text
    values = EditorForm(page.text).values
    assert parse_draft(values) == authored
    assert client.post("/app/scenarios/workcopies/save", data=story(values)).status_code == 200
    raw = draft_form_values(authored)
    assert parse_draft(raw) == authored
    for field, value in (("approach_line", ""), ("approach_wait_minutes", ""), ("approach_wait_minutes", "10081"),
                         ("briefing_clue", ""), ("requires_witnessed_promise", "")):
        with pytest.raises(ValueError, match="他要主动来找玩家|托人查访"):
            parse_draft(raw | {f"search_8_{field}": value})
