from __future__ import annotations

from html import escape
from typing import Any, Mapping
from urllib.parse import quote


def _arrival_groups(snapshot: Mapping[str, Any], actions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    turn = snapshot.get("player_turn_status") or {}
    waiting = set(turn.get("waiting_actor_ids") or []) if snapshot["status"] == "active" else set()
    attendance = snapshot.get("participant_attendance") or {}
    combat = snapshot.get("combat_context") or {}
    combatants: set[str] = set()
    if combat and combat.get("status", "active") == "active":
        combatants = set(combat.get("participant_actor_ids") or [])
        combatants.update(entry["actor_id"] for entry in combat.get("turn_order") or [])
    chase = snapshot.get("chase_context") or {}
    chasing: set[str] = set()
    if chase.get("status") in {"setup", "active", "awaiting_keeper_resolution"}:
        chasing = {p["actor_id"] for p in chase.get("pursuers") or [] if p.get("qualified", True)}
        if chase.get("quarry_id"):
            chasing.add(chase["quarry_id"])
        chasing.difference_update(chase.get("withdrawn_actor_ids") or [])
    participants = {p["actor_id"]: p for p in snapshot.get("participants") or []}
    pending = turn.get("pending_actions") or []
    shown = {action["action_id"] for action in actions}
    actor_ids = dict.fromkeys([*participants, *(action["actor_id"] for action in pending)])
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for actor in actor_ids:
        scene = (snapshot.get("investigator_scenes") or {}).get(actor) or snapshot.get("current_scene") or {}
        location = scene.get("title") or "地点待核对"
        key = (scene.get("scene_id") or "", location)
        group = groups.setdefault(key, {
            "location": location, "member_names": [], "waiting_names": [], "absent_names": [],
            "combat_names": [], "chase_names": [], "action_ids": [], "pending_count": 0,
        })
        name = participants.get(actor, {}).get("display_name") or actor
        group["member_names"].append(name)
        actor_attendance = attendance.get(actor) or {}
        if actor_attendance.get("status") == "absent":
            group["absent_names"].append(name)
            if actor_attendance.get("return_requested_at") and snapshot["status"] in {"active", "paused"}:
                group.setdefault("return_request_names", []).append(name)
        elif actor in waiting:
            group["waiting_names"].append(name)
        if actor in combatants:
            group["combat_names"].append(name)
        if actor in chasing:
            group["chase_names"].append(name)
        for action in pending:
            if action["actor_id"] == actor:
                group["pending_count"] += 1
                if action["action_id"] in shown:
                    group["action_ids"].append(action["action_id"])
    return list(groups.values())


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
        audience = {"investigator_private": "仅本人和 Keeper", "public": "全桌可见",
                    "kp_only": "仅 Keeper 可见", "hidden_clue": "隐藏信息", "system_internal": "内部信息",
                    "shared_clue": "共享线索范围"}.get(scope, "可见范围待核对")
        if scope == "shared_subset":
            witnesses = "、".join(names.get(witness, witness) for witness in action.get("visible_to") or [])
            audience = "原在场分组：" + (witnesses or "原接收人待核对")
        actions.append({
            "action_id": action["action_id"], "actor_name": names.get(actor, actor), "text": action["text"],
            "location": scene.get("title") or "地点待核对",
            "audience": audience,
            "stage": "草稿待审" if action["action_id"] in drafts else "等待执行检定" if action["action_id"] in checks
            else "已检定，待裁定后果" if action["action_id"] in rolled else "待 Keeper 裁定",
        })
    return {
        "session_id": snapshot["session_id"], "keeper_id": snapshot["keeper_id"],
        "state_version": snapshot["state_version"], "read_only": True,
        "status": snapshot["status"], "actions": actions,
        "pending_count": len(turn.get("pending_actions") or []),
        "groups": _arrival_groups(snapshot, actions),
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
    waiting_copy = "尚无普通声明：" + ('、'.join(data['waiting_names']) or '无') if data["status"] == "active" else "当前阶段不等待新声明。"
    root = f'/app/sessions/{quote(data["session_id"], safe="")}/keeper'
    cards = {item["action_id"]: (
        f'<article class="list-card"><h4>{escape(item["actor_name"])} · {escape(item["stage"])}</h4>'
        f'<p>{escape(item["location"])} · {escape(item["audience"])}</p>'
        f'<p style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(item["text"])}</p>'
        f'<a class="button-link secondary" href="{root}{"#keeper-draft-review" if item["stage"] == "草稿待审" else "#keeper-manual-narration"}" '
        'target="_blank" rel="noopener noreferrer">在新页核对这条声明</a></article>'
    ) for item in data["actions"]}
    groups = ''.join(
        f'<section class="list-card"><h3>{escape(group["location"])} · 待裁定 {group["pending_count"]} 条</h3>'
        f'<p>本组：{escape("、".join(group["member_names"]))}</p>'
        + ''.join(f'<p class="helper">{label}：{escape("、".join(group[key]))}</p>'
                  for key, label in (("waiting_names", "尚无普通声明"), ("absent_names", "暂时缺席"),
                                     ("return_request_names", "已报到，待恢复"), ("combat_names", "战斗参与"),
                                     ("chase_names", "追逐参与")) if group.get(key))
        + ''.join(cards[action_id] for action_id in group["action_ids"])
        + ('<p class="empty">本组当前没有待裁定声明。</p>' if not group["pending_count"] else '')
        + '</section>'
        for group in data["groups"]
    ) or '<p class="empty">当前没有待裁定声明。</p>'
    attendance_link = (
        f'<a class="button-link secondary" href="{root}#keeper-participant-attendance" '
        'target="_blank" rel="noopener noreferrer">在新页核对出席</a>'
        if data["status"] in {"active", "paused"} else ""
    )
    return f'''<section id="keeper-arrivals" class="surface" data-session="{escape(data['session_id'], quote=True)}"
        data-keeper="{escape(data['keeper_id'], quote=True)}" data-version="{data['state_version']}" data-status="{escape(data['status'], quote=True)}">
      <h2>新行动接收区</h2>
      <p id="keeper-arrivals-status" role="status" aria-live="polite">{lifecycle_copy}</p>
      <p id="keeper-arrivals-count">待裁定声明：{data['pending_count']}</p>
      <p id="keeper-arrivals-waiting">{escape(waiting_copy)}</p>
      <p class="helper">普通声明按地点分别接收，不要求全桌同时提交。战斗 / 追逐参与标记不是轮次待办；是否轮到行动、已经行动或仍需回应，请核对当前冲突指引与对应控件。</p>
      <div class="toolbar"><button type="button" class="button-button secondary" id="keeper-arrivals-check"{disabled}>检查新行动</button>
        <button type="button" class="button-button secondary" id="keeper-arrivals-pause"{disabled}>暂停接收</button>
        <a class="button-link secondary" id="keeper-arrivals-open" href="{root}#keeper-manual-narration"
          target="_blank" rel="noopener noreferrer">在新页核对并处理（保留本页输入）</a>{attendance_link}</div>
      <p class="helper">这里只接收消息，不更新本页表单版本、来源选择或确认勾选。桌面变化后，请在新页核对最新操作；原文字仍留在本页，可自行复制，不会自动填入或提交。</p>
      <div id="keeper-arrivals-items" class="card-list" style="max-height:26rem;overflow:auto">{groups}</div>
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
    const cards = new Map(data.actions.map(item => {
      if (["action_id", "actor_name", "location", "audience", "stage", "text"].some(key =>
        typeof item[key] !== "string" || item[key].length > 4000)) throw new Error("invalid declaration");
      const card = document.createElement("article"); card.className = "list-card";
      const heading = document.createElement("h4"); heading.textContent = item.actor_name + " · " + item.stage;
      const caption = document.createElement("p"); caption.textContent = item.location + " · " + item.audience;
      const text = document.createElement("p"); text.textContent = item.text;
      text.style.whiteSpace = "pre-wrap"; text.style.overflowWrap = "anywhere";
      const link = document.createElement("a"); link.className = "button-link secondary";
      link.textContent = "在新页核对这条声明";
      link.href = base + (item.stage === "草稿待审" ? "#keeper-draft-review" : "#keeper-manual-narration");
      link.target = "_blank"; link.rel = "noopener noreferrer";
      card.append(heading, caption, text, link); return [item.action_id, card];
    }));
    const seen = new Set(); let pendingCount = 0;
    if (cards.size !== data.actions.length || !Array.isArray(data.groups) || data.groups.length > 20) throw new Error("invalid groups");
    const groups = data.groups.map(group => {
      const returnNames = group.return_request_names ?? [];
      if (typeof group.location !== "string" || group.location.length > 4000 ||
          !Number.isSafeInteger(group.pending_count) || group.pending_count < 0 ||
          ["member_names", "waiting_names", "absent_names", "combat_names", "chase_names"].some(key =>
            !Array.isArray(group[key]) || group[key].length > 20 ||
            group[key].some(name => typeof name !== "string" || name.length > 120)) ||
          !Array.isArray(returnNames) || returnNames.length > 4 ||
          returnNames.some(name => typeof name !== "string" || name.length > 120 || !group.absent_names.includes(name)) ||
          !Array.isArray(group.action_ids) || group.action_ids.length > 20 ||
          group.pending_count < group.action_ids.length) throw new Error("invalid group");
      const section = document.createElement("section"); section.className = "list-card";
      const heading = document.createElement("h3"); heading.textContent = group.location + " · 待裁定 " + group.pending_count + " 条";
      const members = document.createElement("p"); members.textContent = "本组：" + group.member_names.join("、");
      section.append(heading, members);
      for (const [names, label] of [[group.waiting_names, "尚无普通声明"], [group.absent_names, "暂时缺席"],
          [returnNames, "已报到，待恢复"], [group.combat_names, "战斗参与"], [group.chase_names, "追逐参与"]]) {
        if (names.length) { const text = document.createElement("p"); text.className = "helper";
          text.textContent = label + "：" + names.join("、"); section.append(text); }
      }
      for (const id of group.action_ids) {
        if (!cards.has(id) || seen.has(id)) throw new Error("invalid action group");
        seen.add(id); section.append(cards.get(id));
      }
      if (!group.pending_count) { const empty = document.createElement("p");
        empty.textContent = "本组当前没有待裁定声明。"; section.append(empty); }
      pendingCount += group.pending_count;
      return section;
    });
    if (seen.size !== cards.size || pendingCount !== data.pending_count) throw new Error("incomplete groups");
    if (!groups.length) { const empty = document.createElement("p"); empty.textContent = "当前没有待裁定声明。"; groups.push(empty); }
    items.replaceChildren(...groups);
    document.getElementById("keeper-arrivals-count").textContent = "待裁定声明：" + data.pending_count;
    sessionStatus = data.status;
    document.getElementById("keeper-arrivals-waiting").textContent = sessionStatus === "active"
      ? "尚无普通声明：" + (data.waiting_names.join("、") || "无") : "当前阶段不等待新声明。";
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
    // A treatment field named "method" shadows HTMLFormElement.method.
    if (!(event.target instanceof HTMLFormElement) ||
        (event.target.getAttribute("method") || "get").toLowerCase() !== "post") return;
    const reviewing = event.target.matches?.(".keeper-review-form");
    const refreshing = reviewing && event.submitter?.name === "decision" && event.submitter.value === "refresh-copy";
    if (closed || (stale && !refreshing)) {
      event.preventDefault(); event.stopImmediatePropagation();
      status.textContent = "未提交：本页已过期或角色已失效。请在新页核对最新事项；本页文字没有丢失。";
      if (reviewing && !closed) {
        const tip = event.target.querySelector("[data-review-status]");
        if (tip) tip.textContent = "本页已过期。可选「保留文字并核对新桌面」，不会执行审稿。";
        event.target.querySelector('button[name="decision"][value="refresh-copy"]')?.focus();
        return;
      }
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
