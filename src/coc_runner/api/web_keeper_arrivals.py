from __future__ import annotations

from html import escape
from typing import Any, Mapping
from urllib.parse import quote


def keeper_arrivals_payload(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """Read-only presentation of the existing turn inspector, not a second action queue."""
    turn = snapshot.get("player_turn_status") or {}
    names = {p["actor_id"]: p["display_name"] for p in snapshot.get("participants") or []}
    drafts = set(turn.get("pending_draft_source_ids") or [])
    checks = set(turn.get("pending_check_source_ids") or [])
    rolled = {r["structured_action"].get("source_player_action_id") for r in turn.get("rule_check_receipts") or []}
    actions = []
    for action in (turn.get("pending_actions") or [])[:20]:
        actor = action["actor_id"]
        scene = (snapshot.get("investigator_scenes") or {}).get(actor) or snapshot.get("current_scene") or {}
        scope = action["visibility_scope"]
        actions.append({
            "action_id": action["action_id"], "actor_name": names.get(actor, actor), "text": action["text"],
            "location": scene.get("title") or "地点待核对",
            "audience": "仅本人和 Keeper" if scope == "investigator_private" else "原在场分组" if scope == "shared_subset" else "全桌可见",
            "stage": "草稿待审" if action["action_id"] in drafts else "等待执行检定" if action["action_id"] in checks
            else "已检定，待裁定后果" if action["action_id"] in rolled else "待 Keeper 裁定",
        })
    return {
        "session_id": snapshot["session_id"], "keeper_id": snapshot["keeper_id"],
        "state_version": snapshot["state_version"], "read_only": True,
        "status": snapshot["status"], "actions": actions,
        "pending_count": len(turn.get("pending_actions") or []),
        "waiting_names": [names.get(actor, actor) for actor in turn.get("waiting_actor_ids") or []]
        if snapshot["status"] == "active" else [],
    }


def render_keeper_arrivals(snapshot: Mapping[str, Any]) -> str:
    data = keeper_arrivals_payload(snapshot)
    lifecycle_copy = {
        "planned": "本局尚未开始，不等待调查员声明。",
        "paused": "本局已暂停，不等待新声明；已有声明仍须 Keeper 裁定。",
        "completed": "本局已结束，不再接收或等待新声明。可查看结局、回顾或处理幕间事项。",
    }.get(data["status"], "正在接收调查员声明；不会刷新正在填写的裁定。")
    disabled = " disabled" if data["status"] == "completed" else ""
    waiting_copy = "尚待声明：" + ('、'.join(data['waiting_names']) or '无') if data["status"] == "active" else "当前阶段不等待新声明。"
    root = f'/app/sessions/{quote(data["session_id"], safe="")}/keeper'
    cards = ''.join(
        f'<article class="list-card"><h3>{escape(item["actor_name"])} · {escape(item["stage"])}</h3>'
        f'<p>{escape(item["location"])} · {escape(item["audience"])}</p>'
        f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(item["text"])}</p></article>'
        for item in data["actions"]
    ) or '<p class="empty">当前没有待裁定声明。</p>'
    return f'''<section id="keeper-arrivals" class="surface" data-session="{escape(data['session_id'], quote=True)}"
        data-keeper="{escape(data['keeper_id'], quote=True)}" data-version="{data['state_version']}" data-status="{escape(data['status'], quote=True)}">
      <h2>新行动接收区</h2>
      <p id="keeper-arrivals-status" role="status" aria-live="polite">{lifecycle_copy}</p>
      <p id="keeper-arrivals-count">待裁定声明：{data['pending_count']}</p>
      <p id="keeper-arrivals-waiting">{escape(waiting_copy)}</p>
      <div class="toolbar"><button type="button" class="button-button secondary" id="keeper-arrivals-check"{disabled}>检查新行动</button>
        <button type="button" class="button-button secondary" id="keeper-arrivals-pause"{disabled}>暂停接收</button>
        <a class="button-link secondary" id="keeper-arrivals-open" href="{root}#keeper-manual-narration"
          target="_blank" rel="noopener noreferrer">在新页核对并处理（保留本页输入）</a></div>
      <p class="helper">这里只接收消息，不更新本页表单版本、来源选择或确认勾选。桌面变化后，请在新页核对最新操作；原文字仍留在本页，可自行复制，不会自动填入或提交。</p>
      <div id="keeper-arrivals-items" class="card-list" style="max-height:26rem;overflow:auto">{cards}</div>
      <noscript>未启用脚本；刷新前请先保留未提交文字，或在新页打开最新主持台。</noscript>
    </section>'''


KEEPER_ARRIVALS_SCRIPT = r"""
(() => {
  const panel = document.getElementById("keeper-arrivals");
  if (!panel) return;
  const identity = { session: panel.dataset.session, keeper: panel.dataset.keeper };
  const base = "/app/sessions/" + encodeURIComponent(identity.session) + "/keeper";
  const endpoint = new URL(base + "/arrivals", location.href);
  if (endpoint.origin !== location.origin) return;
  const initialVersion = Number(panel.dataset.version);
  if (!Number.isSafeInteger(initialVersion) || initialVersion < 1) return;
  const status = document.getElementById("keeper-arrivals-status");
  const check = document.getElementById("keeper-arrivals-check");
  const pause = document.getElementById("keeper-arrivals-pause");
  const items = document.getElementById("keeper-arrivals-items");
  let version = initialVersion, stale = false, closed = false, paused = false, leaving = false;
  let sessionStatus = panel.dataset.status || "active";
  const lifecycleCopy = () => ({planned: "本局尚未开始，不等待调查员声明。",
    paused: "本局已暂停，不等待新声明；已有声明仍须 Keeper 裁定。",
    completed: "本局已结束，不再接收或等待新声明。可查看结局、回顾或处理幕间事项。"})[sessionStatus];
  const finished = () => sessionStatus === "completed";
  if (finished()) { check.disabled = true; pause.disabled = true; }
  let request = null, timer = null, failures = 0, remaining = 720;
  const fields = () => Array.from(document.querySelectorAll("main form input, main form textarea"))
    .filter(node => !node.disabled && !node.readOnly && !["hidden", "submit", "button", "file"].includes(node.type));
  const dirty = () => fields().some(node => ["checkbox", "radio"].includes(node.type)
    ? node.checked !== node.defaultChecked : node.value !== node.defaultValue);
  const stop = () => { clearTimeout(timer); timer = null; };
  function schedule() {
    stop();
    if (closed || paused || document.hidden || finished()) return;
    if (remaining <= 0) {
      paused = true; pause.textContent = "继续接收";
      status.textContent = "持续接收已暂停；可检查新行动或继续接收。本页未提交文字仍在。";
      return;
    }
    timer = setTimeout(poll, failures ? 15000 : 5000);
  }
  function render(data) {
    if (!Array.isArray(data.actions) || data.actions.length > 20 ||
        !Number.isSafeInteger(data.pending_count) || data.pending_count < data.actions.length ||
        !Array.isArray(data.waiting_names) || data.waiting_names.length > 4 ||
        data.waiting_names.some(name => typeof name !== "string" || name.length > 120) ||
        !["planned", "active", "paused", "completed"].includes(data.status)) throw new Error("invalid inbox");
    const cards = data.actions.map(item => {
      if (["action_id", "actor_name", "location", "audience", "stage", "text"].some(key =>
        typeof item[key] !== "string" || item[key].length > 4000)) throw new Error("invalid declaration");
      const card = document.createElement("article"); card.className = "list-card";
      const heading = document.createElement("h3"); heading.textContent = item.actor_name + " · " + item.stage;
      const caption = document.createElement("p"); caption.textContent = item.location + " · " + item.audience;
      const text = document.createElement("p"); text.textContent = item.text;
      text.style.whiteSpace = "pre-wrap"; text.style.overflowWrap = "anywhere";
      const link = document.createElement("a"); link.className = "button-link secondary";
      link.textContent = "在新页核对这条声明";
      link.href = base + (item.stage === "草稿待审" ? "#keeper-draft-review" : "#keeper-manual-narration");
      link.target = "_blank"; link.rel = "noopener noreferrer";
      card.append(heading, caption, text, link); return card;
    });
    if (!cards.length) { const empty = document.createElement("p"); empty.textContent = "当前没有待裁定声明。"; cards.push(empty); }
    items.replaceChildren(...cards);
    document.getElementById("keeper-arrivals-count").textContent = "待裁定声明：" + data.pending_count;
    sessionStatus = data.status;
    document.getElementById("keeper-arrivals-waiting").textContent = sessionStatus === "active"
      ? "尚待声明：" + (data.waiting_names.join("、") || "无") : "当前阶段不等待新声明。";
    if (finished()) { check.disabled = true; pause.disabled = true; }
  }
  async function poll() {
    stop();
    if (closed || request || document.hidden || finished() || remaining <= 0) { schedule(); return; }
    remaining -= 1;
    const controller = new AbortController(); request = controller;
    const timeout = setTimeout(() => controller.abort(), 8000);
    try {
      const url = new URL(endpoint); url.searchParams.set("since", String(version));
      const response = await fetch(url, {method: "GET", credentials: "same-origin", cache: "no-store",
        redirect: "error", headers: {Accept: "application/json"}, signal: controller.signal});
      if ([401, 403, 404].includes(response.status)) {
        closed = true; stale = true; check.disabled = true; pause.disabled = true;
        status.textContent = "主持人角色或会话已失效，已停止接收和提交。原输入仍在，请重新加入正确角色。"; return;
      }
      if (!response.ok || !response.headers.get("content-type")?.includes("application/json")) throw new Error("unavailable");
      const data = await response.json();
      if (closed || controller.signal.aborted) return;
      if (data.session_id !== identity.session || data.keeper_id !== identity.keeper || data.read_only !== true ||
          !Number.isSafeInteger(data.state_version) || data.state_version < version || typeof data.changed !== "boolean") throw new Error("invalid scope");
      if (data.changed) {
        render(data); version = data.state_version; stale = version !== initialVersion;
        status.textContent = stale
          ? "桌面有新进展；声明列表已更新，原输入和光标保留。本页操作仍是旧版本，请在新页核对后处理。"
          : "已接收当前声明；未提交、掷骰或批准任何内容。";
      } else if (data.state_version !== version) throw new Error("invalid revision");
      else status.textContent = paused ? "本次检查完成；自动接收仍暂停，原输入保留。"
        : stale ? "正在接收新行动；本页仍是旧版本，请在新页核对。原输入保留。"
        : "正在接收调查员声明，当前没有新行动。原输入保留。";
      if (lifecycleCopy()) status.textContent = lifecycleCopy() + (stale ? " 本页版本已过期，请在新页核对；原输入仍在。" : "");
      failures = 0;
    } catch (_) {
      if (!closed && !paused && !document.hidden) {
        failures += 1; status.textContent = "接收暂不可用；原输入仍在，不能据此判断调查员已经声明。可手动检查新行动。";
        if (failures >= 4) { paused = true; pause.textContent = "继续接收"; }
      }
    } finally { clearTimeout(timeout); if (request === controller) request = null; schedule(); }
  }
  check.addEventListener("click", () => { if (remaining <= 0) remaining = 720; poll(); });
  pause.addEventListener("click", () => {
    if (finished()) return;
    paused = !paused; pause.textContent = paused ? "继续接收" : "暂停接收";
    if (paused) { stop(); request?.abort(); status.textContent = "接收已暂停；原输入仍在本页。"; }
    else { remaining = 720; failures = 0; poll(); }
  });
  document.addEventListener("submit", event => {
    if (!(event.target instanceof HTMLFormElement) || event.target.method.toLowerCase() !== "post") return;
    if (stale || closed) {
      event.preventDefault(); event.stopImmediatePropagation();
      status.textContent = "未提交：本页已过期或角色已失效。请在新页核对最新事项；本页文字没有丢失。";
      panel.scrollIntoView({block: "start"}); return;
    }
    leaving = true;
    queueMicrotask(() => { if (event.defaultPrevented) leaving = false; });
  }, true);
  window.addEventListener("beforeunload", event => {
    if (!leaving && dirty()) { event.preventDefault(); event.returnValue = ""; }
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) { stop(); request?.abort(); } else if (!closed && !paused) poll();
  });
  window.addEventListener("pagehide", () => { closed = true; stop(); request?.abort(); });
  window.addEventListener("pageshow", event => {
    leaving = false;
    if (event.persisted && !finished()) { closed = false; paused = false; remaining = 720; check.disabled = false; pause.disabled = false; poll(); }
  });
  schedule();
})();
"""
