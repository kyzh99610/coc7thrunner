"""The Keeper's side of a fight: start it, play the opposition, keep the distances, end it."""
from __future__ import annotations

from html import escape
from itertools import combinations
from typing import Any


from coc_runner.api.web_combat import (
    END_REASONS,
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
from coc_runner.api.web_combat_arrival import render_keeper_combat_arrivals
from coc_runner.api.web_combat_start import render_combat_start_selection
from coc_runner.api.web_keeper_recovery import hanging_on
from coc_runner.domain.automatic_fire import (
    FirearmFiringMode,
    automatic_fire_transition_rounds,
    automatic_fire_volley_capacity,
    parse_firearm_rate_profile,
    resolve_reviewed_automatic_fire_skill,
)
from coc_runner.domain.combat import CombatActorKind, CombatStatus, NpcAttackMode, NpcCombatStatus, compute_combat_build
from coc_runner.domain.models import ParticipantAttendanceStatus, ParticipantKind, SessionStatus

_PENDING = (
    "pending_npc_attack", "pending_npc_fighting_maneuver",
    "pending_investigator_npc_melee_attack", "pending_investigator_npc_fighting_maneuver",
)


def render_keeper_combat(session_id: str, snapshot: dict[str, Any]) -> str:
    if snapshot.get("status") != SessionStatus.ACTIVE.value:
        return '<p class="helper">本局进行中才能战斗。先在页面顶部点“开始”或“恢复”。</p>'
    combat = snapshot.get("combat_context") or {}
    if combat_status(combat) != CombatStatus.ACTIVE.value:
        return _start(session_id, snapshot, combat)
    return _Fight(session_id, snapshot, combat).html()


def _start(session_id: str, snapshot: dict[str, Any], combat: dict[str, Any]) -> str:
    scene = str((snapshot.get("current_scene") or {}).get("scene_id") or "")
    scenes = snapshot.get("investigator_scenes") or {}
    runtime = (snapshot.get("canonical_state") or {}).get("npc_runtime") or {}
    here = [
        (str(p["actor_id"]), str(p.get("display_name") or "调查员")) for p in snapshot.get("participants") or []
        if str((scenes.get(p["actor_id"]) or snapshot.get("current_scene") or {}).get("scene_id") or "") == scene
    ]
    opponents = []
    for npc in (snapshot.get("scenario") or {}).get("npcs") or []:
        state = runtime.get(npc.get("npc_id")) or {}
        if (isinstance(npc.get("combat_profile"), dict) and state.get("known_to_investigators") and state.get("present_in_scene")
                and str(state.get("active_scene_id") or "") == scene and int(state.get("current_hit_points") or 0) > 0
                and state.get("combat_status") != NpcCombatStatus.DEFEATED.value):
            opponents.append((str(npc["npc_id"]), str(npc.get("name") or "没有名字的人物")))
    previous = (
        f'<p class="meta-line">上一场战斗打了 {int(combat.get("round_number") or 1)} 轮，'
        f'{END_REASONS.get(str(combat.get("end_reason") or ""), "主持人结束了战斗")}。伤势还在。</p>' if combat else ""
    )
    if not opponents:
        return (
            f'{previous}<p>这里没有能打的人物。</p><p class="helper">对手要先登场、让玩家认识，还要有战斗资料。'
            '<a href="#keeper-npc-state-control">去人物那里准备</a></p>'
        )
    return (
        f'{previous}<form class="form-stack" method="post" action="/app/sessions/{escape(session_id, quote=True)}/keeper/combat/start">'
        + hidden(operator_id=snapshot.get("keeper_id") or "", expected_state_version=int(snapshot.get("state_version") or 0))
        + render_combat_start_selection(opponents, here, _with_guns(snapshot, [*here, *opponents]))
        + pick("starting_actor_id", here, label="谁先动", empty="敏捷最高的先动", required=False)
        + '<button class="button-button" type="submit">开始战斗</button></form>'
    )


def _with_guns(snapshot: dict[str, Any], people: list[tuple[str, str]]) -> list[tuple[str, str]]:
    armed = {str(p.get("actor_id")) for p in snapshot.get("participants") or [] if (p.get("character") or {}).get("weapons")}
    armed |= {str(npc.get("npc_id")) for npc in (snapshot.get("scenario") or {}).get("npcs") or []
              if (npc.get("combat_profile") or {}).get("firearm_profile")}
    return [(actor, name) for actor, name in people if actor in armed]


class _Fight:
    """One drawing of a running fight; keeps the lookups that every part needs."""

    def __init__(self, session_id: str, snapshot: dict[str, Any], combat: dict[str, Any]) -> None:
        self.session_id, self.snapshot, self.combat = session_id, snapshot, combat
        self.runtime = (snapshot.get("canonical_state") or {}).get("npc_runtime") or {}
        self.npcs = {str(npc.get("npc_id")): npc for npc in (snapshot.get("scenario") or {}).get("npcs") or []}
        self.people = {str(p["actor_id"]): p for p in snapshot.get("participants") or []}
        self.states = snapshot.get("character_states") or {}
        order = combat.get("turn_order") or []
        self.current = str(combat.get("current_actor_id") or "")
        self.npc_turn = any(e.get("actor_id") == self.current and e.get("actor_kind") == CombatActorKind.NPC.value for e in order)
        self.players = [
            (str(e["actor_id"]), str(e.get("display_name") or "调查员")) for e in order
            if e.get("actor_kind", CombatActorKind.INVESTIGATOR.value) == CombatActorKind.INVESTIGATOR.value
            and (self.people.get(str(e.get("actor_id"))) or {}).get("kind") == ParticipantKind.HUMAN.value
        ]
        self.opponents = [(str(npc_id), self.npc_name(str(npc_id))) for npc_id in combat.get("selected_npc_ids") or []]
        self.attack_open = any(combat.get(field) for field in _PENDING)
        self.other_open = bool((snapshot.get("player_turn_status") or {}).get("combat_investigation_pending"))
        self.acted = bool(combat.get("current_turn_action_recorded"))

    def html(self) -> str:
        name = current_name(self.combat)
        waiting = '<p class="feedback-panel warn">还有人的行动没处理完，先处理它。</p>' if self.other_open else ""
        return f"""
          <article id="keeper-combat-control" class="fight">
            <p class="fight-head"><strong>第 {int(self.combat.get('round_number') or 1)} 轮 · 轮到{escape(name)}</strong></p>
            {turn_order(self.combat, self._notes())}
            {waiting}
            {self._dying()}
            {self._now(name)}
            {self._next(name)}
            {self._effects()}
            {self._distances()}
            {render_keeper_combat_arrivals(self.session_id, self.snapshot)}
            {self._withdrawal(name)}
            {self._end()}
          </article>
        """

    def npc_name(self, npc_id: str) -> str:
        return str((self.npcs.get(npc_id) or {}).get("name") or "没有名字的人物")

    def profile(self, npc_id: str) -> dict[str, Any]:
        return (self.npcs.get(npc_id) or {}).get("combat_profile") or {}

    def form(self, path: str, body: str, *, button: str = "", tone: str = "secondary", css: str = "form-stack", **values: Any) -> str:
        fields = hidden(operator_id=self.snapshot.get("keeper_id") or "",
                        expected_state_version=int(self.snapshot.get("state_version") or 0), **values)
        send = f'<button class="button-button {tone}" type="submit">{escape(button)}</button>' if button else ""
        return (f'<form class="{css}" method="post" action="/app/sessions/{escape(self.session_id, quote=True)}/keeper/combat/{path}">'
                f'{fields}{body}{send}</form>')

    def _notes(self) -> dict[str, str]:
        notes = {}
        for actor, count in (self.combat.get("forfeited_action_counts") or {}).items():
            if int(count or 0):
                notes[str(actor)] = f"卧倒了，还要跳过 {int(count)} 次"
        for npc_id, _ in self.opponents:
            state = self.runtime.get(npc_id) or {}
            parts = [f"生命 {state.get('current_hit_points', '—')}/{state.get('max_hit_points', '—')}"]
            if state.get("combat_status") != NpcCombatStatus.READY.value:
                parts.append(npc_condition_label(state.get("combat_status")))
            gun = self.profile(npc_id).get("firearm_profile")
            if isinstance(gun, dict):
                if state.get("firearm_malfunctioned"):
                    left = state.get("firearm_repair_actions_remaining")
                    parts.append(f"{gun.get('name') or '枪'}卡壳了" + (f"，还要修 {left} 次" if left is not None else ""))
                else:
                    parts.append(f"{gun.get('name') or '枪'} {self._ammo(gun, state)}")
                if aimed := state.get("firearm_aimed_target_actor_id"):
                    parts.append(f"瞄准着{(self.people.get(str(aimed)) or {}).get('display_name') or '调查员'}")
            notes[npc_id] = " · ".join(parts)
        return notes

    @staticmethod
    def _ammo(gun: dict[str, Any], state: dict[str, Any]) -> str:
        return (f"{int(state.get('firearm_loaded_ammo') or 0)}/{int(gun.get('magazine_capacity') or 0)} 发，"
                f"备用 {int(state.get('firearm_reserve_ammo') or 0)}")

    # ---- what has to happen now ----

    def _now(self, name: str) -> str:
        if attack := self.combat.get("pending_npc_attack"):
            return self._waiting_for_sweep(attack) if attack.get("sweep_targets") else self._waiting_for_defence(attack)
        if maneuver := self.combat.get("pending_npc_fighting_maneuver"):
            penalty = int(maneuver.get("penalty_dice") or 0)
            return self._panel(
                f"{maneuver.get('npc_display_name') or name}想对{maneuver.get('target_display_name') or '调查员'}用战技：{effect_label(maneuver)}",
                "等玩家选闪避或反击。" + (f"对方体格吃亏，有 {penalty} 个惩罚骰。" if penalty else ""))
        if attack := self.combat.get("pending_investigator_npc_melee_attack"):
            return self._defend(attack, "npc-melee-defense", f"用{attack.get('weapon_name') or '徒手'}打")
        if maneuver := self.combat.get("pending_investigator_npc_fighting_maneuver"):
            penalty = int(maneuver.get("penalty_dice") or 0)
            return self._defend(maneuver, "npc-fighting-maneuver-defense", f"用战技（{effect_label(maneuver)}）对付", (
                f"对方体格大 {maneuver.get('build_difference')} 点，玩家有 {penalty} 个惩罚骰。" if penalty else ""))
        if self.other_open:
            return ""
        if not self.npc_turn:
            return "" if self.acted else f'<p class="helper">等{escape(name)}的玩家决定做什么。</p>'
        if self.acted:
            left = int(self.profile(self.current).get("blows_per_round") or 1) - int(self.combat.get("npc_blows_struck") or 0)
            return self._npc_choices(name, blows_left=left) if left > 0 and self.combat.get("npc_blows_struck") else ""
        return self._npc_choices(name)

    @staticmethod
    def _panel(title: str, body: str, extra: str = "") -> str:
        return f'<section class="feedback-panel fight-now"><h4>{escape(title)}</h4><p>{escape(body)}</p>{extra}</section>'

    def _waiting_for_defence(self, attack: dict[str, Any]) -> str:
        who, target = attack.get("npc_display_name") or "对方", attack.get("target_display_name") or "调查员"
        if attack.get("attack_mode") != NpcAttackMode.FIREARM.value:
            return self._panel(f"{who}在打{target}", f"等{target}选闪避或反击。")
        aimed = "，瞄准过" if attack.get("aim_bonus_applies") else ""
        return self._panel(f"{who}朝{target}{shots_label(attack)}{aimed}", f"等{target}选要不要卧倒。")

    def _waiting_for_sweep(self, attack: dict[str, Any]) -> str:
        blocked = set(self.snapshot.get("defense_blocked_actor_ids") or [])
        attendance = self.snapshot.get("participant_attendance") or {}
        rows, proxies = [], []
        for index, target in enumerate(attack.get("sweep_targets") or []):
            actor = str(target.get("target_actor_id") or "")
            name = str(target.get("target_display_name") or "调查员")
            seat = attendance.get(actor) or {}
            if target.get("response_mode") is not None:
                answer = "你替他选好了" if target.get("response_source") == "keeper_absence_proxy" else "选好了"
                if actor in blocked:
                    answer += "，但之后伤势变了，先看一眼"
            elif actor in blocked:
                answer = "伤势还没处理，不能防御。可以收回这次攻击"
            elif seat.get("status") == ParticipantAttendanceStatus.ABSENT.value and seat.get("keeper_npc_sweep_defense_proxy_enabled"):
                answer = "他不在，等你替他选"
                proxies.append(self.form(
                    "npc-automatic-fire-sweep/proxy-response",
                    f'<div class="toolbar"><span>{escape(name)}：</span>'
                    '<button class="button-button" type="submit" name="response_mode" value="dive_for_cover">替他卧倒</button>'
                    '<button class="button-button secondary" type="submit" name="response_mode" value="do_not_dive">不卧倒</button></div>',
                    target_actor_id=actor, absence_and_proxy_confirmed="true"))
            else:
                answer = "等他选"
            wasted = int(target.get("transition_rounds_before") or 0)
            rows.append(
                f"<li><strong>{escape(name)}</strong> · {int(target.get('rounds_allocated') or 0)} 发"
                f"{f'（转枪口先浪费 {wasted} 发）' if index and wasted else ''} · {escape(answer)}</li>")
        return self._panel(
            f"{attack.get('npc_display_name') or '对方'}在扫射 {len(rows)} 个人", "每个人都选好要不要卧倒，再一起掷骰。",
            f'<ol class="meta-list">{"".join(rows)}</ol>{"".join(proxies)}')

    def _defend(self, attack: dict[str, Any], path: str, verb: str, note: str = "") -> str:
        npc_id = str(attack.get("target_npc_id") or "")
        profile = self.profile(npc_id)
        target = str(attack.get("target_npc_display_name") or self.npc_name(npc_id))
        buttons = self.form(
            path,
            '<div class="toolbar">'
            f'<button class="button-button" type="submit" name="defense_mode" value="dodge">闪避（{escape(str(profile.get("dodge") or "—"))}）</button>'
            '<button class="button-button" type="submit" name="defense_mode" value="counterattack">'
            f'反击（{escape(str(profile.get("fighting_brawl") or "—"))}）</button>'
            '<button class="button-button secondary" type="submit" name="defense_mode" value="caught">没反应过来</button></div>',
            npc_id=npc_id, response_confirmed="true")
        crowded = (f"{target}这一轮已经防过了，玩家有 1 个奖励骰。" if int((self.combat.get("melee_reactions") or {}).get(npc_id) or 0)
                   >= int(profile.get("blows_per_round") or 1) else "")
        unseen = "只要不是大失败就打中" if path == "npc-melee-defense" else "玩家多 1 个奖励骰"
        return self._panel(
            f"{attack.get('actor_display_name') or '调查员'}要{verb}{target}",
            f"{target}怎么挡？{note}{crowded}成功等级一样时，闪避算躲开，反击算没挡住。从背后偷袭、对方动不了，选没反应过来，{unseen}。", buttons)

    # ---- the opposition's turn ----

    def _npc_choices(self, name: str, *, blows_left: int = 0) -> str:
        targets = [
            (actor, person) for actor, person in self.players
            if not (self.states.get(actor) or {}).get("is_unconscious") and not (self.states.get(actor) or {}).get("death_confirmed")
        ]
        if not targets:
            return '<p class="helper">没有能攻击的人。倒下的人要从“直接决定这次攻击”处理。</p>'
        profile = self.profile(self.current)
        common = {"npc_id": self.current, "declaration_confirmed": "true"}
        build = compute_combat_build(strength=int(profile.get("strength") or 1), size=int(profile.get("size") or 1))
        melee = self.form(
            "npc-attack/declare", pick("target_actor_id", targets, label=f"{profile.get('attack_label') or '格斗（斗殴）'}"
                                       f" {profile.get('fighting_brawl') or '—'} · 打谁"),
            button="打", tone="", attack_mode="melee", **common)
        maneuver = self.form(
            "npc-fighting-maneuver/declare",
            pick("target_actor_id", targets, label="对谁") + pick("effect", MELEE_EFFECTS, label="想做到什么")
            + '<label>打掉什么（选缴械才填）<input name="subject_label" maxlength="80" placeholder="例如：手枪" /></label>'
            + f'<p class="helper">他的体格是 {build}。对方每大 1 点，他多 1 个惩罚骰；大 3 点以上就做不到。</p>',
            button="用战技", **common)
        return f"""
          <section class="feedback-panel fight-now"><h4>{escape(f"{name}还能再打 {blows_left} 下" if blows_left else f"{name}要做什么？")}</h4>
            {melee}
            {"" if blows_left else self._npc_gun(targets, common)}
            <details><summary>用战技：擒抱、缴械、击倒……</summary>{maneuver}</details>
          </section>
        """

    def _npc_gun(self, people: list[tuple[str, str]], common: dict[str, str]) -> str:
        gun = self.profile(self.current).get("firearm_profile")
        if not isinstance(gun, dict):
            return ""
        state = self.runtime.get(self.current) or {}
        loaded, reserve = int(state.get("firearm_loaded_ammo") or 0), int(state.get("firearm_reserve_ammo") or 0)
        name = str(gun.get("name") or "枪")
        npc = {"npc_id": self.current}
        if state.get("firearm_malfunctioned"):
            left = state.get("firearm_repair_actions_remaining")
            tip = (f"还要修 {left} 次。" if left is not None
                   else f"先掷{gun.get('skill_name') or '射击'} {gun.get('skill_value') or '—'}，成了再修 1D6 轮。")
            return self._gun_box(f"{name}卡壳了", tip, self.form(
                "npc-firearm/repair", "", button="接着修（用掉这一轮）" if left is not None else "试着修（用掉这一轮）",
                repair_confirmed="true", **npc))
        reload = self.form("npc-firearm/reload", "", button="装填（用掉这一轮）", tone="ghost", reload_confirmed="true", **npc) if (
            loaded < int(gun.get("magazine_capacity") or 0) and reserve) else ""
        targets = [(actor, f"{person} · {distance} 英尺" + (
            "，和自己人缠斗着" if any(npc != self.current and in_a_brawl(self.combat, npc_id=npc, actor_id=actor) for npc, _ in self.opponents) else ""))
            for actor, person in people if (distance := npc_distance(self.combat, actor_id=actor, npc_id=self.current)) is not None]
        damage, reach = firearm_numbers(gun)
        facts = f"{gun.get('skill_name') or '射击'} {gun.get('skill_value') or '—'} · 伤害 {damage} · 射程 {reach} 码 · {self._ammo(gun, state)}"
        if not loaded:
            return self._gun_box(name, f"{facts}。枪里没子弹了。", reload)
        if not targets:
            return self._gun_box(name, f"{facts}。要先在下面填好距离才能开枪。", reload)
        rate = parse_firearm_rate_profile(str(gun.get("attacks_per_round") or "1"))
        fire = {"attack_mode": "firearm", **common}
        forms, more = "", ""
        if shots := min(rate.maximum_discrete_shots, loaded):
            forms = self.form(
                "npc-attack/declare",
                pick("target_actor_id", targets, label="朝谁开枪") + pick(
                    "shot_count", [(str(n), f"{n} 枪") for n in range(1, shots + 1)], label="开几枪", empty=None)
                + ('<p class="helper">连开几枪时，每一枪都有惩罚骰。</p>' if shots > 1 else ""),
                button="开枪", tone="", firing_mode="discrete", **fire)
        if rate.burst_size is not None and loaded >= rate.burst_size:
            more += f"<details><summary>短点射（{rate.burst_size} 发）</summary>" + self.form(
                "npc-attack/declare",
                pick("target_actor_id", targets, label="朝谁") + '<p class="helper">只掷一次。命中算一半子弹打中，极难命中算全部打中。</p>',
                button="短点射", firing_mode="burst", automatic_rounds=rate.burst_size, shot_count=1, **fire) + "</details>"
        if rate.full_auto_supported and loaded >= 3:
            more += self._npc_full_auto(gun, loaded, targets, fire, common)
        aimed = str(state.get("firearm_aimed_target_actor_id") or "")
        aim = self.form(
            "npc-firearm/aim",
            pick("target_actor_id", targets, label="瞄准谁")
            + (f'<p class="helper">正瞄准{escape(str((self.people.get(aimed) or {}).get("display_name") or "调查员"))}。换人就要重新瞄。</p>'
               if aimed else '<p class="helper">下次朝他开枪时，第一枪多 1 个奖励骰。</p>'),
            button="瞄准（用掉这一轮）", tone="ghost", aim_confirmed="true", **npc)
        return self._gun_box(name, facts, f"{forms}{more}<details><summary>瞄准</summary>{aim}</details>{reload}")

    @staticmethod
    def _gun_box(title: str, facts: str, body: str) -> str:
        return f'<div class="fight-weapon"><h5>{escape(title)}</h5><p class="meta-line">{escape(facts)}</p>{body}</div>'

    def _npc_full_auto(
        self, gun: dict[str, Any], loaded: int, targets: list[tuple[str, str]], fire: dict[str, str], common: dict[str, str],
    ) -> str:
        try:
            skill = resolve_reviewed_automatic_fire_skill(
                card_skill_name=str(gun.get("skill_name") or ""), card_skill_value=int(gun.get("skill_value") or 1),
                mode=FirearmFiringMode.FULL_AUTO, reviewed_full_auto_skill_name=gun.get("full_auto_skill_name"),
                reviewed_full_auto_skill_value=gun.get("full_auto_skill_value"))
        except (TypeError, ValueError) as exc:
            return f'<p class="helper">现在不能全自动射击：{escape(str(exc))}</p>'
        volley = automatic_fire_volley_capacity(skill.skill_value)
        tip = f"{skill.skill_name} {skill.skill_value}，每阵最多 {volley} 发。子弹自动分成几阵，越往后越难命中。"
        html = "<details><summary>全自动射击</summary>" + self.form(
            "npc-attack/declare",
            pick("target_actor_id", targets, label="朝谁") + number("automatic_rounds", "打几发", low=3, high=loaded, value=min(loaded, volley))
            + f'<p class="helper">{escape(tip)}</p>',
            button="全自动射击", firing_mode="full_auto", shot_count=1, **fire) + "</details>"
        if loaded < 6 or len(targets) < 2:
            return html
        rounds = max(3, min(volley, loaded // 2))
        rows = "".join(
            f'<div class="form-row">{pick(f"target_actor_id_{n}", targets, label=f"第 {n} 个打谁", required=n < 3, empty="请选择" if n < 3 else "不选")}'
            f'{number(f"rounds_to_fire_{n}", "几发", low=3, high=loaded, value=rounds if n < 3 else None, required=n < 3)}</div>'
            for n in range(1, min(4, len(targets)) + 1))
        return html + "<details><summary>扫射几个人</summary>" + self.form(
            "npc-automatic-fire-sweep/declare",
            f'{rows}<p class="helper">按枪口扫过的先后填。要先在下面填好这几个人之间隔多远。</p>', button="扫射", **common) + "</details>"

    # ---- everything else ----

    def _dying(self) -> str:
        rows = "".join(
            f'<h5><a href="#wound-treatment-{escape(actor, quote=True)}">{escape(name)}</a></h5>{line}'
            for actor, name in self.players if (line := hanging_on(self.snapshot, actor)))
        return self._panel("濒死的人", rows) if rows else ""

    def _next(self, name: str) -> str:
        if self.attack_open or self.other_open:
            return ""
        return self.form("advance", "", button="轮到下一位" if self.acted else f"跳过{name}，轮到下一位",
                         tone="" if self.acted else "secondary")

    def _effects(self) -> str:
        rows = []
        for who, path, key, effects in (
            *((self.npc_name(str(npc_id)), "npc-fighting-maneuver-effect/clear", {"npc_id": npc_id}, state.get("fighting_maneuver_effects"))
              for npc_id, state in self.runtime.items()),
            *((str(person.get("display_name") or "调查员"), "investigator-fighting-maneuver-effect/clear", {"actor_id": actor},
               (self.states.get(actor) or {}).get("fighting_maneuver_effects")) for actor, person in self.people.items()),
        ):
            for effect in effects or []:
                if effect.get("effect_id"):
                    rows.append(self.form(
                        path, f"<span><strong>{escape(who)}</strong>：{escape(effect_label(effect))}</span>", button="解除", tone="ghost",
                        css="form-line", effect_id=effect["effect_id"], removal_confirmed="true", **key))
        if not rows:
            return ""
        return ('<section><h4>还受着影响</h4><p class="helper">情况变了就解除。惩罚骰用掉后会自己消失。</p>' + "".join(rows) + "</section>")

    def _distances(self) -> str:
        if self.attack_open:
            return ""
        missing = False
        rows = []
        for npc_id, npc in self.opponents:
            for actor, person in self.players:
                distance = npc_distance(self.combat, actor_id=actor, npc_id=npc_id)
                missing = missing or distance is None
                rows.append(self.form(
                    "npc-distance", number("distance_feet", f"{person} — {npc}（英尺）", low=0, high=12000, value=distance),
                    button="保存", tone="ghost", css="form-line", participant_actor_id=actor, npc_id=npc_id, distance_confirmed="true"))
        gaps = self._sweep_gaps()
        return (
            f'<details{" open" if missing else ""}><summary>距离</summary>'
            f'<p class="helper">开枪的射程按这里算。有人移动了就改。</p>{"".join(rows)}{gaps}</details>')

    def _sweep_gaps(self) -> str:
        """Only for shooters whose weapon can fire on full automatic."""
        def automatic(weapon: Any) -> bool:
            try:
                return parse_firearm_rate_profile(str((weapon or {}).get("attacks_per_round") or "1")).full_auto_supported
            except ValueError:
                return False

        standing = [(npc_id, name) for npc_id, name in self.opponents
                    if (self.runtime.get(npc_id) or {}).get("combat_status") != NpcCombatStatus.DEFEATED.value]
        sides = [
            *((shooter, standing) for shooter in self.players
              if any(automatic(w) for w in ((self.people[shooter[0]].get("character") or {}).get("weapons") or []))),
            *((shooter, self.players) for shooter in standing if automatic(self.profile(shooter[0]).get("firearm_profile"))),
        ]
        rows = []
        for (shooter, shooter_name), targets in sides:
            for (first, first_name), (second, second_name) in combinations(targets, 2):
                gap = sweep_gap(self.combat, shooter=shooter, targets=(first, second))
                wasted = f"，转枪口浪费 {automatic_fire_transition_rounds(gap)} 发" if gap is not None else ""
                rows.append(self.form(
                    "sweep-transition",
                    number("distance_feet", f"{shooter_name}扫射时，{first_name}和{second_name}隔多远（英尺）{wasted}", low=0, high=12000, value=gap),
                    button="保存", tone="ghost", css="form-line", shooter_actor_id=shooter, first_target_actor_id=first,
                    second_target_actor_id=second, distance_confirmed="true", within_sweep_arc_confirmed="true"))
        return (
            '<h4>扫射</h4><p class="helper">只填一次扫射够得着的两个人。隔得越远，转枪口浪费的子弹越多。</p>' + "".join(rows)
        ) if rows else ""

    def _withdrawal(self, name: str) -> str:
        if self.npc_turn or self.attack_open or self.acted:
            return ""
        here = (self.snapshot.get("current_scene") or {}).get("scene_id")
        places = [(str(scene["scene_id"]), str(scene["title"])) for scene in (self.snapshot.get("scenario") or {}).get("scenes") or []
                  if scene.get("scene_id") != here]
        if not places:
            return '<p class="helper">没有别的地方可以撤。先加一个地点，或者直接结束战斗。</p>'
        hurt = set(self.snapshot.get("combat_rescue_actor_ids") or [])
        carried = [(actor, str(person.get("display_name") or "调查员")) for actor, person in self.people.items() if actor in hurt]
        rescue = (
            pick("assisted_actor_id", carried, label="带上受伤的同伴", empty="不带", required=False)
            + '<label class="checkbox-row"><input type="checkbox" name="rescue_confirmed" value="true" />'
              '问过同伴愿不愿意走，也想好了搬人的风险</label>') if carried else ""
        waiting = "".join(
            f'<label class="checkbox-row"><input type="checkbox" name="resolve_player_action__{escape(str(action["action_id"]), quote=True)}" value="true" />'
            f'{escape(str((self.people.get(str(action.get("actor_id"))) or {}).get("display_name") or "调查员"))}：{escape(str(action.get("text") or ""))}</label>'
            for action in (self.snapshot.get("player_turn_status") or {}).get("pending_actions") or []
            if action.get("actor_id") in {self.current, *hurt})
        sources = f"<fieldset><legend>一起了结他们等着的行动</legend>{waiting}</fieldset>" if waiting else ""
        return f"""
          <details id="keeper-combat-withdrawal"><summary>让{escape(name)}撤离{"，或者带走同伴" if carried else ""}</summary>
            {self.form("withdraw", f'''
              <p class="helper">先问玩家，再确认有退路、没被压住。撤离用掉这一轮；最后一个人撤走，战斗就结束。</p>
              {rescue}
              {pick("target_scene_id", places, label="撤到哪里")}
              {sources}
              <label>结果（只告诉撤离的人）<textarea name="reason" maxlength="200" required rows="2"></textarea></label>
              <details><summary>撤到玩家还不知道的地方</summary>
                <label>他看到的地名<input name="public_title" maxlength="120" /></label>
                <label>他看到的样子<textarea name="public_summary" maxlength="600" rows="3"></textarea></label>
                <label class="checkbox-row"><input type="checkbox" name="keeper_override_confirmed" value="true" />那里还没开放也让他们去</label>
              </details>''', button="撤离", actor_id=self.current, transition_confirmed="true")}
          </details>
        """

    def _end(self) -> str:
        if self.attack_open or self.other_open:
            return ""
        return "<details><summary>结束战斗</summary>" + self.form(
            "end", pick("end_reason", END_REASONS.items(), label="怎么结束的（玩家会看到）")
            + '<p class="helper">伤势会留着。</p>', button="结束战斗", tone="") + "</details>"


