"""One player's side of a fight: whose turn it is, what is coming at them, and what they can do."""
from __future__ import annotations

from collections.abc import Mapping
from html import escape
from itertools import combinations
from typing import Any
from urllib.parse import quote

from coc_runner.api.web_combat import (
    MELEE_EFFECTS,
    combat_status,
    current_name,
    effect_label,
    firearm_numbers,
    hidden,
    in_a_brawl,
    npc_condition_label,
    npc_distance,
    number,
    pick,
    shots_label,
    sweep_gap,
    turn_order,
)
from coc_runner.domain.automatic_fire import (
    FirearmFiringMode,
    automatic_fire_transition_rounds,
    automatic_fire_volley_capacity,
    parse_firearm_rate_profile,
    resolve_automatic_fire_skill_name,
)
from coc_runner.domain.combat import (
    CombatStatus,
    FirearmDefenseChoice,
    NpcAttackMode,
    NpcCombatStatus,
    compute_combat_build,
    format_melee_damage_profile,
    resolve_investigator_combat_skill_value,
    resolve_investigator_firearm_skill_value,
    resolve_investigator_melee_weapon_skill_value,
)
from coc_runner.domain.models import CharacterMeleeWeaponProfile, ParticipantAttendanceStatus, SessionStatus


def render_investigator_combat(
    *, session_id: str, viewer_id: str, view: dict[str, Any], participant: dict[str, Any],
    own_state: dict[str, Any], skills: Mapping[str, int],
) -> str:
    combat = view.get("combat_context") or {}
    effects = "".join(f"<li>{escape(effect_label(effect))}</li>" for effect in own_state.get("fighting_maneuver_effects") or [])
    held = f'<div class="feedback-panel warn"><h3>你还受着影响</h3><ul>{effects}</ul></div>' if effects else ""
    if view.get("session_status") == SessionStatus.COMPLETED.value:
        return held + '<p class="empty">本局已结束。</p>'
    if combat_status(combat) != CombatStatus.ACTIVE.value:
        return held + '<p class="empty">现在没有战斗。</p>'
    return _Side(session_id, viewer_id, view, combat, participant, own_state, skills).html(held)


class _Side:
    def __init__(
        self, session_id: str, viewer_id: str, view: dict[str, Any], combat: dict[str, Any],
        participant: dict[str, Any], own_state: dict[str, Any], skills: Mapping[str, int],
    ) -> None:
        self.base = f"/app/sessions/{quote(session_id, safe='')}/investigator/{quote(viewer_id, safe='')}/"
        self.me, self.view, self.combat, self.own_state, self.skills = viewer_id, view, combat, own_state, dict(skills)
        self.character = participant.get("character") or {}
        attributes = self.character.get("attributes") or {}
        self.dexterity = int(attributes.get("dexterity") or 1)
        self.build = compute_combat_build(strength=int(attributes.get("strength") or 1), size=int(attributes.get("size") or 1))
        self.brawl = resolve_investigator_combat_skill_value(
            skill_name="格斗（斗殴）", skills=self.skills, dexterity=self.dexterity)
        self.dodge = resolve_investigator_combat_skill_value(skill_name="闪避", skills=self.skills, dexterity=self.dexterity)
        self.npcs = {str(npc.get("npc_id")): npc for npc in (view.get("canonical_projection") or {}).get("npcs") or []}

    def html(self, held: str) -> str:
        name = current_name(self.combat)
        mine = self.combat.get("current_actor_id") == self.me
        counts = self.combat.get("forfeited_action_counts") or {}
        notes = {str(actor): f"还要跳过 {int(count)} 次" for actor, count in counts.items() if int(count or 0)}
        joined = int((self.combat.get("action_available_from_round") or {}).get(self.me, 1))
        round_number = int(self.combat.get("round_number") or 1)
        late = (f'<p class="helper">你刚赶到，第 {joined} 轮才能行动。被打时可以防御。</p>' if joined > round_number else "")
        skipped = int(counts.get(self.me) or 0)
        prone = f'<p class="helper">你卧倒了，要跳过接下来的 {skipped} 次行动。</p>' if skipped else ""
        return f"""
          {held}
          <p class="fight-head"><strong>第 {round_number} 轮 · 轮到{'你' if mine else escape(name)}</strong></p>
          {turn_order(self.combat, notes)}
          {late}{prone}
          {self._incoming() or self._outgoing() or self._my_turn(name, mine)}
        """

    def form(self, path: str, body: str, *, button: str = "", tone: str = "", **values: Any) -> str:
        fields = hidden(expected_state_version=int(self.view.get("state_version") or 0), **values)
        send = f'<button class="button-button {tone}" type="submit">{escape(button)}</button>' if button else ""
        return f'<form class="form-stack" method="post" action="{escape(self.base + path, quote=True)}">{fields}{body}{send}</form>'

    @staticmethod
    def panel(title: str, body: str, extra: str = "", *, now: bool = False) -> str:
        return (f'<section class="feedback-panel{" fight-now" if now else ""}"><h3>{escape(title)}</h3>'
                f'<p>{escape(body)}</p>{extra}</section>')

    # ---- something is coming ----

    def _incoming(self) -> str:
        attack = self.combat.get("pending_npc_attack") or {}
        maneuver = self.combat.get("pending_npc_fighting_maneuver") or {}
        sweep = attack.get("sweep_targets") or []
        if not attack and not maneuver:
            return ""
        own = next((t for t in sweep if t.get("target_actor_id") == self.me), None) if sweep else (
            attack if attack.get("target_actor_id") == self.me else maneuver if maneuver.get("target_actor_id") == self.me else None)
        if own is None:
            return '<p class="empty">对方在对付别的调查员，等他们决定怎么防。</p>'
        if reason := self.view.get("active_defense_block_reason"):
            return self.panel("你现在没法防御", f"{reason} 等主持人处理。")
        who = str((attack or maneuver).get("npc_display_name") or "对方")
        if sweep:
            return self._swept(who, own)
        if maneuver:
            penalty = int(maneuver.get("penalty_dice") or 0)
            return self._dodge_or_hit_back(
                f"{who}想对你用战技：{effect_label(maneuver)}", "npc-fighting-maneuver-defense",
                (f"他体格吃亏，有 {penalty} 个惩罚骰。" if penalty else "") + self._surrounded())
        if attack.get("attack_mode") != NpcAttackMode.FIREARM.value:
            return self._dodge_or_hit_back(f"{who}在打你", "npc-defense", f"用的是{attack.get('attack_label') or '拳脚'}。{self._surrounded()}")
        automatic = str(attack.get("firing_mode") or "discrete") != FirearmFiringMode.DISCRETE.value
        distance = attack.get("distance_feet")
        body = f"用{attack.get('attack_label') or '枪'}{shots_label(attack)}" + (f"，离你 {distance} 英尺" if distance is not None else "") + "。"
        if attack.get("aim_bonus_applies"):
            body += "他瞄准过，第一下有奖励骰。"
        return self._dive(f"{who}朝你开枪", body, "npc-automatic-fire-response" if automatic else "npc-firearm-response")

    def _surrounded(self) -> str:
        return "你这一轮已经防过一次，他有 1 个奖励骰。" if (self.combat.get("melee_reactions") or {}).get(self.me) else ""

    def _swept(self, who: str, own: dict[str, Any]) -> str:
        if own.get("response_mode") is not None:
            dived = own.get("response_mode") == FirearmDefenseChoice.DIVE_FOR_COVER.value
            choice = "卧倒" + ("，躲开了" if own.get("dive_for_cover_succeeded") else "，慢了一步") if dived else "不卧倒"
            by_keeper = own.get("response_source") == "keeper_absence_proxy"
            return self.panel("主持人替你选好了" if by_keeper else "你选好了", f"{choice}。等其他人选完，一起掷骰。")
        seat = (self.view.get("participant_attendance") or {}).get(self.me) or {}
        if seat.get("status") == ParticipantAttendanceStatus.ABSENT.value:
            return self.panel("你现在是缺席状态", "主持人会替你选要不要卧倒。" if seat.get("keeper_npc_sweep_defense_proxy_enabled")
                              else "请让主持人先把你改回在场。")
        return self._dive(
            f"{who}在扫射，你在里面",
            f"{int(own.get('rounds_allocated') or 0)} 发子弹朝你来，离你 {int(own.get('distance_feet') or 0)} 英尺。",
            "npc-automatic-fire-sweep-response")

    def _dive(self, title: str, body: str, path: str) -> str:
        return self.panel(title, body, self.form(
            path,
            '<div class="toolbar">'
            f'<button class="button-button" type="submit" name="response_mode" value="dive_for_cover">卧倒（闪避 {self.dodge}）</button>'
            '<button class="button-button secondary" type="submit" name="response_mode" value="do_not_dive">不卧倒</button></div>'
            '<p class="helper">卧倒要掷闪避，成功了对方更难打中。不管成不成，你都会跳过下一次行动。</p>'), now=True)

    def _dodge_or_hit_back(self, title: str, path: str, body: str) -> str:
        return self.panel(title, f"{body}你怎么办？", (
            '<div class="fight-choice">'
            + self.form(path, "", button=f"闪避（{self.dodge}）", defense_mode="dodge")
            + self.form(path, pick("counterattack_weapon_id", self._melee(), label="用什么反击", empty=None, required=False), button="反击", defense_mode="counterattack")
            + "</div>"
            '<p class="helper">成功等级一样时，闪避算你躲开，反击算对方得手。反击只算普通伤害。</p>'), now=True)

    # ---- I or a teammate already struck ----

    def _outgoing(self) -> str:
        attack = self.combat.get("pending_investigator_npc_melee_attack") or {}
        maneuver = self.combat.get("pending_investigator_npc_fighting_maneuver") or {}
        action = attack or maneuver
        if not action:
            return ""
        if action.get("actor_id") != self.me:
            return '<p class="empty">队友出手了，等主持人决定对方怎么防。</p>'
        target = action.get("target_npc_display_name") or "对方"
        what = f"用{attack.get('weapon_name') or '徒手'}打{target}。" if attack else f"对{target}用战技：{effect_label(maneuver)}。"
        penalty = int(maneuver.get("penalty_dice") or 0)
        return self.panel("你出手了", what + (f"对方体格更大，你有 {penalty} 个惩罚骰。" if penalty else "") + "等主持人决定对方怎么防。")

    # ---- my turn ----

    def _my_turn(self, name: str, mine: bool) -> str:
        if not mine:
            return f'<p class="empty">等{escape(name)}行动。</p>'
        if reason := self.view.get("active_action_block_reason"):
            return self.panel("你现在不能出手", f"{reason} 队友可以来救你。")
        if self.combat.get("current_turn_action_recorded"):
            owed = any((prompt.get("structured_action") or {}).get("combat_action_context")
                       and (prompt.get("structured_action") or {}).get("target_actor_id") == self.me
                       for prompt in (self.view.get("player_turn_status") or {}).get("ordinary_check_prompts") or [])
            return f'<p class="empty">{"先掷主持人要的那次骰。" if owed else "你这一轮行动过了，等下一轮。"}</p>'
        foes = [
            (str(npc_id), npc) for npc_id in self.combat.get("selected_npc_ids") or []
            if (npc := self.npcs.get(str(npc_id))) and npc.get("present_in_scene")
            and npc.get("combat_status") != NpcCombatStatus.DEFEATED.value
        ]
        if not foes:
            return '<p class="empty">没有能打的对手了，等主持人。</p>'
        targets = [(npc_id, str(npc.get("name") or "对方") + (
            f"（{npc_condition_label(npc.get('combat_status'))}）" if npc.get("combat_status") == NpcCombatStatus.WOUNDED.value else ""))
            for npc_id, npc in foes]
        melee = self.form(
            "npc-melee-attack", pick("melee_weapon_id", self._melee(), label="用什么", empty=None, required=False) + pick("target_npc_id", targets, label="打谁")
            + ('<p class="helper">几个人打同一个对手：他这一轮防过之后，再打他有奖励骰。</p>'
               if sum(e.get("actor_kind") != "npc" for e in self.combat.get("turn_order") or []) > 1 else ""), button="打")
        maneuver = self.form(
            "npc-fighting-maneuver",
            pick("target_npc_id", targets, label="对谁") + pick("effect", MELEE_EFFECTS, label="想做到什么")
            + '<label>打掉什么（选缴械才填）<input name="subject_label" maxlength="80" placeholder="例如：警棍" /></label>'
            + f'<p class="helper">掷格斗（斗殴）{self.brawl}。你的体格是 {self.build}，对方每大 1 点，你多 1 个惩罚骰；大 3 点以上就做不到。</p>',
            button="动手", tone="secondary")
        guns = "".join(self._gun(weapon, targets) for weapon in self.character.get("weapons") or [] if weapon.get("weapon_id"))
        return f"""
          <section class="feedback-panel fight-now"><h3>轮到你了</h3>
            <p>打一下、开枪，或者在“行动”里写你想做的别的事。一轮只能做一件。</p>
            <h4>近身</h4>{melee}
            <details><summary>不求伤害：擒抱、缴械、击倒……</summary>{maneuver}</details>
            {f"<h4>开枪</h4>{guns}" if guns else ""}
          </section>
        """

    def _melee(self) -> list[tuple[str, str]]:
        choices = [("", f"徒手 · {self.brawl} · 伤害 1D3+DB")]
        for weapon in self.character.get("melee_weapons") or []:
            try:
                item = CharacterMeleeWeaponProfile.model_validate(weapon)
                value = resolve_investigator_melee_weapon_skill_value(
                    skill_name=item.skill_name, skills=self.skills, card_skill_value=item.card_skill_value)
            except ValueError:
                continue
            damage = format_melee_damage_profile(damage_expression=item.damage_expression, damage_bonus_mode=item.damage_bonus_mode)
            choices.append((item.weapon_id, f"{item.name} · {value} · 伤害 {damage}{' · 可贯穿' if item.impaling else ''}"))
        return choices

    def _gun(self, weapon: dict[str, Any], targets: list[tuple[str, str]]) -> str:
        weapon_id, name = str(weapon["weapon_id"]), str(weapon.get("name") or "枪")
        state = (self.own_state.get("weapon_states") or {}).get(weapon_id) or {}
        loaded, reserve = int(state.get("loaded_ammo") or 0), int(state.get("reserve_ammo") or 0)
        capacity, skill_name = int(weapon.get("magazine_capacity") or 0), str(weapon.get("skill_name") or "射击")
        try:
            skill = resolve_investigator_firearm_skill_value(
                skill_name=skill_name, skills=self.skills, card_skill_value=int(weapon.get("card_skill_value") or 0))
        except ValueError:
            skill = 0
        damage, reach = firearm_numbers(weapon)
        aimed = self.npcs.get(str(state.get("aimed_target_npc_id") or ""))
        facts = f"{skill_name} {skill or '—'} · 伤害 {damage} · 射程 {reach} 码 · {loaded}/{capacity} 发，备用 {reserve}"
        if aimed:
            facts += f" · 正瞄准{aimed.get('name') or '对方'}"
        ranged = [(npc_id, f"{label} · {distance} 英尺" + ("，队友和他缠斗着" if self._friend_in_the_way(npc_id) else ""))
                  for npc_id, label in targets
                  if (distance := npc_distance(self.combat, actor_id=self.me, npc_id=npc_id)) is not None]
        reload = self.form("firearm-reload", "", button="装填（用掉这一轮）", tone="ghost", weapon_id=weapon_id) if (
            loaded < capacity and reserve) else ""
        if state.get("malfunctioned"):
            left = state.get("repair_actions_remaining")
            tip = f"卡壳了，还要修 {left} 轮。" if left else "卡壳了。先掷这把枪的技能或机械维修，成了再修 1D6 轮。"
            return self._gun_box(name, facts, f'<p class="helper">{tip}</p>' + self.form(
                "firearm-repair", "", button="接着修（用掉这一轮）" if left else "试着修（用掉这一轮）", weapon_id=weapon_id))
        problem = (
            "枪里没子弹了。" if not loaded
            else "等主持人说清你离对方多远，才能开枪。" if not ranged else "人物卡上没有这把枪的技能，请找主持人补上。" if not skill else "")
        body = f'<p class="helper">{problem}</p>{reload}' if problem else self._shoot(weapon, weapon_id, loaded, ranged) + reload
        return self._gun_box(name, facts, body)

    def _friend_in_the_way(self, npc_id: str) -> bool:
        return any(actor != self.me and in_a_brawl(self.combat, npc_id=npc_id, actor_id=actor)
                   for actor in self.combat.get("participant_actor_ids") or [])

    @staticmethod
    def _gun_box(name: str, facts: str, body: str) -> str:
        return f'<div class="fight-weapon"><h5>{escape(name)}</h5><p class="meta-line">{escape(facts)}</p>{body}</div>'

    def _shoot(self, weapon: dict[str, Any], weapon_id: str, loaded: int, ranged: list[tuple[str, str]]) -> str:
        rate = parse_firearm_rate_profile(str(weapon.get("attacks_per_round") or "1"))
        html = ('<p class="helper">队友和他缠斗着：开枪有惩罚骰，大失败会打中队友。</p>'
                if any(self._friend_in_the_way(npc_id) for npc_id, _ in ranged) else "")
        if shots := min(rate.maximum_discrete_shots, loaded):
            html += self.form(
                "npc-firearm-attack",
                pick("target_npc_id", ranged, label="朝谁开枪") + pick(
                    "shot_count", [(str(n), f"{n} 枪") for n in range(1, shots + 1)], label="开几枪", empty=None)
                + ('<p class="helper">连开几枪时，每一枪都有惩罚骰。</p>' if shots > 1 else ""), button="开枪", weapon_id=weapon_id)
        if rate.burst_size is not None and loaded >= rate.burst_size:
            html += f"<details><summary>短点射（{rate.burst_size} 发）</summary>" + self.form(
                "npc-automatic-fire",
                pick("target_npc_id", ranged, label="朝谁") + '<p class="helper">只掷一次。命中算一半子弹打中，极难命中算全部打中。</p>',
                button="短点射", weapon_id=weapon_id, firing_mode="burst", rounds_to_fire=rate.burst_size) + "</details>"
        if rate.full_auto_supported and loaded >= 3:
            html += self._full_auto(weapon, weapon_id, loaded, ranged)
        return html + "<details><summary>瞄准</summary>" + self.form(
            "firearm-aim", pick("target_npc_id", ranged, label="瞄准谁") + '<p class="helper">下次朝他开枪时，第一枪多 1 个奖励骰。</p>',
            button="瞄准（用掉这一轮）", tone="ghost", weapon_id=weapon_id) + "</details>"

    def _full_auto(self, weapon: dict[str, Any], weapon_id: str, loaded: int, ranged: list[tuple[str, str]]) -> str:
        card_skill = str(weapon.get("skill_name") or "")
        try:
            skill_name = resolve_automatic_fire_skill_name(card_skill_name=card_skill, mode=FirearmFiringMode.FULL_AUTO)
            skill = resolve_investigator_firearm_skill_value(
                skill_name=skill_name, skills=self.skills,
                card_skill_value=int(weapon.get("card_skill_value") or 0) if skill_name == card_skill else None)
        except ValueError as exc:
            return f'<p class="helper">现在不能全自动射击：{escape(str(exc))}</p>'
        volley = automatic_fire_volley_capacity(skill)
        html = "<details><summary>全自动射击</summary>" + self.form(
            "npc-automatic-fire",
            pick("target_npc_id", ranged, label="朝谁")
            + number("rounds_to_fire", "打几发", low=3, high=loaded, value=min(loaded, volley))
            + f'<p class="helper">{escape(skill_name)} {skill}，每阵最多 {volley} 发。子弹自动分成几阵，越往后越难命中。</p>',
            button="全自动射击", weapon_id=weapon_id, firing_mode="full_auto") + "</details>"
        names = dict(ranged)
        pairs, wasted = [], []
        for first, second in combinations(names, 2):
            gap = sweep_gap(self.combat, shooter=self.me, targets=(first, second))
            if gap is not None and loaded >= (lost := automatic_fire_transition_rounds(gap)) + 6:
                pairs += [first, second]
                wasted.append((lost, f"{names[first].split(' · ')[0]}和{names[second].split(' · ')[0]}隔 {gap} 英尺，转枪口浪费 {lost} 发。"))
        if not pairs:
            return html
        targets = [(npc_id, names[npc_id]) for npc_id in names if npc_id in pairs]
        rounds = max(3, min(volley, (loaded - max(lost for lost, _ in wasted)) // 2))
        return html + "<details><summary>扫射两个人</summary>" + self.form(
            "npc-automatic-fire-sweep",
            "".join(f'<div class="form-row">{pick(f"target_npc_id_{n}", targets, label=label)}'
                    f'{number(f"rounds_to_fire_{n}", "几发", low=3, high=loaded, value=rounds)}</div>'
                    for n, label in ((1, "先打谁"), (2, "再打谁")))
            + f'<p class="helper">{escape("".join(text for _, text in wasted))}</p>', button="扫射", weapon_id=weapon_id) + "</details>"
