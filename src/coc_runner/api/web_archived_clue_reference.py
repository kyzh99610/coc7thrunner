from __future__ import annotations

from collections.abc import Iterator
from html import escape
from typing import Any

from coc_runner.domain.archived_clue_reference import (
    ArchivedClueActionReference, archived_clue_source, archived_clue_reference_payload,
)
from coc_runner.domain.clue_action_reference import CLUE_STATUS_LABELS


ARCHIVED_CLUE_PICKER_PAGE_SIZE = 6


def _archived_documents(
    history: list[dict[str, Any]],
) -> Iterator[tuple[ArchivedClueActionReference, dict[str, Any]]]:
    for memory in reversed(history):
        for clue in memory.get("known_clues") or []:
            if (source := archived_clue_source(memory, clue)) is not None:
                yield source, clue


def archived_handout_text(history: list[dict[str, Any]], reference_key: str) -> str | None:
    matches = [clue.get("player_handout") for source, clue in _archived_documents(history)
               if source.reference_key == reference_key]
    if len(matches) == 1 and isinstance(matches[0], str) and matches[0].strip():
        return matches[0]
    return None


def archived_clue_picker_page(
    history: list[dict[str, Any]], query: str, page: int, *, reference_key: str | None = None,
    search_handouts: bool = False,
) -> dict[str, Any]:
    normalized = " ".join(query.split()).casefold() if reference_key is None else ""
    matches: dict[str, dict[str, Any]] = {}
    for source, clue in _archived_documents(history):
        key = source.reference_key
        if key in matches or (reference_key is not None and key != reference_key):
            continue
        original = clue.get("full_text")
        handout = clue.get("player_handout") if search_handouts else None
        has_handout = isinstance(handout, str) and bool(handout.strip())
        searchable = " ".join((source.source_scenario_title, source.title,
                               original if isinstance(original, str) and original.strip() else source.text,
                               handout if has_handout else ""))
        if normalized and normalized not in " ".join(searchable.split()).casefold():
            continue
        status = CLUE_STATUS_LABELS.get(source.status, "旧档案未记理解状态")
        matches[key] = {
            "key": key, "title": source.title, "case": source.source_scenario_title,
            "text": source.text, "status": status, "summary_only": source.summary_only, "excerpt": source.text_is_excerpt,
        }
        if has_handout:
            matches[key]["handout_available"] = True
    pages = max(1, (len(matches) + ARCHIVED_CLUE_PICKER_PAGE_SIZE - 1) // ARCHIVED_CLUE_PICKER_PAGE_SIZE)
    page = min(max(page, 1), pages)
    start = (page - 1) * ARCHIVED_CLUE_PICKER_PAGE_SIZE
    return {"items": list(matches.values())[start:start + ARCHIVED_CLUE_PICKER_PAGE_SIZE],
            "page": page, "pages": pages, "total": len(matches)}


def render_archived_clue_selector(
    history: list[dict[str, Any]], *, archive_href: str, selected_key: str | None = None,
) -> str:
    sources = {}
    for memory in history:
        for clue in memory.get("known_clues") or []:
            reference = archived_clue_source(memory, clue)
            if reference is not None:
                sources[reference.reference_key] = reference
    if not sources:
        return '<p class="helper">所选往期材料不在你的档案中；未选择或提交任何引用。</p>' if selected_key else ''
    recent = list(reversed(list(sources)))[0:24]
    if selected_key in sources and selected_key not in recent:
        recent.insert(0, selected_key)
    options = "".join(
        f'<option value="{key}"{" selected" if key == selected_key else ""}>'
        f'{escape(sources[key].source_scenario_title)} · {escape(sources[key].title)} · '
        f'{CLUE_STATUS_LABELS.get(sources[key].status, "旧档案未记理解状态")}</option>' for key in recent
    )
    return (
        '<label>这条行动是否依据旧案材料？（可选）'
        f'<select name="archived_clue_key" aria-label="引用往期线索"{" data-live-retain=\"true\"" if selected_key in sources else ""}>'
        f'<option value=""{" selected" if selected_key not in sources else ""}>不引用旧案材料</option>{options}</select></label>'
        + ('<p class="helper">所选往期材料不在你的档案中，请重新选择；未提交任何引用。</p>'
           if selected_key is not None and selected_key not in sources else '')
        + '<p class="helper">列出最近的 24 份及本次选择的材料。'
        '提交只保留旧案副本，不把它登记为本案线索；只向持有同一版本的同地点成员与 Keeper 展示。'
        '旧档案只有摘要或未记理解状态时，不会补读前案或推断已经核验。</p>'
        + f'<details class="list-card" data-archived-clue-picker data-url="{escape(archive_href, quote=True)}">'
        '<summary>在此页查找往期线索</summary>'
        '<p>查看你当时已知的材料。选材不会提交行动，也不会改变你的行动文字与可见范围。</p>'
        '<label>搜索往期线索<input type="search" maxlength="120" data-archive-query placeholder="线索、手稿原文或案件名"></label>'
        '<button type="button" class="button-button secondary" data-archive-load>查找线索</button>'
        '<p role="status" aria-live="polite" data-archive-status>输入关键词，或留空查看最近材料。</p>'
        '<div class="card-list" data-archive-results></div>'
        '<div class="toolbar"><button type="button" class="button-button ghost" data-archive-prev hidden>上一页</button> '
        '<button type="button" class="button-button ghost" data-archive-next hidden>下一页</button></div>'
        f'<p><a href="{escape(archive_href, quote=True)}" target="_blank" rel="noopener noreferrer">'
        '在新标签页打开整页档案</a></p></details>'
    )


def render_archived_clue_reference(structured_action: dict[str, Any]) -> str:
    payload = archived_clue_reference_payload(structured_action)
    if not payload:
        return ""
    reference = payload["archived_clue_reference"]
    status_label = CLUE_STATUS_LABELS.get(reference["status"], "旧档案未记录理解状态，不推断已经核验")
    return (
        '<details class="archived-clue-action-reference"><summary>引用往期线索（归档副本，不等同本案事实） · '
        f'{escape(reference["title"])}</summary><p class="helper">来自：{escape(reference["source_scenario_title"])} · '
        f'归档于 {escape(reference["archived_at"])} · {status_label}</p>'
        f'<blockquote style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(reference["text"])}</blockquote>'
        + ('<p class="helper">旧档案仅保存摘要；不是完整原文，不补写省略内容。</p>' if reference["summary_only"] else '')
        + ('<p class="helper">材料过长，此处是提交时归档原文的前段节选。</p>' if reference["text_is_excerpt"] else '')
        + '<p class="helper">保留声明提交时引用的归档版本；不会自动分享、揭示本案线索或裁定行动成功。</p></details>'
    )


ARCHIVED_CLUE_PICKER_SCRIPT = r"""
(() => {
  const states = new WeakMap();
  const pathFor = root => "/app/sessions/" + encodeURIComponent(root.dataset.session) +
    "/investigator/" + encodeURIComponent(root.dataset.viewer) + "/case-history";
  const authorizedPage = () => document.getElementById("investigator-live-rejoin")?.hidden !== false;
  function place(tag, text, parent) {
    const node = document.createElement(tag);
    node.textContent = text;
    parent.append(node);
    return node;
  }
  function select(picker, row) {
    if (!picker.isConnected || !authorizedPage()) return;
    const field = picker.closest("form")?.querySelector('select[name="archived_clue_key"]');
    if (!(field instanceof HTMLSelectElement) || field.disabled) return;
    if (!Array.from(field.options).some(option => option.value === row.key)) {
      field.add(new Option(row.case + " · " + row.title + " · " + row.status, row.key));
    }
    field.value = row.key;
    field.dispatchEvent(new Event("change", { bubbles: true }));
    picker.querySelector("[data-archive-status]").textContent = "已选：" + row.title + "。行动未提交。";
    field.focus();
  }
  function attachHandout(card, row, root, archiveUrl, state, current) {
    const button = place("button", "查看归档手稿", card);
    button.type = "button"; button.className = "button-button ghost";
    const status = place("p", "", card);
    status.setAttribute("role", "status");
    const text = place("blockquote", "", card);
    text.hidden = true; text.style.whiteSpace = "pre-wrap"; text.style.overflowWrap = "anywhere";
    text.setAttribute("data-archive-handout-text", "");
    const visible = () => current() && authorizedPage() && card.isConnected;
    button.addEventListener("click", async () => {
      if (!visible()) return;
      if (!text.hidden) {
        text.replaceChildren(); text.hidden = true;
        button.textContent = "查看归档手稿"; status.textContent = "";
        return;
      }
      const url = new URL(archiveUrl);
      url.searchParams.set("picker", "1");
      url.searchParams.set("handout_key", row.key);
      const request = new AbortController();
      const abort = () => request.abort();
      state.request.signal.addEventListener("abort", abort, { once: true });
      const timeout = setTimeout(abort, 8000);
      button.disabled = true; status.textContent = "正在读取你已获知的手稿…";
      try {
        const response = await fetch(url, { method: "GET", cache: "no-store", credentials: "same-origin",
          redirect: "error", headers: { Accept: "application/json" }, signal: request.signal });
        if (!visible()) return;
        if ([401, 403, 404].includes(response.status)) {
          status.textContent = "手稿已不可用，请重新核对角色与档案。行动未提交。"; return;
        }
        if (!response.ok || !response.headers.get("content-type")?.includes("application/json")) throw new Error();
        const data = await response.json();
        if (!visible()) return;
        if (data.session_id !== root.dataset.session || data.viewer_id !== root.dataset.viewer ||
            data.key !== row.key || typeof data.text !== "string" || data.text.length === 0) throw new Error();
        text.textContent = data.text; text.hidden = false;
        button.textContent = "收起归档手稿"; status.textContent = "手稿已展开。行动未提交。";
      } catch (_) {
        if (visible()) status.textContent = "暂时无法读取手稿；可重试。行动未提交。";
      } finally {
        clearTimeout(timeout);
        state.request.signal.removeEventListener("abort", abort);
        if (card.isConnected) button.disabled = false;
      }
    });
  }
  async function search(picker, page, query, referenceKey = null) {
    const root = picker.closest("#investigator-live-workspace");
    if (!root || !authorizedPage()) return;
    const url = new URL(picker.dataset.url, location.href);
    if (url.origin !== location.origin || url.pathname !== pathFor(root) || url.search || url.hash) return;
    const archiveUrl = url.href;
    states.get(picker)?.request?.abort();
    const request = new AbortController();
    const state = { request, page, query };
    states.set(picker, state);
    const results = picker.querySelector("[data-archive-results]");
    const status = picker.querySelector("[data-archive-status]");
    const previous = picker.querySelector("[data-archive-prev]");
    const next = picker.querySelector("[data-archive-next]");
    results.replaceChildren(); previous.hidden = true; next.hidden = true;
    status.textContent = "正在查找你自己的往期线索…";
    url.searchParams.set("picker", "1");
    url.searchParams.set("search_handouts", "1");
    url.searchParams.set("q", query);
    url.searchParams.set("page", String(page));
    if (referenceKey) url.searchParams.set("reference_key", referenceKey);
    const timeout = setTimeout(() => request.abort(), 8000);
    const current = () => picker.isConnected && states.get(picker) === state;
    try {
      const response = await fetch(url, { method: "GET", credentials: "same-origin", cache: "no-store",
        redirect: "error", headers: { Accept: "application/json" }, signal: request.signal });
      if (!current()) return;
      if ([401, 403, 404].includes(response.status) || !authorizedPage()) {
        status.textContent = "当前角色或案件不可用，请核对角色加入码。行动未提交。"; return;
      }
      if (!response.ok || !response.headers.get("content-type")?.includes("application/json")) throw new Error();
      const data = await response.json();
      if (!current() || !authorizedPage()) return;
      if (data.session_id !== root.dataset.session || data.viewer_id !== root.dataset.viewer ||
          !Array.isArray(data.items) || data.items.length > 6 || !Number.isSafeInteger(data.total) ||
          !Number.isSafeInteger(data.page) || !Number.isSafeInteger(data.pages)) throw new Error();
      state.page = data.page;
      for (const row of data.items) {
        if (!/^[a-f0-9]{64}$/.test(row.key) || typeof row.title !== "string" || typeof row.case !== "string" ||
            typeof row.text !== "string" || typeof row.status !== "string") throw new Error();
        const card = place("article", "", results); card.className = "list-card";
        place("h5", row.title, card);
        place("p", row.case + " · " + row.status, card);
        const details = place("details", "", card);
        place("summary", row.summary_only ? "查看归档摘要" : row.excerpt ? "查看原文节选" : "查看归档原文", details);
        const text = place("blockquote", row.text, details);
        text.style.whiteSpace = "pre-wrap"; text.style.overflowWrap = "anywhere";
        if (row.handout_available === true) attachHandout(card, row, root, archiveUrl, state, current);
        const button = place("button", "使用此线索：" + row.title, card);
        button.type = "button"; button.className = "button-button secondary";
        button.addEventListener("click", () => { if (current()) select(picker, row); });
      }
      status.textContent = referenceKey
        ? (data.total ? "已找到原选的版本；请核对后手动选回。" : "原选版本已不在你的档案中，请重新查找。")
        : (data.total ? data.total + " 份线索 · 第 " + data.page + " / " + data.pages + " 页" : "没有找到匹配的已知线索。");
      previous.hidden = data.page <= 1; next.hidden = data.page >= data.pages;
    } catch (_) {
      if (current()) {
        results.replaceChildren();
        status.textContent = "暂时无法读取档案；可重试。行动文字没有发送。";
      }
    } finally { clearTimeout(timeout); }
  }
  document.addEventListener("click", event => {
    const target = event.target.closest("[data-archive-load], [data-archive-prev], [data-archive-next]");
    const picker = target?.closest("[data-archived-clue-picker]");
    if (!picker) return;
    const state = states.get(picker);
    if (target.hasAttribute("data-archive-load")) search(picker, 1, picker.querySelector("[data-archive-query]").value);
    else if (state) search(picker, state.page + (target.hasAttribute("data-archive-next") ? 1 : -1), state.query);
  });
  document.addEventListener("keydown", event => {
    if (event.key !== "Enter" || event.isComposing || !event.target.matches("[data-archive-query]")) return;
    const picker = event.target.closest("[data-archived-clue-picker]");
    if (!picker) return;
    event.preventDefault();
    search(picker, 1, event.target.value);
  });
  document.addEventListener("investigator:review-archived-clue", event => {
    const picker = event.target;
    const key = event.detail?.key;
    if (!picker.matches("[data-archived-clue-picker]") || !/^[a-f0-9]{64}$/.test(key || "")) return;
    picker.open = true;
    picker.querySelector("[data-archive-query]").value = "";
    search(picker, 1, "", key);
    picker.querySelector("summary").focus();
  });
})();
"""
