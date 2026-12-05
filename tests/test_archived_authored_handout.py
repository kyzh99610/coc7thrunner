from html import escape
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.api.routes.scenario_authoring import draft_form_values
from coc_runner.application.ai_provider_contracts import AiTableRole
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.config import Settings
from coc_runner.domain.models import ViewerRole
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.main import create_app
from tests.test_authored_clue_handouts import HANDOUT, QUERY
from tests.test_authored_opening_time import activate
from tests.test_authored_timed_plot_ending import conclude
from tests.test_fog_harbor_multi_investigator_round import _submit
from tests.test_fog_harbor_opening_routes import _source
from tests.test_investigator_navigation_and_recap import _join
from tests.test_investigator_travel_request import state
from tests.test_original_scenario_authoring import create, draft_payload, form_payload
from tests.test_original_scenario_follow_up import _create_follow_up, _form
from tests.test_web_session_role_access import _network_client


HIDDEN_HANDOUT = "二联背面的全部数字只在未核实的原件上。"


def prepare_handout_follow_up(client: TestClient, *, allow_reentry: bool = False) -> tuple[str, str, tuple[str, ...]]:
    draft = draft_payload()
    first = draft["clues"][0] | {"player_handout": HANDOUT}
    draft["clues"] = [first, first | {"key": 2, "player_handout": HIDDEN_HANDOUT}]
    client.get("/app/scenarios/new")
    parent = create(client, form_payload(count=4) | draft_form_values(ScenarioAuthoringDraft.model_validate(draft)))
    activate(client, parent)
    ready = state(client, parent)
    owner, peer, other = "investigator-1", "investigator-2", "investigator-3"
    for actor, key, outcome in ((other, 1, "partial_fail_forward"), (owner, 0, "shared_with_selected_investigators")):
        _submit(client, parent, actor, "我核对值班柜台的凭证。")
        options = {"outcome": outcome, "operator_id": ready.keeper_id,
                   "expected_state_version": state(client, parent).state_version,
                   "source_player_action_id": _source(client, parent, actor),
                   "no_check_required_confirmed": "true", "resolution_confirmed": "true",
                   "no_check_reason": "值班人主动展示可以核实的部分，不需要额外检定。",
                   "result_narration": "调查员只看到了柜台本次允许展示的材料。"}
        if actor == owner:
            options.update({f"discovery_recipient__{role}": "true" for role in (owner, peer)})
        result = client.post(f"/app/sessions/{parent}/keeper/clues/{ready.scenario.clues[key].clue_id}/discovery-resolution",
                             data=options, follow_redirects=False)
        assert result.status_code == 303 and "demo_error" not in result.headers["location"], result.text[:200]
    before = state(client, parent)
    assert before.scenario.clues[0].visible_to == [owner, peer]
    assert before.scenario.clues[1].status.value == "partially_understood"
    closed = conclude(client, before)
    assert closed.status_code == 201, closed.text
    original = state(client, parent)
    follow = _form(client, parent) | {
        "clue_1_player_handout": "新案的凭证，不能替代任何旧案原件。",
        "roster_investigator-4": "retire", "retirement_reason_investigator-4": "旧案结束后交班。",
        "replacement_1_name": "来接班的调查员", "replacement_1_luck": "48", "roster_change_confirmed": "true",
    }
    if allow_reentry:
        follow["previous_browser_join_allowed"] = "true"
    child_id = _create_follow_up(client, parent, follow)
    child = state(client, child_id)
    assert state(client, parent) == original
    assert all(not character.clue_ids for character in child.character_states.values())
    (replacement,) = child.continuity.new_actor_ids
    return parent, child_id, (owner, peer, other, replacement)


@pytest.mark.parametrize("via_lan", [False, True])
def test_follow_up_preserves_the_handout_only_for_its_original_readers(tmp_path: Path, via_lan: bool) -> None:
    db = tmp_path / "local-data" / "campaigns.sqlite"
    db.parent.mkdir()
    settings = Settings(db_url=f"sqlite:///{db.as_posix()}", local_llm_enabled=False)
    with TestClient(create_app(settings)) as client:
        parent, child_id, actors = prepare_handout_follow_up(client)
        child = state(client, child_id)
    owner, peer, *_ = actors
    address, port = "192.168.24.8", 8443
    endpoint = LanInvestigatorAccess(child_id, address, port) if via_lan else None
    origin = f"https://{address}:{port}"
    with TestClient(create_app(settings)) as reopened:
        service = reopened.app.state.session_service
        keeper_view = service.get_session_view(child_id, viewer_role=ViewerRole.KEEPER, viewer_id=child.keeper_id)
        assert QUERY not in keeper_view.model_dump_json()
        ai = AiTurnContextBuilder(service)
        assert QUERY not in ai.build_context(child_id, role=AiTableRole.KEEPER).to_stable_json()
        for actor in actors:
            role = service.get_session_view(child_id, viewer_role=ViewerRole.INVESTIGATOR, viewer_id=actor).model_dump_json()
            assert all(marker not in role for marker in (QUERY, HIDDEN_HANDOUT))
            assert QUERY not in ai.build_context(child_id, role=AiTableRole.PLAYER, actor_id=actor).to_stable_json()
            browser_client = (
                TestClient(create_app(settings, investigator_guest=endpoint), base_url=origin, client=("192.168.24.15", 42000))
                if via_lan else _network_client(reopened.app)
            )
            with browser_client as browser:
                if via_lan:
                    join = f"/app/sessions/{child_id}/join"
                    assert browser.get(join).status_code == 200
                    code = reopened.app.state.session_role_access.code_for(child_id, actor)
                    joined = browser.post(join, data={"code": code}, headers={"origin": origin}, follow_redirects=False)
                    assert joined.status_code == 303
                else:
                    _join(browser, actor, child_id)
                base = f"/app/sessions/{child_id}/investigator"
                archive = browser.get(f"{base}/{actor}/case-history", params={"q": QUERY})
                assert archive.status_code == 200 and archive.headers["Cache-Control"] == "no-store"
                visible = actor in (owner, peer)
                assert (escape(HANDOUT) in archive.text) is visible
                assert f"· {int(visible)} 场" in archive.text
                assert HANDOUT not in archive.text and HIDDEN_HANDOUT not in archive.text
                assert "新案的凭证" not in archive.text
                assert "/app/sessions/" + parent + "/investigator/" not in archive.text
                picker = browser.get(f"{base}/{actor}/case-history", params={"picker": "true"})
                assert picker.status_code == 200 and QUERY not in picker.text
                assert browser.get(f"{base}/{peer if actor == owner else owner}/case-history").status_code == 403
                assert browser.get(f"/app/sessions/{parent}/investigator/{actor}/recap").status_code == 403
                for scope in ("mine", "public"):
                    exported = browser.get(f"{base}/{actor}/recap/export", params={"scope": scope, "format": "json"})
                    assert exported.status_code == 200 and QUERY not in exported.text
        assert state(reopened, child_id) == child
