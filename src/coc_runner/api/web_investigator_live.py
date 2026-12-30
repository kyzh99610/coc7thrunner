from __future__ import annotations

from html import escape
import hashlib
import json
from typing import Any
from urllib.parse import quote


def investigator_live_revision(view: dict[str, Any]) -> str:
    """Fingerprint only an already role-scoped view, not the underlying session."""
    def content(value: Any) -> Any:
        if isinstance(value, dict):
            return {key: content(item) for key, item in value.items()
                    if key not in {"state_version", "updated_at"}}
        if isinstance(value, list):
            return [content(item) for item in value]
        return value

    payload = json.dumps(content(view), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def render_investigator_live_controls(session_id: str, viewer_id: str) -> str:
    href = f"/app/sessions/{session_id}/investigator/{viewer_id}/live"
    join = f"/app/sessions/{quote(session_id, safe='')}/join"
    return f"""
      <section id="investigator-live-controls" class="feedback-panel" data-live-url="{escape(href, quote=True)}">
        <h2>桌面消息</h2>
        <p id="investigator-live-status" role="status" aria-live="polite">正在接收你可见的桌面变化；不会提交行动或调用 AI。</p>
        <p class="helper">输入时只更新场景与可见结果，不替换表单。旧操作需先核对新情况；未提交内容只保留在此标签页，不写入存档。</p>
        <div class="toolbar">
          <button id="investigator-live-check" class="button-button secondary" type="button">检查桌面消息</button>
          <button id="investigator-live-apply" class="button-button secondary" type="button" hidden>核对新情况并更新操作区</button>
          <button id="investigator-live-pause" class="button-button secondary" type="button">暂停同步</button>
          <a id="investigator-live-rejoin" class="button-link secondary" href="{escape(join, quote=True)}"
             target="_blank" rel="noopener noreferrer" hidden>在新标签页核对角色码</a>
        </div>
        <div id="investigator-live-retained" class="card-list" hidden>
          <h3>更新前的未提交内容</h3>
          <p>只保留文字供你核对，不代表提交。检定参数、关联对象和确认勾选需按新情况重新选择。</p>
          <div id="investigator-live-drafts"></div>
        </div>
        <noscript>浏览器未启用脚本，请手动刷新查看新结果；刷新前请先保留未提交文字。</noscript>
      </section>
    """


def render_unsubmitted_live_action(
    session_id: str, viewer_id: str, text: str | None, *, private_action: bool = False,
) -> str:
    if text is None:
        return ""
    action = f"/app/sessions/{session_id}/investigator/{viewer_id}/action"
    return f"""
      <article id="investigator-live-action-draft" class="feedback-panel">
        <h3>这次行动没有提交</h3><p>原文字仍在此页；请核对最新场景，再决定是否填写新行动。不会自动重试。</p>
        {'<p>原声明仅我与 Keeper 可见；填回文字时会保留私密选项。</p>' if private_action else ''}
        <label>未提交的行动文字<textarea id="investigator-retained-action" aria-label="未提交的行动文字" rows="4" readonly
          data-live-draft-action="{escape(action, quote=True)}" data-live-draft-name="action_text" data-live-draft-private="{str(private_action).lower()}">{escape(text)}</textarea></label>
        <button type="button" class="button-button secondary" data-adopt-source="investigator-retained-action" data-adopt-target="investigator-action-text">填回行动文字（不提交）</button>
      </article>
    """


INVESTIGATOR_LIVE_SCRIPT = r"""
(() => {
  const controls = document.getElementById("investigator-live-controls");
  let workspace = document.getElementById("investigator-live-workspace");
  if (!controls || !workspace) return;
  const identity = { session: workspace.dataset.session, viewer: workspace.dataset.viewer };
  const endpoint = new URL(controls.dataset.liveUrl, location.href);
  // Failed POSTs render the workspace at an action URL, not its canonical GET URL.
  const scopedPath = "/app/sessions/" + encodeURIComponent(identity.session) +
    "/investigator/" + encodeURIComponent(identity.viewer) + "/live";
  if (endpoint.origin !== location.origin || endpoint.pathname !== scopedPath) return;
  const pageUrl = new URL(location.href);
  const receiptResult = pageUrl.searchParams.get("demo_result");
  const receiptId = pageUrl.searchParams.get("receipt_action_id");
  // Carry only an opaque saved-result selector, never draft text or role overrides.
  if (pageUrl.pathname === scopedPath.slice(0, -5) && receiptId && receiptId.length <= 96 &&
      ["action-submitted", "rule-check-recorded", "san-check-resolved", "chase-action-recorded",
       "luck-spent", "push-check-requested", "push-check-resolved",
       "skill-development-recorded", "luck-recovery-recorded"].includes(receiptResult)) {
    endpoint.searchParams.set("demo_result", receiptResult);
    endpoint.searchParams.set("receipt_action_id", receiptId);
  }
  const receiptEventId = pageUrl.searchParams.get("receipt_event_id");
  if (pageUrl.pathname === scopedPath.slice(0, -5) &&
      ["attack-declared", "first-aid-recorded", "npc-defense-resolved"].includes(receiptResult) &&
      receiptEventId && receiptEventId.length <= 96) {
    endpoint.searchParams.set("demo_result", receiptResult);
    endpoint.searchParams.set("receipt_event_id", receiptEventId);
  }
  const status = document.getElementById("investigator-live-status");
  const check = document.getElementById("investigator-live-check");
  const apply = document.getElementById("investigator-live-apply");
  const pause = document.getElementById("investigator-live-pause");
  const rejoin = document.getElementById("investigator-live-rejoin");
  const drafts = document.getElementById("investigator-live-drafts");
  const retainedPanel = document.getElementById("investigator-live-retained");
  const readonlyIds = ["investigator-live-reading", "investigator-live-character"];
  let version = Number(workspace.dataset.version);
  let revision = workspace.dataset.visibleRevision || "";
  let pending = null;
  let timer = null;
  let request = null;
  let closed = false;
  let closedMessage = "";
  let paused = false;
  let failures = 0;
  let checksRemaining = 720;
  let baseline = new WeakMap();
  const retained = new Map();
  const editable = () => Array.from(workspace.querySelectorAll("form input, form textarea, form select"))
    .filter(node => node.name && node.type !== "hidden" && !node.disabled && !node.readOnly);
  const valueOf = node => ["checkbox", "radio"].includes(node.type) ? String(node.checked) : node.value;
  function actionIsPrivate(node) {
    return node.name === "action_text" && editable().some(candidate => candidate.form === node.form &&
      ((candidate.name === "private_action" && candidate.type === "checkbox" && candidate.checked) ||
        (candidate.value && (candidate.hasAttribute("data-compare-clue") ||
          ["travel_destination_scene_id", "clue_id", "archived_clue_key", "npc_conversation_record_id", "show_to_npc_id", "pledge_to_npc_id", "favor_to_npc_id"].includes(candidate.name)))));
  }
  function keepActionPrivate(target, privately) {
    if (!privately || target.name !== "action_text") return;
    const privacy = editable().find(node => node.form === target.form &&
      node.name === "private_action" && node.type === "checkbox");
    if (privacy) { privacy.checked = true; privacy.dispatchEvent(new Event("change", { bubbles: true })); }
  }
  function remember() {
    baseline = new WeakMap();
    for (const node of editable()) baseline.set(node, valueOf(node));
  }
  function changes() {
    return editable().filter(node => valueOf(node) !== baseline.get(node) || node.dataset.liveRetain === "true");
  }
  function scopedDeclaration(root) {
    const form = root.querySelector("form[data-preserve-action-submit]");
    if (!(form instanceof HTMLFormElement) || (form.getAttribute("method") || "get").toLowerCase() !== "post") return null;
    try {
      const target = new URL(form.getAttribute("action") || "", location.href);
      return target.origin === location.origin && target.pathname === scopedPath.slice(0, -5) + "/action" &&
        !target.search && !target.hash ? form : null;
    } catch (_) { return null; }
  }
  function declarationStillOpen(form, root) {
    if (scopedDeclaration(workspace) !== form || !form) return false;
    const current = scopedDeclaration(root);
    if (!current) return false;
    let matched = false;
    for (const name of ["expected_player_turn_token", "expected_demo_round_token"]) {
      const previous = form.querySelector('input[name="' + name + '"]')?.value || "";
      const latest = current.querySelector('input[name="' + name + '"]')?.value || "";
      if (previous !== latest || (previous && !/^[a-f0-9]{24}$/.test(previous))) return false;
      if (previous) matched = true;
    }
    // Only a declaration stays usable across effect-free peer records; keep its original CAS fields.
    return matched;
  }
  function stopTimer() { clearTimeout(timer); timer = null; }
  function schedule() {
    stopTimer();
    if (closed || paused || document.hidden) return;
    if (checksRemaining <= 0) {
      paused = true; pause.textContent = "继续同步";
      status.textContent = "持续同步已暂停；点击检查桌面消息或继续同步即可重新接收。未提交内容仍在此页。";
      return;
    }
    timer = setTimeout(poll, failures ? 15000 : 5000);
  }
  function lock(message, showRejoin = true) {
    closed = true; stopTimer(); request?.abort(); pending = null; apply.hidden = true;
    check.disabled = true; pause.disabled = true;
    if (rejoin) rejoin.hidden = !showRejoin;
    closedMessage = status.textContent = message;
  }
  function parseWorkspace(data) {
    if (data.session_id !== identity.session || data.viewer_id !== identity.viewer ||
        !Number.isSafeInteger(data.state_version) || data.state_version < 1 ||
        typeof data.html !== "string" || data.html.length > 2000000) throw new Error("invalid scoped update");
    const template = document.createElement("template");
    template.innerHTML = data.html;
    if (template.content.querySelector("script, iframe, object, embed, link, style")) throw new Error("invalid markup");
    for (const node of template.content.querySelectorAll("*")) {
      if (Array.from(node.attributes).some(attr => attr.name.toLowerCase().startsWith("on"))) throw new Error("invalid attribute");
    }
    const root = template.content.querySelector("#investigator-live-workspace");
    if (!root || root.dataset.session !== identity.session || root.dataset.viewer !== identity.viewer ||
        Number(root.dataset.version) !== data.state_version ||
        (revision && root.dataset.visibleRevision !== data.visible_revision)) throw new Error("invalid workspace");
    return root;
  }
  function updateReadonly(root) {
    for (const id of readonlyIds) {
      const oldNode = workspace.querySelector("#" + id);
      const newNode = root.querySelector("#" + id);
      if (oldNode && newNode && !oldNode.querySelector("form") && !newNode.querySelector("form")) {
        oldNode.replaceWith(newNode.cloneNode(true));
      }
    }
    for (const button of workspace.querySelectorAll("[data-adopt-travel-destination]")) {
      if (travelReviewPlan(button, root)) {
        button.dataset.liveTravelReview = "true";
        button.textContent = "保留行动文字，核对并填入前往请求（不提交）";
      }
    }
  }
  function travelReviewPlan(button, root) {
    const destination = button.dataset.adoptTravelDestination;
    if (!destination || button.dataset.adoptTarget !== "investigator-action-text") return null;
    const oldForm = scopedDeclaration(workspace), newForm = scopedDeclaration(root);
    if (!oldForm || !newForm) return null;
    const field = (form, name) => form.elements.namedItem(name);
    const oldText = field(oldForm, "action_text"), newText = field(newForm, "action_text");
    const oldPrivacy = field(oldForm, "private_action"), newPrivacy = field(newForm, "private_action");
    const oldTravel = field(oldForm, "travel_destination_scene_id"), newTravel = field(newForm, "travel_destination_scene_id");
    if (!(oldText instanceof HTMLTextAreaElement) || !(newText instanceof HTMLTextAreaElement) ||
        oldText.disabled || oldText.readOnly || newText.disabled || newText.readOnly || newText.value ||
        !oldPrivacy || oldPrivacy.disabled || !newPrivacy || newPrivacy.disabled || oldTravel?.value ||
        newTravel?.value || !newTravel || newTravel.disabled ||
        Array.from(oldTravel?.options || []).some(option => option.value === destination && !option.disabled) ||
        !Array.from(newTravel.options || []).some(option => option.value === destination && !option.disabled)) return null;
    if (changes().some(node => node !== oldText && node !== oldPrivacy) ||
        [oldForm, newForm].some(form => Array.from(form.querySelectorAll("[data-compare-clue]")).some(node => node.value) ||
          ["clue_id", "archived_clue_key", "npc_conversation_record_id", "show_to_npc_id", "pledge_to_npc_id", "favor_to_npc_id"]
          .some(name => Boolean(field(form, name)?.value)))) return null;
    const fresh = Array.from(root.querySelectorAll("[data-adopt-travel-destination]")).find(candidate =>
      !candidate.disabled && candidate.dataset.adoptTravelDestination === destination &&
      candidate.dataset.adoptTarget === "investigator-action-text" && candidate.dataset.adoptMode === "append");
    const source = fresh?.closest("details")?.querySelector("textarea");
    if (!(source instanceof HTMLTextAreaElement) || source.id !== fresh.dataset.adoptSource || !source.value) return null;
    const length = oldText.value.includes(source.value) ? oldText.value.length
      : oldText.value.length + (oldText.value ? 1 : 0) + source.value.length;
    return newText.maxLength >= 0 && length > newText.maxLength ? null : { fresh, oldText, newText };
  }
  function showRetained() {
    drafts.replaceChildren();
    for (const saved of retained.values()) {
      const card = document.createElement("article"); card.className = "list-card";
      const label = document.createElement("label"); label.textContent = saved.label;
      const text = document.createElement("textarea"); text.readOnly = true; text.rows = 3;
      text.value = saved.value; text.setAttribute("aria-label", "未提交内容：" + saved.label);
      label.append(text); card.append(label);
      if (saved.privateAction) {
        const hint = document.createElement("p"); hint.textContent = "仅我与 Keeper 可见；填回时保留私密选项。"; card.append(hint);
      }
      if (saved.copyable) {
        const button = document.createElement("button"); button.type = "button";
        button.className = "button-button secondary"; button.textContent = "填回未提交文字";
        button.addEventListener("click", () => {
          const target = editable().find(node => node.name === saved.name && node.form.action === saved.action &&
            (node instanceof HTMLTextAreaElement || ["text", "search"].includes(node.type)));
          if (!target) { status.textContent = "原表单已不适用；文字仍保留供你核对，请选择新行动。"; return; }
          keepActionPrivate(target, saved.privateAction === true);
          target.value = saved.value; target.dispatchEvent(new Event("input", { bubbles: true })); target.focus();
          status.textContent = "文字已填回但尚未提交；请按最新场景重新核对关联对象与参数。";
        });
        card.append(button);
      }
      if (saved.archivedKey) {
        const button = document.createElement("button"); button.type = "button";
        button.className = "button-button secondary"; button.textContent = "重新核对这份旧案线索";
        button.addEventListener("click", () => {
          if (closed) return;
          const form = Array.from(workspace.querySelectorAll("form")).find(node => node.action === saved.action &&
            node.querySelector("[data-archived-clue-picker]"));
          const picker = form?.querySelector("[data-archived-clue-picker]");
          if (!picker) { status.textContent = "当前表单不再提供往期线索引用；行动没有提交。"; return; }
          picker.dispatchEvent(new CustomEvent("investigator:review-archived-clue", {
            bubbles: true, detail: { key: saved.archivedKey },
          }));
        });
        card.append(button);
      }
      const discard = document.createElement("button"); discard.type = "button";
      discard.className = "button-button secondary"; discard.textContent = "不再保留这份副本";
      discard.addEventListener("click", () => {
        retained.delete(saved.action + "\n" + saved.name); showRetained();
        status.textContent = "已移除此页的未提交副本；不会删除任何已保存笔记或行动。";
      });
      card.append(discard);
      drafts.append(card);
    }
    retainedPanel.hidden = retained.size === 0;
  }
  function replaceWorkspace(root, preserve) {
    if (preserve) {
      for (const node of workspace.querySelectorAll("[data-live-draft-action]")) {
        const action = new URL(node.dataset.liveDraftAction, location.href).href;
        retained.set(action + "\n" + node.dataset.liveDraftName, {
          action, name: node.dataset.liveDraftName,
          label: node.getAttribute("aria-label"), value: node.value, copyable: true,
          privateAction: node.dataset.liveDraftPrivate === "true",
        });
      }
      for (const node of changes()) {
        const label = node.getAttribute("aria-label") || node.labels?.[0]?.textContent.trim().slice(0, 80) || node.name;
        const archivedKey = node.name === "archived_clue_key" && node instanceof HTMLSelectElement &&
          /^[a-f0-9]{64}$/.test(node.value) ? node.value : null;
        const value = archivedKey || node.name === "clue_id" || node.name === "show_to_npc_id" || node.name === "pledge_to_npc_id" || node.name === "favor_to_npc_id" || node.hasAttribute("data-compare-clue")
          ? (node.selectedOptions?.[0]?.textContent.trim().slice(0, 300) || "已选材料")
          : ["checkbox", "radio"].includes(node.type) ? (node.checked ? "已勾选" : "未勾选") : node.value;
        retained.set(node.form.action + "\n" + node.name, { action: node.form.action, name: node.name,
          label, value, archivedKey, privateAction: actionIsPrivate(node),
          copyable: node instanceof HTMLTextAreaElement || ["text", "search"].includes(node.type) });
      }
    }
    const openDetails = Array.from(workspace.querySelectorAll("details[open][id]")).map(node => node.id);
    workspace.replaceChildren(...Array.from(root.childNodes));
    workspace.dataset.version = root.dataset.version;
    workspace.dataset.visibleRevision = root.dataset.visibleRevision || "";
    for (const id of openDetails) { const node = document.getElementById(id); if (node instanceof HTMLDetailsElement) node.open = true; }
    workspace.dataset.preserveDraft = "false";
    remember(); pending = null; apply.hidden = true; showRetained();
    status.textContent = preserve ? "操作区已按新情况更新；原未提交内容保留在上方，没有提交或掷骰。" : "已同步你当前可见的场景、结果和操作区。";
  }
  async function poll() {
    stopTimer();
    if (closed || request || document.hidden) return;
    if (checksRemaining <= 0) { schedule(); return; }
    checksRemaining -= 1;
    const controller = new AbortController(); request = controller;
    const timeout = setTimeout(() => controller.abort(), 8000);
    try {
      const url = new URL(endpoint); url.searchParams.set("since", String(version));
      if (revision) url.searchParams.set("since_view", revision);
      const response = await fetch(url, { method: "GET", credentials: "same-origin", cache: "no-store",
        redirect: "error", headers: { Accept: "application/json" }, signal: controller.signal });
      if ([401, 403, 404].includes(response.status)) {
        lock("角色访问或会话已失效，已停止同步和提交。未提交内容仍在此页；请重新加入正确角色。"); return;
      }
      if (response.status === 409 && response.headers.get("content-type")?.includes("application/json")) {
        const failure = await response.json();
        if (!closed && !controller.signal.aborted && failure?.detail?.code === "stored_session_unreadable") {
          lock("本局存档暂时无法读取，已停止同步和提交。未提交内容仍在此页；请联系主持人检查存档。", false); return;
        }
      }
      if (!response.ok || !response.headers.get("content-type")?.includes("application/json")) throw new Error("unavailable");
      const data = await response.json();
      if (closed || controller.signal.aborted) return;
      if (data.session_id !== identity.session || data.viewer_id !== identity.viewer || data.read_only !== true) throw new Error("invalid scope");
      if (revision && (typeof data.visible_revision !== "string" || !/^[a-f0-9]{64}$/.test(data.visible_revision))) throw new Error("invalid visible revision");
      if (data.changed === true) {
        const root = parseWorkspace(data);
        version = data.state_version;
        revision = data.visible_revision || "";
        if (changes().length || editable().includes(document.activeElement) || workspace.dataset.preserveDraft === "true" || retained.size) {
          updateReadonly(root); pending = root; apply.hidden = false;
          status.textContent = declarationStillOpen(workspace.querySelector("form[data-preserve-action-submit]"), root)
            ? "桌面有新的声明或检定记录；可见消息已更新，正在填写的文字、私密选项和光标保留。你的行动声明仍可继续提交；其他操作请先核对并更新操作区。"
            : "桌面有新情况，可见场景与结果已更新；正在填写的内容和光标保留。请核对后更新操作区再提交。";
        } else replaceWorkspace(root, false);
      } else {
        if (data.changed !== false || !Number.isSafeInteger(data.state_version) || data.state_version < version ||
            (revision ? data.visible_revision !== revision : data.state_version !== version)) throw new Error("invalid revision");
        // An invisible, effect-free peer prompt may advance the storage version.
        // Keep the old form and its turn token; the server still validates both.
        version = data.state_version;
      }
      if (failures && data.changed === false) status.textContent = pending
        ? (declarationStillOpen(workspace.querySelector("form[data-preserve-action-submit]"), pending)
          ? "连接已恢复；你的行动声明仍可继续提交，其他操作请先核对并更新操作区。原输入和私密选项保留。"
          : "连接已恢复；请核对新情况并更新操作区。原输入保留。")
        : "连接已恢复，当前没有新的可见结果。未提交内容仍在此页。";
      failures = 0;
    } catch (_) {
      if (!closed && !paused && !document.hidden) {
        failures += 1;
        status.textContent = "桌面连接暂不可用；未提交内容仍在此页，不能据此判断 Keeper 已裁定。可点击检查桌面消息。";
        if (failures >= 4) { paused = true; pause.textContent = "继续同步"; }
      }
    } finally {
      clearTimeout(timeout); if (request === controller) request = null; schedule();
    }
  }
  apply.addEventListener("click", () => { if (pending && !closed) replaceWorkspace(pending, true); });
  check.addEventListener("click", () => { if (!closed) { if (checksRemaining <= 0) checksRemaining = 720; poll(); } });
  pause.addEventListener("click", () => {
    paused = !paused; pause.textContent = paused ? "继续同步" : "暂停同步";
    if (paused) { stopTimer(); request?.abort(); status.textContent = "同步已暂停；未提交内容仍在此页。"; }
    else { checksRemaining = 720; failures = 0; poll(); }
  });
  // Preserve a failed private declaration before the shared text-adoption handler runs.
  document.addEventListener("click", event => {
    const button = event.target?.closest?.("[data-adopt-source][data-adopt-target]");
    if (!button) return;
    if (button.dataset.liveTravelReview === "true") {
      event.preventDefault(); event.stopImmediatePropagation();
      const plan = !closed && pending && workspace.contains(button) && travelReviewPlan(button, pending);
      if (!plan) {
        status.textContent = "没有改动原输入；请先核对新情况和其他已选内容，再填写前往请求。";
        return;
      }
      const originalText = plan.oldText.value;
      replaceWorkspace(pending, true);
      plan.newText.value = originalText;
      keepActionPrivate(plan.newText, true);
      plan.fresh.click();
      return;
    }
    const source = document.getElementById(button.dataset.adoptSource);
    const target = document.getElementById(button.dataset.adoptTarget);
    if (source instanceof HTMLTextAreaElement && target instanceof HTMLTextAreaElement && workspace.contains(target)) {
      keepActionPrivate(target, source.dataset.liveDraftPrivate === "true");
    }
  }, true);
  document.addEventListener("submit", event => {
    if (!(event.target instanceof HTMLFormElement) || !workspace.contains(event.target)) return;
    if (closed || (pending && !declarationStillOpen(event.target, pending))) {
      event.preventDefault(); event.stopImmediatePropagation();
      status.textContent = closed ? (closedMessage || "访问已失效，不能提交；请重新加入正确角色。") : "请先核对新情况并更新操作区；原输入不会自动提交。";
      controls.scrollIntoView({ block: "start" }); return;
    }
    closed = true; stopTimer(); request?.abort();
  }, true);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) { stopTimer(); request?.abort(); } else if (!paused && !closed) poll();
  });
  window.addEventListener("pagehide", () => { closed = true; stopTimer(); request?.abort(); });
  window.addEventListener("pageshow", event => {
    if (event.persisted) {
      closed = false; closedMessage = ""; paused = false; checksRemaining = 720; check.disabled = false; pause.disabled = false;
      if (rejoin) rejoin.hidden = true;
      poll();
    }
  });
  remember(); schedule();
})();
"""
