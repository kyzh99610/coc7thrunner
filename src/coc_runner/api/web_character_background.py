from __future__ import annotations

from html import escape
from typing import Any
from urllib.parse import quote

from coc_runner.domain.character_background import (
    BACKGROUND_LABELS, BackgroundAmendmentRequest, BackgroundDossier, CharacterBackground,
)


def background_request(form: dict[str, str]) -> BackgroundAmendmentRequest:
    if any(f"background_{field}" not in form for field in BACKGROUND_LABELS):
        raise ValueError("背景表单不完整；未清空任何字段，请重新打开档案后核对。")
    return BackgroundAmendmentRequest(
        operator_id=form.get("operator_id") or "",
        expected_state_version=int(form.get("expected_state_version") or 0),
        final=CharacterBackground(**{field: form[f"background_{field}"] for field in BACKGROUND_LABELS}),
        reason=form.get("reason") or "",
        player_agreement_confirmed=form.get("player_agreement_confirmed") == "true",
        amendment_confirmed=form.get("amendment_confirmed") == "true",
    )


def background_fields(background: CharacterBackground) -> str:
    return '<dl class="stack-list">' + ''.join(
        f'<dt><strong>{label}</strong></dt><dd style="white-space:pre-wrap;overflow-wrap:anywhere">'
        f'{escape(getattr(background, field)) or "未填写"}</dd>'
        for field, label in BACKGROUND_LABELS.items()
    ) + '</dl>'


def render_background_dossier(payload: dict[str, Any] | None) -> str:
    if not payload:
        return '<p class="helper">尚无结构化背景档案；原人物卡说明和私人备注仍保留，未自动解析或改写。</p>'
    dossier = BackgroundDossier.model_validate(payload)
    history = []
    previous = dossier.initial
    for revision in dossier.revisions:
        changes = ''.join(
            f'<li><strong>{label}</strong><p style="white-space:pre-wrap;overflow-wrap:anywhere">'
            f'原：{escape(getattr(previous, field)) or "未填写"}<br>'
            f'改为：{escape(getattr(revision.final, field)) or "未填写"}</p></li>'
            for field, label in BACKGROUND_LABELS.items()
            if getattr(previous, field) != getattr(revision.final, field)
        )
        history.append(
            f'<li><p>{escape(revision.scenario_title)} · {escape(revision.created_at.isoformat())}</p>'
            f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">原因：{escape(revision.reason)}</p>'
            f'<ul>{changes}</ul></li>'
        )
        previous = revision.final
    return (background_fields(dossier.current)
            + f'<details><summary>背景修订记录（{len(history)} 次）</summary>'
            + '<details><summary>最初档案</summary>' + background_fields(dossier.initial) + '</details>'
            + '<ol>' + ''.join(history) + '</ol></details>')


def render_own_background(view: dict[str, Any]) -> str:
    payload = (view.get("own_character_state") or {}).get("background_dossier")
    return ('<section class="surface" id="character-background"><h2>我的人物背景</h2>'
            '<p>仅你和 Keeper 可见。经历后的变化请与 Keeper 商量；不会自动改变人格、秘密或数值。</p>'
            + render_background_dossier(payload) + '</section>')


def background_href(session_id: str, actor_id: str) -> str:
    return (f'/app/sessions/{quote(session_id, safe="")}/keeper/investigators/'
            f'{quote(actor_id, safe="")}/background')


def render_background_editor(
    snapshot: dict[str, Any], actor_id: str, *, draft: dict[str, str] | None = None,
) -> str:
    person = next((p for p in snapshot["participants"] if p["actor_id"] == actor_id and p["kind"] == "human"), None)
    state = snapshot["character_states"].get(actor_id)
    if person is None or state is None:
        raise ValueError("请选择本场的真人调查员。")
    payload = state.get("background_dossier")
    dossier = BackgroundDossier.model_validate(payload) if payload else BackgroundDossier()
    inputs = ''.join(
        f'<label>{label}<textarea name="background_{field}" rows="2" maxlength="600">'
        f'{escape(draft.get("background_" + field, "") if draft is not None else getattr(dossier.current, field))}'
        '</textarea></label>' for field, label in BACKGROUND_LABELS.items()
    )
    if snapshot["status"] in {"planned", "active", "paused"}:
        # On conflict keep the submitted version. A refresh/review is required before a new save.
        version = draft.get("expected_state_version", "0") if draft is not None else str(snapshot["state_version"])
        form = (
            f'<form method="post" action="{escape(background_href(snapshot["session_id"], actor_id), quote=True)}" '
            f'class="form-stack" data-preserve-draft="{str(draft is not None).lower()}">'
            f'<input type="hidden" name="operator_id" value="{escape(snapshot["keeper_id"], quote=True)}">'
            f'<input type="hidden" name="expected_state_version" value="{escape(version, quote=True)}">'
            '<h2>与玩家核对后的定稿</h2><p>留空会明确清除此项的当前内容，旧版本仍保留。'
            '心理弱点只作叙事记录，不是诊断，不触发 SAN、技能、装备或强制行动。</p>'
            + inputs + '<label>修订原因（本人和 Keeper 可见）<textarea name="reason" minlength="5" maxlength="500" rows="2" required>'
            + escape(draft.get("reason", "") if draft else '') + '</textarea></label>'
            '<label class="checkbox-row"><input type="checkbox" name="player_agreement_confirmed" value="true" required>'
            '我已与玩家核对这些变更并取得同意</label>'
            '<label class="checkbox-row"><input type="checkbox" name="amendment_confirmed" value="true" required>'
            'Keeper 确认保存这份背景定稿，不自动公开或改动规则数值</label>'
            '<button class="button-button" type="submit">确认背景修订</button></form>'
        )
    else:
        form = '<p class="helper">本场已结束，背景只读；请在下一场继续修订。</p>'
    legacy = person["character"].get("notes")
    return (
        '<section class="surface"><h2>当前档案</h2><p>仅此调查员和 Keeper 可见；背景物件不会自动加入装备。</p>'
        + render_background_dossier(payload)
        + ('<details><summary>原人物卡说明（保留原文）</summary><p style="white-space:pre-wrap;overflow-wrap:anywhere">'
           + escape(legacy) + '</p></details>' if legacy else '') + '</section>'
        + '<section class="surface">' + form + '</section>'
    )
