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


def _card(html: str) -> str:
    return html.split('<article id="investigator-next-action"', 1)[1].split('</article>', 1)[0]


def _page(client: TestClient, sid: str, actor: str = "investigator-1") -> str:
    before = _session(client, sid).model_dump_json()
    response = client.get(f"/app/sessions/{sid}/investigator/{actor}")
    assert response.status_code == 200
    card = _card(response.text)
    assert '<form' not in card and '<button' not in card
    for target in re.findall(r'href="#([^"]+)"', card):
        assert response.text.count(f'id="{target}"') == 1
    assert _session(client, sid).model_dump_json() == before
    return card


@pytest.mark.parametrize("party_size", [1, 2, 3, 4])
def test_pending_declaration_guides_only_its_author_and_resolution_restores_action(
    client: TestClient, party_size: int,
) -> None:
    sid = _start_session(client, participant_count=party_size)
    assert "声明下一步行动" in _page(client, sid)
    assert _submit(client, sid, "investigator-1", _form(client, sid, "investigator-1")).status_code == 303
    assert "行动已提交，等待 Keeper 裁定" in _page(client, sid)
    assert 'href="#investigator-action-tools"' not in _page(client, sid)
    for index in range(2, party_size + 1):
        assert "声明下一步行动" in _page(client, sid, f"investigator-{index}")
    session = _session(client, sid)
    source = session.authoritative_actions[-1].action_id
    client.app.state.session_service.record_keeper_narration(sid, KeeperNarrationRequest(
        operator_id=session.keeper_id, expected_state_version=session.state_version,
        narration_text="Keeper 确认这次调查结果，现在可以继续。", visibility_scope="public",
        source_player_action_ids=[source], narration_confirmed=True,
    ))
    assert "声明下一步行动" in _page(client, sid)


def test_ordinary_request_navigation_tracks_execution_and_survives_restart(client: TestClient) -> None:
    sid, source, service, backend, prompt = _setup(client, total=20)
    before = _session(client, sid).model_dump_json()
    own = _page(client, sid)
    assert "先完成 Keeper 指定的检定" in own
    assert 'href="#investigator-requested-checks"' in own
    assert "声明下一步行动" in _page(client, sid, "investigator-2")
    assert not backend.requests
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert _page(resumed, sid) == own
        assert _session(resumed, sid).model_dump_json() == before
    _roll(client, sid, source, service, prompt)
    assert "行动已提交，等待 Keeper 裁定" in _page(client, sid)
    assert "查看并执行指定检定" not in _page(client, sid)
    assert len(backend.requests) == 1


@pytest.mark.parametrize("kind,anchor", [("combined", "investigator-combined-check"), ("opposed", "investigator-opposed-check")])
def test_special_check_navigation_uses_only_pending_own_request(
    client: TestClient, kind: str, anchor: str,
) -> None:
    sid = _start_session(client)
    source = _declare_action(client, sid)
    prompt = (_combined_prompt if kind == "combined" else _opposed_prompt)(client, sid, source).authoritative_action
    own = _page(client, sid)
    assert "先完成 Keeper 指定的检定" in own
    assert f'href="#{anchor}"' in own
    assert "声明下一步行动" in _page(client, sid, "investigator-2")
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
    assert f'href="#{anchor}"' not in _page(client, sid)
    assert "等待 Keeper 裁定" in _page(client, sid)


def test_private_san_navigation_and_live_update_never_suggest_peer_checks(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid = _start_session(client)
    initial = client.get(f"/app/sessions/{sid}/investigator/investigator-1")
    revision = re.search(r'data-visible-revision="([a-f0-9]{64})"', initial.text).group(1)
    before = _session(client, sid)
    prompt = _request_san_check(client, sid, before.keeper_id, "investigator-1", source_label="仅一号知道的地下回声")
    own = _page(client, sid)
    assert 'href="#investigator-sanity-check"' in own
    assert "地下回声" not in _page(client, sid, "investigator-2")
    assert "声明下一步行动" in _page(client, sid, "investigator-2")
    saved = _session(client, sid).model_dump_json()
    update = client.get(f"/app/sessions/{sid}/investigator/investigator-1/live", params={
        "since": before.state_version, "since_view": revision,
    }).json()
    assert update["changed"] is True and update["read_only"] is True
    assert _card(update["html"]) == own
    assert _session(client, sid).model_dump_json() == saved
    _use_fixed_san_roll(client, monkeypatch, total=20, loss=0)
    assert _perform_prompt(client, sid, "investigator-1", prompt).status_code == 303
    assert 'href="#investigator-sanity-check"' not in _page(client, sid)
    assert "声明下一步行动" in _page(client, sid)


def test_push_request_and_authorization_have_different_navigation_without_auto_roll(client: TestClient) -> None:
    sid, keeper, actors = _create_active_session(client)
    calls = _use_rolls(client, [85, 20])
    receipt = _record_failed_skill_check(client, sid, actors[0])
    request = _request_push(client, sid, actors[0], receipt)
    assert "孤注一掷请求已提交，等待 Keeper" in _page(client, sid, actors[0])
    assert "孤注一掷请求已提交" not in _page(client, sid, actors[1])
    assert len(calls) == 1
    assert _decide_push(client, sid, keeper, request).status_code == 303
    assert "Keeper 已允许一次孤注一掷" in _page(client, sid, actors[0])
    assert len(calls) == 1
    assert _execute_push(client, sid, actors[0], _authorization(client, sid, request)).status_code == 303
    assert "Keeper 已允许一次孤注一掷" not in _page(client, sid, actors[0])
    assert len(calls) == 2


def test_pending_draft_guidance_never_invites_second_declaration(client: TestClient) -> None:
    sid = _start_session(client)
    source = _declare_action(client, sid)
    service = client.app.state.session_service
    session = _session(client, sid)
    service.submit_kp_draft(sid, KPDraftRequest(
        draft_text="仅用于隔离测试的待审结果。", expected_state_version=session.state_version,
        structured_action={"type": "generic_supervised_outcome", "source_player_action_ids": [source]},
    ))
    card = _page(client, sid)
    assert "待审草稿" in card and "等待 Keeper 裁定" in card
    assert 'href="#investigator-action-tools"' not in card


@pytest.mark.parametrize("view,title,anchor", [
    ({"participant_attendance": {"me": {"status": "absent"}}}, "暂时缺席", "investigator-turn-status"),
    ({"own_character_state": {"is_unconscious": True}}, "当前无法行动", "investigator-turn-status"),
    ({"own_character_state": {"is_dying": True}}, "当前无法行动", "investigator-turn-status"),
    ({"own_character_state": {"death_confirmed": True}}, "当前无法行动", "investigator-turn-status"),
    ({"own_character_state": {"sanity_condition": {"phase": "bout"}}}, "理智发作处理中", "investigator-sanity-check"),
    ({"combat_context": {"status": "active"}}, "战斗进行中", "investigator-combat-controls"),
    ({"chase_context": {"status": "setup"}}, "追逐进行中", "investigator-chase-control"),
    ({"chase_context": {"status": "active"}}, "追逐进行中", "investigator-chase-control"),
])
def test_active_priority_guidance_does_not_advertise_free_action(
    view: dict[str, Any], title: str, anchor: str,
) -> None:
    card = render_active_investigator_next_action(viewer_id="me", view=view, action_block_reason=None)
    assert title in card and f'href="#{anchor}"' in card
    assert "声明下一步行动" not in card
    assert '<form' not in card and '<button' not in card


def test_multiple_requests_are_navigable_and_dynamic_text_is_escaped() -> None:
    links = [("理智检定", "#investigator-sanity-check"), ("指定检定", "#investigator-requested-checks")]
    card = render_active_investigator_next_action(viewer_id="me", view={}, action_block_reason="等待", requested_checks=links)
    assert all(f'href="{href}"' in card for _, href in links)
    hostile = '<img src=x onerror="alert(1)">'
    card = render_active_investigator_next_action(viewer_id="me", view={}, action_block_reason=hostile)
    assert hostile not in card and '&lt;img' in card
    peer = render_active_investigator_next_action(
        viewer_id="me", view={}, action_block_reason=None,
        push_workflow={"pending_authorizations": [{"actor_id": "peer", "failure_consequence": hostile}]},
    )
    assert "声明下一步行动" in peer and hostile not in peer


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
    assert "暂时缺席，等待恢复在场" in _card(page)
    assert 'id="investigator-action-text"' not in page
    assert "目标私密离席原因" not in client.get(f"/app/sessions/{sid}/investigator/{peer}").text
    # A stale form and a freshly forged form both fail without consuming a turn.
    for form in (original_form, {"expected_state_version": str(_session(client, sid).state_version)}):
        response = client.post(f"/app/sessions/{sid}/investigator/{actor}/action", data={
            **form, "keep_action_draft": "true", "action_text": "离席时的未提交文字",
        })
        assert response.status_code in {400, 409}, response.text
        assert "这次行动没有提交" in response.text
        assert "离席时的未提交文字" in response.text
        assert _session(client, sid).model_dump_json() == before
    with pytest.raises(ValueError, match="暂时缺席"):
        service.submit_player_action(sid, PlayerActionRequest(
            actor_id=actor, action_text="绕过 Web 直接提交也不能写入",
            expected_state_version=_session(client, sid).state_version,
            structured_action={"type": "free_text_action"},
        ))
    assert _session(client, sid).model_dump_json() == before
    assert "声明下一步行动" in _page(client, sid, peer)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert "暂时缺席，等待恢复在场" in _page(resumed, sid, actor)
        resumed.app.state.session_service.update_keeper_participant_attendance(sid, KeeperParticipantAttendanceRequest(
            operator_id=keeper, actor_id=actor, status="present",
            expected_state_version=_session(resumed, sid).state_version,
        ))
        assert "声明下一步行动" in _page(resumed, sid, actor)
        response = _submit(resumed, sid, actor, _form(resumed, sid, actor))
        assert response.status_code == 303, response.text
