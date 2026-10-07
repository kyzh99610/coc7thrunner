from __future__ import annotations

import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import build_player_turn_token, inspect_player_turn
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    InvestigatorCombinedSkillCheckRequest,
    InvestigatorPromptedOpposedCheckRequest,
    KeeperCombinedSkillCheckPromptCancelRequest,
    KeeperOpposedCheckPromptCancelRequest,
)
from tests.test_keeper_supervised_player_turn import _session, _start_session
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_keeper_supervised_opposed_check import RecordingOpposedDiceBackend
from tests.test_supervised_combined_skill_check_prompt_workflow import _request_prompt as _combined_prompt
from tests.test_keeper_supervised_opposed_check import _request_prompt as _opposed_prompt
from tests.test_supervised_san_check_workflow import (
    _create_active_session, _perform_prompt, _request_san_check, _use_fixed_san_roll,
)


def _form(client: TestClient, sid: str, actor: str) -> dict[str, str]:
    html = client.get(f"/app/sessions/{sid}/investigator/{actor}").text
    return {
        name: re.search(rf'name="{name}" value="([^"]+)"', html).group(1)
        for name in ("expected_state_version", "expected_player_turn_token")
    }


def _submit(client: TestClient, sid: str, actor: str, form: dict[str, str]) -> Any:
    return client.post(f"/app/sessions/{sid}/investigator/{actor}/action", data={
        **form, "action_text": f"{actor} 核对自己所在现场的记录，不代替其他人行动。",
    }, follow_redirects=False)


def _revision(client: TestClient, sid: str, actor: str) -> str:
    page = client.get(f"/app/sessions/{sid}/investigator/{actor}")
    return re.search(r'data-visible-revision="([a-f0-9]{64})"', page.text).group(1)


def _live(client: TestClient, sid: str, actor: str, version: int, revision: str) -> Any:
    response = client.get(f"/app/sessions/{sid}/investigator/{actor}/live",
                          params={"since": version, "since_view": revision})
    assert response.status_code == 200
    return response.json()


def _prompt(client: TestClient, sid: str, kind: str) -> Any:
    session = _session(client, sid)
    if kind == "san":
        return _request_san_check(client, sid, session.keeper_id, "investigator-1")
    source = next(action for action in inspect_player_turn(session).source_actions
                  if action.actor_id == "investigator-1")
    if kind == "combined":
        return _combined_prompt(client, sid, source.action_id).authoritative_action
    return _opposed_prompt(client, sid, source.action_id).authoritative_action


def _cancel(client: TestClient, sid: str, kind: str, prompt: Any) -> None:
    service = client.app.state.session_service
    current = _session(client, sid)
    params = {"operator_id": current.keeper_id, "expected_state_version": current.state_version}
    if kind == "san":
        response = client.post(f"/app/sessions/{sid}/keeper/san-check-prompts/{prompt['action_id']}/cancel",
                               data=params, follow_redirects=False)
        assert response.status_code == 303
    elif kind == "combined":
        service.cancel_investigator_combined_skill_check(
            sid, prompt.action_id, KeeperCombinedSkillCheckPromptCancelRequest(**params),
        )
    else:
        service.cancel_investigator_opposed_check_prompt(
            sid, prompt.action_id, KeeperOpposedCheckPromptCancelRequest(**params),
        )


@pytest.mark.parametrize("template", ["whispering_guesthouse", "midnight_archive", "blackout_clinic"])
def test_original_modules_keep_all_peer_forms_usable_after_private_san_prompt(
    client: TestClient, template: str,
) -> None:
    sid, keeper, actors = _create_active_session(client, party_size=4, scenario_template=template)
    forms = {actor: _form(client, sid, actor) for actor in actors[1:]}
    before = _session(client, sid).model_dump(mode="json")
    prompt = _request_san_check(client, sid, keeper, actors[0], source_label="仅一号知道的异常回声")
    for actor in actors[1:]:
        assert "仅一号知道的异常回声" not in client.get(f"/app/sessions/{sid}/investigator/{actor}").text
        response = _submit(client, sid, actor, forms[actor])
        assert response.status_code == 303
        assert "demo_result=action-submitted" in response.headers["location"]
    saved = _session(client, sid).model_dump(mode="json")
    assert saved["character_states"] == before["character_states"]
    assert saved["current_scene"] == before["current_scene"]
    assert saved["scenario"] == before["scenario"]
    assert saved["reviewed_actions"] == before["reviewed_actions"]
    assert sum(action["action_id"] == prompt["action_id"] for action in saved["authoritative_actions"]) == 1


@pytest.mark.parametrize("kind", ["san", "combined", "opposed"])
@pytest.mark.parametrize("cancelled", [False, True])
def test_effect_free_prompt_lifecycle_does_not_discard_other_players_inputs(
    client: TestClient, kind: str, cancelled: bool,
) -> None:
    sid = _start_session(client)
    assert _submit(client, sid, "investigator-1", _form(client, sid, "investigator-1")).status_code == 303
    peer_form = _form(client, sid, "investigator-2")
    peer_revision = _revision(client, sid, "investigator-2")
    own_revision = _revision(client, sid, "investigator-1")
    before = _session(client, sid)
    token = build_player_turn_token(before)
    prompt = _prompt(client, sid, kind)
    if cancelled:
        _cancel(client, sid, kind, prompt)
    current = _session(client, sid)
    assert current.character_states == before.character_states
    assert current.current_scene == before.current_scene
    assert current.scenario == before.scenario
    assert build_player_turn_token(current) == token
    peer_live = _live(client, sid, "investigator-2", before.state_version, peer_revision)
    assert peer_live["changed"] is False
    assert "html" not in peer_live
    assert peer_live["state_version"] == current.state_version
    if not cancelled:
        own_live = _live(client, sid, "investigator-1", before.state_version, own_revision)
        assert own_live["changed"] is True
        assert "html" in own_live
    assert _session(client, sid) == current
    assert _submit(client, sid, "investigator-2", peer_form).status_code == 303
    saved = _session(client, sid).model_dump_json()
    assert _submit(client, sid, "investigator-2", peer_form).status_code == 409
    assert _session(client, sid).model_dump_json() == saved


@pytest.mark.parametrize("kind", ["san", "combined", "opposed"])
def test_prompt_execution_preserves_state_effect_rebase_rules(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, kind: str,
) -> None:
    sid = _start_session(client)
    assert _submit(client, sid, "investigator-1", _form(client, sid, "investigator-1")).status_code == 303
    peer_form = _form(client, sid, "investigator-2")
    token = build_player_turn_token(_session(client, sid))
    peer_revision = _revision(client, sid, "investigator-2")
    prompt = _prompt(client, sid, kind)
    service = client.app.state.session_service
    current = _session(client, sid)
    if kind == "san":
        _use_fixed_san_roll(client, monkeypatch, total=90, loss=1)
        assert _perform_prompt(client, sid, "investigator-1", prompt).status_code == 303
    elif kind == "combined":
        service.dice_execution_backend = RecordingDiceBackend(20)
        service.perform_investigator_combined_skill_check(sid, InvestigatorCombinedSkillCheckRequest(
            actor_id="investigator-1", combined_skill_prompt_action_id=prompt.action_id,
            expected_state_version=current.state_version,
        ))
    else:
        service.dice_execution_backend = RecordingOpposedDiceBackend((20, 30))
        service.perform_investigator_prompted_opposed_check(sid, InvestigatorPromptedOpposedCheckRequest(
            actor_id="investigator-1", opposed_check_prompt_action_id=prompt.action_id,
            expected_state_version=current.state_version,
        ))
    if kind == "opposed":
        # A no-effect receipt stays rebasable like a direct check, not a reroll.
        assert build_player_turn_token(_session(client, sid)) == token
        with pytest.raises(ConflictError):
            service.perform_investigator_prompted_opposed_check(sid, InvestigatorPromptedOpposedCheckRequest(
                actor_id="investigator-1", opposed_check_prompt_action_id=prompt.action_id,
                expected_state_version=_session(client, sid).state_version,
            ))
        assert len(service.dice_execution_backend.requests) == 1
    else:
        assert build_player_turn_token(_session(client, sid)) != token
    live = _live(client, sid, "investigator-2", int(peer_form["expected_state_version"]), peer_revision)
    if kind == "san":
        # Private numeric changes still invalidate forms without leaking the SAN source.
        assert live["changed"] is True
        assert "雾中失踪者的声音" not in live["html"]
    elif kind == "combined":
        assert live["changed"] is True
    before = _session(client, sid).model_dump_json()
    rejected = _submit(client, sid, "investigator-2", peer_form)
    if kind == "opposed":
        assert rejected.status_code == 303
        return
    assert rejected.status_code == 409
    assert "investigator-2 核对自己所在现场的记录" in rejected.text
    assert _session(client, sid).model_dump_json() == before
