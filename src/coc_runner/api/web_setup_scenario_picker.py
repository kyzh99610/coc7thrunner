from __future__ import annotations

from collections.abc import Mapping, Sequence
from html import escape
from typing import Any


def render_setup_scenario_picker(
    templates: Sequence[Mapping[str, Any]], *, selected_template: str,
    show_identifiers: bool = False,
) -> str:
    cards: list[str] = []
    previews: list[str] = []
    selectors: list[str] = []
    for index, template in enumerate(templates):
        template_id = str(template["template_id"])
        title = escape(str(template["title"]))
        summary = escape(str(template["summary"]))
        hint = escape(str(template["experience_hint"]))
        party = escape(str(template["recommended_party"]))
        checked = "checked" if template_id == selected_template else ""
        badge = escape(template_id) if show_identifiers else "已选场景"
        cards.append(f"""<label class="radio-card">
          <input type="radio" name="scenario_template" value="{escape(template_id, quote=True)}"
            data-preview-index="{index}" {checked} />
          <div><strong>{title}</strong><p>{summary}</p><p class="meta-line">{hint} · {party}</p></div>
        </label>""")
        previews.append(f"""<article class="list-card setup-scenario-preview"
          data-scenario-preview-index="{index}" aria-label="当前剧本简介">
          <div class="list-head"><h3>当前选择</h3><span class="tag">{badge}</span></div>
          <p><strong>{title}</strong></p><p>{summary}</p><p class="meta-line">{hint} · {party}</p>
        </article>""")
        # Selectors use local numeric indices, never interpolated scenario text.
        selectors.append(
            f'#setup-scenario-picker:has(input[data-preview-index="{index}"]:checked) '
            f'[data-scenario-preview-index="{index}"]{{display:block}}'
        )
    return (
        '<fieldset id="setup-scenario-picker"><legend>原创场景</legend>'
        '<style>#setup-scenario-picker .setup-scenario-preview{display:none}'
        '#setup-scenario-picker .radio-card:has(input:checked){'
        'border-color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent)}'
        + "".join(selectors) + '</style><div class="radio-grid">' + "".join(cards)
        + '</div><div aria-live="polite" aria-atomic="true">' + "".join(previews)
        + '</div></fieldset>'
    )
