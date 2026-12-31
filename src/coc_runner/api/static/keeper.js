// The Keeper's desk: drawers that stay open, and form helpers that never overwrite written text.
(() => {
  "use strict";
  const field = (form, name) => form?.elements.namedItem(name);
  const say = (node, text) => { if (node) node.textContent = text; };
  const fill = (node, text) => { node.value = text; node.dispatchEvent(new Event("input", { bubbles: true })); node.focus(); };

  // ---- remember which drawers were open, by title, for the next visit in this tab.
  const slot = `coc-drawers:${location.pathname}`;
  const drawers = () => Array.from(document.querySelectorAll("details.keeper-tool"));
  const nameOf = (drawer) => drawer.querySelector("summary strong")?.textContent || "";
  document.addEventListener("DOMContentLoaded", () => {
    try {
      const open = JSON.parse(sessionStorage.getItem(slot) || "[]");
      drawers().forEach((drawer) => { if (open.includes(nameOf(drawer))) drawer.open = true; });
    } catch (_) {}
  });
  window.addEventListener("pagehide", () => {
    try { sessionStorage.setItem(slot, JSON.stringify(drawers().filter((drawer) => drawer.open).map(nameOf))); } catch (_) {}
  });

  // ---- the narration form: helpers act on the declarations ticked above the text.
  const narration = () => document.querySelector("#keeper-manual-narration form");
  function syncNarration() {
    const form = narration();
    if (!form) return;
    const picked = form.querySelectorAll('input[name^="resolve_player_action__"]:checked').length;
    form.querySelectorAll("[data-needs-one-declaration]").forEach((node) => { node.disabled = picked !== 1; });
    form.querySelectorAll("[data-needs-declaration]").forEach((node) => { node.disabled = picked === 0; });
    const scope = field(form, "visibility_scope")?.value;
    if (scope !== undefined) form.querySelectorAll("[data-for-scope]").forEach((node) => { node.hidden = node.dataset.forScope !== scope; });
  }
  function previewTrack(row) {
    const input = row.querySelector('input[type="number"]'), before = Number(row.dataset.trackBefore), delta = input.valueAsNumber;
    row.querySelector("output").textContent = !input.value ? ""
      : input.validity.valid && delta ? `${before} → ${before + delta}` : "请填范围内的整数，不改就留空。";
  }
  function syncOpponents() {
    document.querySelectorAll("[data-combat-opponent]").forEach((card) => {
      const joins = card.querySelector("[data-combat-opponent-choice]").checked;
      card.querySelectorAll("[data-combat-pair-distance]").forEach((input) => { input.disabled = !joins; input.required = joins; });
    });
  }
  function sync() {
    syncNarration();
    syncOpponents();
    document.querySelectorAll("[data-track-before]").forEach(previewTrack);
    document.querySelectorAll("[data-append-afterword]").forEach((node) => { node.hidden = false; });
  }
  document.addEventListener("coc:render", sync);
  document.addEventListener("change", (event) => {
    if (event.target.form === narration()) syncNarration();
    if (event.target.matches?.("[data-combat-opponent-choice]")) syncOpponents();
  });
  document.addEventListener("input", (event) => {
    const row = event.target.closest?.("[data-track-before]");
    if (!row || event.target.type !== "number") return;
    row.querySelector('input[type="checkbox"]').checked = false;
    previewTrack(row);
  });
  document.addEventListener("click", (event) => {
    const button = event.target.closest?.("[data-replaces-text]");
    if (button && field(button.form, "narration_text")?.value.trim() &&
        !confirm("你已经写了一些文字。另起一份草稿会清掉它们，继续吗？")) event.preventDefault();
  });

  // ---- reviewing a draft: put the original words back.
  document.addEventListener("click", (event) => {
    const form = event.target.closest?.(".keeper-review-form");
    if (!form) return;
    if (event.target.closest("[data-review-reset]")) {
      for (const name of ["editor_notes", "final_text"]) fill(field(form, name), field(form, name).defaultValue);
      say(form.querySelector("[data-review-status]"), "已恢复成草稿原文。");
    }
  });

  // ---- suggested words the Keeper may take over into a text box.
  document.addEventListener("click", (event) => {
    const afterword = event.target.closest?.("[data-append-afterword]");
    if (afterword) {
      const home = afterword.closest("[data-afterword-recipient]"), box = home.querySelector("textarea");
      const status = home.querySelector("[data-afterword-status]");
      const text = afterword.closest("[data-afterword-draft]").querySelector("[data-afterword-text]").textContent;
      const next = box.value ? `${box.value}\n${text}` : text;
      if (box.value.includes(text)) say(status, "这段已经在里面了。");
      else if (box.maxLength >= 0 && next.length > box.maxLength) say(status, "加上这段就太长了，先删掉一些。");
      else { fill(box, next); say(status, "加进去了，还没有发送。"); }
      return;
    }
    const reply = event.target.closest?.("[data-use-npc-reply]");
    if (reply) {
      const card = reply.closest("[data-briefing-hint]"), status = card.querySelector('[role="status"]'), answer = field(reply.form, "text");
      if (answer.value) { say(status, "已经写了回答，没有覆盖。"); answer.focus(); }
      else if (!field(reply.form, "clue_seen").checked) say(status, "这句话要他看过材料才说得出口。先选“看过了”，或者自己写。");
      else { fill(answer, card.querySelector("blockquote").textContent); say(status, "写进去了，还没有提交。"); }
    }
  });
})();
