from __future__ import annotations

from html import escape
from pathlib import Path
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.config import Settings
from coc_runner.domain.models import CampaignNpcMemory, SessionState
from coc_runner.domain.npc_attitude import prior_attitude_options
from coc_runner.infrastructure.local_campaign_archive import export_campaign_bundle, prepare_campaign_restore
from coc_runner.main import create_app
from tests.helpers import make_participant
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_campaign_roster import create_child, request_for
from tests.test_keeper_supervised_campaign_world_memory import KEEPER_ID, SOURCE_ID, _follow_up, _resolve, _start_source
from tests.test_keeper_supervised_improvised_npc_continuity import NPC_NAME, _activate, _recall, _register, _snapshot
from tests.test_keeper_supervised_returning_npc_reentry import _returning_scenario
from tests.test_personal_npc_attitude import (
    FIRST, MISTRUST, REASON, SECOND, THIRD, TRUST, _adjust, _npc, _path, _state, _visible,
)
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def _finish(client: TestClient, count: int = 2, *, stance: str = TRUST) -> tuple[dict, str]:
    sid = _start_source(client, participant_count=count)
    result = _register(client, sid, expected_state_version=_state(client, sid).state_version,
                       operator_id=KEEPER_ID, introduce_now=True, introduction_confirmed=True)
    assert result.status_code == 200
    npc = next(n.npc_id for n in _state(client, sid).scenario.npcs if n.name == NPC_NAME)
    assert _adjust(client, sid, npc, stance=stance) == 303
    if count > 1:
        assert _adjust(client, sid, npc, investigator_id=SECOND, stance=MISTRUST) == 303
    return _resolve(client, sid), npc


def _form(game: SessionState, actor: str = FIRST) -> dict[str, str]:
    return {"operator_id": game.keeper_id, "investigator_id": actor, "carry_confirmed": "true",
            "source_session_id": SOURCE_ID, "expected_state_version": str(game.state_version)}


def _place(client: TestClient, sid: str, npc: str) -> None:
    result = client.post(f"/app/sessions/{sid}/keeper/npcs/{npc}/state", data={
        "operator_id": KEEPER_ID, "expected_state_version": _state(client, sid).state_version,
        "stance": "戒备", "known_to_investigators": "true", "present_in_current_scene": "true",
        "update_confirmed": "true", "public_note": "值班员把录音带收进包里。",
    }, follow_redirects=False)
    assert result.status_code == 303


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_only_selected_acquaintance_returns_and_only_when_meeting(client: TestClient, count: int) -> None:
    source, npc = _finish(client, count)
    child = _activate(client, _follow_up(client, source))
    sid = child["session_id"]
    url = _path(sid, npc)
    assert not prior_attitude_options(_state(client, sid))
    assert _recall(client, child, npc).status_code == 200
    before = _state(client, sid)
    assert not before.personal_npc_attitudes() and REASON not in before.model_dump_json()
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert page.count("沿用前案交情") == min(count, 2)
    assert "沿用前案交情 · 1 席 · 调查员1" in page
    assert 'name="carry_confirmed" value="true" required' in page
    assert client.post(url, data=_form(before), follow_redirects=False).status_code == 303
    saved = _state(client, sid)
    assert saved.personal_npc_attitudes() == {npc: {FIRST: TRUST}}
    assert saved.state_version == before.state_version + 1
    assert saved.canonical_state == before.canonical_state
    assert not saved.canonical_state.npc_runtime[npc].present_in_scene
    assert saved.timeline[-1].visibility_scope.value == "kp_only"
    assert _snapshot(client, SOURCE_ID) == source
    assert client.post(url, data=_form(before)).status_code == 409
    assert client.post(url, data=_form(saved)).status_code == 400
    assert _state(client, sid) == saved
    assert TRUST not in _visible(client, sid, FIRST)
    _place(client, sid, npc)
    for p in saved.participants:
        view = _visible(client, sid, p.actor_id)
        assert (TRUST in view) == (p.actor_id == FIRST)
        assert not any(x in view for x in (MISTRUST, REASON, "keeper_personal_stances"))
        exported = client.get(f"/app/sessions/{sid}/investigator/{p.actor_id}/recap/export?format=json&scope=public")
        assert exported.status_code == 200 and TRUST not in exported.text and MISTRUST not in exported.text
    assert _npc(client, sid, FIRST, npc)["personal_stance"] == TRUST
    assert _adjust(client, sid, npc, stance="", reset_to_general="true") == 303
    assert client.post(url, data=_form(_state(client, sid))).status_code == 400
    assert TRUST not in _visible(client, sid, FIRST)


def test_same_name_replacement_does_not_inherit_even_after_introduction(client: TestClient) -> None:
    source, npc = _finish(client)
    replacement = "investigator-new"
    request = request_for(source, retire=[FIRST], new=[make_participant(replacement, "调查员1")])
    sid = create_child(client, source, request | {"operator_id": KEEPER_ID})
    child = _activate(client, _snapshot(client, sid))
    assert _recall(client, child, npc).status_code == 200
    assert NPC_NAME not in _visible(client, sid, replacement)
    _place(client, sid, npc)
    game = _state(client, sid)
    assert set(prior_attitude_options(game)[npc]) == {SECOND}
    for actor in (FIRST, replacement):
        assert client.post(_path(sid, npc), data=_form(game, actor)).status_code == 400
    assert client.post(_path(sid, npc), data=_form(game, SECOND)).status_code == 200
    assert MISTRUST in _visible(client, sid, SECOND)
    assert MISTRUST not in _visible(client, sid, replacement)


def test_never_revive_a_skipped_stance_from_an_older_encounter(client: TestClient) -> None:
    source, npc = _finish(client)
    second = _activate(client, _follow_up(client, source, scenario=_returning_scenario()))
    assert _recall(client, second, npc).status_code == 200
    sid = second["session_id"]
    assert client.post(_path(sid, npc), data=_form(_state(client, sid))).status_code == 200
    third = _activate(client, _follow_up(client, _resolve(client, sid)))
    assert _recall(client, third, npc, source_session_id=sid).status_code == 200
    game = _state(client, third["session_id"])
    assert set(prior_attitude_options(game)[npc]) == {FIRST}
    url = _path(game.session_id, npc)
    assert client.post(url, data=_form(game)).status_code == 400
    assert client.post(url, data=_form(game, SECOND) | {"source_session_id": sid}).status_code == 400
    assert client.post(url, data=_form(game) | {"source_session_id": sid}).status_code == 200


def test_legacy_archive_missing_scope_and_identity_mismatches_fail_closed(client: TestClient) -> None:
    source, npc = _finish(client)
    child = _activate(client, _follow_up(client, source))
    assert _recall(client, child, npc).status_code == 200
    game = _state(client, child["session_id"])
    memory = next(n for n in game.campaign_world_memory_history[-1].npc_memories if n.source_npc_id == npc)
    raw = memory.model_dump(mode="json")
    for audience in (None, [FIRST]):
        with pytest.raises(ValidationError, match="原知情调查员"):
            CampaignNpcMemory.model_validate(raw | {"known_to_actor_ids": audience})
    del raw["keeper_personal_stances"]
    assert "keeper_personal_stances" not in CampaignNpcMemory.model_validate(raw).model_dump()
    next(n for n in game.scenario.npcs if n.npc_id == npc).name = "不是原来的人"
    assert not prior_attitude_options(game)


def test_keeper_only_reject_mixed_fields_and_recover_without_private_notes(tmp_path: Path) -> None:
    home = tmp_path / "original"
    db = home / "local-data" / "campaigns.sqlite"
    db.parent.mkdir(parents=True)
    marked = "只替你开门<img src=x>"
    app = create_app(Settings(db_url=f"sqlite:///{db.as_posix()}", local_llm_enabled=False))
    with TestClient(app) as c:
        source, npc = _finish(c, 3, stance=marked)
        child = _activate(c, _follow_up(c, source))
        assert _recall(c, child, npc).status_code == 200
        sid = child["session_id"]
        game = _state(c, sid)
        url, form = _path(sid, npc), _form(game)
        with _network_client(app) as player:
            player.headers["origin"] = LOCAL_ORIGIN
            _join(player, SECOND, sid)
            assert player.post(url, data=form, follow_redirects=False).status_code == 403
        for override in ({"stance": TRUST}, {"reset_to_general": "true"}, {"operator_id": FIRST},
                         {"carry_confirmed": "false"}, {"source_session_id": "session-other"},
                         {"investigator_id": THIRD}):
            assert c.post(url, data=form | override).status_code in {400, 403, 422}
        assert c.post(url, content=urlencode([*form.items(), ("investigator_id", SECOND)]),
                      headers={"content-type": "application/x-www-form-urlencoded"}).status_code == 400
        assert _state(c, sid) == game
        page = c.get(f"/app/sessions/{sid}/keeper").text
        assert escape(marked) in page and marked not in page and REASON not in page
    bundle = export_campaign_bundle(home, tmp_path / "prior.cocsave")
    restored = tmp_path / "restored"
    restored.mkdir()
    with prepare_campaign_restore(restored, bundle) as archive:
        target = archive.restore().restored_path
    with TestClient(create_app(Settings(db_url=f"sqlite:///{target.as_posix()}", local_llm_enabled=False))) as c:
        assert c.post(url, data=form, follow_redirects=False).status_code == 303
        assert _state(c, sid).personal_npc_attitudes()[npc] == {FIRST: marked}
        assert c.post(f"/sessions/{sid}/rollback", json={"target_version": game.state_version}).status_code == 200
        rolled_back = _state(c, sid)
        assert not rolled_back.personal_npc_attitudes()
        assert prior_attitude_options(rolled_back)[npc][FIRST].stance == marked
