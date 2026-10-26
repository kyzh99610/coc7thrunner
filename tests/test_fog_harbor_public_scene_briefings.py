from __future__ import annotations

import json

from fastapi.testclient import TestClient

from coc_runner.domain.models import KeeperClueRevealRequest, ViewerRole
from tests.test_keeper_narration_npc_outcome import _setup, _state


def _reveal(client: TestClient, sid: str, suffix: str) -> None:
    state = _state(client, sid)
    client.app.state.session_service.reveal_keeper_clue(
        sid, f"clue.fog_harbor_{suffix}", KeeperClueRevealRequest(
            operator_id=state.keeper_id, expected_state_version=state.state_version,
            reveal_confirmed=True,
        ),
    )


def _player_text(client: TestClient, sid: str) -> tuple[str, str]:
    view = client.app.state.session_service.get_session_view(
        sid, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR,
    )
    page = client.get(f"/app/sessions/{sid}/investigator/investigator-1")
    assert page.status_code == 200
    return json.dumps(view.model_dump(mode="json"), ensure_ascii=False), page.text


def test_unlocked_scene_briefings_do_not_disclose_uninvestigated_clues(client: TestClient) -> None:
    sid = _setup(client)
    _reveal(client, sid, "unsent_message")
    _reveal(client, sid, "missing_ledger_page")
    state = _state(client, sid)
    assert "beat.fog_harbor_tower_mechanism" not in state.progress_state.completed_beats
    for text in _player_text(client, sid):
        assert "旧钟楼机械层" in text
        assert "最低潮前二十分钟" not in text
        assert "新铜销" not in text

    keeper = client.app.state.session_service.get_session_view(
        sid, viewer_id=state.keeper_id, viewer_role=ViewerRole.KEEPER,
    )
    keeper_text = json.dumps(keeper.model_dump(mode="json"), ensure_ascii=False)
    assert "最低潮前二十分钟" in keeper_text and "三短一长" in keeper_text
    _reveal(client, sid, "tide_mechanism")
    state = _state(client, sid)
    assert "beat.fog_harbor_tower_mechanism" in state.progress_state.completed_beats
    assert "beat.fog_harbor_rescue" not in state.progress_state.completed_beats
    for text in _player_text(client, sid):
        assert "最低潮前二十分钟" in text
        assert "退潮潮洞" in text
        assert "三短一长" not in text
        assert "余温" not in text
        assert "受潮货签" not in text


def test_actual_discovery_still_discloses_the_original_clue_evidence(client: TestClient) -> None:
    sid = _setup(client)
    for suffix in ("unsent_message", "missing_ledger_page", "tide_mechanism", "cave_signal", "smuggling_manifest"):
        _reveal(client, sid, suffix)
    for text in _player_text(client, sid):
        assert "最低潮前二十分钟" in text
        assert "三短一长" in text
        assert "受潮货签" in text
