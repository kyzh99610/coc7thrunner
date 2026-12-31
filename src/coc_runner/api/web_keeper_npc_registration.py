from __future__ import annotations

from html import escape
from typing import Any, Mapping
from urllib.parse import parse_qsl

from fastapi import Request
from pydantic import ValidationError

from coc_runner.api.web_problems import field_message
from coc_runner.api.web_scenario_npc_profile import PROFILE_LABELS, parse_npc_profile_fields, render_npc_profile_editor
from coc_runner.domain.scenario_workcopy import NPC_COMBAT_FIELDS, NPC_COMBAT_LIMITS


NPC_REGISTRATION_LIMITS = {
    'operator_id':80, 'expected_state_version':12, 'target_scene_id':160, 'name':80, 'role':120,
    'initial_attitude':120, 'keeper_motivation':300, 'keeper_fear':300, 'public_note':300,
    'introduce_now':5, 'registration_confirmed':5,
    **{f'npc_1_{field}':limit for field,limit in NPC_COMBAT_LIMITS.items()},
}


async def read_npc_registration_form(request: Request) -> dict[str, str]:
    if request.headers.get('content-type','').split(';',1)[0] != 'application/x-www-form-urlencoded':
        raise ValueError("这次没有保存。请刷新页面再试。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 32 * 1024:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    try:
        pairs = parse_qsl(body.decode('utf-8'), keep_blank_values=True, errors='strict', max_num_fields=48)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("这次没有保存。请刷新页面再试。") from exc
    if len({key for key,_ in pairs}) != len(pairs):
        raise ValueError("这次没有保存。请刷新页面再试。")
    if any(key not in NPC_REGISTRATION_LIMITS for key, _ in pairs):
        raise ValueError("这次没有保存。请刷新页面再试。")
    if any(len(value) > NPC_REGISTRATION_LIMITS[key] for key, value in pairs):
        raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    return dict(pairs)


def registration_profile(form: Mapping[str, str]) -> dict[str, object] | None:
    return parse_npc_profile_fields({field:form.get(f'npc_1_{field}','').strip() for field in NPC_COMBAT_FIELDS}, 1, alone=True)


def registration_error_copy(exc: ValidationError) -> str:
    names = PROFILE_LABELS | {'name':'名字','role':'身份',
        'magazine_capacity':'弹匣容量','malfunction_threshold':'故障值','attacks_per_round':'每轮能打几枪',
        'skill_name':'射击技能','base_range_yards':'射程',
        'initial_attitude':'对玩家的态度','keeper_motivation':'他想要什么','keeper_fear':'他怕什么',
        'public_note':'玩家看到什么','skill_value':'射击技能值','damage_expression':'伤害',
        'starting_loaded_ammo':'枪里的子弹','starting_reserve_ammo':'备用子弹'}
    english={'NPC firearm loaded ammo cannot exceed magazine capacity':'枪里的子弹不能超过容量。',
             'NPC full-auto skill name and value must be reviewed together':'全自动的技能名和数值要一起填。'}
    lines=[]
    for error in exc.errors(include_input=False)[:5]:
        label=names.get(str(error['loc'][-1])) if error['loc'] else None
        if error['type']=='value_error':
            text=str(error['msg']).removeprefix('Value error, ')
            lines.append(english.get(text) or field_message(error))
        else:
            text='请写成 1d6 这样。' if error['type']=='string_pattern_mismatch' else field_message(error)
            lines.append(f'「{label}」{text}' if label and label not in {'战斗资料','枪械资料'} else f'有一格{text}')
    return '人物还没加上：' + ''.join(dict.fromkeys(lines))


def render_npc_registration(session_id: str, snapshot: dict[str, Any], values: Mapping[str, str] | None = None) -> str:
    if snapshot.get('status')=='completed':
        return ''
    # Only bounded writing fields are echoed; consent and operator identity are never replayed.
    fields={key:value for key,value in (values or {}).items() if key in NPC_REGISTRATION_LIMITS and len(value)<=NPC_REGISTRATION_LIMITS[key]}
    current=(snapshot.get('current_scene') or {}).get('scene_id','')
    selected=fields.get('target_scene_id',current)
    options=''.join(f'<option value="{escape(scene["scene_id"],quote=True)}" {"selected" if scene["scene_id"]==selected else ""}>'
        + escape(str(scene.get('title') or scene['scene_id'])) + ('（这里）' if scene['scene_id']==current else '')
        + ('（还没公开）' if not scene.get('revealed') else '') + '</option>'
        for scene in (snapshot.get('scenario') or {}).get('scenes',[]) if isinstance(scene,dict) and scene.get('scene_id'))
    planned = snapshot.get('status') == 'planned'

    def text(name: str, label: str, *, default: str = '', example: str = '', required: bool = True) -> str:
        return (f'<label>{label}<input name="{name}" maxlength="{NPC_REGISTRATION_LIMITS[name]}" '
                f'value="{escape(fields.get(name, default), quote=True)}" placeholder="{escape(example, quote=True)}"'
                f'{" required" if required else ""}></label>')

    introduction = '' if planned else (
        '<label class="checkbox-line"><input type="checkbox" name="introduce_now" value="true"'
        f'{" checked" if fields.get("introduce_now") == "true" else ""}>现在就介绍给在场的玩家</label>'
        '<label data-when="introduce_now=true">玩家看到什么<textarea name="public_note" maxlength="300" rows="2" required '
        f'placeholder="只写此刻看得见、听得到的。">{escape(fields.get("public_note", ""))}</textarea></label>')
    version = fields.get('expected_state_version', str(snapshot.get('state_version') or 0))
    return (f'<details id="keeper-create-npc" class="list-card"{" open" if values is not None else ""}>'
        '<summary>加一个剧本里没有的人物</summary>'
        + ('<p class="notice">人物还没加上，写的字还在。</p>' if values is not None else '')
        + f'<form class="form-stack" method="post" action="/app/sessions/{escape(session_id,quote=True)}/keeper/npcs">'
        f'<input type="hidden" name="operator_id" value="{escape(str(snapshot.get("keeper_id") or ""),quote=True)}" />'
        f'<input type="hidden" name="expected_state_version" value="{escape(version,quote=True)}" />'
        '<div class="field-grid">'
        + text('name', '姓名') + text('role', '身份', example='例如：码头管理员') + text('initial_attitude', '对玩家的态度（认识他的人看得到）', default='戒备')
        + '</div><div class="field-grid">'
        + text('keeper_motivation', '他想要什么（只给主持人）') + text('keeper_fear', '他怕什么（只给主持人，可以不写）', required=False)
        + f'</div><label>在哪里<select name="target_scene_id" required>{options}</select></label>'
        '<p class="helper">没有合适的地点？<a href="#keeper-create-scene">先加一个</a>。</p>'
        + introduction + render_npc_profile_editor(fields, 1, live=True)
        + '<input type="hidden" name="registration_confirmed" value="true" />'
        '<button class="button-button secondary" type="submit">加入</button></form></details>')
