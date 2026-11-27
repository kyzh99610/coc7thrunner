from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.main import create_app
from tests.test_investigator_navigation_and_recap import _join
from tests.test_lan_investigator_access import ORIGIN, SESSION, SESSION_ID, sign_in, table
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


ACTOR = "investigator-1"
PEER = "investigator-2"
OWN = SESSION + "/investigator/" + ACTOR
OTHER = SESSION + "/investigator/" + PEER
REASON = "只让主持人和离席者知道的连接说明。"


def saved(keeper: TestClient):
    return keeper.app.state.session_service.repository.get(SESSION_ID)


def attendance(keeper: TestClient, status: str):
    before = saved(keeper)
    response = keeper.post(f"{SESSION}/keeper/participants/{ACTOR}/attendance", data={
        "operator_id": before.keeper_id, "expected_state_version": str(before.state_version),
        "status": status, **({"absence_reason": REASON} if status == "absent" else {}),
    }, headers={"origin": LOCAL_ORIGIN})
    assert response.status_code == 200 and 'class="detail-error"' not in response.text
    return saved(keeper)


def report(guest: TestClient, absence_updated_at: str, *, origin: str = ORIGIN):
    return guest.post(OWN + "/attendance-return", data={"absence_updated_at": absence_updated_at},
                      headers={"origin": origin}, follow_redirects=False)


def test_lan_report_only_notifies_keeper_and_clears_on_explicit_return(table) -> None:
    keeper, owner, _ = table
    assert sign_in(keeper, owner, ACTOR).status_code == 303
    assert owner.post(OWN + "/action", data={"action_text": "我先在原地等待。", "private_action": "true",
                                                "expected_state_version": str(saved(keeper).state_version)},
                      headers={"origin": ORIGIN}, follow_redirects=False).status_code in {201, 303}
    absent = attendance(keeper, "absent")
    pending = inspect_player_turn(absent)
    assert pending.source_actions and ACTOR not in pending.waiting_actor_ids
    assert "我回来了" in owner.get(OWN).text
    page = owner.get(OWN + "/attendance-return")
    assert page.status_code == 200 and "向 Keeper 报到" in page.text
    assert page.headers["cache-control"] == "no-store"
    version = absent.participant_attendance[ACTOR].updated_at.isoformat()
    assert report(owner, version, origin="https://other.invalid").status_code == 403
    assert saved(keeper) == absent

    response = report(owner, version)
    assert response.status_code == 303 and response.headers["location"] == OWN + "#investigator-attendance"
    sent = saved(keeper)
    assert sent.state_version == absent.state_version + 1
    marked = sent.participant_attendance[ACTOR]
    assert marked.status.value == "absent" and marked.return_requested_at and not marked.keeper_npc_sweep_defense_proxy_enabled
    assert inspect_player_turn(sent) == pending
    assert sent.authoritative_actions == absent.authoritative_actions and sent.timeline == absent.timeline
    assert sent.character_states == absent.character_states and sent.investigator_scenes == absent.investigator_scenes
    assert sent.canonical_state == absent.canonical_state
    assert report(owner, version).status_code == 303 and saved(keeper) == sent
    assert "已向 Keeper 报到" in owner.get(OWN).text
    inbox = keeper.get(SESSION + "/keeper/arrivals").json()
    assert any(group.get("return_request_names") for group in inbox["groups"])
    assert REASON not in str(inbox)
    assert "本人已报到，待 Keeper 确认恢复在场" in keeper.get(SESSION + "/keeper").text

    settings = keeper.app.state.settings.model_copy(deep=True)
    with _network_client(create_app(settings)) as restarted:
        _join(restarted, "keeper", SESSION_ID)
        assert saved(restarted) == sent
        final = attendance(restarted, "present")
        assert final.participant_attendance[ACTOR].return_requested_at is None
        assert inspect_player_turn(final).source_actions == pending.source_actions
    assert "已向 Keeper 报到" not in owner.get(OWN).text


def test_wrong_role_and_stale_absence_do_not_report(table) -> None:
    keeper, guest, _ = table
    first = attendance(keeper, "absent")
    when = first.participant_attendance[ACTOR].updated_at.isoformat()
    path = OWN + "/attendance-return"
    assert keeper.get(path).status_code == 403
    assert keeper.post(path, data={"absence_updated_at": when}, headers={"origin": LOCAL_ORIGIN}).status_code == 403
    assert guest.get(path).status_code == 403
    assert sign_in(keeper, guest, PEER).status_code == 303
    assert guest.get(path).status_code == 403 and report(guest, when).status_code == 403
    assert "我回来了" not in guest.get(OTHER).text
    assert saved(keeper) == first
    assert sign_in(keeper, guest, ACTOR).status_code == 303
    attendance(keeper, "present")
    second = attendance(keeper, "absent")
    assert report(guest, when).status_code == 409
    assert report(guest, "2026-01-01T00:00:00").status_code == 400
    assert saved(keeper) == second


def test_two_tabs_cannot_create_two_return_requests(table) -> None:
    keeper, guest, _ = table
    before = attendance(keeper, "absent")
    when = before.participant_attendance[ACTOR].updated_at.isoformat()
    assert sign_in(keeper, guest, ACTOR).status_code == 303
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(pool.map(lambda _: report(guest, when).status_code, range(2)))
    assert 303 in codes and set(codes) <= {303, 409}
    after = saved(keeper)
    assert after.state_version == before.state_version + 1
    assert [entry.action.value for entry in after.audit_log[len(before.audit_log):]] == ["investigator_return_requested"]
