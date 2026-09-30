from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.effect_resolution_service import EffectResolutionService
from coc_runner.config import Settings
from coc_runner.domain.models import (
    KeeperInvestigatorSceneRequest,
    KeeperSceneFocusRequest,
)
from coc_runner.main import create_app
from tests.test_keeper_supervised_npc_state import (
    ARCHIVE_SCENE_ID,
    NPC_ID,
    _investigator_state,
    _scenario,
    _start_session,
    _update,
)
from tests.test_keeper_supervised_npc_social_resolution import _declare_and_check, _resolve
from tests.test_session_import import KEEPER_ID, _get_snapshot
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def _register(
    client: TestClient,
    session_id: str,
    *,
    expected_state_version: int,
    name: str = "旧电台值班员",
    role: str = "夜班值守",
    stance: str = "戒备",
    keeper_motivation: str = "他想找回失踪同事留下的录音。",
    keeper_fear: str = "担心调查员发现他毁掉了值班簿。",
    introduce_now: bool = False,
    introduction_confirmed: bool = False,
    public_note: str = "值班员正在整理录音带，愿意回答简短问题。",
    registration_confirmed: bool = True,
    operator_id: str = KEEPER_ID,
):
    return client.post(
        f"/app/sessions/{session_id}/keeper/npcs",
        data={
            "operator_id": operator_id,
            "expected_state_version": str(expected_state_version),
            "name": name,
            "role": role,
            "initial_attitude": stance,
            "keeper_motivation": keeper_motivation,
            "keeper_fear": keeper_fear,
            "introduce_now": "true" if introduce_now else "false",
            "introduction_confirmed": "true" if introduction_confirmed else "false",
            "public_note": public_note if introduce_now else "",
            "registration_confirmed": "true" if registration_confirmed else "false",
        },
    )


def test_keeper_registers_hidden_npc_then_introduces_existing_state(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    before = _get_snapshot(client, session_id)
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert "登记即兴 NPC" in keeper_page.text

    registered = _register(
        client, session_id, expected_state_version=before["state_version"]
    )
    assert registered.status_code == 200, registered.text
    after = _get_snapshot(client, session_id)
    npc = next(item for item in after["scenario"]["npcs"] if item["name"] == "旧电台值班员")
    assert npc["npc_id"].startswith("npc.keeper-")
    assert npc["keeper_notes"] == [
        "动机：他想找回失踪同事留下的录音。",
        "顾虑：担心调查员发现他毁掉了值班簿。",
    ]
    runtime = after["canonical_state"]["npc_runtime"][npc["npc_id"]]
    assert runtime["present_in_scene"] is True
    assert runtime["active_scene_id"] == after["current_scene"]["scene_id"]
    assert runtime["known_to_investigators"] is False
    assert after["state_version"] == before["state_version"] + 1

    for actor_id in ("investigator-1", "investigator-2"):
        state = _investigator_state(client, session_id, actor_id)
        assert "旧电台值班员" not in json.dumps(state, ensure_ascii=False)
        assert "他想找回失踪同事" not in json.dumps(state, ensure_ascii=False)

    keeper_after = client.get(f"/app/sessions/{session_id}/keeper")
    assert "旧电台值班员" in keeper_after.text
    assert "确认 NPC 状态" in keeper_after.text
    assert "他想找回失踪同事" not in keeper_after.text
    introduced = _update(
        client,
        session_id,
        expected_state_version=after["state_version"],
        npc_id=npc["npc_id"],
        stance="谨慎合作",
    )
    assert introduced.status_code == 201, introduced.text
    for actor_id in ("investigator-1", "investigator-2"):
        state = _investigator_state(client, session_id, actor_id)
        assert any(item["npc_id"] == npc["npc_id"] for item in state["canonical_projection"]["npcs"])
        assert "他想找回失踪同事" not in json.dumps(state, ensure_ascii=False)
        assert "担心调查员发现" not in json.dumps(state, ensure_ascii=False)


def test_keeper_can_introduce_new_npc_only_with_separate_public_confirmation(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    before = _get_snapshot(client, session_id)
    rejected = _register(
        client,
        session_id,
        expected_state_version=before["state_version"],
        introduce_now=True,
    )
    assert rejected.status_code == 400
    assert _get_snapshot(client, session_id) == before

    accepted = _register(
        client,
        session_id,
        expected_state_version=before["state_version"],
        introduce_now=True,
        introduction_confirmed=True,
    )
    assert accepted.status_code == 200, accepted.text
    after = _get_snapshot(client, session_id)
    npc = next(item for item in after["scenario"]["npcs"] if item["name"] == "旧电台值班员")
    introduced_event = next(
        event for event in reversed(after["timeline"])
        if event["structured_payload"].get("type") == "keeper_npc_introduced"
    )
    assert "scene_id" not in introduced_event["structured_payload"]
    for actor_id in ("investigator-1", "investigator-2"):
        state = _investigator_state(client, session_id, actor_id)
        serialized = json.dumps(state, ensure_ascii=False)
        assert "旧电台值班员" in serialized
        assert "值班员正在整理录音带" in serialized
        assert "他想找回失踪同事" not in serialized
        assert "担心调查员发现" not in serialized
        assert state["scenario"]["npcs"] == []
        assert any(item["npc_id"] == npc["npc_id"] for item in state["canonical_projection"]["npcs"])


def test_npc_registration_rejects_stale_duplicate_or_unauthorized_changes(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=1)
    before = _get_snapshot(client, session_id)
    for response in (
        _register(client, session_id, expected_state_version=before["state_version"], registration_confirmed=False),
        _register(client, session_id, expected_state_version=before["state_version"], operator_id="investigator-1"),
    ):
        assert response.status_code in {400, 403}
        assert _get_snapshot(client, session_id) == before

    accepted = _register(client, session_id, expected_state_version=before["state_version"])
    assert accepted.status_code == 200
    after = _get_snapshot(client, session_id)
    stale = _register(client, session_id, expected_state_version=before["state_version"], name="另一个值班员")
    duplicate = _register(client, session_id, expected_state_version=after["state_version"], name=" 旧电台值班员 ")
    assert stale.status_code == 409
    assert duplicate.status_code == 400
    assert _get_snapshot(client, session_id) == after


def test_npc_registration_survives_restart_and_rollback(client: TestClient) -> None:
    session_id = _start_session(client, participant_count=1)
    before = _get_snapshot(client, session_id)
    response = _register(client, session_id, expected_state_version=before["state_version"])
    assert response.status_code == 200, response.text
    after = _get_snapshot(client, session_id)
    npc = next(item for item in after["scenario"]["npcs"] if item["name"] == "旧电台值班员")

    restarted_app = create_app(Settings(db_url=str(client.app.state.settings.db_url)))
    with TestClient(restarted_app) as restarted:
        restored = _get_snapshot(restarted, session_id)
        assert restored["scenario"]["npcs"] == after["scenario"]["npcs"]
        assert restored["canonical_state"]["npc_runtime"][npc["npc_id"]] == after["canonical_state"]["npc_runtime"][npc["npc_id"]]
        rolled_back = restarted.post(
            f"/sessions/{session_id}/rollback",
            json={"target_version": before["state_version"]},
        )
        assert rolled_back.status_code == 200, rolled_back.text
        final = _get_snapshot(restarted, session_id)
        assert npc["npc_id"] not in final["canonical_state"]["npc_runtime"]
        assert all(item["npc_id"] != npc["npc_id"] for item in final["scenario"]["npcs"])


def test_npc_registration_escapes_public_and_private_text(client: TestClient) -> None:
    session_id = _start_session(client, participant_count=1)
    before = _get_snapshot(client, session_id)
    response = _register(
        client,
        session_id,
        expected_state_version=before["state_version"],
        name='<script>alert("npc")</script>',
        role='<img src=x onerror="alert(1)">',
        keeper_motivation="SECRET_MOTIVATION",
        keeper_fear="SECRET_FEAR",
        introduce_now=True,
        introduction_confirmed=True,
        public_note="他走到门口。",
    )
    assert response.status_code == 200, response.text
    assert '<script>alert("npc")</script>' not in response.text
    assert '&lt;script&gt;alert' in response.text
    assert "SECRET_MOTIVATION" not in response.text
    assert "SECRET_FEAR" not in response.text
    player = client.get(f"/app/sessions/{session_id}/investigator/investigator-1")
    assert player.status_code == 200
    assert '<script>alert("npc")</script>' not in player.text
    assert '<img src=x onerror=' not in player.text
    assert "SECRET_MOTIVATION" not in player.text
    assert "SECRET_FEAR" not in player.text


def test_split_party_can_introduce_off_script_npc_only_to_local_witness(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    service = client.app.state.session_service
    before_split = _get_snapshot(client, session_id)
    service.move_keeper_investigators(
        session_id,
        KeeperInvestigatorSceneRequest(
            operator_id=KEEPER_ID,
            expected_state_version=before_split["state_version"],
            actor_ids=["investigator-1"],
            target_scene_id=ARCHIVE_SCENE_ID,
            reason="单独查阅档案",
            transition_confirmed=True,
        ),
    )
    split = _get_snapshot(client, session_id)
    assert split["state_version"] == before_split["state_version"] + 1
    introduced = _register(
        client,
        session_id,
        expected_state_version=split["state_version"],
        introduce_now=True,
        introduction_confirmed=True,
    )
    assert introduced.status_code == 200, introduced.text
    registered = _get_snapshot(client, session_id)
    npc = next(item for item in registered["scenario"]["npcs"] if item["name"] == "旧电台值班员")
    runtime = registered["canonical_state"]["npc_runtime"][npc["npc_id"]]
    assert runtime["visibility_scope"] == "shared_subset"
    assert runtime["visible_to"] == ["investigator-2"]
    remote = _investigator_state(client, session_id, "investigator-1")
    local = _investigator_state(client, session_id, "investigator-2")
    assert "旧电台值班员" not in json.dumps(remote, ensure_ascii=False)
    assert "旧电台值班员" in json.dumps(local, ensure_ascii=False)
    assert "他想找回失踪同事" not in json.dumps(local, ensure_ascii=False)
    assert "旧电台值班员" not in client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    ).text
    recap = client.get(f"/app/sessions/{session_id}/recap").text
    public_recap = recap.split('id="session-public-recap"', 1)[1].split(
        "</section>", 1
    )[0]
    assert "旧电台值班员" not in public_recap
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert "仅 1 名调查员已知" in keeper_page.text
    assert "已知调查员：" in keeper_page.text

    access = client.app.state.session_role_access
    assert access.is_protected(session_id)
    with _network_client(client.app) as remote_browser, _network_client(client.app) as local_browser:
        for browser, actor_id, should_see_npc in (
            (remote_browser, "investigator-1", False),
            (local_browser, "investigator-2", True),
        ):
            assert browser.get(f"/app/sessions/{session_id}/join").status_code == 200
            joined = browser.post(
                f"/app/sessions/{session_id}/join",
                data={"code": access.code_for(session_id, actor_id)},
                headers={"origin": LOCAL_ORIGIN},
                follow_redirects=False,
            )
            assert joined.status_code == 303
            page = browser.get(f"/app/sessions/{session_id}/investigator/{actor_id}")
            assert page.status_code == 200
            assert ("旧电台值班员" in page.text) is should_see_npc
            assert browser.get(f"/app/sessions/{session_id}/recap").status_code == 403

    with TestClient(create_app(client.app.state.settings)) as restarted:
        remote_after_restart = _investigator_state(restarted, session_id, "investigator-1")
        assert "旧电台值班员" not in json.dumps(remote_after_restart, ensure_ascii=False)

    local_note = "接线员只向码头的调查员说明了录音的编号。"
    local_update = _update(
        client, session_id, expected_state_version=registered["state_version"],
        npc_id=npc["npc_id"], stance="谨慎合作", public_note=local_note,
    )
    assert local_update.status_code == 201, local_update.text
    remote_after_update = _investigator_state(client, session_id, "investigator-1")
    local_after_update = _investigator_state(client, session_id, "investigator-2")
    assert local_note not in json.dumps(remote_after_update, ensure_ascii=False)
    assert local_note in json.dumps(local_after_update, ensure_ascii=False)
    after_local_update = _get_snapshot(client, session_id)
    service.move_keeper_investigators(
        session_id,
        KeeperInvestigatorSceneRequest(
            operator_id=KEEPER_ID,
            expected_state_version=after_local_update["state_version"],
            actor_ids=["investigator-1"],
            target_scene_id=split["current_scene"]["scene_id"],
            reason="返回同伴所在的场景",
            transition_confirmed=True,
        ),
    )
    reunited = _get_snapshot(client, session_id)
    before_introduction = _investigator_state(client, session_id, "investigator-1")
    assert "旧电台值班员" not in json.dumps(before_introduction, ensure_ascii=False)
    revealed_to_reunited_party = _update(
        client,
        session_id,
        expected_state_version=reunited["state_version"],
        npc_id=npc["npc_id"],
        stance="谨慎合作",
    )
    assert revealed_to_reunited_party.status_code == 201, revealed_to_reunited_party.text
    for actor_id in ("investigator-1", "investigator-2"):
        state = _investigator_state(client, session_id, actor_id)
        assert "旧电台值班员" in json.dumps(state, ensure_ascii=False)


def test_hidden_off_script_npc_can_be_revealed_to_local_witnesses(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    service = client.app.state.session_service
    initial = _get_snapshot(client, session_id)
    service.move_keeper_investigators(
        session_id,
        KeeperInvestigatorSceneRequest(
            operator_id=KEEPER_ID,
            expected_state_version=initial["state_version"],
            actor_ids=["investigator-1"],
            target_scene_id=ARCHIVE_SCENE_ID,
            reason="单独查阅档案",
            transition_confirmed=True,
        ),
    )
    split = _get_snapshot(client, session_id)
    hidden = _register(client, session_id, expected_state_version=split["state_version"])
    assert hidden.status_code == 200, hidden.text
    registered = _get_snapshot(client, session_id)
    npc = next(item for item in registered["scenario"]["npcs"] if item["name"] == "旧电台值班员")
    revealed = _update(
        client, session_id, expected_state_version=registered["state_version"],
        npc_id=npc["npc_id"],
    )
    assert revealed.status_code == 201, revealed.text
    remote = _investigator_state(client, session_id, "investigator-1")
    local = _investigator_state(client, session_id, "investigator-2")
    assert "旧电台值班员" not in json.dumps(remote, ensure_ascii=False)
    assert "旧电台值班员" in json.dumps(local, ensure_ascii=False)


def test_local_npc_social_resolution_preserves_knowledge_and_rejects_unknown_actor(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    service = client.app.state.session_service
    initial = _get_snapshot(client, session_id)
    service.move_keeper_investigators(
        session_id,
        KeeperInvestigatorSceneRequest(
            operator_id=KEEPER_ID,
            expected_state_version=initial["state_version"],
            actor_ids=["investigator-1"],
            target_scene_id=ARCHIVE_SCENE_ID,
            reason="单独查阅档案",
            transition_confirmed=True,
        ),
    )
    split = _get_snapshot(client, session_id)
    introduced = _register(
        client, session_id, expected_state_version=split["state_version"],
        introduce_now=True, introduction_confirmed=True,
    )
    assert introduced.status_code == 200
    registered = _get_snapshot(client, session_id)
    npc = next(item for item in registered["scenario"]["npcs"] if item["name"] == "旧电台值班员")
    source, receipt = _declare_and_check(
        client, session_id, actor_id="investigator-2", skill_name="心理学",
        action_text="我观察值班员提到录音时的反应。",
    )
    response_text = "值班员提到录音带时停顿了片刻。"
    resolved = _resolve(
        client, session_id, source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"], npc_id=npc["npc_id"],
        operator_id=KEEPER_ID, outcome="insight_obtained", stance="戒备",
        public_response=response_text,
    )
    assert resolved.status_code == 201, resolved.text
    after = _get_snapshot(client, session_id)
    runtime = after["canonical_state"]["npc_runtime"][npc["npc_id"]]
    assert runtime["visibility_scope"] == "shared_subset"
    assert runtime["visible_to"] == ["investigator-2"]
    remote = json.dumps(_investigator_state(client, session_id, "investigator-1"), ensure_ascii=False)
    assert "旧电台值班员" not in remote
    assert response_text not in remote

    service.move_keeper_investigators(
        session_id,
        KeeperInvestigatorSceneRequest(
            operator_id=KEEPER_ID,
            expected_state_version=after["state_version"],
            actor_ids=["investigator-1"],
            target_scene_id=split["current_scene"]["scene_id"],
            reason="返回同伴所在的场景",
            transition_confirmed=True,
        ),
    )
    source, receipt = _declare_and_check(
        client, session_id, actor_id="investigator-1", skill_name="心理学",
        action_text="我观察房间里的人。",
    )
    before_invalid_resolution = _get_snapshot(client, session_id)
    rejected = _resolve(
        client, session_id, source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"], npc_id=npc["npc_id"],
        operator_id=KEEPER_ID, outcome="insight_obtained", stance="戒备",
    )
    assert rejected.status_code == 400
    assert _get_snapshot(client, session_id) == before_invalid_resolution


def test_off_script_npc_cannot_be_introduced_without_local_witness(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    service = client.app.state.session_service
    initial = _get_snapshot(client, session_id)
    service.move_keeper_investigators(
        session_id,
        KeeperInvestigatorSceneRequest(
            operator_id=KEEPER_ID,
            expected_state_version=initial["state_version"],
            actor_ids=["investigator-1", "investigator-2"],
            target_scene_id=ARCHIVE_SCENE_ID,
            reason="全队离开码头",
            transition_confirmed=True,
        ),
    )
    empty_scene = _get_snapshot(client, session_id)
    rejected = _register(
        client, session_id, expected_state_version=empty_scene["state_version"],
        introduce_now=True, introduction_confirmed=True,
    )
    assert rejected.status_code == 400
    assert _get_snapshot(client, session_id) == empty_scene


def test_four_investigators_keep_local_npc_identity_scoped(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=4)
    service = client.app.state.session_service
    initial = _get_snapshot(client, session_id)
    service.move_keeper_investigators(
        session_id,
        KeeperInvestigatorSceneRequest(
            operator_id=KEEPER_ID,
            expected_state_version=initial["state_version"],
            actor_ids=["investigator-1", "investigator-2"],
            target_scene_id=ARCHIVE_SCENE_ID,
            reason="两人单独查阅档案",
            transition_confirmed=True,
        ),
    )
    split = _get_snapshot(client, session_id)
    introduced = _register(
        client, session_id, expected_state_version=split["state_version"],
        introduce_now=True, introduction_confirmed=True,
    )
    assert introduced.status_code == 200, introduced.text
    after = _get_snapshot(client, session_id)
    npc = next(item for item in after["scenario"]["npcs"] if item["name"] == "旧电台值班员")
    runtime = after["canonical_state"]["npc_runtime"][npc["npc_id"]]
    assert runtime["visible_to"] == ["investigator-3", "investigator-4"]
    for actor_id in ("investigator-1", "investigator-2"):
        state = _investigator_state(client, session_id, actor_id)
        assert "旧电台值班员" not in json.dumps(state, ensure_ascii=False)
    for actor_id in ("investigator-3", "investigator-4"):
        state = _investigator_state(client, session_id, actor_id)
        assert "旧电台值班员" in json.dumps(state, ensure_ascii=False)
        assert "他想找回失踪同事" not in json.dumps(state, ensure_ascii=False)


def test_npc_effect_rejects_nonparticipant_known_actor_ids(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    initial = _get_snapshot(client, session_id)
    updated = _update(
        client, session_id, expected_state_version=initial["state_version"]
    )
    assert updated.status_code == 201, updated.text
    session = client.app.state.session_service.repository.get(session_id)
    action = session.authoritative_actions[-1]
    action.effects.npc_state_effects[0].known_to_actor_ids = [
        "investigator-1", "not-a-participant"
    ]
    with pytest.raises(ValueError, match="NPC 已知调查员必须属于当前会话"):
        EffectResolutionService().resolve_authoritative_action(
            session=session,
            authoritative_action=action,
            current_time=datetime.now(timezone.utc),
            previous_active_scene_id=session.current_scene.scene_id,
        )


def test_split_party_receives_only_local_updates_for_known_npc(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=2)
    initial = _get_snapshot(client, session_id)
    introduced = _update(
        client, session_id, expected_state_version=initial["state_version"]
    )
    assert introduced.status_code == 201, introduced.text
    service = client.app.state.session_service
    before_split = _get_snapshot(client, session_id)
    service.move_keeper_investigators(
        session_id,
        KeeperInvestigatorSceneRequest(
            operator_id=KEEPER_ID,
            expected_state_version=before_split["state_version"],
            actor_ids=["investigator-1"],
            target_scene_id=ARCHIVE_SCENE_ID,
            reason="单独查阅档案",
            transition_confirmed=True,
        ),
    )
    split = _get_snapshot(client, session_id)
    local_note = "巡官只对留在码头的人透露了旧电台的暗号。"
    changed = _update(
        client,
        session_id,
        expected_state_version=split["state_version"],
        npc_id=NPC_ID,
        stance="开始信任码头调查员",
        public_note=local_note,
    )
    assert changed.status_code == 201, changed.text
    remote_state = _investigator_state(client, session_id, "investigator-1")
    local_state = _investigator_state(client, session_id, "investigator-2")
    assert local_note not in json.dumps(remote_state, ensure_ascii=False)
    assert local_note in json.dumps(local_state, ensure_ascii=False)


def test_off_script_npc_in_private_scene_keeps_scene_ref_private(
    client: TestClient,
) -> None:
    scenario = _scenario()
    scenario["scenes"].append(
        {
            "scene_id": "scene.keeper-private-switchboard",
            "title": "仅 Keeper 知道的旧电话间",
            "summary": "门后的线索尚不能公开。",
            "phase": "investigation",
            "visibility_scope": "kp_only",
            "revealed": False,
        }
    )
    session_id = _start_session(client, participant_count=2, scenario=scenario)
    service = client.app.state.session_service
    initial = _get_snapshot(client, session_id)
    service.move_keeper_investigators(
        session_id,
        KeeperInvestigatorSceneRequest(
            operator_id=KEEPER_ID,
            expected_state_version=initial["state_version"],
            actor_ids=["investigator-1", "investigator-2"],
            target_scene_id="scene.keeper-private-switchboard",
            public_title="旧电话间",
            public_summary="房间里只有一盏灯亮着。",
            reason="一起寻找接线员",
            keeper_override_confirmed=True,
            transition_confirmed=True,
        ),
    )
    moved = _get_snapshot(client, session_id)
    service.focus_keeper_investigator_scene(
        session_id,
        KeeperSceneFocusRequest(
            operator_id=KEEPER_ID,
            expected_state_version=moved["state_version"],
            actor_id="investigator-1",
            focus_confirmed=True,
        ),
    )
    focused = _get_snapshot(client, session_id)
    registered = _register(
        client,
        session_id,
        expected_state_version=focused["state_version"],
        introduce_now=True,
        introduction_confirmed=True,
    )
    assert registered.status_code == 200, registered.text
    after = _get_snapshot(client, session_id)
    npc = next(item for item in after["scenario"]["npcs"] if item["name"] == "旧电台值班员")
    event = next(
        item for item in reversed(after["timeline"])
        if item["structured_payload"].get("type") == "keeper_npc_introduced"
    )
    assert "scene_id" not in event["structured_payload"]

    updated = _update(
        client,
        session_id,
        expected_state_version=after["state_version"],
        npc_id=npc["npc_id"],
        stance="愿意进一步合作",
        public_note="接线员递出一张公开的时刻表。",
    )
    assert updated.status_code == 201, updated.text
    for actor_id in ("investigator-1", "investigator-2"):
        state = _investigator_state(client, session_id, actor_id)
        serialized = json.dumps(state, ensure_ascii=False)
        assert "scene.keeper-private-switchboard" not in serialized
        assert "仅 Keeper 知道的旧电话间" not in serialized
        assert "他想找回失踪同事" not in serialized
        assert "担心调查员发现" not in serialized
        assert "接线员递出一张公开的时刻表" in json.dumps(
            state["visible_events"], ensure_ascii=False
        )


def test_keeper_created_scene_can_hold_hidden_off_script_npc(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=1)
    before = _get_snapshot(client, session_id)
    created = client.post(
        f"/app/sessions/{session_id}/keeper/scenes",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(before["state_version"]),
            "title": "临时电台",
            "summary": "一间新发现的旧电台。",
            "phase": "investigation",
            "creation_confirmed": "true",
        },
    )
    assert created.status_code == 200, created.text
    after_create = _get_snapshot(client, session_id)
    scene_id = next(
        scene["scene_id"] for scene in after_create["scenario"]["scenes"]
        if scene["title"] == "临时电台"
    )
    service = client.app.state.session_service
    service.move_keeper_investigators(
        session_id,
        KeeperInvestigatorSceneRequest(
            operator_id=KEEPER_ID,
            expected_state_version=after_create["state_version"],
            actor_ids=["investigator-1"],
            target_scene_id=scene_id,
            reason="进入临时电台",
            keeper_override_confirmed=True,
            transition_confirmed=True,
        ),
    )
    moved = _get_snapshot(client, session_id)
    service.focus_keeper_investigator_scene(
        session_id,
        KeeperSceneFocusRequest(
            operator_id=KEEPER_ID,
            expected_state_version=moved["state_version"],
            actor_id="investigator-1",
            focus_confirmed=True,
        ),
    )
    focused = _get_snapshot(client, session_id)
    registered = _register(
        client, session_id, expected_state_version=focused["state_version"]
    )
    assert registered.status_code == 200, registered.text
    after = _get_snapshot(client, session_id)
    npc = next(item for item in after["scenario"]["npcs"] if item["name"] == "旧电台值班员")
    assert after["canonical_state"]["npc_runtime"][npc["npc_id"]]["active_scene_id"] == scene_id
    player = _investigator_state(client, session_id, "investigator-1")
    assert "旧电台值班员" not in json.dumps(player, ensure_ascii=False)
    assert "他想找回失踪同事" not in json.dumps(player, ensure_ascii=False)
