from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import KeeperParticipantAttendanceRequest
from coc_runner.main import create_app
from tests.test_fog_harbor_multi_investigator_round import (
    _approve, _create_session, _prepare, _session, _start, _submit,
)


def test_absent_investigator_not_waited_for_but_existing_declaration_survives(
    client: TestClient,
) -> None:
    sid, keeper, actors = _create_session(client, "林舟", "周岚", "沈砚", "许墨")
    _start(client, sid, keeper)
    _submit(client, sid, actors[0], "我检查码头脚印。")
    service = client.app.state.session_service
    for actor in actors:
        service.update_keeper_participant_attendance(sid, KeeperParticipantAttendanceRequest(
            operator_id=keeper, actor_id=actor, status="absent",
            absence_reason="只有本人和主持人看得到可见的离席原因",
            expected_state_version=_session(client, sid).state_version,
        ))
    before = inspect_player_turn(_session(client, sid))
    assert before.submitted_actor_ids == (actors[0],)
    assert before.waiting_actor_ids == ()
    assert inspect_player_turn(_session(client, sid)).waiting_actor_ids == ()
    page = client.get(f"/app/sessions/{sid}/keeper").text
    peer = client.get(f"/app/sessions/{sid}/investigator/{actors[1]}").text

    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert inspect_player_turn(_session(resumed, sid)) == before
        _approve(resumed, sid, keeper, _prepare(resumed, sid))
        assert not inspect_player_turn(_session(resumed, sid)).source_actions
        page = resumed.get(f"/app/sessions/{sid}/keeper").text
        resumed.app.state.session_service.update_keeper_participant_attendance(
            sid, KeeperParticipantAttendanceRequest(
                operator_id=keeper, actor_id=actors[1], status="present",
                expected_state_version=_session(resumed, sid).state_version,
            ),
        )
        assert inspect_player_turn(_session(resumed, sid)).waiting_actor_ids == (actors[1],)
        assert inspect_player_turn(_session(resumed, sid)).waiting_actor_ids == (actors[1],)
        _submit(resumed, sid, actors[1], "我询问阿岚。")
        assert inspect_player_turn(_session(resumed, sid)).submitted_actor_ids == (actors[1],)


def test_legacy_attendance_defaults_to_waiting_without_changing_session(client: TestClient) -> None:
    sid, keeper, actors = _create_session(client, "林舟", "周岚")
    _start(client, sid, keeper)
    session = _session(client, sid).model_copy(deep=True)
    session.participant_attendance = {}
    before = session.model_dump_json()
    assert inspect_player_turn(session).waiting_actor_ids == tuple(actors)
    assert inspect_player_turn(session).waiting_actor_ids == tuple(actors)
    assert session.model_dump_json() == before
