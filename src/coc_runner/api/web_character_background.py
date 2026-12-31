from __future__ import annotations

from html import escape
from typing import Any
from urllib.parse import quote

from coc_runner.api.web_app_layout import local_time
from coc_runner.domain.character_background import (
    BACKGROUND_LABELS, BackgroundAmendmentRequest, BackgroundDossier, CharacterBackground,
)


def background_request(form: dict[str, str]) -> BackgroundAmendmentRequest:
    if any(f"background_{field}" not in form for field in BACKGROUND_LABELS):
        raise ValueError("没有保存，请重新打开再试。")
    return BackgroundAmendmentRequest(
        operator_id=form.get("operator_id") or "",
        expected_state_version=int(form.get("expected_state_version") or 0),
        final=CharacterBackground(**{field: form[f"background_{field}"] for field in BACKGROUND_LABELS}),
        reason=(form.get("reason") or "").strip() or "和玩家商量后修改",
        player_agreement_confirmed=form.get("player_agreement_confirmed") == "true",
        amendment_confirmed=form.get("amendment_confirmed") == "true",
    )


def background_fields(background: CharacterBackground) -> str:
    return '<dl class="manual-facts">' + ''.join(
        f'<dt><strong>{label}</strong></dt><dd style="white-space:pre-wrap;overflow-wrap:anywhere">'
        f'{escape(getattr(background, field)) or "未填写"}</dd>'
        for field, label in BACKGROUND_LABELS.items()
    ) + '</dl>'


def render_background_dossier(payload: dict[str, Any] | None) -> str:
    if not payload:
        return '<p class="helper">人物卡上还没有写背景。</p>'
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
            f'<li><p>{escape(revision.scenario_title)} · {local_time(revision.created_at.isoformat())}</p>'
            f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">原因：{escape(revision.reason)}</p>'
            f'<ul>{changes}</ul></li>'
        )
        previous = revision.final
    return (background_fields(dossier.current)
            + f'<details><summary>改过 {len(history)} 次</summary>'
            + '<details><summary>最初的背景</summary>' + background_fields(dossier.initial) + '</details>'
            + '<ol>' + ''.join(history) + '</ol></details>')


def render_own_background(view: dict[str, Any]) -> str:
    payload = (view.get("own_character_state") or {}).get("background_dossier")
    return ('<section class="surface" id="character-background"><h2>人物背景</h2>'
            '<p>只有你和主持人看得到。想改就和主持人说。</p>'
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
        raise ValueError("请选择本场的玩家。")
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
            '<h2>和玩家商量后的定稿</h2><p>留空就是清掉这一项，以前的版本还查得到。</p>'
            + inputs + '<label>为什么改（玩家看得到，可以不写）<input name="reason" maxlength="500" value="'
            + escape(draft.get("reason", "") if draft else '', quote=True) + '"></label>'
            '<label class="checkbox-row"><input type="checkbox" name="player_agreement_confirmed" value="true" required>'
            '已经和玩家说好</label>'
            '<input type="hidden" name="amendment_confirmed" value="true" />'
            '<button class="button-button" type="submit">保存背景</button></form>'
        )
    else:
        form = '<p class="helper">本场结束了，下一场再改背景。</p>'
    legacy = person["character"].get("notes")
    return (
        '<section class="surface"><h2>现在的档案</h2><p>只有本人和主持人看得到。</p>'
        + render_background_dossier(payload)
        + ('<details><summary>人物卡上原来的说明</summary><p style="white-space:pre-wrap;overflow-wrap:anywhere">'
           + escape(legacy) + '</p></details>' if legacy else '') + '</section>'
        + '<section class="surface">' + form + '</section>'
    )
