"""Chase wording and the fleeing character's own turn, used by both the Keeper's and the player's panel."""
from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.api.web_roll_form import ATTRIBUTE_LABELS
from coc_runner.domain.chase import ChaseDirection
from coc_runner.domain.check_difficulty import difficulty_label


def chase_names(chase: dict[str, Any], participants: list[dict[str, Any]]) -> dict[str, str]:
    names = {str(p.get("actor_id")): str(p.get("display_name") or "调查员") for p in participants}
    names[str(chase.get("quarry_id") or "")] = str(chase.get("quarry_name") or "对方")
    return names


def chase_result_label(chase: dict[str, Any]) -> str:
    escaping = chase.get("direction") == ChaseDirection.ESCAPE.value
    return {
        "setup": "先掷体质，看谁跑得快",
        "active": "正在逃" if escaping else "正在追",
        "awaiting_keeper_resolution": "等主持人决定",
        "caught": "被追上了" if escaping else "追上了",
        "escaped": "跑掉了",
        "aborted": "主持人叫停了",
    }.get(str(chase.get("status") or ""), "还没开始")


def chase_obstacle_summary(chase: dict[str, Any]) -> str:
    obstacles = chase.get('obstacles') or []
    if not obstacles:
        if not chase.get('obstacle_label'):
            return '没有'
        return f"{chase['obstacle_label']}（{difficulty_label(chase.get('difficulty') or 'regular')}难度）"
    return '；'.join(f"第 {o['position']} 格，{o['label']}（{'危险' if o['kind'] == 'hazard' else '障碍'}，{difficulty_label(o['difficulty'])}难度）"
                     + ('，已经清掉' if o.get('removed') else '') for o in obstacles)


# What people usually run, climb or drive past things with.
_RUNNING_SKILLS = ("攀爬", "跳跃", "闪避", "游泳", "潜行", "汽车驾驶", "骑术", "妙手", "锁匠", "力量", "敏捷", "体质")


def obstacle_skill_options(choices: list[tuple[str, str, int]]) -> str:
    """Options for (form value, label, score), with the likely ones first."""
    def row(value: str, label: str, score: int) -> str:
        return f'<option value="{escape(value, quote=True)}">{escape(label)}（{score}）</option>'

    likely = sorted((c for c in choices if c[1] in _RUNNING_SKILLS), key=lambda c: -c[2])
    rest = sorted((c for c in choices if c[1] not in _RUNNING_SKILLS), key=lambda c: -c[2])
    return ('<option value="">选一项</option><optgroup label="常用">' + "".join(row(*c) for c in likely)
            + '</optgroup><optgroup label="其他">' + "".join(row(*c) for c in rest) + "</optgroup>")


def render_move_fields(
    chase: dict[str, Any], *, actor_id: str, position: int, remaining: int, check_fields: str,
) -> str:
    """How far to run, and only when something is in the way, how to get past it."""
    ahead = sorted(
        (o for o in chase.get("obstacles") or [] if isinstance(o, dict) and not o.get("removed")
         and actor_id not in {str(actor) for actor in o.get("cleared_by_actor_ids") or []}
         and position < int(o["position"]) <= position + remaining),
        key=lambda o: int(o["position"]))
    # One move gets past one obstacle.
    farthest = min(remaining, int(ahead[1]["position"]) - position - 1) if len(ahead) > 1 else remaining
    first = int(ahead[0]["position"]) - position if ahead else farthest + 1
    label = str(ahead[0].get("label") or "障碍") if ahead else ""
    steps = "".join(
        f'<option value="{n}">{n} 格{escape(f"，要过「{label}」") if n >= first else ""}</option>'
        for n in range(1, farthest + 1))
    fields = f'<label>往前跑几格<select name="positions_to_move">{steps}</select></label>'
    if not ahead:
        return fields
    crossing = "|".join(str(n) for n in range(first, farthest + 1))
    slow = ""
    if ahead[0].get("kind") == "hazard" and remaining > first:
        slow = ('<label>放慢脚步<select name="cautious_action_points"><option value="0">不放慢</option>'
                + "".join(f'<option value="{n}">多用 {n} 个行动点，加 {n} 个奖励骰</option>'
                          for n in range(1, min(2, remaining - first) + 1)) + "</select></label>")
    return fields + f'<div class="form-stack" data-when="positions_to_move={crossing}">{check_fields}{slow}</div>'


def quarry_form_parameters(form: dict[str, Any], *, keeper: bool) -> dict[str, Any]:
    name = None
    kind = 'skill'
    if keeper:
        if form.get('use_obstacle_check') == 'true':
            name = str(form.get('check_name') or '').strip() or None
            kind = str(form.get('check_kind') or 'skill')
    else:
        selection = str(form.get('check_selection') or '')
        if selection:
            kind, name = selection.split(':', 1)
    return dict(chase_id=str(form.get('chase_id') or ''), expected_state_version=int(form.get('expected_state_version') or 0),
        action_type=str(form.get('action_type') or 'move'), positions_to_move=int(form.get('positions_to_move') or 0),
        cautious_action_points=int(form.get('cautious_action_points') or 0), check_name=name, check_kind=kind)


def render_quarry_turn(session_id: str, snapshot: dict[str, Any], *, keeper: bool, participant: dict[str, Any] | None = None) -> str:
    chase = snapshot.get('chase_context') or {}
    turn = chase.get('quarry_turn')
    title = '被追的人' if keeper else '你在逃'
    if not turn or chase.get('current_turn_actor_id') != chase.get('quarry_id') or chase.get('status') != 'active':
        return '' if keeper else '<section id="investigator-chase-control" class="surface"><h2>你在逃</h2><p>还没轮到你。</p></section>'
    position = int(chase['quarry_position'])
    remaining = int(turn['movement_actions_remaining'])
    url = (f'/app/sessions/{session_id}/keeper/chase/quarry/action' if keeper else
           f'/app/sessions/{session_id}/investigator/{chase["quarry_id"]}/chase/quarry-action')
    hidden = (f'<input type="hidden" name="expected_state_version" value="{int(snapshot["state_version"])}">'
              f'<input type="hidden" name="chase_id" value="{escape(chase["chase_id"], quote=True)}">'
              + (f'<input type="hidden" name="operator_id" value="{escape(snapshot["keeper_id"], quote=True)}">' if keeper else ''))
    delayed = int(chase.get("quarry_delayed_movement_actions") or 0)
    delay = f'，下一轮要少 {delayed} 点' if delayed else ''
    parts = [f'<section id="{"keeper-quarry-turn" if keeper else "investigator-chase-control"}" class="surface"><h2>{title}</h2>'
        f'<p>{escape(chase["quarry_name"])} 在第 {position} 格，还有 {remaining} 个行动点{delay}</p>']
    if (snapshot.get('session_status') or snapshot.get('status')) != 'active':
        return ''.join(parts) + '<p>主持人继续之后再行动。</p></section>'
    if not keeper:
        parts.append('<p>想开锁、喊话或做别的，写在上面的行动框里。</p>')
        task = snapshot.get('player_turn_status') or {}
        if task.get('chase_investigation_pending'):
            waiting = any((p.get('structured_action') or {}).get('chase_action_context')
                          for p in task.get('ordinary_check_prompts') or [])
            parts.append('<p>先掷主持人要的那次骰。</p><a href="#investigator-requested">去掷骰</a>'
                         if waiting else '<p>掷过骰了，等主持人说结果。</p>')
            return ''.join(parts) + '</section>'
    if remaining == 0:
        return ''.join(parts) + (f'<p>行动点用完了。</p>'
            f'<form method="post" action="{escape(url, quote=True)}">{hidden}'
            '<input type="hidden" name="action_type" value="end_turn"><input type="hidden" name="positions_to_move" value="0">'
            '<button class="button-button" type="submit">结束这一轮</button></form></section>')
    if keeper:
        check_fields = ('<input type="hidden" name="use_obstacle_check" value="true">'
            '<div class="field-grid"><label>用什么过去<input name="check_name" maxlength="80" required placeholder="例如：攀爬或敏捷"></label>'
            '<label>这是<select name="check_kind"><option value="skill">技能</option><option value="attribute">属性</option></select></label>'
            '<label>他有多少<input name="verified_target_value" type="number" min="1" max="99" required></label></div>'
            '<input type="hidden" name="value_verified" value="true">')
    else:
        character = (participant or {}).get('character') or {}
        skills = dict(character.get('skills') or {})
        skills.update(((snapshot.get('character_states') or {}).get(chase['quarry_id']) or {}).get('skill_baseline') or {})
        skills.update((snapshot.get('own_character_state') or {}).get('skill_baseline') or {})
        check_fields = '<label>用什么过去<select name="check_selection" required>' + obstacle_skill_options([
            (f'{kind}:{name}', ATTRIBUTE_LABELS.get(name, name) if kind == 'attribute' else name, value)
            for kind, scores in (('skill', skills), ('attribute', character.get('attributes') or {}))
            for name, value in scores.items() if isinstance(value, int) and value > 0
        ]) + '</select></label>'
    parts.append(f'<form class="form-stack" method="post" action="{escape(url, quote=True)}">{hidden}'
        '<input type="hidden" name="action_type" value="move">'
        + render_move_fields(chase, actor_id=str(chase['quarry_id']), position=position, remaining=remaining, check_fields=check_fields)
        + '<button class="button-button" type="submit">跑</button></form>'
        f'<form method="post" action="{escape(url, quote=True)}">{hidden}'
        '<input type="hidden" name="action_type" value="end_turn"><input type="hidden" name="positions_to_move" value="0">'
        f'<button class="button-button ghost" type="submit">停在这里，结束这一轮</button></form></section>')
    return ''.join(parts)
