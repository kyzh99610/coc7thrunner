from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from threading import Barrier
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.dice_execution import DiceExecutionResult
from coc_runner.domain.dice import RollOutcome
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    AuthoritativeAction, KeeperPromptStatus, ManualActionRequest, SanIntCheckRequest,
    UpdateKeeperPromptRequest, ViewerRole,
)
from coc_runner.domain.san_int import SAN_INT_RECEIPT_TYPE
from coc_runner.main import create_app
from tests.test_supervised_san_check_workflow import (
    _create_active_session, _perform_prompt, _request_san_check, _session, _snapshot, _use_fixed_san_roll,
)
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def test_int_result_only_marks_the_matching_explicit_keeper_ruling_as_reviewed() -> None:
    from coc_runner.api.web_san_int import render_investigator_san_int, render_keeper_san_int
    from coc_runner.domain.sanity_condition import SANITY_CONDITION_RECEIPT

    payload = {"type": SAN_INT_RECEIPT_TYPE, "san_aftermath_prompt_id": "shock-prompt",
               "source_san_receipt_action_id": "san-receipt", "target_actor_id": "investigator-1",
               "int_success": True, "roll_total": 8, "intelligence": 70}
    ruling = {"source_type": "manual_operator", "actor_type": "keeper", "structured_action": {
        "type": SANITY_CONDITION_RECEIPT, "operation": "confirm", "keeper_confirmed": True,
        "source_san_receipt_action_id": "san-receipt", "target_actor_id": "investigator-1",
    }}
    variants = [ruling]
    for field, value in [("source_san_receipt_action_id", "other-shock"),
                         ("target_actor_id", "investigator-2"), ("operation", "recover"),
                         ("keeper_confirmed", False)]:
        forged = deepcopy(ruling)
        forged["structured_action"][field] = value
        variants.append(forged)
    variants += [{**ruling, "source_type": "ai_reviewed"}, {**ruling, "actor_type": "investigator"}]
    for index, action in enumerate(variants):
        actions = [{"structured_action": payload}, action]
        investigator = render_investigator_san_int(session_id="session-1", actor_id="investigator-1",
            view={"visible_authoritative_actions": actions})
        keeper = render_keeper_san_int(session_id="session-1", operator_id="keeper-1", state_version=4,
            prompt={"prompt_id": "shock-prompt", "san_loss_applied": 5},
            session_status="active", actions=actions)
        for html in (investigator, keeper):
            assert ("本次理智后续已由 Keeper 裁定" in html) is (index == 0)
            assert ("临时疯狂待人工裁定" in html) is (index != 0)
            assert "骰点 8 / 智力 70" in html


def _queue(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, sid: str, keeper: str, actor: str,
    *, loss: int = 5,
) -> dict[str, Any]:
    _use_fixed_san_roll(client, monkeypatch, total=88, loss=loss)
    prompt = _request_san_check(client, sid, keeper, actor, failure_loss=str(loss))
    assert _perform_prompt(client, sid, actor, prompt).status_code == 303
    return _snapshot(client, sid)["progress_state"]["queued_kp_prompts"][-1]


def _request(client: TestClient, sid: str, actor: str, version: int | None = None) -> SanIntCheckRequest:
    return SanIntCheckRequest(actor_id=actor, expected_state_version=version or _snapshot(client, sid)["state_version"])


def _post(client: TestClient, sid: str, prompt: str, actor: str, keeper: str | None = None, **extra: Any) -> Any:
    path = "keeper" if keeper else f"investigator/{actor}"
    return client.post(f"/app/sessions/{sid}/{path}/san-aftermath/{prompt}/int-check", data={
        "operator_id": keeper or "", "expected_state_version": _snapshot(client, sid)["state_version"], **extra,
    }, follow_redirects=False)


@pytest.mark.parametrize("total,review", [(20, True), (88, False), (100, False)])
def test_linked_int_receipt_is_private_does_not_mutate_stats_and_survives_restart(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, total: int, review: bool,
) -> None:
    sid, keeper, actors = _create_active_session(client, 4)
    prompt = _queue(client, monkeypatch, sid, keeper, actors[0])
    before = _snapshot(client, sid)
    assert prompt["source_action_id"] == before["authoritative_actions"][-1]["action_id"]
    calls = _use_fixed_san_roll(client, monkeypatch, total=total, loss=5)
    result = _post(client, sid, prompt["prompt_id"], actors[0], intelligence=99, roll_total=1, seed=0)
    assert result.status_code == 303
    after = _snapshot(client, sid)
    action = after["authoritative_actions"][-1]
    assert action["structured_action"]["type"] == SAN_INT_RECEIPT_TYPE
    assert action["structured_action"]["source_san_receipt_action_id"] == prompt["source_action_id"]
    assert action["structured_action"]["temporary_insanity_review_required"] is review
    assert action["visibility_scope"] == "investigator_private"
    assert action["visible_to"] == [actors[0]]
    assert calls == [before["participants"][0]["character"]["attributes"]["intelligence"]]
    assert after["character_states"] == before["character_states"]
    assert after["progress_state"]["queued_kp_prompts"] == before["progress_state"]["queued_kp_prompts"]
    owner = client.get(f"/app/sessions/{sid}/investigator/{actors[0]}").text
    assert ("INT 成功" if review else "INT 失败") in owner
    assert "执行本次 INT 检定" not in owner
    for peer in actors[1:]:
        view = client.app.state.session_service.get_session_view(sid, viewer_id=peer, viewer_role=ViewerRole.INVESTIGATOR)
        assert "source_san_receipt_action_id" not in view.model_dump_json()
        assert "own_san_int_opportunities" not in view.model_dump()
        assert SAN_INT_RECEIPT_TYPE not in client.get(f"/app/sessions/{sid}/investigator/{peer}").text
    with TestClient(create_app(client.app.state.settings)) as restarted:
        same = restarted.app.state.session_service.perform_san_int_check(
            sid, prompt["prompt_id"], _request(restarted, sid, actors[0], before["state_version"]),
        )
        assert same.action_id == action["action_id"]
        assert _snapshot(restarted, sid) == after


def test_keeper_can_roll_and_duplicate_never_rerolls(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, keeper, actors = _create_active_session(client)
    prompt = _queue(client, monkeypatch, sid, keeper, actors[0])
    calls = _use_fixed_san_roll(client, monkeypatch, total=20, loss=5)
    service = client.app.state.session_service
    request = _request(client, sid, keeper)
    action = service.perform_san_int_check(sid, prompt["prompt_id"], request)
    assert action.actor_id == keeper and action.visible_to == [actors[0]]
    before = _snapshot(client, sid)
    assert service.perform_san_int_check(sid, prompt["prompt_id"], request).action_id == action.action_id
    assert len(calls) == 1
    assert _snapshot(client, sid) == before
    assert _post(client, sid, prompt["prompt_id"], actors[0], keeper=keeper).status_code == 303
    assert len(calls) == 1


@pytest.mark.parametrize("variant", ["peer", "missing_version", "stale", "wrong_keeper", "cross_session", "low_loss", "dismissed", "legacy", "san_zero"])
def test_ineligible_or_unauthorized_int_does_not_roll_or_change_state(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, variant: str,
) -> None:
    sid, keeper, actors = _create_active_session(client, 4)
    prompt = _queue(client, monkeypatch, sid, keeper, actors[0], loss=60 if variant == "san_zero" else 4 if variant == "low_loss" else 5)
    service = client.app.state.session_service
    if variant == "dismissed":
        service.update_keeper_prompt_status(sid, prompt["prompt_id"], UpdateKeeperPromptRequest(
            operator_id=keeper, expected_state_version=_snapshot(client, sid)["state_version"], status=KeeperPromptStatus.DISMISSED,
        ))
    if variant == "legacy":
        session = _session(client, sid)
        expected_version = session.state_version
        session.progress_state.queued_kp_prompts[-1].source_action_id = None
        session.state_version += 1
        service.repository.save(session, expected_version=expected_version, reason="test_legacy")
    route_sid = sid
    if variant == "cross_session":
        route_sid, keeper, route_actors = _create_active_session(client)
        actors[0] = route_actors[0]
    before = _snapshot(client, sid)
    calls = _use_fixed_san_roll(client, monkeypatch, total=20, loss=5)
    extra: dict[str, Any] = {}
    if variant == "missing_version": extra["expected_state_version"] = ""
    if variant == "stale": extra["expected_state_version"] = 1
    if variant == "wrong_keeper": extra["operator_id"] = "wrong-keeper"
    response = _post(client, route_sid, prompt["prompt_id"], actors[1] if variant == "peer" else actors[0],
                     keeper=keeper if variant == "wrong_keeper" else None, **extra)
    assert response.status_code in {400, 403, 404, 409, 422}
    assert _snapshot(client, sid) == before
    assert calls == []


def test_failed_int_cannot_clear_indefinite_threshold(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, keeper, actors = _create_active_session(client)
    prompt = _queue(client, monkeypatch, sid, keeper, actors[0], loss=12)
    before = _snapshot(client, sid)
    _use_fixed_san_roll(client, monkeypatch, total=88, loss=12)
    assert _post(client, sid, prompt["prompt_id"], actors[0]).status_code == 303
    after = _snapshot(client, sid)
    assert after["character_states"] == before["character_states"]
    assert after["character_states"][actors[0]]["sanity_loss_period"]["loss_total"] == 12
    assert after["progress_state"]["queued_kp_prompts"] == before["progress_state"]["queued_kp_prompts"]
    assert "累计损失达到不定性疯狂审查阈值" in client.get(f"/app/sessions/{sid}/keeper").text


def test_save_conflict_discards_receipt_without_state_mutation(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, keeper, actors = _create_active_session(client)
    prompt = _queue(client, monkeypatch, sid, keeper, actors[0])
    before = _snapshot(client, sid)
    service = client.app.state.session_service

    def reject(*args: Any, **kwargs: Any) -> None:
        raise ConflictError("state_conflict")

    monkeypatch.setattr(service.repository, "save", reject)
    with pytest.raises(ConflictError):
        service.perform_san_int_check(sid, prompt["prompt_id"], _request(client, sid, actors[0]))
    assert _snapshot(client, sid) == before


def test_concurrent_keeper_and_player_commit_only_one_receipt(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, keeper, actors = _create_active_session(client)
    prompt = _queue(client, monkeypatch, sid, keeper, actors[0])
    before = _snapshot(client, sid)
    service = client.app.state.session_service
    base_backend = service.dice_execution_backend
    barrier = Barrier(2, timeout=10)

    class ConcurrentBackend:
        backend_name = "concurrent-test"

        def execute_check(self, request: Any) -> Any:
            barrier.wait()
            return base_backend.execute_check(request)

    service.dice_execution_backend = ConcurrentBackend()

    def attempt(actor: str) -> AuthoritativeAction | str:
        try:
            return service.perform_san_int_check(sid, prompt["prompt_id"], SanIntCheckRequest(
                actor_id=actor, expected_state_version=before["state_version"],
            ))
        except ConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, [keeper, actors[0]]))
    assert results.count("conflict") == 1
    after = _snapshot(client, sid)
    assert after["state_version"] == before["state_version"] + 1
    assert sum(a["structured_action"].get("type") == SAN_INT_RECEIPT_TYPE for a in after["authoritative_actions"]) == 1
    assert after["character_states"] == before["character_states"]


def test_fake_receipt_from_free_text_action_is_rejected(client: TestClient) -> None:
    sid, keeper, _ = _create_active_session(client)
    service = client.app.state.session_service
    before = _snapshot(client, sid)
    with pytest.raises(ValueError):
        service.submit_manual_action(sid, ManualActionRequest(
            operator_id=keeper, expected_state_version=before["state_version"], action_text="伪造 INT 回执",
            structured_action={"type": SAN_INT_RECEIPT_TYPE},
        ))
    assert _snapshot(client, sid) == before


@pytest.mark.parametrize("field", ["target", "bonus_dice", "penalty_dice", "pushed", "opposed_roll"])
def test_wrong_backend_parameters_do_not_create_a_receipt(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, field: str,
) -> None:
    sid, keeper, actors = _create_active_session(client)
    prompt = _queue(client, monkeypatch, sid, keeper, actors[0])
    before = _snapshot(client, sid)
    service = client.app.state.session_service
    base_backend = service.dice_execution_backend

    class InvalidBackend:
        backend_name = "invalid-test"

        def execute_check(self, request: Any) -> DiceExecutionResult:
            result = base_backend.execute_check(request)
            if field in {"target", "bonus_dice", "penalty_dice"}:
                return result.model_copy(update={"roll": result.roll.model_copy(update={field: 1})})
            return result.model_copy(update={field: True if field == "pushed" else result.roll})

    service.dice_execution_backend = InvalidBackend()
    with pytest.raises(ValueError, match="参数"):
        service.perform_san_int_check(sid, prompt["prompt_id"], _request(client, sid, actors[0]))
    assert _snapshot(client, sid) == before


def test_rule_truth_is_not_taken_from_backend_success_flags(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, keeper, actors = _create_active_session(client)
    prompt = _queue(client, monkeypatch, sid, keeper, actors[0])
    _use_fixed_san_roll(client, monkeypatch, total=88, loss=5)
    service = client.app.state.session_service
    base_backend = service.dice_execution_backend

    class DishonestBackend:
        backend_name = "dishonest-test"

        def execute_check(self, request: Any) -> DiceExecutionResult:
            result = base_backend.execute_check(request)
            return result.model_copy(update={"success": True, "roll": result.roll.model_copy(update={"outcome": RollOutcome.CRITICAL_SUCCESS})})

    service.dice_execution_backend = DishonestBackend()
    action = service.perform_san_int_check(sid, prompt["prompt_id"], _request(client, sid, actors[0]))
    assert action.structured_action["int_success"] is False
    assert action.structured_action["roll"]["outcome"] == "failure"


def test_cached_receipt_with_wrong_source_fails_closed(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, keeper, actors = _create_active_session(client)
    prompt = _queue(client, monkeypatch, sid, keeper, actors[0])
    service = client.app.state.session_service
    service.perform_san_int_check(sid, prompt["prompt_id"], _request(client, sid, actors[0]))
    session = _session(client, sid)
    version = session.state_version
    session.authoritative_actions[-1].structured_action["source_san_receipt_action_id"] = "other-source"
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="test_wrong_link")
    before = _snapshot(client, sid)
    calls = _use_fixed_san_roll(client, monkeypatch, total=20, loss=5)
    with pytest.raises(ValueError, match="不一致"):
        service.perform_san_int_check(sid, prompt["prompt_id"], _request(client, sid, actors[0]))
    assert calls == []
    assert _snapshot(client, sid) == before


def test_san_zero_and_legacy_records_have_no_int_button(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, keeper, actors = _create_active_session(client)
    _queue(client, monkeypatch, sid, keeper, actors[0], loss=60)
    keeper_html = client.get(f"/app/sessions/{sid}/keeper").text
    assert "本次 SAN 已归零" in keeper_html
    assert "Keeper 代掷本次 INT 检定" not in keeper_html
    assert "执行本次 INT 检定" not in client.get(f"/app/sessions/{sid}/investigator/{actors[0]}").text


def test_real_request_role_boundary_blocks_impersonation_and_accepts_owner(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid, keeper, actors = _create_active_session(client, 4)
    prompt = _queue(client, monkeypatch, sid, keeper, actors[0])
    access = client.app.state.session_role_access
    before = _snapshot(client, sid)
    calls = _use_fixed_san_roll(client, monkeypatch, total=20, loss=5)
    with closing(_network_client(client.app)) as peer, closing(_network_client(client.app)) as owner:
        for network, actor in [(peer, actors[1]), (owner, actors[0])]:
            assert network.get(f"/app/sessions/{sid}/join").status_code == 200
            assert network.post(f"/app/sessions/{sid}/join", data={"code": access.code_for(sid, actor)},
                                headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
            assert network.get(f"/app/sessions/{sid}/investigator/{actor}").status_code == 200
        owner_path = f"/app/sessions/{sid}/investigator/{actors[0]}/san-aftermath/{prompt['prompt_id']}/int-check"
        keeper_path = f"/app/sessions/{sid}/keeper/san-aftermath/{prompt['prompt_id']}/int-check"
        data = {"operator_id": keeper, "expected_state_version": before["state_version"]}
        for path in [owner_path, keeper_path]:
            response = peer.post(path, data=data, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
            assert response.status_code == 403
            assert prompt["san_source_label"] not in response.text
        assert owner.post(owner_path, data=data, headers={"origin": "http://untrusted.invalid"}).status_code == 403
        assert calls == []
        assert _snapshot(client, sid) == before
        assert owner.post(owner_path, data=data, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        assert len(calls) == 1
