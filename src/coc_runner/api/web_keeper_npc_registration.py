from __future__ import annotations

from html import escape
from typing import Any, Mapping
from urllib.parse import parse_qsl

from fastapi import Request
from pydantic import ValidationError

from coc_runner.api.web_scenario_npc_profile import PROFILE_LABELS, parse_npc_profile_fields, render_npc_profile_editor
from coc_runner.domain.scenario_workcopy import NPC_COMBAT_FIELDS, NPC_COMBAT_LIMITS


NPC_REGISTRATION_LIMITS = {
    'operator_id':80, 'expected_state_version':12, 'target_scene_id':160, 'name':80, 'role':120,
    'initial_attitude':120, 'keeper_motivation':300, 'keeper_fear':300, 'public_note':300,
    'introduce_now':5, 'introduction_confirmed':5, 'registration_confirmed':5,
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
    if any(key not in NPC_REGISTRATION_LIMITS or len(value) > NPC_REGISTRATION_LIMITS[key] for key,value in pairs):
        raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    return dict(pairs)


def registration_profile(form: Mapping[str, str]) -> dict[str, object] | None:
    return parse_npc_profile_fields({field:form.get(f'npc_1_{field}','').strip() for field in NPC_COMBAT_FIELDS}, 1)


def registration_error_copy(exc: ValidationError) -> str:
    names = PROFILE_LABELS | {'combat_profile_confirmed':'战斗资料','name':'姓名','role':'身份',
        'initial_attitude':'初始态度','keeper_motivation':'私密动机','keeper_fear':'私密顾虑',
        'public_note':'公开说明','skill_value':'射击技能值','damage_expression':'伤害表达式',
        'starting_loaded_ammo':'初始装填弹药','starting_reserve_ammo':'初始备用弹药'}
    lines=[]
    for error in exc.errors(include_input=False)[:5]:
        location=' / '.join(names.get(str(part),str(part)) for part in error['loc'])
        ctx=error.get('ctx') or {}
        text={'missing':'请补上这一项。','int_parsing':'请填写有效的整数。','string_too_short':'内容不能为空。',
              'greater_than_equal':f'数值不得小于 {ctx.get("ge")}。','less_than_equal':f'数值不得大于 {ctx.get("le")}。',
              'string_pattern_mismatch':'格式不对，伤害请写成 1d6 这样。'}.get(error['type'], '有内容太长，或数值不对，请检查。')
        if error['type']=='value_error':
            message=error['msg'].removeprefix('Value error, ')
            text={'NPC firearm loaded ammo cannot exceed magazine capacity':'初始装填弹药不能超过容量。',
                  'NPC full-auto skill name and value must be reviewed together':'全自动的技能名和数值要一起填。'}.get(message, message if any('\u4e00' <= char <= '\u9fff' for char in message) else text)
        lines.append(f'{location}：{text}')
    return '人物还没加上，请检查：' + '；'.join(lines)


def render_npc_registration(session_id: str, snapshot: dict[str, Any], values: Mapping[str, str] | None = None) -> str:
    if snapshot.get('status')=='completed':
        return ''
    # Only bounded writing fields are echoed; consent and operator identity are never replayed.
    fields={key:value for key,value in (values or {}).items() if key in NPC_REGISTRATION_LIMITS and len(value)<=NPC_REGISTRATION_LIMITS[key]}
    current=(snapshot.get('current_scene') or {}).get('scene_id','')
    selected=fields.get('target_scene_id',current)
    options=''.join(f'<option value="{escape(scene["scene_id"],quote=True)}" {"selected" if scene["scene_id"]==selected else ""}>'
        + escape(str(scene.get('title') or scene['scene_id'])) + (' · 你正在主持的地点' if scene['scene_id']==current else '')
        + (' · 还没公开' if not scene.get('revealed') else '') + '</option>'
        for scene in (snapshot.get('scenario') or {}).get('scenes',[]) if isinstance(scene,dict) and scene.get('scene_id'))
    def text(name: str, label: str, *, large: bool = False, default: str = '') -> str:
        value=escape(fields.get(name,default),quote=True)
        limit=NPC_REGISTRATION_LIMITS[name]
        control=(f'<textarea name="{name}" maxlength="{limit}" rows="2">{value}</textarea>' if large else
                 f'<input name="{name}" maxlength="{limit}" value="{value}" />')
        if name not in {'keeper_fear','public_note'}:
            control=control.replace('name=', 'required name=', 1)
        if name=='public_note':
            control=control.replace('name=', 'placeholder="只写玩家此刻能看到、听到的。" name=',1)
            if snapshot.get('status')=='planned':
                control=control.replace('name=','disabled name=',1)
        return f'<label>{label}{control}</label>'
    disabled=' disabled' if snapshot.get('status')=='planned' else ''
    version=fields.get('expected_state_version',str(snapshot.get('state_version') or 0))
    return (f'<details id="keeper-create-npc" class="web-shell-advanced" {"open" if values is not None else ""}>'
        '<summary>加一个剧本里没有的人物</summary><p class="helper">默认只有你看得到。地点不在列表里？<a href="#keeper-create-scene">先加一个地点</a>。</p>'
        + ('<p class="helper">人物还没加上，写的字还在。请检查后再提交一次。</p>' if values is not None else '')
        + f'<form class="form-stack" method="post" action="/app/sessions/{escape(session_id,quote=True)}/keeper/npcs">'
        f'<input type="hidden" name="operator_id" value="{escape(str(snapshot.get("keeper_id") or ""),quote=True)}" />'
        f'<input type="hidden" name="expected_state_version" value="{escape(version,quote=True)}" />'
        f'<label>在哪里<select name="target_scene_id" required>{options}</select></label>'
        + text('name','姓名') + text('role','玩家看到的身份') + text('initial_attitude','初始态度',default='戒备')
        + text('keeper_motivation','他想要什么（只给主持人）',large=True) + text('keeper_fear','他怕什么（只给主持人，可不填）',large=True)
        + render_npc_profile_editor(fields,1,live=True)
        + f'<label class="checkbox-row"><input type="checkbox" name="introduce_now" value="true"{disabled} /> 现在就介绍给在场的玩家（开场后才能用）</label>'
        + text('public_note','玩家看到什么（现在介绍时必填）',large=True)
        + f'<label class="checkbox-row"><input type="checkbox" name="introduction_confirmed" value="true"{disabled} /> 把他的姓名、身份、态度和上面的说明告诉玩家</label>'
        '<input type="hidden" name="registration_confirmed" value="true" />'
        '<button class="button-button secondary" type="submit">加入</button></form></details>')
