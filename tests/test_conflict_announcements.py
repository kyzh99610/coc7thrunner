"""The people who are there hear that a fight or chase began, ended, or turned on them. Nobody else does."""
from fastapi.testclient import TestClient

from coc_runner.domain.models import KeeperInvestigatorSceneRequest
from tests.test_escape_chase_workflow import EXIT, _decision, _prepare, _request
from tests.test_keeper_supervised_melee_weapons import NPC_ID, _declare_npc_attack, _start_session
from tests.test_session_import import KEEPER_ID

ELSEWHERE = "investigator-4"


def _page(client: TestClient, sid: str, actor: str) -> str:
    return client.get(f"/app/sessions/{sid}/investigator/{actor}").text


def test_a_chase_is_announced_to_those_who_can_see_it(client: TestClient) -> None:
    sid = _prepare(client)
    service = client.app.state.session_service
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=KEEPER_ID, expected_state_version=service.repository.get(sid).state_version,
        actor_ids=[ELSEWHERE], target_scene_id=EXIT, reason="留在避风处", transition_confirmed=True,
    ))
    service.start_chase_context(sid, _request(client, sid))
    for actor in ("investigator-1", "investigator-3"):
        assert "追上来了，快跑！" in _page(client, sid, actor)
    assert "追上来了" not in _page(client, sid, ELSEWHERE)
    _decision(client, sid, "abort")
    for actor in ("investigator-1", "investigator-3"):
        page = _page(client, sid, actor)
        assert "追逐结束：主持人叫停了。" in page and 'id="investigator-chase-control"' not in page
    assert "追逐结束" not in _page(client, sid, ELSEWHERE)


def test_the_one_being_attacked_is_told_at_once(client: TestClient) -> None:
    sid, _version = _start_session(client, starting_actor_id=NPC_ID, include_second_participant=True)
    assert "战斗开始，" in _page(client, sid, "investigator-1")
    assert "在攻击你" not in _page(client, sid, "investigator-1")
    _declare_npc_attack(client, sid)
    assert "在攻击你" in _page(client, sid, "investigator-1")
    assert "在攻击你" not in _page(client, sid, "investigator-2")
