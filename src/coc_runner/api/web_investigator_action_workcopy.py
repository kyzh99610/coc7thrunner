from __future__ import annotations

from html import escape
import re
from urllib.parse import parse_qsl

from fastapi import Request
from starlette.requests import ClientDisconnect

from coc_runner.api.local_web_trust import session_role_cookie_value, session_role_from_request
from coc_runner.domain.investigator_action_workcopy import (
    MAX_ACTION_WORKCOPY_REVISION,
    MAX_ACTION_WORKCOPY_TEXT,
    InvestigatorActionWorkCopy,
    InvestigatorActionWorkCopyOwner,
)


def own_action_workcopy(request: Request, session_id: str, actor_id: str) -> InvestigatorActionWorkCopyOwner | None:
    access = request.app.state.session_role_access
    role = session_role_from_request(request, access, session_id)
    if role is None or role == "keeper" or role != actor_id:
        return None
    cookie_role, _, code = session_role_cookie_value(request, session_id).rpartition(".")
    if cookie_role != role or re.fullmatch(r"[0-9a-f]{64}", code) is None:
        return None
    return InvestigatorActionWorkCopyOwner.from_verified_role(session_id, actor_id, code)


async def read_action_workcopy_form(request: Request) -> tuple[int, str | None]:
    invalid = "草稿表单无效；没有保存或提交行动。"
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError(invalid)
    try:
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > 16_384:
                raise ValueError(invalid)
            data.extend(chunk)
        encoded = data.decode("utf-8")
        if re.search(r"%(?![0-9a-fA-F]{2})", encoded):
            raise ValueError(invalid)
        pairs = parse_qsl(encoded, keep_blank_values=True, strict_parsing=True, errors="strict", max_num_fields=4)
    except (ClientDisconnect, UnicodeError, ValueError) as exc:
        raise ValueError(invalid) from exc
    form = dict(pairs)
    version = form.get("workcopy_revision", "")
    if len(form) != len(pairs) or re.fullmatch(r"[0-9]{1,10}", version) is None:
        raise ValueError(invalid)
    revision = int(version)
    if revision >= MAX_ACTION_WORKCOPY_REVISION:
        raise ValueError(invalid)
    if form.get("operation") == "save" and set(form) == {"operation", "workcopy_revision", "workcopy_text"}:
        return revision, form["workcopy_text"]
    if (form.get("operation") == "clear" and set(form) == {"operation", "workcopy_revision", "clear_confirmed"}
            and form["clear_confirmed"] == "true"):
        return revision, None
    raise ValueError(invalid)


def render_action_workcopy(
    private_copy: InvestigatorActionWorkCopy, *, endpoint: str, editable: bool,
    notice: str | None = None, attempted_text: str | None = None,
) -> str:
    note = f'<p role="status">{escape(notice)}</p>' if notice else ""
    saved = escape(private_copy.text or "")
    dirty_copy = (
        f'<label>这次未保存的文字<textarea rows="3" readonly>{escape(attempted_text)}</textarea></label>'
        if attempted_text is not None else ""
    )
    actions = ""
    target = escape(endpoint, quote=True)
    version = f'<input type="hidden" name="workcopy_revision" value="{private_copy.revision}">'
    if editable:
        actions = f"""
        <form method="post" action="{target}" class="form-stack" data-private-draft-save>
          <input type="hidden" name="operation" value="save">{version}
          <label>只给自己看的行动草稿
            <textarea name="workcopy_text" maxlength="{MAX_ACTION_WORKCOPY_TEXT}" rows="4" required>{saved}</textarea>
          </label>
          <div class="toolbar">
            <button class="button-button secondary" type="submit">保存私人行动草稿</button>
            <button class="button-button ghost" type="button" data-copy-action-to-draft hidden>从行动框复制</button>
            {'<button class="button-button ghost" type="button" data-copy-draft-to-action hidden>把已保存的草稿填回行动框</button>' if private_copy.text is not None else ''}
          </div>
        </form>
        """
    elif private_copy.text is not None:
        actions = f'<label>已保存的私人草稿<textarea rows="4" readonly>{saved}</textarea></label>'
    elif not notice and attempted_text is None:
        return ""
    if private_copy.text is not None:
        actions += f"""
        <form method="post" action="{target}" class="form-stack">
          <input type="hidden" name="operation" value="clear">{version}
          <label class="checkbox-line"><input type="checkbox" name="clear_confirmed" value="true" required>只清除已保存的私人副本</label>
          <button class="button-button ghost" type="submit">清除私人草稿</button>
        </form>
        """
    headline = "私人行动草稿" + (" · 已保存" if private_copy.text is not None else "")
    return f"""
    <details id="investigator-private-action-workcopy" class="surface" {'open' if notice or dirty_copy else ''}>
      <summary>{headline}</summary>
      <p>保存只保留文字，不出现在 Keeper 或同伴的页面。它不会提交行动，也不保留接收者和引用。</p>
      {note}{dirty_copy}{actions}
      <p data-private-draft-message role="status" aria-live="polite"></p>
    </details>
    """


INVESTIGATOR_ACTION_WORKCOPY_SCRIPT = r"""
(() => {
  const panel = document.getElementById("investigator-private-action-workcopy");
  const draft = panel?.querySelector('textarea[name="workcopy_text"]');
  if (!(draft instanceof HTMLTextAreaElement)) return;
  const message = panel.querySelector("[data-private-draft-message]");
  const action = () => document.querySelector('form[data-preserve-action-submit] textarea[name="action_text"]');
  const tell = text => { message.textContent = text; };
  panel.querySelector("[data-copy-action-to-draft]")?.removeAttribute("hidden");
  panel.querySelector("[data-copy-draft-to-action]")?.removeAttribute("hidden");
  panel.addEventListener("click", event => {
    const button = event.target.closest?.("button");
    const field = action();
    if (!button || (!button.hasAttribute("data-copy-action-to-draft") && !button.hasAttribute("data-copy-draft-to-action"))) return;
    if (!(field instanceof HTMLTextAreaElement) || field.disabled || field.readOnly) {
      tell("目前不能填写新行动，私人草稿仍保留。"); return;
    }
    if (button.hasAttribute("data-copy-action-to-draft")) {
      if (!field.value.trim() || draft.value !== draft.defaultValue) {
        tell("行动框为空，或草稿已有未保存改动；没有覆盖文字。"); return;
      }
      draft.value = field.value;
      draft.focus(); tell("已复制，点击保存才会保留草稿；没有提交行动。");
    } else {
      if (field.value.trim() || !draft.defaultValue || draft.value !== draft.defaultValue) {
        tell("行动框或草稿已有未处理的文字；请先核对，未覆盖任何内容。"); return;
      }
      const privacy = field.form.elements.namedItem("private_action");
      if (!(privacy instanceof HTMLInputElement) || privacy.type !== "checkbox") return;
      field.form.reset();
      for (const name of ["travel_destination_scene_id", "npc_conversation_record_id", "show_to_npc_id", "pledge_to_npc_id", "favor_to_npc_id", "clue_id", "archived_clue_key"]) {
        const reference = field.form.elements.namedItem(name);
        if (reference instanceof HTMLInputElement || reference instanceof HTMLSelectElement) {
          reference.value = "";
          reference.dispatchEvent(new Event("change", { bubbles: true }));
        }
      }
      field.value = draft.defaultValue;
      privacy.checked = true;
      field.dispatchEvent(new Event("input", { bubbles: true }));
      privacy.dispatchEvent(new Event("change", { bubbles: true }));
      field.focus(); tell("只填回文字，已选择私密。请重新核对当前情况；没有提交行动。");
    }
  });
  panel.addEventListener("submit", event => {
    const form = event.target;
    const field = action();
    const operation = form.elements.namedItem("operation")?.value;
    if ((operation === "clear" && draft.value !== draft.defaultValue) ||
        (field?.value.trim() && (operation !== "save" || field.value !== draft.value))) {
      event.preventDefault();
      tell("页面还有另一份未保存的行动文字。请核对两份文字，避免离开时丢失。");
    }
  });
})();
"""
