from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from coc_runner.application.session_role_access import SessionRoleAccessService
from coc_runner.config import Settings
from coc_runner.domain.keeper_review_workcopy import KeeperReviewCopyExpectation, KeeperReviewText
from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.infrastructure.local_campaign_archive import export_campaign_bundle, import_campaign_bundle, restore_campaign_backup
from coc_runner.infrastructure.database import Database
from coc_runner.infrastructure.session_role_access_repository import SqlAlchemySessionRoleAccessRepository
from coc_runner.main import create_app
from tests.test_authored_npc_schedule import state
from tests.test_paused_turn_reentry import _prepare_paused_case, _role, isolated_db
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


TEXT = '私存叙事：等两队再核对一次 <保留未定稿>'
NOTES = '只供 Keeper 重新核对，不交付玩家。'


def test_signed_keeper_can_resume_private_text_without_touching_game(isolated_db: Path) -> None:
    settings = Settings(db_url='sqlite:///' + isolated_db.as_posix(), local_llm_enabled=False)
    sid, draft_id, codes, before = _prepare_paused_case(settings, 'whispering_guesthouse')
    base = f'/app/sessions/{sid}'
    review = base + f'/draft-actions/{draft_id}/review'
    form = {'reviewer_id': before.keeper_id, 'decision': 'save-copy', 'final_text': TEXT, 'editor_notes': NOTES,
            'review_workcopy_revision': '0', 'keep_review_draft': 'true', 'review_context_confirmed': 'true'}
    first = create_app(settings)
    with _network_client(first) as keeper, _network_client(first) as player, _network_client(first) as stranger:
        path = _role(keeper, sid, 'keeper', codes['keeper'])
        own = _role(player, sid, 'investigator-1', codes['investigator-1'])
        assert '保存私人审稿副本' in keeper.get(path).text
        assert player.post(review, data=form, follow_redirects=False).status_code == 403
        stranger.headers['origin'] = LOCAL_ORIGIN
        assert stranger.get('/app/sessions').status_code == 200
        assert stranger.post(review, data=form, follow_redirects=False).status_code == 403
        assert TEXT not in player.get(own).text
        saved = keeper.post(review, data=form, follow_redirects=False)
        assert saved.status_code == 303 and saved.headers['location'] == path + '#keeper-draft-review'
        assert state(keeper, sid) == before
        assert keeper.post(review, data=form | {'final_text': '旧标签页试图覆盖'}, follow_redirects=False).status_code == 409
        assert state(keeper, sid) == before

    restarted = create_app(settings)
    with _network_client(restarted) as keeper, _network_client(restarted) as player:
        path = _role(keeper, sid, 'keeper', codes['keeper'])
        own = _role(player, sid, 'investigator-1', codes['investigator-1'])
        page = keeper.get(path)
        assert page.headers['cache-control'] == 'no-store' and 'Cookie' in page.headers['vary']
        assert '载入已保存的私人审稿' in page.text and '&lt;保留未定稿&gt;' in page.text and NOTES in page.text
        assert page.text.index('保存私人审稿副本') < page.text.index('>采用修改后文本')
        assert '只保存为审查备注 · 稍后实现' not in page.text
        assert TEXT not in page.text and 'name="review_context_confirmed" value="true" required' in page.text
        hint = page.text.split('name="review_workcopy_revision"', 1)[1][:30]
        assert 'value="1"' in hint
        for body in (player.get(own).text, player.get(own + '/recap/export?format=json').text,
                     player.get(own + '/recap/export?format=json&scope=public').text,
                     restarted.state.session_service.get_session_view(sid, viewer_id='investigator-1',
                         viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()):
            assert '保留未定稿' not in body and NOTES not in body
        assert keeper.post(path + '/lifecycle', data={'operator_id': before.keeper_id,
            'expected_state_version': before.state_version, 'target_status': 'active'}, follow_redirects=False).status_code == 303
        resumed = state(keeper, sid)
        regenerated = keeper.post(f'/sessions/{sid}/draft-actions/{draft_id}/review', json={
            'reviewer_id': before.keeper_id, 'decision': 'regenerate', 'expected_state_version': resumed.state_version,
        })
        assert regenerated.status_code == 200, regenerated.status_code
        active = state(keeper, sid)
        replacement = active.draft_actions[-1]
        assert replacement.supersedes_draft_id == draft_id
        page = keeper.get(path).text
        assert f'data-draft-id="{replacement.draft_id}"' in page and '载入已保存的私人审稿' in page
        updated_review = base + f'/draft-actions/{replacement.draft_id}/review'
        assert keeper.post(review, data=form | {'review_workcopy_revision': '1'}, follow_redirects=False).status_code == 409
        removed = keeper.post(updated_review, data=form | {'decision': 'discard-copy', 'review_workcopy_revision': '1'},
                               follow_redirects=False)
        assert removed.status_code == 303
        page = keeper.get(path).text
        assert '载入已保存的私人审稿' not in page and '保留未定稿' not in page
        assert 'name="review_workcopy_revision" value="2"' in page
        assert keeper.post(updated_review, data=form, follow_redirects=False).status_code == 409
        assert state(keeper, sid) == active


def test_review_text_is_in_portable_backups_and_older_backups_still_restore(isolated_db: Path) -> None:
    room = isolated_db.parent / 'portable'
    db = room / 'local-data/campaigns.sqlite'
    settings = Settings(db_url='sqlite:///' + db.as_posix(), local_llm_enabled=False)
    sid, draft_id, codes, before = _prepare_paused_case(settings, 'whispering_guesthouse')
    review = f'/app/sessions/{sid}/draft-actions/{draft_id}/review'
    form = {'reviewer_id': before.keeper_id, 'decision': 'save-copy', 'final_text': TEXT, 'editor_notes': NOTES,
            'review_workcopy_revision': '0', 'keep_review_draft': 'true'}
    with _network_client(create_app(settings)) as keeper:
        _role(keeper, sid, 'keeper', codes['keeper'])
        assert keeper.post(review, data=form, follow_redirects=False).status_code == 303
    portable = export_campaign_bundle(room, isolated_db.parent / 'workcopy.cocsave')
    restored_room = isolated_db.parent / 'restored'
    imported = import_campaign_bundle(restored_room, portable)
    assert imported.session_count == 1
    restored_db = restore_campaign_backup(restored_room, imported.path).restored_path
    restored_settings = settings.model_copy(update={'db_url': 'sqlite:///' + restored_db.as_posix()})
    with _network_client(create_app(restored_settings)) as keeper:
        path = _role(keeper, sid, 'keeper', codes['keeper'])
        assert '载入已保存的私人审稿' in keeper.get(path).text
        assert state(keeper, sid) == before

    revoked_room = isolated_db.parent / 'revoked-installation'
    old_bundle = import_campaign_bundle(revoked_room, portable)
    revoked_db = restore_campaign_backup(revoked_room, old_bundle.path).restored_path
    revoked_settings = settings.model_copy(update={'db_url': 'sqlite:///' + revoked_db.as_posix()})
    database = Database(revoked_settings.db_url)
    try:
        access = SessionRoleAccessService(SqlAlchemySessionRoleAccessRepository(database.session_factory))
        fresh_code = access.rotate_code(sid, 'keeper', codes['keeper'])
    finally:
        database.engine.dispose()
    # Restore the older bundle while no app holds a connection to the installation.
    assert restore_campaign_backup(revoked_room, old_bundle.path).session_count == 1
    revoked_app = create_app(revoked_settings)
    with _network_client(revoked_app) as old_keeper, _network_client(revoked_app) as new_keeper:
        old_keeper.headers['origin'] = LOCAL_ORIGIN
        assert old_keeper.get('/app/sessions').status_code == 200
        denied = old_keeper.post('/app/join', data={'code': codes['keeper']}, follow_redirects=False)
        assert denied.status_code != 303 and '保留未定稿' not in denied.text
        private = old_keeper.get(f'/app/sessions/{sid}/keeper')
        assert private.status_code == 403 and '保留未定稿' not in private.text
        confirmed = _role(new_keeper, sid, 'keeper', fresh_code)
        assert '载入已保存的私人审稿' in new_keeper.get(confirmed).text
        assert state(new_keeper, sid) == before

    legacy_room = isolated_db.parent / 'legacy'
    legacy_import = import_campaign_bundle(legacy_room, portable)
    legacy_db = restore_campaign_backup(legacy_room, legacy_import.path).restored_path
    with closing(sqlite3.connect(legacy_db)) as destination, destination:
        destination.execute('DROP TABLE keeper_review_workcopies')
    legacy_bundle = export_campaign_bundle(legacy_room, isolated_db.parent / 'legacy.cocsave')
    closed_room = isolated_db.parent / 'closed-installation'
    current_package = import_campaign_bundle(closed_room, portable)
    restore_campaign_backup(closed_room, current_package.path)
    old_backup = import_campaign_bundle(closed_room, legacy_bundle)
    upgraded = restore_campaign_backup(closed_room, old_backup.path)
    assert upgraded.session_count == 1
    upgraded_settings = settings.model_copy(update={'db_url': 'sqlite:///' + upgraded.restored_path.as_posix()})
    with _network_client(create_app(upgraded_settings)) as keeper:
        path = _role(keeper, sid, 'keeper', codes['keeper'])
        page = keeper.get(path).text
        assert '保存私人审稿副本' in page and '载入已保存的私人审稿' not in page
        assert state(keeper, sid) == before


def test_old_editor_cannot_publish_over_a_newer_private_copy(isolated_db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(db_url='sqlite:///' + isolated_db.as_posix(), local_llm_enabled=False)
    sid, draft_id, codes, paused = _prepare_paused_case(settings, 'whispering_guesthouse')
    review = f'/app/sessions/{sid}/draft-actions/{draft_id}/review'
    app = create_app(settings)
    with _network_client(app) as old_tab, _network_client(app) as new_tab:
        keep = _role(old_tab, sid, 'keeper', codes['keeper'])
        assert old_tab.post(keep + '/lifecycle', data={'operator_id': paused.keeper_id,
            'expected_state_version': paused.state_version, 'target_status': 'active'}, follow_redirects=False).status_code == 303
        _role(new_tab, sid, 'keeper', codes['keeper'])
        before = state(old_tab, sid)
        assert 'name="review_workcopy_revision" value="0"' in old_tab.get(keep).text
        review_fields = {'reviewer_id': before.keeper_id, 'expected_state_version': before.state_version,
                         'keep_review_draft': 'true', 'review_context_confirmed': 'true', 'review_workcopy_revision': '0'}
        saved = new_tab.post(review, data=review_fields | {'decision': 'save-copy', 'final_text': TEXT, 'editor_notes': NOTES},
                             follow_redirects=False)
        assert saved.status_code == 303 and state(old_tab, sid) == before
        stale = old_tab.post(review, data=review_fields | {'decision': 'edit', 'final_text': '旧标签页已经过时的答复'},
                             follow_redirects=False)
        assert stale.status_code == 409 and '私人审稿副本已更新' in stale.text
        assert state(old_tab, sid) == before
        assert '旧标签页已经过时的答复' in stale.text and '载入已保存的私人审稿' in stale.text
        refused_reject = old_tab.post(review, data=review_fields | {'decision': 'reject'}, follow_redirects=False)
        assert refused_reject.status_code == 409 and state(old_tab, sid) == before

        repository = app.state.session_service.repository
        commit_review = repository.save
        latest_text = '核对新副本后才决定采用的主持文字。'

        def save_other_tab_first(
            session: SessionState, *, reason: str, expected_version: int, review_copy: KeeperReviewCopyExpectation,
        ) -> None:
            assert review_copy.revision == 1 and reason == 'draft_review_edited'
            app.state.keeper_review_workcopy_service.save(sid, draft_id, keeper_id=before.keeper_id,
                expected_revision=1, text=KeeperReviewText(final_text=latest_text))
            commit_review(session, reason=reason, expected_version=expected_version, review_copy=review_copy)

        with monkeypatch.context() as writer:
            writer.setattr(repository, 'save', save_other_tab_first)
            interleaved = new_tab.post(review, data=review_fields | {'decision': 'edit', 'final_text': TEXT,
                                                                   'review_workcopy_revision': '1'}, follow_redirects=False)
        assert interleaved.status_code == 409 and state(old_tab, sid) == before
        assert latest_text in interleaved.text
        accepted = new_tab.post(review, data=review_fields | {'decision': 'edit', 'final_text': latest_text,
                                                              'review_workcopy_revision': '2'}, follow_redirects=False)
        assert accepted.status_code == 303
        final = state(old_tab, sid)
        assert final.state_version == before.state_version + 1 and final.reviewed_actions[-1].final_text == latest_text
