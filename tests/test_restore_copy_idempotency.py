from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor
from collections.abc import Callable
from threading import Barrier
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.application.session_autosaves import SessionAutosaveService
from coc_runner.application.session_restore_copy import restore_session_copy
from coc_runner.application.session_restore_copy import RestoredCopy
from coc_runner.application.session_role_access import SessionRoleAccessService
from coc_runner.application.session_service import SessionService
from coc_runner.domain.models import SessionState
from coc_runner.domain.session_restore_copy import RestoreCopyIdentity
from coc_runner.infrastructure.models import SessionRecord
from coc_runner.main import create_app
from tests.restore_helpers import restore_form
from tests.test_keeper_clock_resource_refresh import Table, table
from tests.test_web_session_role_access import LOCAL_ORIGIN
from tests.test_web_session_role_access import _network_client


def restore_source(table: Table, kind: str) -> str:
    app, keeper, _, sid, _ = table
    if kind == 'autosave':
        return SessionAutosaveService(app.state.session_service).list_page(sid).items[0].snapshot_id
    assert keeper.get(f'/app/sessions/{sid}/keeper').status_code == 200
    response = keeper.post(f'/app/sessions/{sid}/keeper/checkpoints/create',
        data={'label': '进入下一章前', 'note': 'QA_PRIVATE_RESTORE_NOTE'},
        headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
    assert response.status_code == 303
    return app.state.session_service.list_checkpoints(sid).checkpoints[0].checkpoint_id


@pytest.mark.parametrize('kind', ('autosave', 'checkpoint'))
def test_double_submission_opens_one_copy_without_touching_original(table: Table, kind: str) -> None:
    app, keeper, _, sid, _ = table
    record_id = restore_source(table, kind)
    path, payload = restore_form(keeper, sid, kind, record_id)
    original = app.state.session_service.repository.get(sid)
    before = len(app.state.session_service.repository.list_sessions())
    first = keeper.post(path, data=payload, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
    second = keeper.post(path, data=payload, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
    assert first.status_code == second.status_code == 303
    assert urlsplit(first.headers['location']).path == urlsplit(second.headers['location']).path
    assert len(app.state.session_service.repository.list_sessions()) == before + 1
    assert app.state.session_service.repository.get(sid) == original
    restored_id = urlsplit(first.headers['location']).path.split('/')[3]
    assert len(SessionAutosaveService(app.state.session_service).list_page(restored_id).items) == 1


def _post(keeper: TestClient, path: str, payload: dict[str, str]) -> Response:
    return keeper.post(path, data=payload, headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)


@pytest.mark.parametrize('kind', ('autosave', 'checkpoint'))
def test_old_confirmation_never_resets_progress_and_new_confirmation_can_make_another_copy(table: Table, kind: str) -> None:
    app, keeper, _, sid, db = table
    record_id = restore_source(table, kind)
    path, payload = restore_form(keeper, sid, kind, record_id)
    first = _post(keeper, path, payload)
    restored_id = urlsplit(first.headers['location']).path.split('/')[3]
    assert keeper.get(first.headers['location']).status_code == 200
    changed = _post(keeper, f'/app/sessions/{restored_id}/keeper/lifecycle', {
        'operator_id': app.state.session_service.repository.get(restored_id).keeper_id,
        'expected_state_version': '1', 'target_status': 'paused'})
    assert changed.status_code == 303
    state = app.state.session_service.repository.get(restored_id)
    digest = hashlib.sha256(db.read_bytes()).hexdigest()
    replay = _post(keeper, path, payload)
    assert replay.status_code == 303 and 'save_result=restore-copy-reopened' in replay.headers['location']
    assert app.state.session_service.repository.get(restored_id) == state
    assert hashlib.sha256(db.read_bytes()).hexdigest() == digest
    page = keeper.get(replay.headers['location'])
    assert '没有再建一份、重置进度或重放任何行动' in page.text
    path, second_payload = restore_form(keeper, sid, kind, record_id)
    assert second_payload['restore_request_id'] != payload['restore_request_id']
    second = _post(keeper, path, second_payload)
    assert second.status_code == 303 and urlsplit(second.headers['location']).path != urlsplit(first.headers['location']).path
    assert len(app.state.session_service.repository.list_sessions()) == 3


@pytest.mark.parametrize('kind', ('autosave', 'checkpoint'))
def test_confirmation_survives_app_restart_without_reimporting(table: Table, kind: str) -> None:
    app, keeper, _, sid, _ = table
    path, payload = restore_form(keeper, sid, kind, restore_source(table, kind))
    first = _post(keeper, path, payload)
    assert first.status_code == 303
    restored_id = urlsplit(first.headers['location']).path.split('/')[3]
    saved = app.state.session_service.repository.get(restored_id)
    restarted = create_app(app.state.settings.model_copy(deep=True))
    with _network_client(restarted) as reopened:
        reopened.get('/app/sessions')
        joined = reopened.post('/app/join', data={'code': app.state.session_role_access.code_for(sid, 'keeper')},
            headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
        assert joined.status_code == 303
        assert reopened.get(f'/app/sessions/{sid}/keeper').status_code == 200
        result = _post(reopened, path, payload)
        assert result.status_code == 303 and urlsplit(result.headers['location']).path == urlsplit(first.headers['location']).path
        assert len(restarted.state.session_service.repository.list_sessions()) == 2
        assert restarted.state.session_service.repository.get(restored_id) == saved
        assert reopened.get(result.headers['location']).status_code == 200


@pytest.mark.parametrize('kind', ('autosave', 'checkpoint'))
@pytest.mark.parametrize('invalid', ('missing', 'bad-id', 'source', 'version', 'unconfirmed'))
def test_unbound_or_unconfirmed_requests_do_not_reserve_access(table: Table, kind: str, invalid: str) -> None:
    app, keeper, _, sid, _ = table
    path, payload = restore_form(keeper, sid, kind, restore_source(table, kind))
    if invalid == 'missing':
        payload.pop('restore_request_id')
    elif invalid == 'bad-id':
        payload['restore_request_id'] = '../other-copy'
    elif invalid == 'source':
        payload['restore_source_id'] = 'different-source'
    elif invalid == 'version':
        payload['expected_snapshot_version' if kind == 'autosave' else 'expected_source_version'] = '999'
    else:
        payload['restore_as_new_session_confirmed'] = 'false'
    before = app.state.session_service.repository.get(sid)
    protected = app.state.session_role_access.protected_session_ids()
    result = _post(keeper, path, payload)
    assert result.status_code in {400, 409}
    assert app.state.session_role_access.protected_session_ids() == protected
    assert app.state.session_service.repository.list_sessions() == [before]


@pytest.mark.parametrize('kind', ('autosave', 'checkpoint'))
def test_players_cannot_restore_or_reuse_a_keeper_confirmation(table: Table, kind: str) -> None:
    app, keeper, players, sid, _ = table
    path, payload = restore_form(keeper, sid, kind, restore_source(table, kind))
    for player in players:
        assert _post(player, path, payload).status_code == 403
    assert keeper.post(path, data=payload, headers={'origin': 'https://foreign.invalid'}, follow_redirects=False).status_code == 403
    first = _post(keeper, path, payload)
    assert first.status_code == 303
    restored_id = urlsplit(first.headers['location']).path.split('/')[3]
    for index, player in enumerate(players, 1):
        assert _post(player, path, payload).status_code == 403
        assert player.get(f'/app/sessions/{restored_id}/investigator/investigator-{index}').status_code == 403
        assert not app.state.session_role_access.verify_code(restored_id, f'investigator-{index}',
            app.state.session_role_access.code_for(sid, f'investigator-{index}'))
        player.get('/app/sessions')
        joined = player.post('/app/join', data={'code': app.state.session_role_access.code_for(restored_id, f'investigator-{index}')},
            headers={'origin': LOCAL_ORIGIN}, follow_redirects=False)
        assert joined.status_code == 303
        page = player.get(f'/app/sessions/{restored_id}/investigator/investigator-{index}')
        assert page.status_code == 200
        for private in ('restore_copy_receipt', payload['restore_request_id'], 'QA_PRIVATE_RESTORE_NOTE'):
            assert private not in page.text


@pytest.mark.parametrize('kind', ('autosave', 'checkpoint'))
def test_two_app_instances_commit_one_copy_even_when_both_reach_insert(table: Table, kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    app, keeper, _, sid, _ = table
    record_id = restore_source(table, kind)
    _, payload = restore_form(keeper, sid, kind, record_id)
    identity = RestoreCopyIdentity(restore_request_id=payload['restore_request_id'], restore_source_id=record_id,
        expected_source_version=payload.get('expected_snapshot_version') or payload['expected_source_version'])
    with _network_client(create_app(app.state.settings.model_copy(deep=True))) as other_keeper:
        other = other_keeper.app
        barrier = Barrier(2)
        services = [(app.state.session_service, app.state.session_role_access),
                    (other.state.session_service, other.state.session_role_access)]
        for service, _ in services:
            create = service.repository.create
            def racing_create(state: SessionState, *, reason: str, original: Callable[..., None] = create) -> None:
                barrier.wait(timeout=15)
                return original(state, reason=reason)
            monkeypatch.setattr(service.repository, 'create', racing_create)
        def run(pair: tuple[SessionService, SessionRoleAccessService]) -> RestoredCopy:
            return restore_session_copy(*pair, session_id=sid, source_kind=kind, source_id=record_id, identity=identity)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(run, services))
    assert len({result.response.new_session_id for result in results}) == 1
    assert sorted(result.reused for result in results) == [False, True]
    assert len(app.state.session_service.repository.list_sessions()) == 2


@pytest.mark.parametrize('kind', ('autosave', 'checkpoint'))
@pytest.mark.parametrize('crash_at', ('after-reservation', 'after-commit'))
def test_interrupted_response_can_resume_same_intent_without_second_copy(
    table: Table, kind: str, crash_at: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from coc_runner.api.routes import web_app
    app, keeper, _, sid, _ = table
    path, payload = restore_form(keeper, sid, kind, restore_source(table, kind))
    def interrupted(*args: object, **kwargs: object) -> None:
        raise RuntimeError('simulated connection interruption')
    with monkeypatch.context() as patch:
        if crash_at == 'after-reservation':
            patch.setattr(app.state.session_service, 'import_session', interrupted)
        else:
            patch.setattr(web_app, 'set_session_role_cookie', interrupted)
        with pytest.raises(RuntimeError, match='simulated connection'):
            _post(keeper, path, payload)
    assert len(app.state.session_service.repository.list_sessions()) == (1 if crash_at == 'after-reservation' else 2)
    result = _post(keeper, path, payload)
    assert result.status_code == 303 and len(app.state.session_service.repository.list_sessions()) == 2
    assert keeper.get(result.headers['location']).status_code == 200


@pytest.mark.parametrize('kind', ('autosave', 'checkpoint'))
def test_recovering_a_recovery_preserves_ancestor_receipts_without_confusing_identity(table: Table, kind: str) -> None:
    app, keeper, players, sid, db = table
    path, payload = restore_form(keeper, sid, kind, restore_source(table, kind))
    first = _post(keeper, path, payload)
    child = urlsplit(first.headers['location']).path.split('/')[3]
    child_table = app, keeper, players, child, db
    path, payload = restore_form(keeper, child, kind, restore_source(child_table, kind))
    second = _post(keeper, path, payload)
    replay = _post(keeper, path, payload)
    assert second.status_code == replay.status_code == 303
    assert urlsplit(second.headers['location']).path == urlsplit(replay.headers['location']).path
    assert len(app.state.session_service.repository.list_sessions()) == 3


@pytest.mark.parametrize('kind', ('autosave', 'checkpoint'))
@pytest.mark.parametrize('damage', ('receipt', 'unreadable', 'unprotected', 'replaced-access', 'rotated'))
def test_unverifiable_existing_copy_is_never_overwritten_or_granted_access(table: Table, kind: str, damage: str) -> None:
    app, keeper, _, sid, _ = table
    path, payload = restore_form(keeper, sid, kind, restore_source(table, kind))
    first = _post(keeper, path, payload)
    target = urlsplit(first.headers['location']).path.split('/')[3]
    repo = app.state.session_service.repository
    if damage == 'unreadable':
        with repo.session_factory.begin() as db:
            db.get(SessionRecord, target).session_json = 'UNREADABLE_PRIVATE_SAVE'
    elif damage in {'unprotected', 'replaced-access'}:
        from coc_runner.infrastructure.models import SessionRoleAccessRecord
        with repo.session_factory.begin() as db:
            db.delete(db.get(SessionRoleAccessRecord, target))
        if damage == 'replaced-access':
            app.state.session_role_access.reserve(target)
    elif damage == 'rotated':
        access = app.state.session_role_access
        access.rotate_code(target, 'keeper', access.code_for(target, 'keeper'))
    else:
        state = repo.get(target)
        version = state.state_version
        state.audit_log[-1].details['restore_copy_receipt']['source_sha256'] = '0' * 64
        state.state_version += 1
        repo.save(state, expected_version=version, reason='test_damaged_receipt')
    with repo.session_factory() as db:
        before = db.get(SessionRecord, target).session_json
    protected = app.state.session_role_access.protected_session_ids()
    result = _post(keeper, path, payload)
    assert result.status_code == 409 and 'UNREADABLE_PRIVATE_SAVE' not in result.text
    if damage == 'rotated':
        assert '副本的主持人恢复码已轮换' in result.text
    with repo.session_factory() as db:
        assert db.get(SessionRecord, target).session_json == before
    assert app.state.session_role_access.protected_session_ids() == protected


@pytest.mark.parametrize('kind', ('autosave', 'checkpoint'))
def test_recovered_pending_npc_attack_remains_playable_without_changing_original(
    table: Table, kind: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import coc_runner.application.session_service as dice_module
    from tests.test_keeper_clock_resource_refresh import _state, _submit
    from tests.test_wound_consciousness import ACTOR, NPC, _check, _injure, _roller
    from tests.test_keeper_unopposed_npc_attack import _request
    app, keeper, _, sid, _ = table
    prompt_id = _injure(table, monkeypatch)
    for _ in range(6):
        if _state(table).combat_context.round_number == 2 and _state(table).combat_context.current_actor_id == NPC:
            break
        assert _submit(table, 'combat/advance', {}).status_code == 303
    assert _submit(table, 'combat/npc-attack/declare', {'npc_id': NPC,
        'target_actor_id': ACTOR, 'declaration_confirmed': 'true'}).status_code == 303
    _roller(table, 1)
    assert _check(table, prompt_id).status_code == 303
    source_id = restore_source(table, kind)
    path, payload = restore_form(keeper, sid, kind, source_id)
    if kind == 'autosave':
        preview = keeper.get(f'/app/sessions/{sid}/keeper/autosaves', params={'selected': source_id})
        assert '先由 Keeper 处理无法防御的攻击' in preview.text
        assert 'HP 5 / SAN 60 / MP 12 / 幸运 50 · 昏迷、重伤' in preview.text
        assert '调查员1 尚需回应已保存的攻击或战技' not in preview.text
    original = _state(table)
    copied = _post(keeper, path, payload)
    assert copied.status_code == 303 and keeper.get(copied.headers['location']).status_code == 200
    child = urlsplit(copied.headers['location']).path.split('/')[3]
    request = _request(keeper, child, attack_roll_mode='keeper_no_roll')
    monkeypatch.setattr(dice_module, 'roll_damage_expression', lambda *args, **kwargs: 1)
    attack = _post(keeper, f'/app/sessions/{child}/keeper/combat/unopposed-attack',
        request.model_dump(mode='json', exclude_none=True))
    assert attack.status_code == 303
    saved = app.state.session_service.repository.get(child)
    assert saved.state_version == 2 and saved.character_states[ACTOR].current_hit_points == 4
    assert saved.character_states[ACTOR].is_unconscious and saved.combat_context.pending_npc_attack is None
    assert _state(table) == original
    replay = _post(keeper, path, payload)
    assert replay.status_code == 303 and app.state.session_service.repository.get(child) == saved
