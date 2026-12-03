from __future__ import annotations

from html import escape
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.application.clue_share_workflow import pending_clue_share_requests
from coc_runner.domain.models import ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.domain.scenario_authoring_limits import MAX_CLUE_HANDOUT_LENGTH
from coc_runner.domain.scenario_workcopy import ScenarioWorkCopy
from coc_runner.main import create_app
from tests.test_authored_opening_time import activate
from tests.test_fog_harbor_multi_investigator_round import _submit
from tests.test_fog_harbor_opening_routes import _resolve, _source
from tests.test_investigator_navigation_and_recap import _join
from tests.test_investigator_travel_request import state
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, draft_payload, form_payload
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


HANDOUT = '封存单第八联：渡口回执原样记录。\n<image onerror="no()">是纸上的印章符号，不是标记。'
QUERY = "封存单第八联"


def _draft() -> ScenarioAuthoringDraft:
    payload = draft_payload()
    payload["clues"][0]["player_handout"] = HANDOUT
    return ScenarioAuthoringDraft.model_validate(payload)


def test_import_edit_workcopy_and_export_handout_without_materializing_a_game(client: TestClient) -> None:
    draft = _draft()
    assert parse_draft(draft_form_values(draft) | {"clue_1_player_handout": HANDOUT.replace("\n", "\r\n")}) == draft
    assert export_authored_draft(draft.compile("a" * 32)) == draft
    assert "player_handout" not in ScenarioAuthoringDraft.model_validate(draft_payload()).portable_json()
    imported = client.post("/app/scenarios/import", files={
        "scenario_file": ("handout.json", draft.portable_json().encode("utf-8"), "application/json"),
    })
    assert imported.status_code == 200 and escape(HANDOUT) in imported.text and HANDOUT not in imported.text
    values = EditorForm(imported.text).values
    saved = client.post("/app/scenarios/workcopies/save", data=values)
    assert saved.status_code == 200 and parse_draft(EditorForm(saved.text).values) == draft
    exported = client.post("/app/scenarios/export", data=values)
    assert exported.status_code == 200 and exported.json() == draft.model_dump(mode="json")
    assert client.app.state.session_service.repository.list_sessions() == []
    exact = "甲\n" * (MAX_CLUE_HANDOUT_LENGTH // 2 - 1) + "乙丙"
    assert len(exact) == MAX_CLUE_HANDOUT_LENGTH
    assert ScenarioWorkCopy(fields={"clue_1_player_handout": exact.replace("\n", "\r\n")}).fields == {
        "clue_1_player_handout": exact,
    }
    too_long = "旁" * (MAX_CLUE_HANDOUT_LENGTH + 1)
    with pytest.raises(ValidationError):
        parse_draft(values | {"clue_1_player_handout": too_long})
    with pytest.raises(ValidationError):
        ScenarioWorkCopy(fields={"clue_1_player_handout": too_long})


def test_partial_discovery_share_reopen_and_rollback_keep_the_same_handout_scope(client: TestClient) -> None:
    client.get("/app/scenarios/new")
    draft = _draft()
    sid = create(client, form_payload(count=4) | draft_form_values(draft))
    activate(client, sid)
    active = state(client, sid)
    clue = active.scenario.clues[0]
    keeper_url = f"/app/sessions/{sid}/keeper"
    actor = {i: f"investigator-{i}" for i in range(1, 5)}
    clue_id = clue.clue_id

    def recap(keeper: TestClient, seat: int, *, visible: bool) -> None:
        with _network_client(keeper.app) as browser:
            _join(browser, actor[seat], sid)
            root = f"/app/sessions/{sid}/investigator"
            url = f"{root}/{actor[seat]}/recap"
            response = browser.get(url, params={"clue_q": QUERY})
            assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
            assert f"找到 {int(visible)} 条线索。" in response.text
            assert (escape(HANDOUT) in response.text) == visible
            assert HANDOUT not in response.text and "隐藏真相标记" not in response.text
            assert browser.get(f"{root}/{actor[(seat % 4) + 1]}/recap").status_code == 403
            for fmt in ("txt", "html", "json"):
                public = browser.get(url + "/export", params={"format": fmt, "scope": "public"})
                assert public.status_code == 200 and QUERY not in public.text

    recap(client, 1, visible=False)
    _submit(client, sid, actor[1], "我请值班员辨认还没核对的压印。")
    review = client.get(keeper_url)
    assert escape(HANDOUT) in review.text and "玩家资料预览" in review.text
    assert _resolve(client, sid, active.keeper_id, _source(client, sid, actor[1]), clue_id,
                    outcome="partial_fail_forward").status_code == 303
    partial = state(client, sid)
    assert partial.scenario.clues[0].status.value == "partially_understood"
    recap(client, 1, visible=False)
    _submit(client, sid, actor[1], "我在候船厅核对获准查看的完整收据。")
    assert _resolve(client, sid, active.keeper_id, _source(client, sid, actor[1]), clue_id,
                    outcome="private_to_investigator").status_code == 303
    private = state(client, sid)
    recap(client, 1, visible=True)
    recap(client, 2, visible=False)
    assert QUERY not in client.app.state.session_service.get_session_view(
        sid, viewer_id=actor[1], viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump_json()
    with _network_client(client.app) as browser:
        _join(browser, actor[1], sid)
        response = browser.post(f"/app/sessions/{sid}/investigator/{actor[1]}/clue-share-requests", data={
            "clue_id": clue_id, "expected_state_version": private.state_version, f"share_target__{actor[2]}": "true",
            "scene_requests_explicit": "true",
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert response.status_code == 303 and "clue-share-requested" in response.headers["location"]
    pending = state(client, sid)
    request, = pending_clue_share_requests(pending.authoritative_actions)
    recap(client, 2, visible=False)
    query = urlencode({"source": "collaboration", "prompt": f"clue_share:{request.action_id}"})
    queue = client.get(f"{keeper_url}/prompts?{query}")
    assert queue.status_code == 200 and escape(HANDOUT) in queue.text
    allowed = client.post(f"{keeper_url}/clue-share-requests/{request.action_id}/decision?{query}&return_to_queue=true",
                          data={"expected_state_version": pending.state_version, "operator_id": active.keeper_id,
                                "decision": "approve", "decision_confirmed": "true"}, follow_redirects=False)
    assert allowed.status_code == 303 and "demo_error" not in allowed.headers["location"]
    handed_over = state(client, sid)
    assert handed_over.scenario.clues[0].visible_to == [actor[1], actor[2]]
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as reopened:
        assert state(reopened, sid) == handed_over
        for seat in actor:
            recap(reopened, seat, visible=seat in {1, 2})
        rollback = reopened.post(f"/sessions/{sid}/rollback", json={"target_version": partial.state_version})
        assert rollback.status_code == 200
        for seat in actor:
            recap(reopened, seat, visible=False)
