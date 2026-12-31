from __future__ import annotations

import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.web_investigator_next_action import render_active_investigator_next_action
from coc_runner.domain.models import (
    InvestigatorCombinedSkillCheckRequest,
    InvestigatorPromptedOpposedCheckRequest,
    KeeperNarrationRequest,
    KeeperParticipantAttendanceRequest,
    KPDraftRequest,
    PlayerActionRequest,
)
from coc_runner.main import create_app
from tests.helpers import can_act, part
from tests.test_keeper_ordinary_check_difficulty import _setup, _roll
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_keeper_supervised_opposed_check import (
    RecordingOpposedDiceBackend,
    _request_prompt as _opposed_prompt,
)
from tests.test_keeper_supervised_player_turn import _session, _start_session
from tests.test_parallel_investigator_prompt_forms import _form, _submit
from tests.test_supervised_combined_skill_check_prompt_workflow import (
    _declare_action,
    _request_prompt as _combined_prompt,
)
from tests.test_supervised_pushed_check_workflow import (
    _authorization, _create_active_session, _decide_push, _execute_push,
    _record_failed_skill_check, _request_push, _use_rolls,
)
from tests.test_supervised_san_check_workflow import (
    _request_san_check, _perform_prompt, _use_fixed_san_roll,
)


def _page(client: TestClient, sid: str, actor: str = "investigator-1") -> str:
    before = _session(client, sid).model_dump_json()
    response = client.get(f"/app/sessions/{sid}/investigator/{actor}")
    assert response.status_code == 200
    for target in re.findall(r'href="#([^"]+)"', response.text):
        assert response.text.count(f'id="{target}"') == 1, target
    assert _session(client, sid).model_dump_json() == before
    return response.text


@pytest.mark.parametrize("party_size", [1, 2, 3, 4])
def test_a_submitted_action_waits_for_its_author_only(client: TestClient, party_size: int) -> None:
    sid = _start_session(client, participant_count=party_size)
    assert _submit(client, sid, "investigator-1", _form(client, sid, "investigator-1")).status_code == 303
    mine = _page(client, sid)
    assert not can_act(mine) and "主持人收到你的行动了" in part(mine, "investigator-turn-status")
    for index in range(2, party_size + 1):
        assert can_act(_page(client, sid, f"investigator-{index}"))
    session = _session(client, sid)
    source = session.authoritative_actions[-1].action_id
    client.app.state.session_service.record_keeper_narration(sid, KeeperNarrationRequest(
        operator_id=session.keeper_id, expected_state_version=session.state_version,
        narration_text="主持人确认这次调查结果，现在可以继续。", visibility_scope="public",
        source_player_action_ids=[source], narration_confirmed=True,
    ))
    assert can_act(_page(client, sid))


def test_a_requested_roll_is_offered_until_it_is_made_and_survives_restart(client: TestClient) -> None:
    sid, source, service, backend, prompt = _setup(client, total=20)
    before = _session(client, sid).model_dump_json()
    asked = part(_page(client, sid), "investigator-requested")
    assert "轮到你掷骰" in asked
    peer = _page(client, sid, "investigator-2")
    assert can_act(peer) and not part(peer, "investigator-requested")
    assert not backend.requests
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert part(_page(resumed, sid), "investigator-requested") == asked
        assert _session(resumed, sid).model_dump_json() == before
    _roll(client, sid, source, service, prompt)
    rolled = _page(client, sid)
    assert not part(rolled, "investigator-requested") and not can_act(rolled)
    assert "主持人收到你的行动了" in part(rolled, "investigator-turn-status")
    assert len(backend.requests) == 1


@pytest.mark.parametrize("kind,anchor", [("combined", "investigator-combined-check"), ("opposed", "investigator-opposed-check")])
def test_special_checks_are_offered_only_to_the_asked_player(client: TestClient, kind: str, anchor: str) -> None:
    sid = _start_session(client)
    source = _declare_action(client, sid)
    prompt = (_combined_prompt if kind == "combined" else _opposed_prompt)(client, sid, source).authoritative_action
    assert part(_page(client, sid), anchor)
    peer = _page(client, sid, "investigator-2")
    assert can_act(peer) and not part(peer, anchor)
    service = client.app.state.session_service
    version = _session(client, sid).state_version
    if kind == "combined":
        service.dice_execution_backend = RecordingDiceBackend(20)
        service.perform_investigator_combined_skill_check(sid, InvestigatorCombinedSkillCheckRequest(
            actor_id="investigator-1", combined_skill_prompt_action_id=prompt.action_id,
            expected_state_version=version,
        ))
    else:
        service.dice_execution_backend = RecordingOpposedDiceBackend((20, 50))
        service.perform_investigator_prompted_opposed_check(sid, InvestigatorPromptedOpposedCheckRequest(
            actor_id="investigator-1", opposed_check_prompt_action_id=prompt.action_id,
            expected_state_version=version,
        ))
    rolled = _page(client, sid)
    assert not part(rolled, anchor) and "主持人收到你的行动了" in part(rolled, "investigator-turn-status")


def test_a_private_sanity_roll_never_reaches_the_other_player(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid = _start_session(client)
    before = _session(client, sid)
    prompt = _request_san_check(client, sid, before.keeper_id, "investigator-1", source_label="仅一号知道的地下回声")
    assert "地下回声" in part(_page(client, sid), "investigator-sanity-check")
    peer = _page(client, sid, "investigator-2")
    assert "地下回声" not in peer and can_act(peer)
    _use_fixed_san_roll(client, monkeypatch, total=20, loss=0)
    assert _perform_prompt(client, sid, "investigator-1", prompt).status_code == 303
    rolled = _page(client, sid)
    assert not part(rolled, "investigator-sanity-check") and can_act(rolled)


def test_a_pushed_roll_is_offered_only_after_the_keeper_agrees(client: TestClient) -> None:
    sid, keeper, actors = _create_active_session(client)
    calls = _use_rolls(client, [85, 20])
    receipt = _record_failed_skill_check(client, sid, actors[0])
    request = _request_push(client, sid, actors[0], receipt)
    execute = "/push-check-authorizations/"
    assert execute not in _page(client, sid, actors[0]) and execute not in _page(client, sid, actors[1])
    assert _decide_push(client, sid, keeper, request).status_code == 303
    assert execute in _page(client, sid, actors[0]) and execute not in _page(client, sid, actors[1])
    assert len(calls) == 1
    assert _execute_push(client, sid, actors[0], _authorization(client, sid, request)).status_code == 303
    assert execute not in _page(client, sid, actors[0])
    assert len(calls) == 2


def test_a_draft_being_reviewed_never_invites_a_second_action(client: TestClient) -> None:
    sid = _start_session(client)
    source = _declare_action(client, sid)
    service = client.app.state.session_service
    session = _session(client, sid)
    service.submit_kp_draft(sid, KPDraftRequest(
        draft_text="仅用于隔离测试的待审结果。", expected_state_version=session.state_version,
        structured_action={"type": "generic_supervised_outcome", "source_player_action_ids": [source]},
    ))
    page = _page(client, sid)
    assert "主持人正在写结果" in part(page, "investigator-turn-status")
    assert not can_act(page) and "仅用于隔离测试的待审结果" not in page


@pytest.mark.parametrize("view,title,anchor", [
    ({"own_character_state": {"is_unconscious": True}}, "你现在动不了", None),
    ({"own_character_state": {"is_dying": True}}, "你现在动不了", None),
    ({"own_character_state": {"death_confirmed": True}}, "你现在动不了", None),
    ({"own_character_state": {"sanity_condition": {"phase": "bout"}}}, "疯狂发作中", "investigator-sanity"),
])
def test_what_holds_a_player_up_is_named_with_a_way_there(view: dict[str, Any], title: str, anchor: str | None) -> None:
    card = render_active_investigator_next_action(viewer_id="me", view=view | {"session_status": "active"})
    assert f"<h2>{title}</h2>" in card
    assert re.findall(r'href="#([^"]+)"', card) == ([anchor] if anchor else [])


def test_nothing_is_said_to_a_player_who_can_simply_act() -> None:
    for view in ({}, {"participant_attendance": {"me": {"status": "absent"}}}):
        assert render_active_investigator_next_action(viewer_id="me", view=view | {"session_status": "active"}) == ""
    hostile = '<img src=x onerror="alert(1)">'
    card = render_active_investigator_next_action(
        viewer_id="me", view={"session_status": "active", "active_check_block_reason": hostile})
    assert hostile not in card and "&lt;img" in card


@pytest.mark.parametrize("scenario_kind", ["generic", "fog_harbor"])
def test_absence_blocks_web_and_service_declarations_without_changing_history(
    client: TestClient, scenario_kind: str,
) -> None:
    if scenario_kind == "fog_harbor":
        from tests.test_fog_harbor_multi_investigator_round import _create_session, _start
        sid, keeper, actors = _create_session(client, "林舟", "周岚")
        _start(client, sid, keeper)
        actor, peer = actors
    else:
        sid = _start_session(client, participant_count=2)
        keeper = _session(client, sid).keeper_id
        actor, peer = "investigator-1", "investigator-2"
    original_form = _form(client, sid, actor)
    service = client.app.state.session_service
    service.update_keeper_participant_attendance(sid, KeeperParticipantAttendanceRequest(
        operator_id=keeper, actor_id=actor, status="absent", absence_reason="目标私密离席原因",
        expected_state_version=_session(client, sid).state_version,
    ))
    before = _session(client, sid).model_dump_json()
    page = client.get(f"/app/sessions/{sid}/investigator/{actor}").text
    assert 'id="investigator-action-text"' not in page
    assert "目标私密离席原因" not in client.get(f"/app/sessions/{sid}/investigator/{peer}").text
    # A stale form and a freshly forged form both fail without consuming a turn.
    for form in (original_form, {"expected_state_version": str(_session(client, sid).state_version)}):
        response = client.post(f"/app/sessions/{sid}/investigator/{actor}/action", data={
            **form, "keep_action_draft": "true", "action_text": "离席时的未提交文字",
        })
        assert response.status_code in {400, 409}, response.text
        assert _session(client, sid).model_dump_json() == before
    with pytest.raises(ValueError, match="player_action_invalid"):
        service.submit_player_action(sid, PlayerActionRequest(
            actor_id=actor, action_text="绕过 Web 直接提交也不能写入",
            expected_state_version=_session(client, sid).state_version,
            structured_action={"type": "free_text_action"},
        ))
    assert _session(client, sid).model_dump_json() == before
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        resumed.app.state.session_service.update_keeper_participant_attendance(sid, KeeperParticipantAttendanceRequest(
            operator_id=keeper, actor_id=actor, status="present",
            expected_state_version=_session(resumed, sid).state_version,
        ))
        response = _submit(resumed, sid, actor, _form(resumed, sid, actor))
        assert response.status_code == 303, response.text
