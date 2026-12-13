from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.application import npc_investigation
from coc_runner.application.check_prompt_workflow import pending_check_prompts
from coc_runner.config import Settings
from coc_runner.domain.companion_care import CompanionRestRule
from coc_runner.domain.companion_check import companion_candidates
from coc_runner.domain.dice import roll_d100
from coc_runner.domain.models import InvestigatorCompanionReliefRequest, InvestigatorSkillCheckRequest, SessionState
from coc_runner.domain.scenario_workcopy import ScenarioWorkCopy
from coc_runner.main import create_app
from tests.test_authored_ending_exclusions import submit_choice
from tests.test_authored_npc_continuity import finish, follow_up, recall
from tests.test_keeper_npc_investigation import _advance, _introduce, _post, _start, clock, setup, state
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_keeper_supervised_opposed_check import _declare_action
from tests.test_keeper_timed_plot import create, draft, form_payload
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client

ACTOR = "investigator-1"
PRIVATE = "私密裁定：最后一夜仍然留在原岗位。"


def _keeper(sid: str) -> str:
    return f"/app/sessions/{sid}/keeper"


def _fields(s: SessionState) -> dict[str, Any]:
    return {"operator_id": s.keeper_id, "expected_state_version": s.state_version, "confirmed": "true"}


def _rule(c: TestClient, sid: str, rule: str, **extra: Any) -> Response:
    return c.post(_keeper(sid) + "/npc-investigation/rest-rule",
                  data=_fields(state(c, sid)) | {"rule": rule} | extra, follow_redirects=False)


def _decide(c: TestClient, s: SessionState, choice: str, **extra: Any) -> Response:
    npc, = s.companion_care.conditions
    fields = _fields(s) | {"choice": choice, "npc_id": npc}
    if pending := s.companion_care.conditions[npc].pending:
        fields["evidence_id"] = pending.evidence_id
    return c.post(_keeper(s.session_id) + "/npc-investigation/care", data=fields | extra, follow_redirects=False)


def _prepare(c: TestClient, rule: str = "two_marks", count: int = 3) -> str:
    sid = setup(c, count)
    _introduce(c, sid)
    assert clock(c, sid).status_code == 201
    assert _rule(c, sid, rule).status_code == 303
    return sid


def _attempt(
    c: TestClient, sid: str, total: int, *, actor: str = ACTOR, mode: str = "delegate", score: int = 45,
) -> SessionState:
    source = submit_choice(c, sid, actor, "在纸张背面找邮戳，暂时不告诉其他人。")
    current = state(c, sid)
    npc = current.scenario.npcs[0].npc_id
    form = {"operator_id": current.keeper_id, "target_actor_id": actor, "source_player_action_id": source,
            "check_selection": "skill:侦查", "difficulty": "hard", "expected_state_version": current.state_version}
    if mode == "relief":
        form.update(relief_npc_id=npc, relief_value=score, relief_confirmed="true")
    else:
        form.update(companion_npc_id=npc, companion_value=score, companion_confirmed="true", allow_delegation="true")
    assert c.post(_keeper(sid) + "/check-prompts", data=form, follow_redirects=False).status_code == 303
    current = state(c, sid)
    prompt, = pending_check_prompts(current)
    svc = c.app.state.session_service
    totals = {"together": [12, total], "delegate": [total], "relief": [83, total]}[mode]
    svc.dice_execution_backend = backend = RecordingDiceBackend(*totals)
    result = svc.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id=actor, expected_state_version=current.state_version, source_player_action_id=source,
        skill_name="侦查", check_prompt_action_id=prompt.action_id, companion_choice=None if mode == "relief" else mode,
    ))
    if mode == "together":
        assert result.success
    if mode == "relief":
        svc.perform_companion_relief(sid, InvestigatorCompanionReliefRequest(
            actor_id=actor, confirmed=True, expected_state_version=result.state_version,
            rule_check_receipt_action_id=result.authoritative_action.action_id,
        ))
    assert len(backend.requests) == len(totals)
    return state(c, sid)


@pytest.mark.parametrize("rule", list(CompanionRestRule))
def test_authored_suggestion_round_trips_but_never_activates_itself(client: TestClient, rule: CompanionRestRule) -> None:
    source = draft().model_copy(update={"suggested_companion_rest": rule})
    values = draft_form_values(source)
    assert ScenarioWorkCopy(fields=values).fields["suggested_companion_rest"] == rule.value
    assert parse_draft(values) == source
    client.get("/app/scenarios/new")
    sid = create(client, form_payload() | values)
    keeper = _keeper(sid)
    client.get(keeper)
    s = state(client, sid)
    assert s.companion_care is None and "companion_care" not in s.model_dump(mode="json")
    assert client.get(keeper + "/module/export").json() == source.model_dump(mode="json")
    assert client.post(keeper + "/lifecycle", data={"operator_id": s.keeper_id, "expected_state_version": s.state_version,
                       "target_status": "active"}, follow_redirects=False).status_code == 303
    assert _rule(client, sid, rule).status_code == 400
    assert clock(client, sid).status_code == 201
    assert f'value="{rule.value}" selected' in client.get(keeper).text
    assert state(client, sid).companion_care is None
    with pytest.raises(ValidationError):
        ScenarioWorkCopy(fields={"suggested_companion_rest": "invented"})
    for invalid in ({"confirmed": "false"}, {"rule": "invalid"}, {"confirmed": ["true", "true"]}, {"minutes": 1}):
        response = client.post(keeper + "/npc-investigation/rest-rule",
                               data=_fields(state(client, sid)) | {"rule": rule.value} | invalid)
        assert response.status_code in (400, 422)
    assert state(client, sid).companion_care is None


@pytest.mark.parametrize("rule", list(CompanionRestRule))
def test_per_companion_not_per_player_exact_expiry_and_no_automatic_reveal(
    client: TestClient, rule: CompanionRestRule,
) -> None:
    sid = _prepare(client, rule, 4)
    for i, mode in enumerate(("together", "delegate", "relief")[:rule.threshold]):
        before = _attempt(client, sid, 96 + i, mode=mode, actor=f"investigator-{i + 1}")
        npc = before.scenario.npcs[0].npc_id
        record = before.companion_care.conditions[npc]
        assert record.pending.source == mode and record.pending.total == 96 + i and record.marks == i
        assert record.pending.evidence_id == before.authoritative_actions[-1].action_id
        page = client.get(_keeper(sid)).text
        assert "核对伤势与休息" in page
        if i + 1 == rule.threshold:
            assert "再记一次就要休息" in page and "预计 第 6 日 01:30 恢复" in page
        else:
            assert f"记伤后为 {i + 1}/{rule.threshold}，无需休息" in page
        assert _start(client, before).status_code == 400
        assert _decide(client, before, "mark").status_code == 303
        after = state(client, sid)
        assert after.authoritative_actions == before.authoritative_actions
        assert after.character_states == before.character_states and after.canonical_state == before.canonical_state
        assert after.timeline[-1].visibility_scope.value == "kp_only"
        assert after.companion_care.conditions[npc].marks == (i + 1) % rule.threshold
        assert _decide(client, before, "mark").status_code == 409
        assert _rule(client, sid, "off").status_code == 409
    source = _declare_action(client, sid, actor_id="investigator-4")
    s = state(client, sid)
    assert s.companion_care.conditions[npc].remaining(0) == 120
    assert "第 6 日 01:30" in client.get(_keeper(sid)).text
    assert _start(client, s).status_code == 400
    _advance(client, sid, minutes=119)
    s = state(client, sid)
    action = next(a for a in s.authoritative_actions if a.action_id == source)
    assert not companion_candidates(s, action)
    assert "还剩 1 分钟" in client.get(_keeper(sid)).text
    _advance(client, sid, minutes=1)
    s = state(client, sid)
    assert npc in companion_candidates(s, action)
    assert "休息已结束" in client.get(_keeper(sid)).text
    assert _start(client, s).status_code == 303


def test_use_actual_fumble_grade_and_allow_only_explicit_scoped_rulings(client: TestClient) -> None:
    sid = _prepare(client)
    assert not _attempt(client, sid, 97, score=60).companion_care.conditions
    s = _attempt(client, sid, 100, actor="investigator-2")
    for change in ({"evidence_id": "false"}, {"npc_id": "false"}, {"choice": "mark"}, {"confirmed": "false"},
                   {"remaining": 0}, {"operator_id": ACTOR}, {"choice": "waive"}, {"choice": "clear"}):
        assert _decide(client, s, **({"choice": "rest"} | change)).status_code in (400, 403, 409, 422)
    assert state(client, sid) == s
    assert _decide(client, s, "waive", reason=PRIVATE).status_code == 303
    final = state(client, sid)
    assert not final.companion_care.conditions[s.scenario.npcs[0].npc_id].unavailable(0)
    assert PRIVATE in final.timeline[-1].text
    assert _rule(client, sid, "off").status_code == 303
    assert _attempt(client, sid, 100, actor="investigator-3").companion_care is None
    assert _rule(client, sid, "two_marks").status_code == 303
    assert not state(client, sid).companion_care.conditions


def test_independent_investigation_cannot_bypass_rest_or_repeat_roll(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid = _prepare(client)
    assert _start(client, state(client, sid), dice_modifier=0).status_code == 303
    _advance(client, sid, minutes=30)
    roll = next(r for i in range(2000) if (r := roll_d100(60, seed=i)).total == 100)
    monkeypatch.setattr(npc_investigation, "roll_d100", lambda *a, **k: roll)
    assert _post(client, state(client, sid), "roll").status_code == 303
    s = state(client, sid)
    task, = s.npc_investigations
    mishap = s.companion_care.conditions[task.npc_id].pending
    assert mishap.evidence_id == task.task_id and mishap.source == "independent"
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = sorted(pool.map(lambda _: _decide(client, s, "rest").status_code, range(2)))
    assert codes == [303, 409]
    resting = state(client, sid)
    assert resting.companion_care.conditions[task.npc_id].rest_until == 150
    assert _post(client, resting, "roll").status_code == 400
    assert _post(client, resting, "report", delivery="in_person", narration="没能查清时间。",
                 **{"recipient__investigator-1": "true"}).status_code == 400
    assert _decide(client, resting, "clear").status_code == 400
    assert _decide(client, resting, "clear", reason="核对后确认改判。").status_code == 303
    assert _start(client, state(client, sid)).status_code == 303


def test_resume_preserves_private_pending_and_returning_npc_rest(tmp_path: Path) -> None:
    settings = Settings(db_url=f"sqlite:///{(tmp_path / 'care.sqlite').as_posix()}", local_llm_enabled=False)
    with TestClient(create_app(settings)) as client:
        sid = _prepare(client, "three_marks_direct_100")
        s = _attempt(client, sid, 100, mode="relief")
    with TestClient(create_app(settings)) as keeper:
        npc = s.scenario.npcs[0].npc_id
        pending = s.companion_care.conditions[npc].pending
        base = f"/app/sessions/{sid}"
        assert state(keeper, sid).companion_care == s.companion_care
        with _network_client(keeper.app) as other:
            other.headers.update({"origin": LOCAL_ORIGIN})
            other.get(base + "/join")
            assert other.post(base + "/join", data={"code": keeper.app.state.session_role_access.code_for(
                sid, "investigator-2")}, follow_redirects=False).status_code == 303
            assert _decide(other, s, "rest").status_code == 403
            assert _decide(keeper, s, "rest", reason=PRIVATE).status_code == 303
            page = other.get(base + "/investigator/investigator-2")
            assert page.status_code == 200
            assert all(term not in page.text for term in (
                PRIVATE, "keeper-companion-care", pending.evidence_id, "companion_care", "纸张背面", "老陈 100",
            ))
        assert keeper.post(f"/sessions/{sid}/keeper/narration", json={
            "operator_id": s.keeper_id, "expected_state_version": state(keeper, sid).state_version,
            "source_player_action_ids": [s.authoritative_actions[-1].structured_action["source_player_action_id"]],
            "visibility_scope": "investigator_private", "recipient_actor_id": ACTOR,
            "narration_text": "邮戳模糊不清，明早还可以核对邮局存根。", "narration_confirmed": True,
        }).status_code == 201
        _advance(keeper, sid, minutes=30)
        finish(keeper, sid)
        child = follow_up(keeper, sid)
        assert recall(keeper, child, npc, sid).status_code == 200
        assert state(keeper, child).companion_care.conditions[npc].remaining(30) == 90
        assert "还剩 1 小时 30 分钟" in keeper.get(_keeper(child)).text
    with TestClient(create_app(settings)) as reopened:
        _advance(reopened, child, minutes=90)
        assert "休息已结束" in reopened.get(_keeper(child)).text
        assert state(reopened, sid).companion_care.conditions[npc].remaining(30) == 90
