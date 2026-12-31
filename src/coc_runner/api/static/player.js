// The investigator's page: rolling dice, attaching clues to an action, and looking up old cases.
(() => {
  "use strict";
  const field = (form, name) => form?.elements.namedItem(name);

  // ---- a new roll tumbles before it settles. The result is already saved; this is only for show.
  document.addEventListener("coc:render", () => {
    const die = document.querySelector(".roll-result .die");
    if (!die) return;
    let seen = "";
    const roll = die.closest(".roll-result").dataset.rollId || location.pathname + location.search;
    const sides = Number(die.dataset.sides) || 100;
    try { seen = sessionStorage.getItem("coc-roll") || ""; sessionStorage.setItem("coc-roll", roll); } catch (_) {}
    if (seen === roll || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const face = die.firstChild, result = face.nodeValue, card = die.closest(".roll-result"), end = performance.now() + 900;
    card.classList.add("is-rolling");
    (function spin(now) {
      if (now < end && face.isConnected) {
        face.nodeValue = String(1 + Math.floor(Math.random() * sides));
        setTimeout(() => requestAnimationFrame(spin), 40 + 90 * (1 - (end - now) / 900));
      } else { face.nodeValue = result; card.classList.remove("is-rolling"); }
    })(performance.now());
  });

  // ---- extras chosen for an action stay in view.
  const showExtras = (event) => {
    const drawer = event.target.closest?.("details[data-action-extras]");
    if (drawer && (event.type === "invalid" || event.target.value)) drawer.open = true;
  };
  document.addEventListener("change", showExtras);
  document.addEventListener("invalid", showExtras, true);

  // ---- clues attached to an action.
  function compare(panel) {
    if (!panel) return;
    const primary = panel.querySelector('select[name="clue_id"]');
    const others = Array.from(panel.querySelectorAll("[data-compare-clue]"));
    const picked = [primary, ...others].filter((node) => node.value), keys = new Set(picked.map((node) => node.value));
    const recipient = panel.querySelector('[name="show_to_npc_id"]');
    const showing = recipient?.value, favor = field(primary.form, "favor_to_npc_id")?.value;
    const privacy = field(primary.form, "private_action");
    if (privacy instanceof HTMLInputElement) {
      // Clearing the recipient must never make the text public again by itself.
      if (showing || favor) privacy.checked = true;
      privacy.disabled = Boolean(showing || favor);
    }
    const audience = panel.querySelector("[data-reference-audience]");
    if (audience) audience.hidden = Boolean(showing || favor);
    const problem = showing && !primary.value ? "请先选要拿出来的线索。"
      : favor && primary.value && showing !== favor ? "线索要拿给你拜托的那个人看，或者不选线索。"
      : picked.length && !primary.value ? "请先选第一条线索。"
      : keys.size !== picked.length ? "选了重复的线索。" : "";
    primary.setCustomValidity(problem);
    const consent = panel.querySelector("[data-confirm-briefing]");
    if (consent) {
      const box = consent.querySelector("input"), needed = Boolean(showing && !problem && picked.length > 1);
      consent.hidden = box.disabled = !needed;
      box.required = needed;
      box.checked = false;
      if (needed) consent.querySelector("span").textContent = `把这 ${picked.length} 条线索一起拿给${recipient.selectedOptions[0].textContent}`;
    }
    const status = panel.querySelector("[data-comparison-status]");
    status.hidden = !problem && !picked.length;
    status.textContent = problem || (showing ? "只有你和主持人看得到。" : `已选 ${picked.length} 条线索。`);
    const preview = panel.querySelector("[data-comparison-preview]");
    preview.hidden = !keys.size;
    preview.replaceChildren(...Array.from(keys, (key) => {
      const option = Array.from(primary.options).find((item) => item.value === key);
      const card = document.createElement("article"), name = document.createElement("strong"), text = document.createElement("p");
      card.className = "list-card"; text.className = "clue-quote";
      name.textContent = option.textContent; text.textContent = option.dataset.quote;
      card.append(name, text);
      return card;
    }));
  }
  const panelIn = (form) => form?.querySelector("[data-clue-comparison]");
  document.addEventListener("change", (event) => {
    if (event.target.nodeName !== "SELECT") return;
    if (event.target.name === "favor_to_npc_id") compare(panelIn(event.target.form));
    else compare(event.target.closest("[data-clue-comparison]"));
  });
  document.addEventListener("reset", (event) => queueMicrotask(() => compare(panelIn(event.target))));
  document.addEventListener("coc:render", () => compare(document.querySelector("[data-clue-comparison]")));

  // ---- speaking to one person keeps the action between the player and the Keeper.
  document.addEventListener("change", (event) => {
    if (!["pledge_to_npc_id", "favor_to_npc_id"].includes(event.target.name) || !event.target.value) return;
    const privacy = field(event.target.form, "private_action");
    if (privacy) privacy.checked = true;
  });
  document.addEventListener("click", (event) => {
    const button = event.target.closest?.("[data-address-reference]");
    if (!button) return;
    const form = button.form, status = button.closest("[data-private-addresses]").querySelector('[role="status"]');
    const talk = field(form, "npc_conversation_record_id"), privacy = field(form, "private_action"), text = field(form, "action_text");
    if (!talk || !privacy || !text || privacy.disabled || text.disabled ||
        Array.from(form.querySelectorAll("select")).some((node) => node.value)) {
      status.textContent = "你已经选了别的内容，请先清掉再点。";
      return;
    }
    talk.value = button.dataset.addressReference;
    if (!talk.value) return;
    privacy.checked = true;
    for (const node of [talk, privacy]) node.dispatchEvent(new Event("change", { bubbles: true }));
    text.focus();
    status.textContent = "选好了。写下你要说的话再交。";
  });

  // ---- looking through clues from earlier cases.
  const searches = new WeakMap();
  const add = (parent, tag, text, className = "") => {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    parent.append(node);
    return node;
  };
  const button = (parent, text, run) => {
    const node = add(parent, "button", text, "button-button secondary");
    node.type = "button";
    node.addEventListener("click", () => run(node));
    return node;
  };
  const load = async (picker, params) => {
    const url = new URL(picker.dataset.url, location.href);
    Object.entries({ picker: "1", ...params }).forEach(([name, value]) => url.searchParams.set(name, value));
    const response = await fetch(url, { credentials: "same-origin", cache: "no-store", headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error(String(response.status));
    return response.json();
  };
  function use(picker, row) {
    const choice = field(picker.closest("form"), "archived_clue_key");
    if (!(choice instanceof HTMLSelectElement) || choice.disabled) return;
    if (!Array.from(choice.options).some((option) => option.value === row.key)) {
      choice.add(new Option(`${row.case} · ${row.title} · ${row.status}`, row.key));
    }
    choice.value = row.key;
    choice.dispatchEvent(new Event("change", { bubbles: true }));
    picker.querySelector("[data-archive-status]").textContent = `已选：${row.title}。`;
    choice.focus();
  }
  async function search(picker, query, page) {
    const ticket = { query, page };
    searches.set(picker, ticket);
    const part = (name) => picker.querySelector(`[data-archive-${name}]`);
    part("status").textContent = "正在找……";
    try {
      const found = await load(picker, { search_handouts: "1", q: query, page: String(page) });
      if (searches.get(picker) !== ticket) return;
      ticket.page = found.page;
      part("results").replaceChildren();
      for (const row of found.items) {
        const card = add(part("results"), "article", "", "list-card");
        add(card, "h5", row.title);
        add(card, "p", `${row.case} · ${row.status}`, "helper");
        const more = add(card, "details", "");
        add(more, "summary", row.summary_only ? "看摘要" : row.excerpt ? "看节选" : "看原文");
        add(more, "blockquote", row.text, "clue-quote");
        const actions = add(card, "div", "", "toolbar");
        button(actions, "用这条线索", () => use(picker, row));
        if (row.handout_available) button(actions, "看手稿", async (node) => {
          try {
            const handout = await load(picker, { handout_key: row.key });
            node.replaceWith(Object.assign(document.createElement("blockquote"), { className: "clue-quote", textContent: handout.text }));
          } catch (_) { node.textContent = "手稿打不开，再试一次"; }
        });
      }
      part("status").textContent = found.total ? `${found.total} 份线索 · 第 ${found.page} / ${found.pages} 页` : "没有找到。";
      part("prev").hidden = found.page <= 1;
      part("next").hidden = found.page >= found.pages;
    } catch (_) {
      if (searches.get(picker) === ticket) part("status").textContent = "暂时打不开旧档案，等一下再试。";
    }
  }
  document.addEventListener("click", (event) => {
    const target = event.target.closest?.("[data-archive-load], [data-archive-prev], [data-archive-next]");
    const picker = target?.closest("[data-archived-clue-picker]");
    if (!picker) return;
    const last = searches.get(picker);
    if ("archiveLoad" in target.dataset || !last) search(picker, picker.querySelector("[data-archive-query]").value, 1);
    else search(picker, last.query, last.page + ("archiveNext" in target.dataset ? 1 : -1));
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.isComposing || !event.target.matches?.("[data-archive-query]")) return;
    event.preventDefault();
    search(event.target.closest("[data-archived-clue-picker]"), event.target.value, 1);
  });
})();
