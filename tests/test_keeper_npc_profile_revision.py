from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.api.web_npc_profile_revision import npc_profile_href
from coc_runner.api.web_scenario_npc_profile import npc_profile_form_values
from coc_runner.config import Settings
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import KeeperNpcHealthRequest, StartCombatContextRequest, KeeperNpcStateRequest
from coc_runner.domain.npc_profile_revision import KeeperNpcProfileRequest, plan_npc_profile_revision
from coc_runner.main import create_app
from tests.test_keeper_current_turn_guidance import start
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


PRIVATE = "KEEPER_PROFILE_ONLY_本次核对原人物的临场战斗资料"
PROFILE = {"strength": 50, "constitution": 50, "size": 50, "dexterity": 55,
           "fighting_brawl": 35, "dodge": 25, "attack_label": "KEEPER_PROFILE_ONLY_徒手",
           "armor_value": 0, "damage_expression": "1d3+db"}
GUN = {"weapon_id": "npc.reviewed-pistol", "name": "已核对的手枪", "skill_value": 30,
       "damage_expression": "1d6", "base_range_yards": 10, "magazine_capacity": 6,
       "starting_loaded_ammo": 5, "starting_reserve_ammo": 7, "malfunction_threshold": 99}


def setup(client: TestClient, template: str = "blackout_clinic") -> tuple[str, str]:
    sid = start(client, template)
    return sid, client.app.state.session_service.repository.get(sid).scenario.npcs[0].npc_id


def request(client: TestClient, sid: str, **changes: object) -> KeeperNpcProfileRequest:
    state = client.app.state.session_service.repository.get(sid)
    return KeeperNpcProfileRequest.model_validate({
        "operator_id": state.keeper_id, "expected_state_version": state.state_version,
        "combat_profile": deepcopy(PROFILE), "reason": PRIVATE,
        "profile_confirmed": True, "resources_confirmed": True, **changes,
    })


def form(client: TestClient, sid: str, **changes: object) -> dict[str, str]:
    req = request(client, sid, **changes)
    return {"operator_id": req.operator_id, "expected_state_version": str(req.expected_state_version),
            "reason": req.reason, "profile_confirmed": "true", "resources_confirmed": "true",
            **{f"npc_1_{key}": value for key, value in npc_profile_form_values(req.combat_profile).items()}}


@pytest.mark.parametrize("template", ["blackout_clinic", "fog_harbor_bells", "whispering_guesthouse", "midnight_archive"])
def test_original_npc_gets_profile_without_replacing_or_disclosing_anyone(client: TestClient, template: str) -> None:
    sid, npc = setup(client, template)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    result = service.revise_keeper_npc_profile(sid, npc, request(client, sid))
    after = service.repository.get(sid)
    assert after.state_version == before.state_version + 1
    assert len(after.scenario.npcs) == len(before.scenario.npcs)
    person = next(item for item in after.scenario.npcs if item.npc_id == npc)
    prior = next(item for item in before.scenario.npcs if item.npc_id == npc)
    assert person.model_dump(exclude={"combat_profile"}) == prior.model_dump(exclude={"combat_profile"})
    runtime = after.canonical_state.npc_runtime[npc]
    assert runtime.current_hit_points == runtime.max_hit_points == 10
    assert runtime.combat_capable and runtime.combat_status == "ready"
    fields = {"combat_capable", "max_hit_points", "current_hit_points", "combat_status"}
    assert runtime.model_dump(exclude=fields) == before.canonical_state.npc_runtime[npc].model_dump(exclude=fields)
    assert after.character_states == before.character_states and after.progress_state == before.progress_state
    assert after.current_scene == before.current_scene and after.authoritative_actions == before.authoritative_actions
    assert after.timeline[:-1] == before.timeline and result.visibility_scope == "kp_only"
    assert after.canonical_state.npc_last_seen_by_actor == before.canonical_state.npc_last_seen_by_actor


def test_injured_profile_revision_preserves_hp_and_cannot_undo_defeat(client: TestClient) -> None:
    sid, npc = setup(client)
    service = client.app.state.session_service
    service.revise_keeper_npc_profile(sid, npc, request(client, sid))
    for hp in (4, 0):
        state = service.repository.get(sid)
        service.record_keeper_npc_health(sid, npc, KeeperNpcHealthRequest(
            operator_id=state.keeper_id, expected_state_version=state.state_version, hit_points=hp,
            kind="injury", reason="人工伤害结果，仅用于合成测试", ruling_confirmed=True,
        ))
        profile = deepcopy(PROFILE) | {"constitution": 60 if hp else 70, "fighting_brawl": 40}
        service.revise_keeper_npc_profile(sid, npc, request(client, sid, combat_profile=profile))
        runtime = service.repository.get(sid).canonical_state.npc_runtime[npc]
        assert runtime.current_hit_points == hp
        assert runtime.combat_status == ("wounded" if hp else "defeated")


@pytest.mark.parametrize("hp,status", [(3, "wounded"), (0, "defeated")])
def test_first_profile_can_record_existing_injury_instead_of_assuming_full_hp(client: TestClient, hp: int, status: str) -> None:
    sid, npc = setup(client)
    service = client.app.state.session_service
    service.revise_keeper_npc_profile(sid, npc, request(client, sid, initial_hit_points=hp))
    runtime = service.repository.get(sid).canonical_state.npc_runtime[npc]
    assert runtime.current_hit_points == hp and runtime.combat_status == status
    with pytest.raises(ValueError, match="不能再次初始化"):
        service.revise_keeper_npc_profile(sid, npc, request(client, sid,
            initial_hit_points=10, combat_profile=PROFILE | {"dexterity": 65}))


def armed_state(client: TestClient):
    sid, npc = setup(client)
    service = client.app.state.session_service
    profile = deepcopy(PROFILE) | {"firearm_profile": deepcopy(GUN)}
    service.revise_keeper_npc_profile(sid, npc, request(client, sid, combat_profile=profile))
    state = service.repository.get(sid)
    version = state.state_version
    runtime = state.canonical_state.npc_runtime[npc]
    runtime.firearm_loaded_ammo = 1
    runtime.firearm_reserve_ammo = 2
    runtime.firearm_malfunctioned = True
    runtime.firearm_repair_actions_remaining = 3
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason="synthetic_spent_ammo_and_fault")
    return sid, npc, profile


def test_profile_edit_preserves_consumed_ammo_malfunction_and_repair_progress(client: TestClient) -> None:
    sid, npc, profile = armed_state(client)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    profile["dexterity"] = 60
    service.revise_keeper_npc_profile(sid, npc, request(client, sid, combat_profile=profile))
    after = service.repository.get(sid)
    assert after.canonical_state.npc_runtime == before.canonical_state.npc_runtime
    assert after.character_states == before.character_states


@pytest.mark.parametrize("change", ["remove", "replace", "refill", "capacity"])
def test_profile_editor_cannot_discard_or_reset_existing_gun_resources(client: TestClient, change: str) -> None:
    sid, npc, profile = armed_state(client)
    service = client.app.state.session_service
    if change == "remove":
        profile.pop("firearm_profile")
    elif change == "replace":
        profile["firearm_profile"]["weapon_id"] = "replacement-gun"
    elif change == "refill":
        profile["firearm_profile"]["starting_loaded_ammo"] = 6
    else:
        # A new capacity cannot silently discard an already loaded cartridge.
        state = service.repository.get(sid)
        version = state.state_version
        state.canonical_state.npc_runtime[npc].firearm_loaded_ammo = 6
        state.state_version += 1
        service.repository.save(state, expected_version=version, reason="synthetic_full_magazine")
        profile["firearm_profile"]["magazine_capacity"] = 5
    before = service.repository.get(sid)
    with pytest.raises(ValueError):
        service.revise_keeper_npc_profile(sid, npc, request(client, sid, combat_profile=profile))
    assert service.repository.get(sid) == before


@pytest.mark.parametrize("damage", ["1000d1000", "1d999999"])
def test_unbounded_damage_is_rejected_before_any_write(client: TestClient, damage: str) -> None:
    sid, _ = setup(client)
    with pytest.raises(ValidationError):
        request(client, sid, combat_profile=PROFILE | {"damage_expression": damage})


@pytest.mark.parametrize("kind", ["missing_runtime", "missing_hp", "missing_ammo", "no_profile_with_hp", "max_hp", "unconfirmed"])
def test_incomplete_saved_resources_never_initialize_or_heal(client: TestClient, kind: str) -> None:
    sid, npc, profile = armed_state(client)
    state = client.app.state.session_service.repository.get(sid).model_copy(deep=True)
    runtime = state.canonical_state.npc_runtime[npc]
    if kind == "missing_runtime":
        del state.canonical_state.npc_runtime[npc]
    elif kind == "missing_hp":
        runtime.current_hit_points = None
    elif kind == "missing_ammo":
        runtime.firearm_loaded_ammo = None
    elif kind == "no_profile_with_hp":
        state.scenario.npcs[0].combat_profile = None
    elif kind == "max_hp":
        profile["constitution"] = 10
    profile["dexterity"] = 60
    req = request(client, sid, combat_profile=profile, resources_confirmed=kind != "unconfirmed")
    before = state.model_dump()
    with pytest.raises(ValueError):
        plan_npc_profile_revision(state, npc, req)
    assert state.model_dump() == before


def test_ui_success_refresh_and_restart_are_read_only_and_keeper_scoped(client: TestClient) -> None:
    sid, npc = setup(client)
    path = npc_profile_href(sid, npc)
    service = client.app.state.session_service
    assert path in client.get(f"/app/sessions/{sid}/keeper").text
    page = client.get(path)
    assert page.status_code == 200 and "不新建同名 NPC" in page.text
    assert f'href="/app/sessions/{sid}/keeper/module"' in page.text
    assert page.headers["cache-control"] == "no-store"
    saved = client.post(path, data=form(client, sid), follow_redirects=False)
    assert saved.status_code == 303 and "receipt_event_id=" in saved.headers["location"]
    before = service.snapshot_session(sid)
    for _ in range(2):
        page = client.get(saved.headers["location"])
        assert "人物资料已保存" in page.text and "刷新不会再次保存" in page.text and PRIVATE in page.text
        assert service.snapshot_session(sid) == before
    with TestClient(create_app(Settings(db_url=client.app.state.settings.db_url))) as restarted:
        restarted.cookies.update(client.cookies)
        assert "人物资料已保存" in restarted.get(saved.headers["location"]).text
        assert restarted.app.state.session_service.snapshot_session(sid) == before
    with _network_client(client.app) as player:
        player.get("/app/sessions")
        player.post("/app/join", data={"code": client.app.state.session_role_access.code_for(sid, "investigator-1")},
                    headers={"Origin": LOCAL_ORIGIN})
        for method in ("get", "post"):
            denied = getattr(player, method)(path, **({"data": form(client, sid)} if method == "post" else {}))
            assert denied.status_code == 403 and PRIVATE not in denied.text
        for leaf in ("investigator/investigator-1", "investigator/investigator-1/recap", "recap"):
            view = player.get(f"/app/sessions/{sid}/{leaf}")
            assert PRIVATE not in view.text and "KEEPER_PROFILE_ONLY_徒手" not in view.text
    assert service.snapshot_session(sid) == before


def test_stale_duplicate_and_failed_ui_edits_do_not_rebind_or_replay_consent(client: TestClient) -> None:
    sid, npc = setup(client)
    path = npc_profile_href(sid, npc)
    values = form(client, sid)
    first = client.post(path, data=values, follow_redirects=False)
    assert first.status_code == 303
    before = client.app.state.session_service.snapshot_session(sid)
    stale = client.post(path, data=values)
    assert stale.status_code == 409 and "填写文字保留" in stale.text
    assert PRIVATE in stale.text and 'name="profile_confirmed" value="true" required' in stale.text
    assert 'name="profile_confirmed" value="true" checked' not in stale.text
    assert f'name="expected_state_version" value="{values["expected_state_version"]}"' in stale.text
    assert client.app.state.session_service.snapshot_session(sid) == before
    for bad in ({"profile_confirmed": ""}, {"resources_confirmed": ""}, {"current_hit_points": "99"}):
        response = client.post(path, data=form(client, sid) | bad)
        assert response.status_code == 400
        assert client.app.state.session_service.snapshot_session(sid) == before


def test_prepared_npc_can_join_actual_combat_and_cannot_be_revised_mid_conflict(client: TestClient) -> None:
    sid, npc = setup(client)
    service = client.app.state.session_service
    service.revise_keeper_npc_profile(sid, npc, request(client, sid))
    state = service.repository.get(sid)
    service.update_keeper_npc_state(sid, npc, KeeperNpcStateRequest(
        operator_id=state.keeper_id, expected_state_version=state.state_version, stance="戒备",
        known_to_investigators=True, present_in_current_scene=True, public_note="此人在前台警惕地观察众人。",
        update_confirmed=True,
    ))
    state = service.repository.get(sid)
    service.start_combat_context(sid, StartCombatContextRequest(
        operator_id=state.keeper_id, expected_state_version=state.state_version,
        npc_actor_ids=[npc], npc_distance_feet={npc: 6},
    ))
    before = service.repository.get(sid)
    assert npc in [entry.actor_id for entry in before.combat_context.turn_order]
    with pytest.raises(ValueError, match="先结算并结束"):
        service.revise_keeper_npc_profile(sid, npc, request(client, sid, combat_profile=PROFILE | {"dexterity": 60}))
    assert service.repository.get(sid) == before
    assert "保存原 NPC 战斗资料" not in client.get(npc_profile_href(sid, npc)).text


def test_concurrent_profiles_commit_exactly_one_version(client: TestClient) -> None:
    sid, npc = setup(client)
    service = client.app.state.session_service
    req = request(client, sid)
    before = service.repository.get(sid)
    barrier = Barrier(2)
    def submit() -> str:
        barrier.wait(timeout=10)
        try:
            service.revise_keeper_npc_profile(sid, npc, req)
            return "saved"
        except ConflictError:
            return "conflict"
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: submit(), range(2)))
    assert sorted(results) == ["conflict", "saved"]
    after = service.repository.get(sid)
    assert after.state_version == before.state_version + 1
    assert len(after.timeline) == len(before.timeline) + 1


def test_adding_first_gun_keeps_existing_injury_and_records_explicit_initial_ammo(client: TestClient) -> None:
    sid, npc = setup(client)
    service = client.app.state.session_service
    service.revise_keeper_npc_profile(sid, npc, request(client, sid))
    state = service.repository.get(sid)
    service.record_keeper_npc_health(sid, npc, KeeperNpcHealthRequest(
        operator_id=state.keeper_id, expected_state_version=state.state_version, hit_points=3,
        kind="injury", reason="人工核对伤势保留测试", ruling_confirmed=True,
    ))
    service.revise_keeper_npc_profile(sid, npc, request(client, sid, combat_profile=PROFILE | {"firearm_profile": GUN}))
    runtime = service.repository.get(sid).canonical_state.npc_runtime[npc]
    assert runtime.current_hit_points == 3 and runtime.combat_status == "wounded"
    assert runtime.firearm_loaded_ammo == 5 and runtime.firearm_reserve_ammo == 7


def test_forged_receipt_and_rollback_cannot_claim_saved_profile(client: TestClient) -> None:
    sid, npc = setup(client)
    path = npc_profile_href(sid, npc)
    service = client.app.state.session_service
    before = service.repository.get(sid)
    saved = client.post(path, data=form(client, sid), follow_redirects=False)
    receipt = saved.headers["location"]
    for url in (path + "?receipt_event_id=made-up", receipt.replace(npc, before.scenario.npcs[1].npc_id)):
        page = client.get(url)
        assert "人物资料已保存" not in page.text
        assert "这条回执已不在本局有效记录中" in page.text
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": before.state_version}).status_code == 200
    rolled = service.snapshot_session(sid)
    page = client.get(receipt)
    assert "人物资料已保存" not in page.text and "这条回执已不在本局有效记录中" in page.text
    assert service.snapshot_session(sid) == rolled


@pytest.mark.parametrize("attack", ["duplicate", "oversized", "unknown", "bad_encoding", "wrong_operator"])
def test_malformed_web_form_is_refused_without_writing(client: TestClient, attack: str) -> None:
    from urllib.parse import urlencode

    sid, npc = setup(client)
    path = npc_profile_href(sid, npc)
    values = form(client, sid)
    if attack == "duplicate":
        body = urlencode(values) + "&profile_confirmed=true"
    elif attack == "oversized":
        body = urlencode(values) + "&reason=" + "x" * 33000
    elif attack == "unknown":
        body = urlencode(values | {"current_hit_points": "99"})
    elif attack == "bad_encoding":
        body = urlencode(values) + "&reason=%FF"
    else:
        body = urlencode(values | {"operator_id": "not-the-keeper"})
    before = client.app.state.session_service.snapshot_session(sid)
    response = client.post(path, content=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert response.status_code in {400, 403}
    assert client.app.state.session_service.snapshot_session(sid) == before


def test_missing_saved_health_is_not_repaired_as_part_of_a_profile_edit(client: TestClient) -> None:
    sid, npc = setup(client)
    service = client.app.state.session_service
    service.revise_keeper_npc_profile(sid, npc, request(client, sid))
    state = service.repository.get(sid)
    version = state.state_version
    state.canonical_state.npc_runtime[npc].current_hit_points = None
    state.state_version += 1
    service.repository.save(state, expected_version=version, reason="synthetic_missing_saved_health")
    before = service.repository.get(sid)
    with pytest.raises(ValueError, match="原生命值记录缺失"):
        service.revise_keeper_npc_profile(sid, npc, request(client, sid, combat_profile=PROFILE | {"dexterity": 65}))
    assert service.repository.get(sid) == before


def test_profile_endpoints_have_separate_documented_get_and_post_operations(client: TestClient) -> None:
    schema = client.app.openapi()
    operations = schema["paths"]["/app/sessions/{session_id}/keeper/npcs/{npc_id}/combat-profile"]
    assert operations["get"]["operationId"] != operations["post"]["operationId"]


def test_receipt_requires_a_matching_profile_audit_not_just_a_manual_event_marker(client: TestClient) -> None:
    from coc_runner.api.web_npc_profile_revision import render_keeper_npc_profile
    from coc_runner.domain.models import ActorType, EventType, SessionEvent, VisibilityScope
    from coc_runner.domain.npc_profile_revision import NPC_PROFILE_REVISION

    sid, npc = setup(client)
    state = client.app.state.session_service.repository.get(sid)
    event = SessionEvent(event_type=EventType.MANUAL_ACTION, actor_type=ActorType.KEEPER,
        actor_id=state.keeper_id, visibility_scope=VisibilityScope.KP_ONLY, is_authoritative=True,
        text="普通主持人记录，不是资料保存", structured_payload={"control_type": NPC_PROFILE_REVISION, "npc_id": npc})
    state.timeline.append(event)
    page = render_keeper_npc_profile(state, npc, receipt_event_id=event.event_id)
    assert "人物资料已保存" not in page and "这条回执已不在本局有效记录中" in page
