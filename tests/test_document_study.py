from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from httpx import Response
import pytest

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.application.check_prompt_workflow import pending_check_prompts
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    InvestigatorLuckSpendRequest, InvestigatorPushCheckRequest, InvestigatorPushedCheckExecutionRequest,
    InvestigatorSkillCheckRequest, KeeperCheckPromptCancelRequest, KeeperCheckPromptRequest,
    KeeperPushCheckDecisionRequest, SessionState,
)
from coc_runner.domain.scenario_handouts import delivered_pages, investigator_inserts, page_offers
from coc_runner.main import create_app
from tests.test_authored_npc_schedule import clock, state
from tests.test_authored_npc_placement import focus, move
from tests.test_authored_opening_time import activate
from tests.test_document_reading import deliver, reading_draft, study
from tests.test_fog_harbor_opening_routes import _source
from tests.test_handout_delivery import A, B, C, FIRST, endpoint, give
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_original_scenario_authoring import create, form_payload
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def fields() -> dict[str, str]:
    return draft_form_values(reading_draft()) | {
        "clue_1_insert_study_minutes": "10", "clue_1_insert_study_difficulty": "hard",
        "clue_1_insert_study_extra_minutes": "15",
    }


def test_author_must_pair_check_with_cost_and_location() -> None:
    draft = parse_draft(fields())
    assert parse_draft(draft_form_values(draft)) == draft
    for change in ({"difficulty": ""}, {"difficulty": "auto"}, {"extra_minutes": ""},
                   {"extra_minutes": "0"}, {"extra_minutes": "1441"}, {"minutes": "", "scene": ""}):
        with pytest.raises(ValueError):
            parse_draft(fields() | {"clue_1_insert_study_" + k: v for k, v in change.items()})


def setup(client: TestClient) -> str:
    client.get("/app/scenarios/new")
    sid = create(client, form_payload(count=3) | fields())
    activate(client, sid)
    assert clock(client, sid).status_code == 201
    give(client, sid, 0)
    give(client, sid, 1)
    return sid


def declare(client: TestClient, sid: str, actor: str = A, private: bool = True) -> str:
    with _network_client(client.app) as player:
        _join(player, actor, sid)
        data = {"expected_state_version": str(state(client, sid).state_version),
                "action_text": "我翻检旧词典的专名附表，逐字核对原件。"}
        if private:
            data["private_action"] = "true"
        response = player.post(f"/app/sessions/{sid}/investigator/{actor}/action", data=data,
                               headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert response.status_code == 303, response.text
    return _source(client, sid, actor)


def request_check(client: TestClient, now: SessionState, source: str, **changes: str) -> Response:
    return client.post(endpoint(now) + "/check", data={
        "reader": A, "operator_id": now.keeper_id, "source_id": source, "check_confirmed": "true",
        "expected_state_version": str(now.state_version), **changes,
    }, follow_redirects=False)


def roll(client: TestClient, now: SessionState, backend: RecordingDiceBackend, actor: str = A) -> Response:
    prompt, = pending_check_prompts(now)
    with _network_client(client.app) as player:
        _join(player, actor, now.session_id)
        player.app.state.session_service.dice_execution_backend = backend
        return player.post(f"/app/sessions/{now.session_id}/investigator/{A}/requested-check", data={
            "expected_state_version": str(now.state_version), "check_prompt_action_id": prompt.action_id,
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)


def resolve(client: TestClient, sid: str, source: str) -> None:
    before = state(client, sid)
    response = client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": before.keeper_id, "expected_state_version": before.state_version,
        "source_player_action_ids": [source], "narration_text": "你标记出还要核对的几行。",
        "visibility_scope": "investigator_private", "recipient_actor_id": A, "narration_confirmed": True,
    })
    assert response.status_code == 201, response.text


def test_only_private_declaration_from_reader_at_completed_desk_is_eligible(client: TestClient) -> None:
    sid = setup(client)
    source = declare(client, sid)
    assert request_check(client, state(client, sid), source).status_code == 400
    assert study(client, state(client, sid), A, 10).status_code == 303
    other = declare(client, sid, B)
    public = declare(client, sid, C, private=False)
    before = state(client, sid)
    assert request_check(client, before, other).status_code == 400
    for data in ({"check_confirmed": "false"}, {"reader": B}, {"difficulty": "regular"}, {"success": "true"},
                 {"dice_modifier": "3"}, {"dice_modifier": "-3"}):
        assert request_check(client, before, source, **data).status_code == 400
    assert study(client, before, C, 10).status_code == 303
    current = state(client, sid)
    assert request_check(client, current, public, reader=C).status_code == 400
    with _network_client(client.app) as player:
        _join(player, A, sid)
        assert request_check(player, current, source).status_code == 403
    assert state(client, sid) == current
    assert request_check(client, current, source, dice_modifier="-2").status_code == 303
    assert request_check(client, current, source).status_code == 409
    prompted = state(client, sid)
    prompt, = pending_check_prompts(prompted)
    assert prompt.structured_action["penalty_dice"] == 2 and not prompt.structured_action["bonus_dice"]
    assert prompted.scenario.clues[0].title in prompt.text
    assert request_check(client, prompted, source).status_code == 400
    assert deliver(client, prompted, A, "ruling", reason="不能留下悬空的检定").status_code == 400


@pytest.mark.parametrize("passed", [True, False])
def test_threshold_result_requires_keeper_resolution_and_personal_delivery(client: TestClient, passed: bool) -> None:
    sid = setup(client)
    initial = state(client, sid)
    key = initial.scenario.clues[0].clue_id
    assert study(client, initial, A, 10).status_code == 303
    assert deliver(client, state(client, sid), A, "study").status_code == 400
    source = declare(client, sid)
    keeper = f"/app/sessions/{sid}/keeper"
    assert "请求查阅检定" in client.get(keeper).text
    assert request_check(client, state(client, sid), source).status_code == 303
    prompted = state(client, sid)
    prompt, = pending_check_prompts(prompted)
    assert prompt.structured_action["difficulty"] == "hard"
    assert prompt.structured_action["check_name"] == "图书馆使用"
    target = prompt.structured_action["target_value"]
    threshold = max(1, target // 2)
    backend = RecordingDiceBackend(threshold if passed else threshold + 1)
    assert roll(client, prompted, backend, "keeper").status_code == 403
    assert roll(client, prompted, backend, B).status_code == 403
    assert not backend.requests
    assert roll(client, prompted, backend).status_code == 303
    assert roll(client, prompted, backend).status_code == 409
    assert len(backend.requests) == 1
    result = state(client, sid)
    check = page_offers(result)[key].reading_options[A].study.check
    assert check.passed is passed and not check.finalized
    assert deliver(client, result, A, "study").status_code == 400
    assert study(client, result, A, 15).status_code == 400
    resolve(client, sid, source)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as reopened:
        now = state(reopened, sid)
        assert not investigator_inserts(now, actor_id=A)
        if not passed:
            assert "补查还需 15 分钟" in reopened.get(keeper).text
            assert deliver(reopened, now, A, "study").status_code == 400
            assert study(reopened, now, A, 16).status_code == 400
            assert study(reopened, now, A, 15).status_code == 303
        ready = state(reopened, sid)
        assert ready.canonical_state.world_time_state.elapsed_minutes_total == (10 if passed else 25)
        assert deliver(reopened, ready, B, "study").status_code == 400
        assert deliver(reopened, ready, A, "study").status_code == 303
        done = state(reopened, sid)
        assert delivered_pages(done)[key, A].reading.check_receipt_id == check.receipt_id
        assert FIRST in investigator_inserts(done, actor_id=A)[key]
        assert not investigator_inserts(done, actor_id=B)
        assert ("达标 · 共 10 分钟" if passed else "未达标，已补查 · 共 25 分钟") in reopened.get(keeper).text
        assert len(backend.requests) == 1
        damaged = done.model_dump(mode="json")
        for record in damaged["authoritative_actions"]:
            if record["action_id"] == check.receipt_id:
                record["structured_action"]["success"] = not passed
        with pytest.raises(ValueError, match="查阅检定"):
            SessionState.model_validate(damaged)


def test_departure_cancel_and_reissue_do_not_credit_an_unrolled_check(client: TestClient) -> None:
    sid = setup(client)
    assert study(client, state(client, sid), A, 10).status_code == 303
    source = declare(client, sid)
    assert request_check(client, state(client, sid), source).status_code == 303
    with pytest.raises(ConflictError, match="未裁定声明"):
        move(client, sid, [A], 2)
    before = state(client, sid)
    backend = RecordingDiceBackend(1)
    prompt, = pending_check_prompts(before)
    client.app.state.session_service.cancel_investigator_check(sid, prompt.action_id, KeeperCheckPromptCancelRequest(
        operator_id=before.keeper_id, expected_state_version=before.state_version,
    ))
    current = state(client, sid)
    assert deliver(client, current, A, "study").status_code == 400
    assert request_check(client, current, source).status_code == 303
    move(client, sid, [B], 2)
    focus(client, sid, B)
    assert "请在本人的指定检定中掷骰" in client.get(f"/app/sessions/{sid}/investigator/{A}").text
    assert roll(client, state(client, sid), backend).status_code == 303
    assert len(backend.requests) == 1


@pytest.mark.parametrize("adjustment", ["luck", "push"])
def test_adjusted_result_is_the_only_valid_study_evidence(client: TestClient, adjustment: str) -> None:
    sid = setup(client)
    assert study(client, state(client, sid), A, 10).status_code == 303
    source = declare(client, sid)
    assert request_check(client, state(client, sid), source).status_code == 303
    before = state(client, sid)
    key = before.scenario.clues[0].clue_id
    threshold = page_offers(before)[key].reading_options[A].study.check.threshold
    backend = RecordingDiceBackend(threshold + 1, 1)
    assert roll(client, before, backend).status_code == 303
    service = client.app.state.session_service
    failed = state(client, sid)
    first = page_offers(failed)[key].reading_options[A].study.check
    assert not first.passed
    def keeper_cannot_act(path: str) -> None:
        current = state(client, sid)
        with _network_client(client.app) as keeper:
            _join(keeper, "keeper", sid)
            keeper.app.state.session_service.dice_execution_backend = backend
            response = keeper.post(f"/app/sessions/{sid}/investigator/{A}/{path}", data={
                "rule_check_receipt_action_id": first.receipt_id, "expected_state_version": current.state_version,
                "justification": "不能替玩家决定冒险。",
            }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
            assert response.status_code == 303 and "demo_error" in response.headers["location"]
            assert state(keeper, sid) == current
            assert len(backend.requests) == 1

    keeper_cannot_act("luck-spends")
    keeper_cannot_act("push-check-requests")
    if adjustment == "luck":
        result = service.spend_investigator_luck(sid, InvestigatorLuckSpendRequest(
            actor_id=A, rule_check_receipt_action_id=first.receipt_id, expected_state_version=failed.state_version,
        ))
    else:
        request = service.request_investigator_pushed_check(sid, InvestigatorPushCheckRequest(
            actor_id=A, rule_check_receipt_action_id=first.receipt_id,
            expected_state_version=failed.state_version, justification="拆开装订，逐页对照内封下的旧索引。",
        ))
        authorized = service.decide_investigator_pushed_check(sid, KeeperPushCheckDecisionRequest(
            operator_id=failed.keeper_id, decision="approve", failure_consequence="装订损坏，保管人要求立即归还。",
            expected_state_version=state(client, sid).state_version,
        ), push_request_action_id=request.push_request_action_id)
        keeper_cannot_act(f"push-check-authorizations/{authorized.authoritative_action.action_id}/execute")
        result = service.perform_investigator_pushed_check(sid, InvestigatorPushedCheckExecutionRequest(
            actor_id=A, push_authorization_action_id=authorized.authoritative_action.action_id,
            expected_state_version=state(client, sid).state_version,
        ))
    assert result.authoritative_action.structured_action["success"]
    resolve(client, sid, source)
    now = state(client, sid)
    assert study(client, now, A, 1).status_code == 400
    assert deliver(client, now, A, "study").status_code == 303
    proof = delivered_pages(state(client, sid))[key, A].reading
    assert proof.check_receipt_id == result.authoritative_action.action_id
    assert len(backend.requests) == (1 if adjustment == "luck" else 2)


def test_other_library_roll_is_not_credit_even_with_same_reader_and_threshold(client: TestClient) -> None:
    sid = setup(client)
    assert study(client, state(client, sid), A, 10).status_code == 303
    source = declare(client, sid)
    before = state(client, sid)
    client.app.state.session_service.request_investigator_check(sid, KeeperCheckPromptRequest(
        operator_id=before.keeper_id, expected_state_version=before.state_version, target_actor_id=A,
        source_player_action_id=source, check_kind="skill", check_name="图书馆使用", difficulty="hard",
    ))
    assert roll(client, state(client, sid), RecordingDiceBackend(1)).status_code == 303
    resolve(client, sid, source)
    now = state(client, sid)
    assert not page_offers(now)[now.scenario.clues[0].clue_id].reading_options[A].study.check
    assert deliver(client, now, A, "study").status_code == 400
    assert state(client, sid) == now


def test_double_roll_and_rollback_do_not_leave_a_second_receipt(client: TestClient) -> None:
    sid = setup(client)
    assert study(client, state(client, sid), A, 10).status_code == 303
    source = declare(client, sid)
    before = state(client, sid)
    key = before.scenario.clues[0].clue_id
    assert request_check(client, before, source).status_code == 303
    prompted = state(client, sid)
    prompt, = pending_check_prompts(prompted)
    service = client.app.state.session_service
    backend = RecordingDiceBackend(1)
    service.dice_execution_backend = backend
    data = InvestigatorSkillCheckRequest(
        actor_id=A, skill_name="图书馆使用", source_player_action_id=source, check_prompt_action_id=prompt.action_id,
        expected_state_version=prompted.state_version,
    )
    with pytest.raises(PermissionError):
        service.perform_investigator_skill_check(sid, data)

    def try_roll() -> bool:
        try:
            return service.perform_investigator_skill_check(sid, data, authenticated_investigator_id=A).success
        except ConflictError:
            return False

    with ThreadPoolExecutor(max_workers=2) as workers:
        attempts = [workers.submit(try_roll) for _ in range(2)]
        assert sorted(f.result() for f in attempts) == [False, True]
    assert len(backend.requests) == 1
    resolve(client, sid, source)
    assert deliver(client, state(client, sid), A, "study").status_code == 303
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": before.state_version}).status_code == 200
    restored = state(client, sid)
    assert not investigator_inserts(restored, actor_id=A)
    study_state = page_offers(restored)[key].reading_options[A].study
    assert study_state.spent == 10 and not study_state.check
    assert deliver(client, restored, A, "study").status_code == 400
    assert request_check(client, restored, source).status_code == 303
