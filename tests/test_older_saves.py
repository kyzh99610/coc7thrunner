"""Campaigns saved with last year's sentences still open: only what a record says it did is checked, not its wording."""
from __future__ import annotations

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from coc_runner.domain.document_reading import STUDY
from coc_runner.domain.models import SessionState
from coc_runner.domain.npc_agenda import CHOICE
from coc_runner.domain.scenario_handouts import DELIVERY
from tests.test_authored_npc_schedule import state
from tests.test_document_reading import A, setup_case, study
from tests.test_handout_delivery import send
from tests.test_npc_agenda import choose, simple_case
from tests.test_tide_ticket import opening_tickets


def _handout(client: TestClient) -> str:
    sid = opening_tickets(client)
    assert send(client, state(client, sid), A).status_code == 303
    return sid


def _study(client: TestClient) -> str:
    sid = setup_case(client)
    assert study(client, state(client, sid), A, 20).status_code == 303
    return sid


def _priority(client: TestClient) -> str:
    sid = simple_case(client)
    assert choose(client, state(client, sid), 0).status_code == 303
    return sid


@pytest.mark.parametrize("play,control,old", [
    (_handout, DELIVERY, "守秘人已当面交付资料附页。"),
    (_study, STUDY, "守秘人已核对个人查阅时间。"),
    (_priority, CHOICE, "优先安排：{title}。仅调整顺序，未出发。"),
])
def test_a_receipt_in_its_old_words_still_opens(
    client: TestClient, play: Callable[[TestClient], str], control: str, old: str,
) -> None:
    sid = play(client)
    session = state(client, sid)
    receipts = [event for event in session.timeline if event.structured_payload.get("control_type") == control]
    assert receipts, {event.structured_payload.get("control_type") for event in session.timeline}
    title = session.scenario.npc_investigation_plans[0].title if control == CHOICE else ""
    for event in receipts:
        event.text = old.format(title=title)
    reopened = SessionState.model_validate(session.model_dump(mode="json"))
    assert [event.text for event in reopened.timeline] == [event.text for event in session.timeline]

    version, session.state_version = session.state_version, session.state_version + 1
    client.app.state.session_service.repository.save(session, expected_version=version, reason="older_wording")
    assert client.get(f"/app/sessions/{sid}/keeper").status_code == 200
