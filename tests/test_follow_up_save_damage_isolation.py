from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from coc_runner.application.session_service import SessionService
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import SessionStatus, UpdateSessionLifecycleRequest
from coc_runner.infrastructure.models import SessionRecord, SessionSnapshotRecord
from coc_runner.infrastructure.repositories import SqlAlchemySessionRepository
from tests.test_original_scenario_authoring import create, form_payload
from tests.test_original_scenario_follow_up import _completed_source, _create_follow_up, _form, _prefix


DAMAGED_TEXT = '{synthetic_keepers_private_fragment'


def _game_rows(repository: SqlAlchemySessionRepository) -> tuple[dict[str, str], dict[str, str]]:
    with repository.session_factory() as db:
        return (
            dict(db.execute(select(SessionRecord.session_id, SessionRecord.session_json)).all()),
            dict(db.execute(select(SessionSnapshotRecord.snapshot_id, SessionSnapshotRecord.session_json)).all()),
        )


def _set_status(service: SessionService, session_id: str, status: SessionStatus) -> None:
    session = service.repository.get(session_id)
    service.update_keeper_session_lifecycle(session_id, UpdateSessionLifecycleRequest(
        operator_id=session.keeper_id, target_status=status, expected_state_version=session.state_version,
    ))


@pytest.mark.parametrize('damaged', [DAMAGED_TEXT, '[]', '{"continuity":false}'])
def test_unrelated_damaged_save_does_not_stop_play_or_continuation(client: TestClient, damaged: str) -> None:
    source = _completed_source(client, count=4)
    form = _form(client, source)
    playable = create(client, form_payload())
    unrelated = create(client, form_payload())
    service = client.app.state.session_service
    repository = service.repository
    _set_status(service, playable, SessionStatus.ACTIVE)
    with repository.session_factory.begin() as db:
        db.execute(update(SessionRecord).where(SessionRecord.session_id == unrelated).values(session_json=damaged))

    before = _game_rows(repository)
    assert client.get(f'/app/sessions/{source}/keeper').status_code == 200
    _set_status(service, playable, SessionStatus.PAUSED)
    assert repository.get(playable).status == SessionStatus.PAUSED
    child = _create_follow_up(client, source, form)
    assert _create_follow_up(client, source, form) == child
    assert [child] == [record.session_id for record in repository.list_follow_up_sessions(source)]
    assert len(repository.get(child).participants) == 4
    assert repository.get(child).status == SessionStatus.PLANNED
    after = _game_rows(repository)
    assert len(after[0]) == len(before[0]) + 1
    assert len(after[1]) == len(before[1]) + 2
    assert after[0][unrelated] == damaged
    assert after[0][source] == before[0][source]


@pytest.mark.parametrize('damage', ['malformed', 'invalid_schema', 'erased_link', 'wrong_parent'])
def test_damaged_child_retains_parent_lock_without_a_broken_or_private_link(client: TestClient, damage: str) -> None:
    source = _completed_source(client)
    form = _form(client, source)
    child_id = _create_follow_up(client, source, form)
    other = _completed_source(client)
    service = client.app.state.session_service
    repository = service.repository
    if damage == 'malformed':
        damaged = DAMAGED_TEXT
    else:
        payload = repository.get(child_id).model_dump(mode='json')
        if damage == 'invalid_schema':
            payload['scenario'] = DAMAGED_TEXT
        elif damage == 'erased_link':
            payload.pop('continuity')
        else:
            payload['continuity']['previous_session_id'] = other
        damaged = json.dumps(payload)
    with repository.session_factory.begin() as db:
        db.execute(update(SessionRecord).where(SessionRecord.session_id == child_id).values(session_json=damaged))

    before = _game_rows(repository)
    assert repository.has_follow_up_session(source)
    assert repository.list_follow_up_sessions(source) == []
    assert repository.list_follow_up_sessions(other) == []
    keeper = client.get(f'/app/sessions/{source}/keeper')
    assert keeper.status_code == 200
    assert '下一场存档无法读取' in keeper.text
    assert f'/app/sessions/{child_id}/keeper' not in keeper.text
    assert DAMAGED_TEXT[1:] not in keeper.text
    rejected = client.post(_prefix(source) + '/create', data=form, follow_redirects=False)
    assert rejected.status_code == 409
    assert '无法安全核对连续团归属' in rejected.text
    assert DAMAGED_TEXT[1:] not in rejected.text
    parent = repository.get(source)
    parent.state_version += 1
    with pytest.raises(ConflictError, match='follow_up_source_read_only'):
        repository.save(parent, reason='synthetic_parent_edit', expected_version=parent.state_version - 1)
    with pytest.raises(ConflictError, match='follow_up_source_read_only'):
        repository.rollback(source, target_version=1, event_text='不能执行的回滚')
    assert _game_rows(repository) == before


def test_unverifiable_lineage_never_writes_a_duplicate_or_rolls_history_back(client: TestClient) -> None:
    source = _completed_source(client)
    form = _form(client, source)
    service = client.app.state.session_service
    repository = service.repository
    unknown = create(client, form_payload())
    with repository.session_factory.begin() as db:
        db.execute(update(SessionRecord).where(SessionRecord.session_id == unknown).values(session_json=DAMAGED_TEXT))
        db.execute(update(SessionSnapshotRecord).where(SessionSnapshotRecord.session_id == unknown)
                   .values(session_json=DAMAGED_TEXT))

    before = _game_rows(repository)
    assert client.get(f'/app/sessions/{source}/keeper').status_code == 200
    rejected = client.post(_prefix(source) + '/create', data=form, follow_redirects=False)
    assert rejected.status_code == 409
    assert '无法安全核对连续团归属' in rejected.text
    assert DAMAGED_TEXT[1:] not in rejected.text
    with pytest.raises(ConflictError, match='follow_up_lineage_unavailable'):
        repository.rollback(source, target_version=1, event_text='不能执行的回滚')
    assert _game_rows(repository) == before
