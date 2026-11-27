from __future__ import annotations

from contextlib import closing
from pathlib import Path
import sqlite3

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.session_continuity import (
    build_campaign_world_memory, build_continuity_record, build_investigator_case_memory,
)
from coc_runner.config import Settings
from coc_runner.domain.models import ArchivedClueMemory, SessionState
from coc_runner.infrastructure.local_campaign_archive import (
    export_campaign_bundle, import_campaign_bundle, restore_campaign_backup,
)
from coc_runner.main import create_app
from tests.test_original_scenario_follow_up import _completed_source, _create_follow_up, _form
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


EARLY_PLAYER_NOTE = "第一场本人保管的老石阶底片"
EARLY_KEEPER_NOTE = "第一场主持人尚未公开的旧告示原话"
ACTORS = tuple(f"investigator-{number}" for number in range(1, 5))


def seed_completed_archive(client: TestClient, history_count: int) -> SessionState:
    sid = _completed_source(client, count=4)
    service = client.app.state.session_service
    source = service.repository.get(sid)
    if not history_count:
        return source
    origins = [f"session-lab-archive-{sequence:04d}" for sequence in range(1, history_count + 1)]
    for actor in ACTORS:
        current = build_investigator_case_memory(source, actor_id=actor)
        records = [current.model_copy(deep=True, update={
            "source_session_id": original, "campaign_sequence_number": n, "scenario_title": f"往期案件 {n}",
        }) for n, original in enumerate(origins, start=1)]
        if actor == ACTORS[0]:
            records[0].known_clues.append(ArchivedClueMemory(title=EARLY_PLAYER_NOTE, summary="负片上留着原始刻度。"))
        source.character_states[actor].case_memory_history = records
    world = build_campaign_world_memory(source, operator_id=source.keeper_id, current_time=source.updated_at)
    source.campaign_world_memory_history = [world.model_copy(deep=True, update={
        "source_session_id": original, "campaign_sequence_number": n, "scenario_title": f"往期世界交接 {n}",
    }) for n, original in enumerate(origins, start=1)]
    source.campaign_world_memory_history[0].npc_memories[0].keeper_notes = [EARLY_KEEPER_NOTE]
    source.continuity = build_continuity_record(
        source, operator_id=source.keeper_id, carried_actor_ids=list(ACTORS), current_time=source.updated_at,
    ).model_copy(update={"sequence_number": history_count + 1, "previous_session_id": origins[-1]})
    version = source.state_version
    source.state_version += 1
    # Seed validated non-production history directly rather than replaying identical cases in every test.
    source = SessionState.model_validate_json(source.model_dump_json())
    service.repository.save(source, reason="synthetic_completed_archive_history", expected_version=version)
    return source


@pytest.mark.parametrize("history_count", [100, 140])
def test_long_campaign_can_continue_without_losing_or_widening_earlier_history(
    tmp_path: Path, history_count: int,
) -> None:
    settings = Settings(db_url=f"sqlite:///{(tmp_path / 'local-data' / 'campaigns.sqlite').as_posix()}", local_llm_enabled=False)
    app = create_app(settings)
    with TestClient(app) as client:
        source = seed_completed_archive(client, history_count)
        sid = _create_follow_up(client, source.session_id, _form(client, source.session_id))
        service = app.state.session_service
        child = service.repository.get(sid)
        assert child.continuity.sequence_number == history_count + 2
        assert len(child.campaign_world_memory_history) == history_count + 1
        assert child.campaign_world_memory_history[:-1] == source.campaign_world_memory_history
        for actor in ACTORS:
            assert child.character_states[actor].case_memory_history[:-1] == source.character_states[actor].case_memory_history
            assert child.character_states[actor].case_memory_history[-1].source_session_id == source.session_id
            assert not child.character_states[actor].clue_ids
        assert service.repository.get(source.session_id) == source
        assert _create_follow_up(client, source.session_id, _form(client, source.session_id)) == sid

    bundle = export_campaign_bundle(tmp_path, tmp_path / "long-campaign.cocsave")
    target = tmp_path / "migrated"
    backup = import_campaign_bundle(target, bundle)
    restored = restore_campaign_backup(target, backup.path)
    assert restored.session_count == 2
    with closing(sqlite3.connect(restored.restored_path.as_uri() + "?mode=ro", uri=True)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    reopened = create_app(Settings(db_url=f"sqlite:///{restored.restored_path.as_posix()}", local_llm_enabled=False))
    with TestClient(reopened) as client:
        service = reopened.state.session_service
        assert service.repository.get(sid) == child
        assert service.repository.get(source.session_id) == source
        base = f"/app/sessions/{sid}"
        archive = client.get(base + "/keeper/world-history", params={"page": 999999})
        assert archive.status_code == 200 and "第 1 场归档" in archive.text and EARLY_KEEPER_NOTE in archive.text
        for actor, knows in zip(ACTORS, (True, False, False, False), strict=True):
            with _network_client(reopened) as player:
                player.get(base + "/join")
                assert player.post(base + "/join", headers={"origin": LOCAL_ORIGIN}, data={
                    "code": reopened.state.session_role_access.code_for(sid, actor),
                }).status_code == 200
                own = player.get(base + f"/investigator/{actor}/case-history", params={"q": EARLY_PLAYER_NOTE})
                assert own.status_code == 200 and ("往期案件 1<" in own.text) == knows
                assert EARLY_KEEPER_NOTE not in own.text
                denied = player.get(base + "/keeper/world-history")
                assert denied.status_code == 403 and EARLY_KEEPER_NOTE not in denied.text
