from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import coc_runner.application.session_service as session_service_module
from coc_runner.domain.combat import (
    COC7_FIGHTING_MANEUVER_RULE_REFERENCE,
    COC7_FIGHTING_MANEUVER_SHEET_REFERENCE,
    FightingManeuverEffect,
    FightingManeuverResolution,
    compare_fighting_maneuver_builds,
    compute_combat_build,
)
from coc_runner.domain.dice import AttackDefenseMode
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    AdvanceCombatTurnRequest,
    InvestigatorNpcDefenseRequest,
    InvestigatorNpcFightingManeuverRequest,
    InvestigatorNpcMeleeAttackRequest,
    KeeperNpcAttackDeclarationRequest,
    KeeperNpcFightingManeuverDefenseRequest,
    KeeperNpcFightingManeuverEffectClearRequest,
    KeeperNpcMeleeDefenseRequest,
    KeeperNpcStateRequest,
    StartCombatContextRequest,
)
from tests.helpers import make_participant
from tests.test_keeper_supervised_melee_weapons import (
    NPC_ID,
    NPC_SECRET,
    _scenario,
    _start_session,
    _use_rolls,
)
from tests.test_session_import import KEEPER_ID, _get_snapshot


def _declare_maneuver(
    client: TestClient,
    session_id: str,
    version: int,
    *,
    effect: FightingManeuverEffect = FightingManeuverEffect.RESTRAIN,
    subject_label: str | None = None,
):
    return client.app.state.session_service.declare_investigator_npc_fighting_maneuver(
        session_id,
        InvestigatorNpcFightingManeuverRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            effect=effect,
            subject_label=subject_label,
            expected_state_version=version,
        ),
    )


def _resolve_maneuver(
    client: TestClient,
    session_id: str,
    version: int,
    *,
    defense_mode: AttackDefenseMode = AttackDefenseMode.DODGE,
):
    return client.app.state.session_service.resolve_keeper_npc_fighting_maneuver_defense(
        session_id,
        KeeperNpcFightingManeuverDefenseRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            defense_mode=defense_mode,
            expected_state_version=version,
            response_confirmed=True,
        ),
    )


def _start_small_investigator_session(client: TestClient) -> tuple[str, int]:
    participant = make_participant("investigator-1", "林舟")
    participant["character"]["attributes"]["strength"] = 20
    participant["character"]["attributes"]["size"] = 20
    participant["character"]["skills"]["格斗（斗殴）"] = 65
    started = client.post(
        "/sessions/start",
        json={
            "keeper_name": "战技主持人",
            "keeper_id": KEEPER_ID,
            "scenario": _scenario(),
            "participants": [participant],
        },
    )
    assert started.status_code == 201, started.text
    session_id = started.json()["session_id"]
    activated = client.post(
        f"/app/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activated.status_code == 200, activated.text
    version = _get_snapshot(client, session_id)["state_version"]
    revealed = client.app.state.session_service.update_keeper_npc_state(
        session_id,
        NPC_ID,
        KeeperNpcStateRequest(
            operator_id=KEEPER_ID,
            expected_state_version=version,
            stance="敌意",
            known_to_investigators=True,
            present_in_current_scene=True,
            public_note="看守挡住去路。",
            update_confirmed=True,
        ),
    )
    combat = client.app.state.session_service.start_combat_context(
        session_id,
        StartCombatContextRequest(
            operator_id=KEEPER_ID,
            npc_actor_ids=[NPC_ID],
            starting_actor_id="investigator-1",
            expected_state_version=revealed.state_version,
        ),
    )
    return session_id, combat.state_version


def test_character_card_build_table_and_maneuver_gap_are_exact() -> None:
    assert compute_combat_build(strength=1, size=1) == -2
    assert compute_combat_build(strength=32, size=33) == -1
    assert compute_combat_build(strength=42, size=43) == 0
    assert compute_combat_build(strength=62, size=63) == 1
    assert compute_combat_build(strength=82, size=83) == 2
    assert compute_combat_build(strength=100, size=105) == 3
    assert compute_combat_build(strength=142, size=143) == 4
    assert compute_combat_build(strength=182, size=183) == 5

    one_smaller = compare_fighting_maneuver_builds(
        actor_strength=50,
        actor_size=60,
        target_strength=55,
        target_size=70,
    )
    assert one_smaller.actor_build == 0
    assert one_smaller.target_build == 1
    assert one_smaller.build_difference == 1
    assert one_smaller.penalty_dice == 1
    assert one_smaller.maneuver_allowed is True

    too_small = compare_fighting_maneuver_builds(
        actor_strength=20,
        actor_size=20,
        target_strength=55,
        target_size=70,
    )
    assert too_small.build_difference == 3
    assert too_small.penalty_dice == 2
    assert too_small.maneuver_allowed is False
    assert "PDF p88-89" in COC7_FIGHTING_MANEUVER_RULE_REFERENCE
    assert "人物卡!AM55:AP55" in COC7_FIGHTING_MANEUVER_SHEET_REFERENCE


@pytest.mark.parametrize(
    ("total", "expected_build"),
    [
        (2, -2),
        (64, -2),
        (65, -1),
        (84, -1),
        (85, 0),
        (124, 0),
        (125, 1),
        (164, 1),
        (165, 2),
        (204, 2),
        (205, 3),
        (284, 3),
        (285, 4),
        (364, 4),
        (365, 5),
        (444, 5),
        (445, 6),
    ],
)
def test_character_card_build_formula_boundaries(
    total: int,
    expected_build: int,
) -> None:
    assert compute_combat_build(strength=1, size=total - 1) == expected_build


def test_maneuver_declaration_applies_build_penalty_and_public_safe_effect(
    client: TestClient,
) -> None:
    session_id, version = _start_session(client)
    declared = _declare_maneuver(
        client,
        session_id,
        version,
        effect=FightingManeuverEffect.CREATE_DISADVANTAGE,
    )

    assert declared.pending_maneuver.actor_build == 0
    assert declared.pending_maneuver.penalty_dice == 1
    assert declared.pending_maneuver.attack_target_value == 65
    assert "target_build" not in declared.pending_maneuver.model_dump(mode="json")
    pending = _get_snapshot(client, session_id)
    assert pending["combat_context"][
        "pending_investigator_npc_fighting_maneuver"
    ]["effect"] == "create_disadvantage"
    assert pending["combat_context"]["current_turn_action_recorded"] is False

    _use_rolls(client, 20, 80)
    resolved = _resolve_maneuver(
        client,
        session_id,
        declared.state_version,
    )

    assert resolved.roll.penalty_dice == 1
    assert resolved.maneuver_resolution == FightingManeuverResolution.MANEUVER_SUCCESS
    assert resolved.effect_applied is True
    assert resolved.applied_effect is not None
    assert resolved.applied_effect.next_melee_penalty_dice_remaining == 1
    after = _get_snapshot(client, session_id)
    effects = after["canonical_state"]["npc_runtime"][NPC_ID][
        "fighting_maneuver_effects"
    ]
    assert [effect["effect"] for effect in effects] == ["create_disadvantage"]
    assert after["combat_context"].get(
        "pending_investigator_npc_fighting_maneuver"
    ) is None
    assert after["combat_context"]["current_turn_action_recorded"] is True

    player_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-1"},
    ).json()
    projected_npc = next(
        npc
        for npc in player_view["canonical_projection"]["npcs"]
        if npc["npc_id"] == NPC_ID
    )
    resolution_event = next(
        event
        for event in reversed(player_view["visible_events"])
        if (event.get("structured_payload") or {}).get("control_type")
        == "keeper_npc_fighting_maneuver_defense"
    )
    public_resolution = resolution_event["structured_payload"]
    assert "target_build" not in public_resolution
    assert "defense_target_value" not in public_resolution
    assert "damage_expression" not in public_resolution
    assert "target" not in public_resolution["defender_roll"]
    assert projected_npc["fighting_maneuver_effects"][0]["effect_label"] == "制造劣势"
    assert "current_hit_points" not in projected_npc
    assert NPC_SECRET not in str(player_view)
    assert "raw_provider_body" not in str(player_view)


def test_disadvantage_is_consumed_by_npc_next_melee_roll(
    client: TestClient,
) -> None:
    session_id, version = _start_session(client)
    declared = _declare_maneuver(
        client,
        session_id,
        version,
        effect=FightingManeuverEffect.CREATE_DISADVANTAGE,
    )
    _use_rolls(client, 20, 80)
    resolved = _resolve_maneuver(client, session_id, declared.state_version)
    advanced = client.app.state.session_service.advance_combat_turn(
        session_id,
        AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID,
            expected_state_version=resolved.state_version,
        ),
    )
    attack = client.app.state.session_service.declare_keeper_npc_attack(
        session_id,
        KeeperNpcAttackDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            target_actor_id="investigator-1",
            expected_state_version=advanced.state_version,
            declaration_confirmed=True,
        ),
    )
    _use_rolls(client, 50, 80)
    defense = client.app.state.session_service.resolve_investigator_npc_defense(
        session_id,
        InvestigatorNpcDefenseRequest(
            actor_id="investigator-1",
            defense_mode=AttackDefenseMode.DODGE,
            expected_state_version=attack.state_version,
        ),
    )

    assert defense.roll.penalty_dice == 1
    after = _get_snapshot(client, session_id)
    assert after["canonical_state"]["npc_runtime"][NPC_ID].get(
        "fighting_maneuver_effects"
    ) in (None, [])
    assert after["timeline"][-1]["structured_payload"][
        "npc_existing_disadvantage_penalty_used"
    ] == 1


def test_npc_dodge_preserves_disadvantage_until_a_melee_roll(
    client: TestClient,
) -> None:
    session_id, version = _start_session(client)
    declared = _declare_maneuver(
        client,
        session_id,
        version,
        effect=FightingManeuverEffect.CREATE_DISADVANTAGE,
    )
    _use_rolls(client, 20, 80)
    resolved = _resolve_maneuver(client, session_id, declared.state_version)
    service = client.app.state.session_service

    npc_turn = service.advance_combat_turn(
        session_id,
        AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID,
            expected_state_version=resolved.state_version,
        ),
    )
    investigator_turn = service.advance_combat_turn(
        session_id,
        AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID,
            expected_state_version=npc_turn.state_version,
        ),
    )
    first_attack = service.declare_investigator_npc_melee_attack(
        session_id,
        InvestigatorNpcMeleeAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            expected_state_version=investigator_turn.state_version,
        ),
    )
    _use_rolls(client, 80, 20)
    dodged = service.resolve_keeper_npc_melee_defense(
        session_id,
        KeeperNpcMeleeDefenseRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            defense_mode=AttackDefenseMode.DODGE,
            expected_state_version=first_attack.state_version,
            response_confirmed=True,
        ),
    )

    assert dodged.defender_roll.penalty_dice == 0
    after_dodge = _get_snapshot(client, session_id)
    effects = after_dodge["canonical_state"]["npc_runtime"][NPC_ID][
        "fighting_maneuver_effects"
    ]
    assert [effect["effect"] for effect in effects] == ["create_disadvantage"]
    assert after_dodge["timeline"][-1]["structured_payload"][
        "npc_existing_disadvantage_penalty_used"
    ] == 0

    next_npc_turn = service.advance_combat_turn(
        session_id,
        AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID,
            expected_state_version=dodged.state_version,
        ),
    )
    next_investigator_turn = service.advance_combat_turn(
        session_id,
        AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID,
            expected_state_version=next_npc_turn.state_version,
        ),
    )
    second_attack = service.declare_investigator_npc_melee_attack(
        session_id,
        InvestigatorNpcMeleeAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            expected_state_version=next_investigator_turn.state_version,
        ),
    )
    _use_rolls(client, 80, 50)
    counterattacked = service.resolve_keeper_npc_melee_defense(
        session_id,
        KeeperNpcMeleeDefenseRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            defense_mode=AttackDefenseMode.COUNTERATTACK,
            expected_state_version=second_attack.state_version,
            response_confirmed=True,
        ),
    )

    assert counterattacked.defender_roll.penalty_dice == 1
    after_counterattack = _get_snapshot(client, session_id)
    assert after_counterattack["canonical_state"]["npc_runtime"][NPC_ID].get(
        "fighting_maneuver_effects"
    ) in (None, [])
    assert after_counterattack["timeline"][-1]["structured_payload"][
        "npc_existing_disadvantage_penalty_used"
    ] == 1


def test_persistent_maneuver_effect_requires_explicit_keeper_removal(
    client: TestClient,
) -> None:
    session_id, version = _start_session(client)
    declared = _declare_maneuver(client, session_id, version)
    _use_rolls(client, 20, 80)
    resolved = _resolve_maneuver(client, session_id, declared.state_version)
    assert resolved.applied_effect is not None
    effect_id = resolved.applied_effect.effect_id
    service = client.app.state.session_service
    before = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="确认"):
        service.clear_keeper_npc_fighting_maneuver_effect(
            session_id,
            KeeperNpcFightingManeuverEffectClearRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                effect_id=effect_id,
                expected_state_version=resolved.state_version,
                removal_confirmed=False,
            ),
        )
    assert _get_snapshot(client, session_id) == before

    cleared = service.clear_keeper_npc_fighting_maneuver_effect(
        session_id,
        KeeperNpcFightingManeuverEffectClearRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            effect_id=effect_id,
            expected_state_version=resolved.state_version,
            removal_confirmed=True,
        ),
    )
    assert cleared.removed_effect.effect == FightingManeuverEffect.RESTRAIN
    after = _get_snapshot(client, session_id)
    assert after["canonical_state"]["npc_runtime"][NPC_ID].get(
        "fighting_maneuver_effects"
    ) in (None, [])

    with pytest.raises(ConflictError):
        service.clear_keeper_npc_fighting_maneuver_effect(
            session_id,
            KeeperNpcFightingManeuverEffectClearRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                effect_id=effect_id,
                expected_state_version=resolved.state_version,
                removal_confirmed=True,
            ),
        )


def test_npc_counterattack_can_hurt_maneuvering_investigator_without_effect(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_session(client)
    declared = _declare_maneuver(client, session_id, version)
    _use_rolls(client, 80, 5)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda _expression, *, db_expression=None, seed=None: 4,
    )
    resolved = _resolve_maneuver(
        client,
        session_id,
        declared.state_version,
        defense_mode=AttackDefenseMode.COUNTERATTACK,
    )

    assert resolved.maneuver_resolution == FightingManeuverResolution.COUNTERATTACK_SUCCESS
    assert resolved.effect_applied is False
    assert resolved.final_damage == 4
    assert resolved.hp_before == 11
    assert resolved.hp_after == 7
    after = _get_snapshot(client, session_id)
    assert after["canonical_state"]["npc_runtime"][NPC_ID].get(
        "fighting_maneuver_effects"
    ) in (None, [])
    public_payload = after["timeline"][-1]["structured_payload"]
    assert "hp_before" not in public_payload
    assert "hp_after" not in public_payload


@pytest.mark.parametrize(("damage", "hp_after", "dying"), [(6, 5, False), (11, 0, True)])
def test_a_heavy_counterattack_wounds_the_investigator_and_tells_the_keeper(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, damage: int, hp_after: int, dying: bool,
) -> None:
    session_id, version = _start_session(client)
    declared = _declare_maneuver(client, session_id, version)
    _use_rolls(client, 80, 5)
    monkeypatch.setattr(session_service_module, "roll_damage_expression", lambda *_args, **_kwargs: damage)
    resolved = _resolve_maneuver(
        client, session_id, declared.state_version, defense_mode=AttackDefenseMode.COUNTERATTACK,
    )
    assert (resolved.hp_before, resolved.hp_after) == (11, hp_after)
    session = client.app.state.session_service.repository.get(session_id)
    victim = session.character_states["investigator-1"]
    assert victim.heavy_wound_active and victim.is_dying is dying
    assert [prompt.combat_actor_id for prompt in session.progress_state.queued_kp_prompts] == ["investigator-1"]


def test_resolution_save_conflict_rolls_back_effect_and_combat_state(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_session(client)
    declared = _declare_maneuver(client, session_id, version)
    before = _get_snapshot(client, session_id)
    _use_rolls(client, 20, 80)

    service = client.app.state.session_service

    def reject_save(*_args: object, **_kwargs: object) -> None:
        raise ConflictError("simulated optimistic save conflict")

    monkeypatch.setattr(service, "_save_session", reject_save)
    with pytest.raises(ConflictError, match="simulated optimistic save conflict"):
        _resolve_maneuver(client, session_id, declared.state_version)

    assert _get_snapshot(client, session_id) == before


def test_resolution_rejects_changed_character_card_skill_before_dice(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_session(client)
    declared = _declare_maneuver(client, session_id, version)
    before = _get_snapshot(client, session_id)
    service = client.app.state.session_service

    monkeypatch.setattr(
        service,
        "_require_character_combat_skill",
        lambda *_args, **_kwargs: declared.pending_maneuver.attack_target_value - 1,
    )
    with pytest.raises(ConflictError, match="人物卡变了，这次战技作废，请重新来。"):
        _resolve_maneuver(client, session_id, declared.state_version)

    assert _get_snapshot(client, session_id) == before


def test_build_gap_three_rejects_before_roll_or_mutation(client: TestClient) -> None:
    session_id, version = _start_small_investigator_session(client)
    before = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="对方体格太大，不能用战技。"):
        _declare_maneuver(client, session_id, version)

    assert _get_snapshot(client, session_id) == before


def test_disarm_requires_public_subject_and_pending_maneuver_is_single_use(
    client: TestClient,
) -> None:
    session_id, version = _start_session(client)
    with pytest.raises(ValueError, match="公开物件"):
        InvestigatorNpcFightingManeuverRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            effect=FightingManeuverEffect.DISARM,
            expected_state_version=version,
        )
    declared = _declare_maneuver(
        client,
        session_id,
        version,
        effect=FightingManeuverEffect.DISARM,
        subject_label="警棍",
    )
    before = _get_snapshot(client, session_id)

    with pytest.raises(ConflictError, match="先等主持人决定对方怎么防御。|先等调查员应对这次战技。"):
        _declare_maneuver(
            client,
            session_id,
            declared.state_version,
            effect=FightingManeuverEffect.KNOCK_DOWN,
        )
    with pytest.raises(ValueError, match="确认"):
        client.app.state.session_service.resolve_keeper_npc_fighting_maneuver_defense(
            session_id,
            KeeperNpcFightingManeuverDefenseRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                defense_mode=AttackDefenseMode.DODGE,
                expected_state_version=declared.state_version,
                response_confirmed=False,
            ),
        )
    assert _get_snapshot(client, session_id) == before


def test_web_flow_keeps_maneuver_defense_and_exact_npc_build_on_keeper_side(
    client: TestClient,
) -> None:
    session_id, version = _start_session(client)
    investigator_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert investigator_page.status_code == 200
    assert NPC_SECRET not in investigator_page.text

    declared = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/npc-fighting-maneuver",
        data={
            "target_npc_id": NPC_ID,
            "effect": FightingManeuverEffect.CREATE_DISADVANTAGE.value,
            "subject_label": "",
            "expected_state_version": version,
        },
    )
    assert declared.status_code == 200, declared.text
    assert 'name="defense_mode"' not in declared.text
    assert "体格：0 对 1" not in declared.text
    assert NPC_SECRET not in declared.text

    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "对方体格大 1 点，玩家有 1 个惩罚骰。" in keeper_page.text
    assert "/keeper/combat/npc-fighting-maneuver-defense" in keeper_page.text
    assert 'name="response_confirmed"' in keeper_page.text
    assert 'name="defense_mode" value="dodge"' in keeper_page.text
    assert 'name="defense_mode" value="counterattack"' in keeper_page.text

    pending = _get_snapshot(client, session_id)
    missing_confirmation = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-fighting-maneuver-defense",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "defense_mode": AttackDefenseMode.DODGE.value,
            "expected_state_version": pending["state_version"],
        },
    )
    assert missing_confirmation.status_code == 400
    assert "确认" in missing_confirmation.text
    assert _get_snapshot(client, session_id) == pending

    _use_rolls(client, 20, 80)
    resolved = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-fighting-maneuver-defense",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "defense_mode": AttackDefenseMode.DODGE.value,
            "expected_state_version": pending["state_version"],
            "response_confirmed": "true",
        },
    )
    assert resolved.status_code == 200, resolved.text

    player_after = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert player_after.status_code == 200
    assert "制造劣势" in player_after.text
    assert "/keeper/combat/npc-fighting-maneuver-effect/clear" not in player_after.text
    assert "current_hit_points" not in player_after.text
    assert NPC_SECRET not in player_after.text


def test_web_flow_requires_keeper_confirmation_to_clear_persistent_effect(
    client: TestClient,
) -> None:
    session_id, version = _start_session(client)
    declared = _declare_maneuver(client, session_id, version)
    _use_rolls(client, 20, 80)
    resolved = _resolve_maneuver(client, session_id, declared.state_version)
    assert resolved.applied_effect is not None
    effect_id = resolved.applied_effect.effect_id

    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "擒抱 / 控制" in keeper_page.text
    assert "/keeper/combat/npc-fighting-maneuver-effect/clear" in keeper_page.text
    before = _get_snapshot(client, session_id)

    missing_confirmation = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-fighting-maneuver-effect/clear",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "effect_id": effect_id,
            "expected_state_version": before["state_version"],
        },
    )
    assert missing_confirmation.status_code == 400
    assert "确认" in missing_confirmation.text
    assert _get_snapshot(client, session_id) == before

    cleared = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-fighting-maneuver-effect/clear",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "effect_id": effect_id,
            "expected_state_version": before["state_version"],
            "removal_confirmed": "true",
        },
    )
    assert cleared.status_code == 200, cleared.text
    assert _get_snapshot(client, session_id)["canonical_state"]["npc_runtime"][
        NPC_ID
    ].get("fighting_maneuver_effects") in (None, [])


def test_web_flow_rejects_wrong_investigator_and_build_gap_without_mutation(
    client: TestClient,
) -> None:
    session_id, version = _start_session(
        client,
        include_second_participant=True,
    )
    before = _get_snapshot(client, session_id)
    wrong_actor = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-2/npc-fighting-maneuver",
        data={
            "target_npc_id": NPC_ID,
            "effect": FightingManeuverEffect.KNOCK_DOWN.value,
            "expected_state_version": version,
        },
    )
    assert wrong_actor.status_code == 403
    assert _get_snapshot(client, session_id) == before

    small_session_id, small_version = _start_small_investigator_session(client)
    small_before = _get_snapshot(client, small_session_id)
    impossible = client.post(
        f"/app/sessions/{small_session_id}/investigator/investigator-1/npc-fighting-maneuver",
        data={
            "target_npc_id": NPC_ID,
            "effect": FightingManeuverEffect.RESTRAIN.value,
            "expected_state_version": small_version,
        },
    )
    assert impossible.status_code == 400
    assert _get_snapshot(client, small_session_id) == small_before
