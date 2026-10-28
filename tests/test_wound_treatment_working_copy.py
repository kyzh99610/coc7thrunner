from __future__ import annotations

from html import escape
import re
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.web_wound_treatment import render_treatment_working_copy
from coc_runner.domain.models import SessionStatus
from tests.test_gameplay_submission_navigation import _snapshot
from tests.test_wound_treatment import _data, _prepare, _url


REASON = '未提交的治疗依据：<script>不是脚本</script> & 请先核对肩伤。'


def _copy(html: str) -> str:
    match = re.search(r'<article id="wound-treatment-working-copy"[^>]*>(.*?)</article>', html, re.S)
    assert match is not None
    return match[1]


def _treatment_form(html: str, sid: str) -> str:
    match = re.search(r'<form\b[^>]*action="' + re.escape(_url(sid)) + r'"[^>]*>(.*?)</form>', html, re.S)
    assert match is not None
    return match[1]


def _status(client: TestClient, sid: str, status: SessionStatus, *, full_hp: bool = False) -> None:
    service = client.app.state.session_service
    state = service.repository.get(sid)
    old_version = state.state_version
    state.status = status
    if full_hp:
        actor = next(p for p in state.participants if p.actor_id == "investigator-1")
        state.character_states["investigator-1"].current_hit_points = actor.character.max_hit_points
    state.state_version += 1
    service.repository.save(state, expected_version=old_version, reason="synthetic_treatment_ui_state")


@pytest.mark.parametrize("phase", list(SessionStatus))
def test_treatment_controls_follow_session_phase_without_changing_saved_history(
    client: TestClient, phase: SessionStatus,
) -> None:
    sid, calls = _prepare(client)
    _status(client, sid, phase)
    before = _snapshot(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert page.status_code == 200
    assert (_url(sid) in page.text) is (phase in {SessionStatus.ACTIVE, SessionStatus.PAUSED})
    if phase == SessionStatus.PLANNED:
        assert "本局尚未开始；请先在会话控制中开始本局" in page.text
    elif phase == SessionStatus.COMPLETED:
        assert "本局已结束；伤势记录保留" in page.text
    assert _snapshot(client, sid) == before and not calls


@pytest.mark.parametrize("phase", [SessionStatus.PLANNED, SessionStatus.COMPLETED])
def test_blocked_phase_keeps_bounded_unsent_data_read_only_without_a_submit_form(
    client: TestClient, phase: SessionStatus,
) -> None:
    sid, calls = _prepare(client)
    _status(client, sid, phase)
    before = _snapshot(client, sid)
    response = client.post(_url(sid), data=_data(client, sid, reason=REASON), follow_redirects=False)
    assert response.status_code == 400
    working = _copy(response.text)
    assert escape(REASON) in working and REASON not in response.text
    assert "原填桌面 D100" in working and "原填医学 1D3" in working
    assert "<form" not in working and "<input" not in working
    assert _url(sid) not in response.text
    assert _snapshot(client, sid) == before and not calls


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_stale_treatment_keeps_a_readonly_copy_and_never_refills_or_retries(
    client: TestClient, count: int,
) -> None:
    sid, calls = _prepare(client, count=count)
    data = _data(client, sid, reason=REASON, pushed="true", treatment_minutes=75,
                 injury_age_minutes=75, expected_state_version=1)
    if count == 1:
        data["caregiver_actor_id"] = "investigator-1"
    before = _snapshot(client, sid)
    response = client.post(_url(sid), data=data, follow_redirects=False)
    assert response.status_code == 409
    working = _copy(response.text)
    for label in ("原提交版本", "完整治疗分钟数", "原选治疗者", "原填桌面 D100", "原填医学 1D3", "原提交推动选择"):
        assert label in working
    assert escape(REASON) in working and "不是正式骰点或治疗回执" in working
    assert "不会自动重发" in working
    form = _treatment_form(response.text, sid)
    assert escape(REASON) not in form and " checked" not in form
    for field in ("roll_total", "healing_roll", "reason"):
        assert not re.search(r'<input\b[^>]*name="' + field + r'"[^>]*value="[^"]+"', form)
    assert f'name="expected_state_version" value="{before["state_version"]}"' in form
    assert _snapshot(client, sid) == before and not calls
    # Neither a refresh nor any player/public view acquires this unsent content.
    assert 'id="wound-treatment-working-copy"' not in client.get(f"/app/sessions/{sid}/keeper").text
    for role in before["character_states"]:
        for suffix in ("", "/recap", "/character-card.json"):
            assert "未提交的治疗依据" not in client.get(f"/app/sessions/{sid}/investigator/{role}{suffix}").text
    assert "未提交的治疗依据" not in client.get(f"/app/sessions/{sid}/recap").text
    assert _snapshot(client, sid) == before and not calls


def test_copy_survives_when_another_tab_already_healed_the_target(client: TestClient) -> None:
    sid, calls = _prepare(client)
    data = _data(client, sid, reason=REASON)
    _status(client, sid, SessionStatus.ACTIVE, full_hp=True)
    before = _snapshot(client, sid)
    response = client.post(_url(sid), data=data, follow_redirects=False)
    assert response.status_code == 409
    assert escape(REASON) in _copy(response.text)
    assert _url(sid) not in response.text
    assert _snapshot(client, sid) == before and not calls


@pytest.mark.parametrize("changes", [
    {"treatment_minutes": "59"}, {"caregiver_actor_id": "missing"},
    {"dice_source": "server"}, {"timing_confirmed": "false"}, {"treatment_confirmed": "false"},
])
def test_validation_errors_preserve_the_copy_without_mutating_any_state(
    client: TestClient, changes: dict[str, str],
) -> None:
    sid, calls = _prepare(client)
    before = _snapshot(client, sid)
    response = client.post(_url(sid), data=_data(client, sid, reason=REASON, **changes), follow_redirects=False)
    assert response.status_code == 400
    assert escape(REASON) in _copy(response.text)
    assert _snapshot(client, sid) == before and not calls


@pytest.mark.parametrize("tamper", ["duplicate", "extra", "long_reason", "too_many_fields", "too_large", "invalid_utf8", "json"])
def test_malformed_forms_are_rejected_before_rng_or_reflecting_untrusted_data(
    client: TestClient, tamper: str,
) -> None:
    sid, calls = _prepare(client)
    pairs = [(key, str(value)) for key, value in _data(client, sid, reason=REASON).items()]
    if tamper == "duplicate":
        pairs.append(("roll_total", "1"))
    elif tamper == "extra":
        pairs.append(("private_state", "must-not-reflect"))
    elif tamper == "long_reason":
        pairs = [(key, "x" * 301 if key == "reason" else value) for key, value in pairs]
    elif tamper == "too_many_fields":
        pairs += [("same_day", "true")] * 21
    body = urlencode(pairs).encode()
    content_type = "application/x-www-form-urlencoded"
    if tamper == "too_large":
        body = b"reason=" + b"x" * 8193
    elif tamper == "invalid_utf8":
        body = b"reason=%FF"
    elif tamper == "json":
        body, content_type = b'{}', "application/json"
    before = _snapshot(client, sid)
    response = client.post(_url(sid), content=body, headers={"content-type": content_type}, follow_redirects=False)
    assert response.status_code == 400
    assert 'id="wound-treatment-working-copy"' not in response.text
    assert "must-not-reflect" not in response.text and escape(REASON) not in response.text
    assert _snapshot(client, sid) == before and not calls


def test_unknown_target_copy_is_not_rendered_as_a_different_investigator() -> None:
    snapshot = {"participants": [{"actor_id": "investigator-1", "display_name": "甲"}], "state_version": 3}
    assert render_treatment_working_copy(snapshot, ("missing", {"reason": REASON})) == ""


def test_success_redirect_does_not_create_or_persist_an_unsent_copy(client: TestClient) -> None:
    sid, calls = _prepare(client)
    response = client.post(_url(sid), data=_data(client, sid), follow_redirects=False)
    assert response.status_code == 303
    saved = _snapshot(client, sid)
    page = client.get(response.headers["location"])
    assert "已保存的伤势治疗回执" in page.text
    assert 'id="wound-treatment-working-copy"' not in page.text
    assert _snapshot(client, sid) == saved and not calls
