from __future__ import annotations

from html import escape
from urllib.parse import quote


def render_action_submit_feedback(session_id: str, viewer_id: str) -> str:
    href = f"/app/sessions/{quote(session_id, safe='')}/investigator/{quote(viewer_id, safe='')}#investigator-turn-status"
    return (
        '<div data-action-submit-feedback class="feedback-panel" hidden>'
        '<p data-action-submit-message role="alert"></p>'
        f'<a class="button-link secondary" href="{escape(href, quote=True)}" target="_blank" rel="noopener noreferrer">'
        '在新页核对当前行动（保留本页文字）</a>'
        '<p>请保留本页，必要时手动复制文字。新页确认尚未保存后，再按最新情况填写；'
        '私密选项和关联对话也需重新核对。本页不会自动重试，关闭后不保留草稿。</p></div>'
    )


INVESTIGATOR_ACTION_SUBMIT_SCRIPT = r"""
(() => {
  const attempted = new WeakSet();
  let active = null;
  document.addEventListener("submit", async event => {
    const form = event.target;
    if (event.defaultPrevented || !(form instanceof HTMLFormElement) ||
        !form.hasAttribute("data-preserve-action-submit")) return;
    const workspace = form.closest("#investigator-live-workspace");
    if (!workspace) return;
    event.preventDefault(); event.stopImmediatePropagation();
    if (attempted.has(form)) return;
    attempted.add(form);
    const feedback = form.querySelector("[data-action-submit-feedback]");
    const message = form.querySelector("[data-action-submit-message]");
    const pagePath = "/app/sessions/" + encodeURIComponent(workspace.dataset.session) +
      "/investigator/" + encodeURIComponent(workspace.dataset.viewer);
    const controller = new AbortController(); active = controller;
    let timeout = null;
    function inform(text) {
      if (feedback && message) { feedback.hidden = false; message.textContent = text; }
    }
    try {
      const action = new URL(form.action, location.href);
      if (action.origin !== location.origin || action.pathname !== pagePath + "/action" ||
          action.search || action.hash || (form.getAttribute("method") || "get").toLowerCase() !== "post") throw new Error("invalid action");
      const body = new URLSearchParams(new FormData(form));
      for (const button of form.querySelectorAll('button[type="submit"], input[type="submit"]')) button.disabled = true;
      form.setAttribute("aria-busy", "true");
      inform("正在确认保存结果，请保留本页；不会自动重试。");
      timeout = setTimeout(() => controller.abort(), 15000);
      const response = await fetch(action.href, { method: "POST", body, credentials: "same-origin",
        mode: "same-origin", redirect: "error", cache: "no-store", signal: controller.signal,
        headers: { Accept: "application/json", "X-CoC-Action-Receipt": "1" } });
      if (controller.signal.aborted) throw new Error("interrupted");
      const length = response.headers.get("content-length") || "";
      if (response.status !== 201 || response.redirected ||
          !response.headers.get("content-type")?.includes("application/json") ||
          !/^[0-9]{1,4}$/.test(length) || Number(length) < 1 || Number(length) > 2048) throw new Error("unconfirmed");
      const saved = await response.json();
      const receipt = saved?.receipt_action_id;
      if (controller.signal.aborted || saved?.saved !== true || saved.session_id !== workspace.dataset.session ||
          saved.viewer_id !== workspace.dataset.viewer || typeof receipt !== "string" ||
          !/^[A-Za-z0-9_-]{1,96}$/.test(receipt)) throw new Error("unconfirmed");
      if (new URLSearchParams(new FormData(form)).toString() !== body.toString()) {
        inform("提交时的行动已保存，使用的是提交时的文字和可见范围；当前输入已改动，这些修改尚未提交。请保留本页，并先在新页核对已保存的版本，不要重复提交。");
        return;
      }
      // Navigate only to a fresh GET receipt, never replay the POST or echo draft text in a URL.
      const destination = new URL(pagePath, location.origin);
      destination.searchParams.set("demo_result", "action-submitted");
      destination.searchParams.set("receipt_action_id", receipt);
      destination.hash = "investigator-turn-status";
      location.assign(destination.href);
    } catch (_) {
      inform("尚未取得可靠的保存回执，不能确认这条行动是否已保存。原文字和私密选项仍在本页；请先在新页核对，不要重复提交。");
    } finally {
      clearTimeout(timeout); form.setAttribute("aria-busy", "false");
      if (active === controller) active = null;
    }
  }, true);
  window.addEventListener("pagehide", () => active?.abort());
})();
"""
