// Shortcuts: the two levels of detail, finding a tool by name, words that go in with one tap, and forms that open filled in.
(() => {
  "use strict";
  const make = (tag, className, text) => Object.assign(document.createElement(tag), { className, textContent: text });
  const simple = () => document.documentElement.dataset.detail === "simple";

  // ---- the simple level hides what is rarely needed (.fuller). Each place says what else it has, and one tap shows it.
  const unfolded = new Set();
  const placeOf = (node) => node.closest("[id]")?.id || "page";
  const nameOf = (node) => node.dataset.name || node.querySelector("summary strong, .nav-label")?.textContent || "";
  function fold() {
    const groups = new Map();
    document.querySelectorAll(".fuller").forEach((node) => {
      const open = unfolded.has(placeOf(node.parentElement));
      node.classList.toggle("shown", open);
      if (!open) groups.set(node.parentElement, [...(groups.get(node.parentElement) || []), node]);
    });
    document.querySelectorAll(".show-fuller").forEach((button) => { if (!groups.has(button.parentElement)) button.remove(); });
    for (const [home, nodes] of groups) {
      let button = Array.from(home.children).find((node) => node.matches(".show-fuller"));
      if (!button) {
        button = make("button", "show-fuller", "");
        button.type = "button";
        button.dataset.own = "";
      }
      const names = nodes.map(nameOf).filter(Boolean);
      button.textContent = names.length ? `更多：${names.slice(0, 5).join("、")}${names.length > 5 ? "……" : ""}` : "更多选项";
      home.append(button);
    }
  }
  document.addEventListener("click", (event) => {
    const button = event.target.closest?.(".show-fuller");
    if (!button) return;
    const first = Array.from(button.parentElement.children).find((node) => node.matches(".fuller"));
    unfolded.add(placeOf(button.parentElement));
    fold();
    first?.querySelector("summary, a, input, select, button")?.focus({ preventScroll: true });
  });
  // A link, a refused form or the finder may lead to something hidden.
  const uncover = (target) => {
    let found = false;
    for (let node = target; node; node = node.parentElement) if (node.matches(".fuller")) { unfolded.add(placeOf(node.parentElement)); found = true; }
    if (found) fold();
  };
  document.addEventListener("coc:reveal", (event) => uncover(event.detail));

  // At the full level the extra choices of a form start open.
  const spread = () => { if (!simple()) document.querySelectorAll("details.action-extras").forEach((node) => { node.open = true; }); };

  // ---- a sentence, or the start of one, put into a text box.
  document.addEventListener("click", (event) => {
    const button = event.target.closest?.("button[data-put]");
    const box = button && document.getElementById(button.dataset.into);
    if (!box) return;
    const words = button.dataset.put, before = box.value.trimEnd();
    const next = before ? `${before}${/[。！？…，、：“]$/.test(before) ? "" : "，"}${words}` : words;
    if (box.maxLength >= 0 && next.length > box.maxLength) return;
    box.value = next;
    box.focus();
    const gap = next.indexOf("…", before.length);
    if (gap >= 0) box.setSelectionRange(gap, gap + next.slice(gap).match(/^…+/)[0].length); else box.setSelectionRange(next.length, next.length);
    box.dispatchEvent(new Event("input", { bubbles: true }));
  });

  // ---- a link that opens a form with something already chosen: data-fill='{"field": "value"}'.
  function fill(form, values) {
    for (const [name, value] of Object.entries(values)) {
      const field = form.elements.namedItem(name);
      const nodes = field instanceof RadioNodeList ? Array.from(field) : field ? [field] : [];
      for (const node of nodes) {
        if (node.disabled) continue;
        if (node.type === "checkbox") {
          const family = name.slice(0, name.includes("__") ? name.indexOf("__") + 2 : name.indexOf("_") + 1);
          if (family) for (const other of form.elements) if (other.type === "checkbox" && other.name.startsWith(family)) other.checked = other === node;
          node.checked = true;
        } else if (node.type === "radio") node.checked = node.value === value;
        else node.value = value;
        node.dispatchEvent(new Event("change", { bubbles: true }));
      }
    }
  }
  document.addEventListener("coc:arrive", ({ detail: { link, target } }) => {
    if (!link.dataset.fill) return;
    const form = target.matches("form") ? target : target.querySelector("form");
    if (!form) return;
    fill(form, JSON.parse(link.dataset.fill));
    const open = Array.from(form.elements).filter((node) => node.offsetParent && !node.disabled && node.matches("input:not([type=checkbox], [type=radio]), select, textarea"));
    (open.find((node) => node.required && !node.value) || open[0])?.focus({ preventScroll: true });
  });

  // ---- choosing somebody by touching them: a name in the turn order or a token on the map.
  document.addEventListener("click", (event) => {
    const mark = event.target.closest?.("[data-aim]");
    if (!mark || event.target.closest("a, button, input, select, summary")) return;
    const lists = Array.from(document.querySelectorAll("select[data-aims]"));
    for (const list of lists) {
      const option = Array.from(list.options).find((item) => item.value === mark.dataset.aim && !item.disabled);
      if (!option) continue;
      list.value = option.value;
      list.dispatchEvent(new Event("change", { bubbles: true }));
      if (!list.offsetParent) continue;
      list.animate?.([{ backgroundColor: "var(--fresh)" }, {}], { duration: 900 });
    }
  });

  // ---- finding a tool by typing part of its name.
  const finder = () => document.querySelector("[data-finder]");
  function tools() {
    const rows = [];
    document.querySelectorAll(".desk-pages [data-tab-panel]").forEach((page) => {
      const tab = document.querySelector(`[data-tab-link="${CSS.escape(page.dataset.tabPanel)}"] span`)?.textContent || "";
      page.querySelectorAll("details.keeper-tool, .surface > h2, .surface > .surface-header > h2, .keeper-tool-body h3, .keeper-entry > summary > strong").forEach((node) => {
        const drawer = node.matches("details"), name = (drawer ? node.querySelector("summary strong") : node).textContent.trim();
        const hint = drawer ? node.querySelector("summary .helper")?.textContent || "" : "";
        if (name && !rows.some((row) => row.name === name && row.tab === tab)) rows.push({ name, hint, tab, node });
      });
    });
    return rows;
  }
  function list(box) {
    const home = finder(), words = box.value.trim().toLowerCase();
    home.querySelector("ol")?.remove();
    if (document.activeElement !== box) return;
    const rows = tools().filter((row) => !words || `${row.name}${row.hint}${row.tab}`.toLowerCase().includes(words))
      .sort((a, b) => b.name.toLowerCase().includes(words) - a.name.toLowerCase().includes(words)).slice(0, 12);
    const menu = make("ol", "", "");
    menu.dataset.own = "";
    if (!rows.length) { const none = make("li", "", ""); none.append(make("p", "", "没有叫这个的工具。")); menu.append(none); }
    rows.forEach((row, index) => {
      const item = make("li", "", ""), link = make("a", index ? "" : "picked", "");
      link.href = "#";
      link.append(make("strong", "", row.name), make("span", "helper", row.hint), make("small", "", row.tab));
      link.addEventListener("mousedown", (event) => event.preventDefault());
      link.addEventListener("click", (event) => { event.preventDefault(); event.stopPropagation(); go(box, row.node); });
      item.append(link); menu.append(item);
    });
    home.append(menu);
  }
  function go(box, node) {
    box.value = "";
    box.blur();
    finder().querySelector("ol")?.remove();
    window.CocTabs.reveal(node);
    window.CocTabs.bring(node);
    const body = node.matches("details") ? node : node.closest(".keeper-entry, .surface, .keeper-tool-body");
    body?.querySelector(".keeper-tool-body :is(select, input:not([type=hidden]), textarea)")?.focus({ preventScroll: true });
  }
  for (const kind of ["focusin", "input"]) {
    document.addEventListener(kind, (event) => { if (event.target.matches?.("[data-finder] input")) list(event.target); });
  }
  document.addEventListener("focusout", (event) => { if (event.target.matches?.("[data-finder] input")) finder()?.querySelector("ol")?.remove(); });
  document.addEventListener("keydown", (event) => {
    const box = finder()?.querySelector("input");
    if (event.target === box && box) {
      const links = Array.from(finder().querySelectorAll("ol a")), at = links.findIndex((link) => link.matches(".picked"));
      if (event.key === "Enter" && !event.isComposing) { event.preventDefault(); links[Math.max(at, 0)]?.click(); }
      else if (event.key === "Escape") box.blur();
      else if (["ArrowDown", "ArrowUp"].includes(event.key) && links.length) {
        event.preventDefault();
        links[at]?.classList.remove("picked");
        const next = links[(at + (event.key === "ArrowDown" ? 1 : links.length - 1)) % links.length];
        next.classList.add("picked");
        next.scrollIntoView({ block: "nearest" });
      }
      return;
    }
    if (event.isComposing || event.altKey) return;
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k" && box?.offsetParent) { event.preventDefault(); box.focus(); box.select(); return; }
    // "/" goes to where one writes, unless one is writing already.
    if (event.key !== "/" || event.ctrlKey || event.metaKey || event.target.matches?.("input, textarea, select, [contenteditable]")) return;
    const say = document.querySelector("[data-say]");
    if (!say) return;
    event.preventDefault();
    window.CocTabs?.reveal(say);
    say.focus();
  });

  document.addEventListener("coc:render", () => { fold(); spread(); });
  document.addEventListener("coc:detail", () => { fold(); spread(); });
})();
