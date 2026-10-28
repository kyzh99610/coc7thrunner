from __future__ import annotations

from html import escape
import re

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.models import (
    CloseDevelopmentPhaseRequest,
    InvestigatorLuckRecoveryRequest,
    InvestigatorSkillCheckRequest,
    InvestigatorSkillDevelopmentRequest,
)
from tests.test_investigator_development_workflow import (
    KEEPER_ID, _open_phase, _pause_session, _scripted_development_roller, _scripted_roller,
    _snapshot, _start_session,
)


def _close(client: TestClient, sid: str, *, skip: bool = False) -> None:
    client.app.state.session_service.close_investigator_development_phase(sid, CloseDevelopmentPhaseRequest(
        operator_id=KEEPER_ID, expected_state_version=_snapshot(client, sid).state_version,
        skip_remaining_confirmed=skip,
    ))


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_closed_phase_is_visible_and_next_interval_is_not_silently_prefilled(client: TestClient, count: int) -> None:
    sid = _start_session(client, participant_count=count)
    _pause_session(client, sid)
    _open_phase(client, sid, luck_recovery_enabled=False)
    _close(client, sid)
    before = _snapshot(client, sid)
    response = client.get(f"/app/sessions/{sid}/keeper")
    assert response.status_code == 200
    assert 'aria-label="已保存的幕间结果"' in response.text
    assert "第一章结束" in response.text and "上一次幕间已结束" in response.text
    assert "本次未启用幸运恢复" in response.text
    assert 'name="interval_label" maxlength="120" required value=""' in response.text
    assert "新的、尚未处理的" in response.text and "开启下一次幕间成长" in response.text
    assert " checked" not in re.search(r'<form[^>]*action="[^"]*/development/open"[^>]*>(.*?)</form>', response.text, re.S)[1]
    assert _snapshot(client, sid) == before


def test_closed_mixed_luck_results_remain_distinct_and_private_to_each_player(client: TestClient) -> None:
    sid = _start_session(client, participant_count=4)
    _pause_session(client, sid)
    _open_phase(client, sid)
    service = client.app.state.session_service
    service.dice_execution_backend = LocalDiceExecutionBackend(roller=_scripted_roller([80, 20, 80, 20]))
    service.development_die_roller = _scripted_development_roller([(10, 4), (10, 6)])
    for i in range(1, 5):
        service.perform_investigator_luck_recovery(sid, InvestigatorLuckRecoveryRequest(
            actor_id=f"investigator-{i}", expected_state_version=_snapshot(client, sid).state_version))
    _close(client, sid)
    before = _snapshot(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert "幸运恢复已处理 4 人" in page.text
    assert "幸运 50 → 54" in page.text and "幸运 50 → 56" in page.text and "幸运 50 → 50" in page.text
    assert "未放弃待处理项" in page.text
    for i in range(1, 5):
        own = client.get(f"/app/sessions/{sid}/investigator/investigator-{i}")
        assert "已保存的幕间结果" not in own.text
        assert "已保存的结果仍然有效" in own.text
        if i in {2, 4}:
            assert "幸运 50 → 54" not in own.text and "幸运 50 → 56" not in own.text
    assert _snapshot(client, sid) == before


def test_explicitly_skipped_luck_is_not_displayed_as_completed(client: TestClient) -> None:
    sid = _start_session(client, participant_count=2)
    _pause_session(client, sid)
    _open_phase(client, sid)
    _close(client, sid, skip=True)
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert "幸运恢复已处理 0 人" in page.text
    assert "未处理并已结束" in page.text and "幸运 2 人" in page.text
    assert "未放弃待处理项" not in page.text


def test_history_shows_actual_growth_and_mastery_but_does_not_reuse_an_earlier_phase(client: TestClient) -> None:
    sid = _start_session(client, mastery_skill=True)
    service = client.app.state.session_service
    service.dice_execution_backend = LocalDiceExecutionBackend(roller=_scripted_roller([20]))
    service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id="investigator-1", skill_name="密码分析",
        expected_state_version=_snapshot(client, sid).state_version,
    ))
    _pause_session(client, sid)
    _open_phase(client, sid, luck_recovery_enabled=False)
    service.dice_execution_backend = LocalDiceExecutionBackend(roller=_scripted_roller([97]))
    service.development_die_roller = _scripted_development_roller([(10, 3), (6, 4), (6, 5)])
    service.perform_investigator_skill_development(sid, InvestigatorSkillDevelopmentRequest(
        actor_id="investigator-1", skill_name="密码分析",
        expected_state_version=_snapshot(client, sid).state_version,
    ))
    _close(client, sid)
    before = _snapshot(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert "技能成长已处理 1 次" in page.text
    assert "密码分析 89 → 92" in page.text and "理智 60 → 69" in page.text
    assert _snapshot(client, sid) == before

    _open_phase(client, sid, luck_recovery_enabled=False)
    _close(client, sid)
    before_next_read = _snapshot(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper")
    history = re.search(r'<section[^>]*aria-label="已保存的幕间结果"[^>]*>(.*?)</section>', page.text, re.S)[1]
    assert "技能成长已处理 0 次" in history and "本阶段无技能成长结算" in history
    assert "89 → 92" not in history and "60 → 69" not in history
    assert _snapshot(client, sid) == before_next_read


def test_history_remains_visible_when_follow_up_freezes_source_controls(client: TestClient) -> None:
    from coc_runner.api.routes.web_app import _render_keeper_development_controls

    sid = _start_session(client)
    _pause_session(client, sid)
    _open_phase(client, sid, luck_recovery_enabled=False)
    _close(client, sid)
    snapshot = _snapshot(client, sid).model_dump(mode="json")
    snapshot["follow_up_sessions"] = [{"session_id": "session-next"}]
    html = _render_keeper_development_controls(session_id=sid, snapshot=snapshot)
    assert "上一次幕间已结束" in html and "本场只读" in html
    assert "/development/open" not in html and "/development/close" not in html


def test_retired_character_results_are_not_misreported_or_assigned_to_a_replacement(client: TestClient) -> None:
    from coc_runner.domain.models import OpenDevelopmentPhaseRequest
    from tests.helpers import make_participant
    from tests.test_keeper_campaign_roster import completed_source, create_child, request_for

    source = completed_source(client, count=2)
    sid, keeper = source["session_id"], source["keeper_id"]
    service = client.app.state.session_service
    service.open_investigator_development_phase(sid, OpenDevelopmentPhaseRequest(
        operator_id=keeper, expected_state_version=source["state_version"], interval_label="旧队伍散场",
        interval_confirmed=True, luck_recovery_enabled=True,
    ))
    service.dice_execution_backend = LocalDiceExecutionBackend(roller=_scripted_roller([80, 80]))
    service.development_die_roller = _scripted_development_roller([(10, 4), (10, 6)])
    for actor in ("investigator-1", "investigator-2"):
        service.perform_investigator_luck_recovery(sid, InvestigatorLuckRecoveryRequest(
            actor_id=actor, expected_state_version=_snapshot(client, sid).state_version,
        ))
    service.close_investigator_development_phase(sid, CloseDevelopmentPhaseRequest(
        operator_id=keeper, expected_state_version=_snapshot(client, sid).state_version,
    ))
    source = service.snapshot_session(sid)
    child = create_child(client, source, request_for(
        source, retire=["investigator-1"], new=[make_participant("investigator-new", "新队员")],
    ))
    before = _snapshot(client, child)
    page = client.get(f"/app/sessions/{child}/keeper")
    history = re.search(r'<section[^>]*aria-label="已保存的幕间结果"[^>]*>(.*?)</section>', page.text, re.S)[1]
    assert "幸运恢复已处理 2 人" in history
    assert "旧角色2" in history and "幸运 50 → 56" in history
    assert "1 位历史调查员的详细人物卡未随队保留" in history and "不代表当时未处理" in history
    assert "新队员" not in history and "幸运 50 → 54" not in history
    assert "本场保留的技能结算 0 次" in history
    own = client.get(f"/app/sessions/{child}/investigator/investigator-new")
    assert "幸运 50 → 54" not in own.text and "幸运 50 → 56" not in own.text
    assert _snapshot(client, child) == before and service.snapshot_session(sid) == source


def test_interval_labels_are_escaped_and_first_open_flow_is_unchanged(client: TestClient) -> None:
    from coc_runner.domain.models import OpenDevelopmentPhaseRequest

    sid = _start_session(client)
    _pause_session(client, sid)
    first = client.get(f"/app/sessions/{sid}/keeper")
    assert 'value="本次游戏结束"' in first.text
    assert "上一次幕间已结束" not in first.text
    label = '阶段 <script>不是脚本</script> & 下一章'
    client.app.state.session_service.open_investigator_development_phase(sid, OpenDevelopmentPhaseRequest(
        operator_id=KEEPER_ID, interval_label=label, interval_confirmed=True,
        expected_state_version=_snapshot(client, sid).state_version,
    ))
    _close(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert escape(label) in page.text and label not in page.text
