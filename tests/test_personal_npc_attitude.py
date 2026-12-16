from __future__ import annotations

from html import escape
from pathlib import Path
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.config import Settings
from coc_runner.domain.models import InvestigatorSkillCheckRequest, SessionState
from coc_runner.infrastructure.local_campaign_archive import export_campaign_bundle, prepare_campaign_restore
from coc_runner.main import create_app
from tests import test_keeper_supervised_npc_social_resolution as social
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_npc_relocation import _move_actor, _relocate
from tests.test_keeper_npc_scene_travel import NPC, OTHER, _setup, _state, _view
from tests.test_private_investigator_declarations import _declare, _visible
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


FIRST, SECOND, THIRD, FOURTH = (f"investigator-{i}" for i in range(1, 5))
TRUST = "只信你保管簿册"
MISTRUST = "怀疑你在替人遮掩"
REASON = "幕后：认出了夹在纸里的旧车票"
REPLY = "林巡官把桌上的账簿合上。"


def _form(client: TestClient, sid: str, **fields: str) -> dict[str, str]:
    game = _state(client, sid)
    return {
        "expected_state_version": str(game.state_version), "operator_id": game.keeper_id,
        "investigator_id": FIRST, "confirmed": "true", "reason": REASON, "stance": TRUST, **fields,
    }


def _path(sid: str, npc: str = social.NPC_ID) -> str:
    return f"/app/sessions/{sid}/keeper/npcs/{npc}/personal-attitude"


def _adjust(client: TestClient, sid: str, npc: str = social.NPC_ID, **fields: str) -> int:
    return client.post(_path(sid, npc), data=_form(client, sid, **fields), follow_redirects=False).status_code


def _npc(client: TestClient, sid: str, actor: str, npc: str = social.NPC_ID) -> dict:
    known = _view(client, sid, actor)["canonical_projection"]["npcs"]
    return next(entry for entry in known if entry["npc_id"] == npc)


def test_private_social_outcome_never_becomes_general_even_for_legacy_clients(client: TestClient) -> None:
    sid = social._start_session(client, participant_count=4)
    assert _declare(client, sid, FIRST).status_code == 303
    pending = _state(client, sid)
    src = inspect_player_turn(pending).source_actions[0]
    social._use_rolls(client, [20])
    receipt = client.app.state.session_service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id=FIRST, skill_name="说服", expected_state_version=pending.state_version,
        source_player_action_id=src.action_id,
    )).authoritative_action
    before = _state(client, sid)
    request = {
        "operator_id": before.keeper_id, "expected_state_version": before.state_version,
        "source_player_action_id": src.action_id, "rule_check_receipt_action_id": receipt.action_id,
        "outcome": "limited_cooperation", "stance": TRUST, "public_response": REPLY, "resolution_confirmed": True,
    }
    url = f"/sessions/{sid}/keeper/npcs/{social.NPC_ID}/social-resolution"
    assert client.post(url, json=request | {"stance_scope": "general"}).status_code == 400
    assert client.post(url, json=request | {"investigator_id": SECOND}).status_code == 422
    assert _state(client, sid) == before
    response = client.post(url, json=request)
    assert response.status_code == 201
    assert response.json()["stance_scope"] == "personal" and response.json()["effective_stance"] == TRUST
    assert response.json()["npc_state"]["stance"] == "戒备"
    game = _state(client, sid)
    assert game.state_version == before.state_version + 1 and not inspect_player_turn(game).source_actions
    assert game.canonical_state.npc_runtime == before.canonical_state.npc_runtime
    assert game.progress_state.npc_attitudes == before.progress_state.npc_attitudes
    assert game.personal_npc_attitudes() == {social.NPC_ID: {FIRST: TRUST}}
    assert game.canonical_state.clue_runtime == before.canonical_state.clue_runtime
    assert not game.authoritative_actions[-1].effects.npc_state_effects
    assert _npc(client, sid, FIRST)["personal_stance"] == TRUST
    assert REPLY in _visible(client, sid, FIRST)
    for other in (SECOND, THIRD, FOURTH):
        payload = _visible(client, sid, other)
        assert TRUST not in payload and REPLY not in payload
        assert TRUST not in client.get(f"/app/sessions/{sid}/investigator/{other}").text
    assert TRUST not in client.get(f"/app/sessions/{sid}").text
    assert client.post(url, json=request).status_code == 409
    assert _state(client, sid) == game


def test_personal_stances_survive_a_public_reply_but_never_appear_in_it(client: TestClient) -> None:
    sid = social._start_session(client)
    assert _adjust(client, sid) == 303
    assert _adjust(client, sid, investigator_id=SECOND, stance=MISTRUST) == 303
    source, receipt = social._declare_and_check(client, sid)
    url = f"/app/sessions/{sid}/keeper"
    page = client.get(url).text
    card = page.split('class="form-stack keeper-npc-social-form"', 1)[1].split("</form>", 1)[0]
    assert f'name="stance" value="{TRUST}"' in card and 'name="stance_scope" value="personal"' in card
    assert MISTRUST not in card and REASON not in card
    new = "可以陪你核对船期"
    result = client.post(f"{url}/npcs/{social.NPC_ID}/social-resolution", data={
        "operator_id": social.KEEPER_ID, "expected_state_version": _state(client, sid).state_version,
        "source_player_action_id": source["action_id"], "rule_check_receipt_action_id": receipt["action_id"],
        "stance_scope": "personal", "stance": new, "public_response": REPLY, "outcome": "limited_cooperation",
        "resolution_confirmed": "true",
    })
    assert result.status_code == 200 and f"对本人的态度：{new}" in result.text
    assert _npc(client, sid, FIRST)["personal_stance"] == new
    assert _npc(client, sid, SECOND)["personal_stance"] == MISTRUST
    for actor in (FIRST, SECOND):
        view = _visible(client, sid, actor)
        assert REPLY in view and TRUST not in view and REASON not in view
        assert (new in view) == (actor == FIRST)
        assert (MISTRUST in view) == (actor == SECOND)
        exported = client.get(f"/app/sessions/{sid}/investigator/{actor}/recap/export?format=json&scope=public")
        assert exported.status_code == 200
        assert all(marker not in exported.text for marker in (new, TRUST, REASON, MISTRUST))
    assert _declare(client, sid, SECOND).status_code == 303
    dialogue = client.get(url).text.split('class="form-stack npc-dialogue-response-form"', 1)[1].split("</form>", 1)[0]
    assert MISTRUST in dialogue and new not in dialogue and REASON not in dialogue


def test_psychology_uses_personal_baseline_without_changing_it(client: TestClient) -> None:
    sid = social._start_session(client)
    assert _adjust(client, sid) == 303
    source, receipt = social._declare_and_check(client, sid, skill_name="心理学")
    fields = dict(source_action_id=source["action_id"], receipt_action_id=receipt["action_id"],
                  outcome="insight_obtained", public_response=REPLY)
    before = _state(client, sid)
    assert social._resolve(client, sid, **fields, stance="戒备").status_code == 400
    assert _state(client, sid) == before
    assert social._resolve(client, sid, **fields, stance=TRUST).status_code == 201
    assert _state(client, sid).personal_npc_attitudes() == before.personal_npc_attitudes()
    assert TRUST not in _visible(client, sid, SECOND)


def test_manual_attitude_respects_identity_location_and_disappears_when_remote(client: TestClient) -> None:
    sid = _setup(client, audience=[FIRST, SECOND])
    initial = _state(client, sid)
    assert _adjust(client, sid, NPC, investigator_id=THIRD) == 400
    assert _adjust(client, sid, NPC, confirmed="false") == 400
    assert _adjust(client, sid, NPC, operator_id=FIRST) == 403
    assert _adjust(client, sid, NPC, investigator_id="not-a-seat") == 400
    assert _adjust(client, sid, NPC, reset_to_general="true") in {400, 422}
    assert _state(client, sid) == initial
    assert _adjust(client, sid, NPC) == 303
    assert _adjust(client, sid, NPC, expected_state_version=str(initial.state_version)) == 409
    assert _npc(client, sid, FIRST, NPC)["personal_stance"] == TRUST
    assert _npc(client, sid, FIRST, OTHER).get("personal_stance") is None
    assert TRUST not in _visible(client, sid, SECOND)
    assert TRUST not in _visible(client, sid, THIRD)
    assert _relocate(client, sid).status_code == 201
    assert TRUST not in _visible(client, sid, FIRST)
    assert _adjust(client, sid, NPC, stance=MISTRUST) == 400
    _move_actor(client, sid, FIRST)
    assert _npc(client, sid, FIRST, NPC)["personal_stance"] == TRUST
    assert TRUST not in _visible(client, sid, SECOND)


def test_restore_permission_tamper_reset_and_rollback(tmp_path: Path) -> None:
    home = tmp_path / "original"
    db = home / "local-data" / "campaigns.sqlite"
    db.parent.mkdir(parents=True)
    app = create_app(Settings(db_url=f"sqlite:///{db.as_posix()}", local_llm_enabled=False))
    marked = '另有安排<img src=x>'
    with TestClient(app) as c:
        sid = social._start_session(c)
        form = _form(c, sid, stance=marked)
        with _network_client(app) as player:
            player.headers["origin"] = LOCAL_ORIGIN
            _join(player, FIRST, sid)
            assert player.post(_path(sid), data=form, follow_redirects=False).status_code == 403
        duplicate = c.post(_path(sid), content=urlencode([*form.items(), ("investigator_id", SECOND)]),
                           headers={"content-type": "application/x-www-form-urlencoded"})
        assert duplicate.status_code == 400
        assert c.post(_path(sid), data=form, follow_redirects=False).status_code == 303
        saved = _state(c, sid)
        for edits in ({"actor_id": FIRST}, {"visibility_scope": "public"}, {"visible_to": [SECOND]}):
            data = saved.model_dump(mode="json")
            data["timeline"][-1].update(edits)
            with pytest.raises(ValidationError, match="个人态度"):
                SessionState.model_validate(data)
        swapped = saved.model_dump(mode="json")
        swapped["timeline"][-1]["personal_npc_attitude"]["investigator_id"] = SECOND
        with pytest.raises(ValidationError, match="交往记录"):
            SessionState.model_validate(swapped)
    bundle = export_campaign_bundle(home, tmp_path / "personal.cocsave")
    restored = tmp_path / "restored"
    restored.mkdir()
    with prepare_campaign_restore(restored, bundle) as archive:
        target = archive.restore().restored_path
    with TestClient(create_app(Settings(db_url=f"sqlite:///{target.as_posix()}", local_llm_enabled=False))) as c:
        assert _state(c, sid) == saved
        for role in ("keeper", f"investigator/{FIRST}"):
            page = c.get(f"/app/sessions/{sid}/{role}").text
            assert escape(marked) in page and marked not in page
            assert (REASON in page) == (role == "keeper")
        assert marked not in _visible(c, sid, SECOND)
        assert _adjust(c, sid, stance="", reset_to_general="true") == 303
        assert not _state(c, sid).personal_npc_attitudes()
        assert marked not in _visible(c, sid, FIRST)
        assert c.post(f"/sessions/{sid}/rollback", json={"target_version": saved.state_version}).status_code == 200
        assert _npc(c, sid, FIRST)["personal_stance"] == marked
        assert marked not in _visible(c, sid, SECOND)
