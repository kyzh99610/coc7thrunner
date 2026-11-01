from __future__ import annotations

from html.parser import HTMLParser
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.models import KeeperWoundRecoveryRequest, ParticipantAttendanceState, QueuedKPPrompt
from coc_runner.domain.wound_treatment import WoundTreatmentState
from tests.test_keeper_supervised_wound_recovery import _start_session, _injure, _scripted_roller
from tests.test_session_import import KEEPER_ID, _get_snapshot
from coc_runner.application.dice_execution import LocalDiceExecutionBackend


def _prepare(client: TestClient, condition: str) -> str:
    sid = _start_session(client)
    _injure(client, sid, hit_points=3, heavy_wound=True)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    version = session.state_version
    doctor = session.character_states["investigator-2"]
    doctor.skill_baseline["医学"] = 83
    if condition == "missing_state":
        del session.character_states["investigator-2"]
    elif condition == "absent":
        session.participant_attendance["investigator-2"] = ParticipantAttendanceState(
            actor_id="investigator-2", status="absent", absence_reason="PRIVATE_CAREGIVER_ABSENCE",
            updated_by_operator_id=KEEPER_ID,
        )
    elif condition == "pending_consciousness":
        doctor.heavy_wound_active = True
        session.progress_state.queued_kp_prompts.append(QueuedKPPrompt(
            prompt_text="护理者的重伤意识需要先裁定。", category="combat_follow_up",
            combat_actor_id="investigator-2", wound_consciousness_pending=True,
        ))
    elif condition == "unconscious":
        doctor.is_unconscious = doctor.is_stable = True
    elif condition == "dying":
        doctor.current_hit_points = 0
        doctor.heavy_wound_active = doctor.is_unconscious = doctor.is_dying = doctor.rescue_window_open = True
    elif condition == "dead":
        doctor.current_hit_points = 0
        doctor.death_confirmed = True
    elif condition == "zero_hp":
        doctor.current_hit_points = 0
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="synthetic_weekly_caregiver_fixture")
    return sid


def _request(client: TestClient, sid: str, *, caregiver: str | None = "investigator-2") -> KeeperWoundRecoveryRequest:
    return KeeperWoundRecoveryRequest(
        operator_id=KEEPER_ID, expected_state_version=_get_snapshot(client, sid)["state_version"],
        elapsed_days=7, elapsed_interval_confirmed=True, medical_caregiver_actor_id=caregiver,
    )


@pytest.mark.parametrize("condition", ["unconscious", "dying", "dead", "zero_hp", "absent", "pending_consciousness", "missing_state"])
def test_unavailable_weekly_caregiver_is_rejected_before_any_dice_or_write(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, condition: str,
) -> None:
    sid = _prepare(client, condition)
    service = client.app.state.session_service
    before = _get_snapshot(client, sid)

    def no_roll(**kwargs: Any) -> Any:
        raise AssertionError("Unavailable caregiver must not roll medicine or grant a CON modifier")

    monkeypatch.setattr(service, "_execute_dice_check", no_roll)
    with pytest.raises(ValueError, match="医学护理者"):
        service.record_keeper_wound_recovery(sid, "investigator-1", _request(client, sid))
    assert _get_snapshot(client, sid) == before


class Caregivers(HTMLParser):
    def __init__(self, html: str) -> None:
        super().__init__()
        self.inside = False
        self.options: list[dict[str, str | None]] = []
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "select":
            self.inside = values.get("name") == "medical_caregiver_actor_id"
        elif tag == "option" and self.inside:
            self.options.append(values)

    def handle_endtag(self, tag: str) -> None:
        if tag == "select":
            self.inside = False


@pytest.mark.parametrize("condition", ["healthy", "unconscious", "absent", "pending_consciousness"])
def test_keeper_care_choices_show_effective_medicine_and_current_availability(client: TestClient, condition: str) -> None:
    sid = _prepare(client, condition)
    before = _get_snapshot(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert page.status_code == 200
    options = [o for o in Caregivers(page.text).options if o.get("value") == "investigator-2"]
    assert options and all(("disabled" in option) == (condition != "healthy") for option in options)
    assert "调查员2（医学 83" in page.text
    assert "本周实际提供护理" in page.text
    assert _get_snapshot(client, sid) == before
    other = client.get(f"/app/sessions/{sid}/investigator/investigator-3")
    assert "PRIVATE_CAREGIVER_ABSENCE" not in other.text
    assert "medical_caregiver_actor_id" not in other.text


def test_past_confirmed_medical_bonus_remains_usable_without_rolling_an_absent_doctor_again(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid = _prepare(client, "absent")
    service = client.app.state.session_service
    session = service.repository.get(sid)
    version = session.state_version
    session.character_states["investigator-1"].wound_treatment = WoundTreatmentState(
        medicine_succeeded=True, medical_recovery_bonus_available=True,
    )
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="synthetic_prior_confirmed_care")
    captured: list[tuple[int, int, int]] = []
    service.dice_execution_backend = LocalDiceExecutionBackend(roller=_scripted_roller([30], captured))
    monkeypatch.setattr("coc_runner.application.session_service.roll_damage_expression", lambda expression: 2)
    before = _get_snapshot(client, sid)
    response = service.record_keeper_wound_recovery(sid, "investigator-1", _request(client, sid, caregiver=None))
    assert len(captured) == 1 and captured[0][1:] == (1, 0)
    assert response.recovery.medical_skill_roll is None
    saved = _get_snapshot(client, sid)
    assert not saved["character_states"]["investigator-1"]["wound_treatment"]["medical_recovery_bonus_available"]
    assert saved["character_states"]["investigator-2"] == before["character_states"]["investigator-2"]
