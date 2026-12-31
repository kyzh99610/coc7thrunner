// Shared page furniture: tabs, local times, and buttons that copy a suggestion into a form.
(() => {
  "use strict";
  // ---- tabs: one [data-tab-panel] at a time inside each [data-tabs] group.
  // A link or address that points inside a panel opens that panel.
  const chosen = new Map();
  const remember = (key, value) => { try { sessionStorage.setItem(key, value); } catch (_) {} };
  const recall = (key) => { try { return sessionStorage.getItem(key) || ""; } catch (_) { return ""; } };
  // Beside a wide desk the first panel always shows, and the tabs only turn the pages of the binder.
  const wide = matchMedia("(min-width: 1160px)");
  const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const panelsOf = (group) => Array.from(group.querySelectorAll("[data-tab-panel]"))
    .filter((panel) => panel.closest("[data-tabs]") === group);
  function apply() {
    document.querySelectorAll("[data-tabs]").forEach((group) => {
      const now = group.dataset.desk, spread = Boolean(now) && wide.matches;
      const panels = panelsOf(group), names = panels.map((panel) => panel.dataset.tabPanel).filter((name) => !spread || name !== now);
      if (!names.length) return;
      const key = `coc-tab:${location.pathname}:${group.id}`;
      const current = [chosen.get(group.id), "tabFresh" in group.dataset ? "" : recall(key), spread ? "" : now, group.dataset.tabDefault, names[0]].find((name) => names.includes(name));
      group.toggleAttribute("data-wide", spread);
      group.toggleAttribute("data-at-now", current === now);
      chosen.set(group.id, current);
      remember(key, current);
      panels.forEach((panel) => { panel.hidden = panel.dataset.tabPanel !== current && !(spread && panel.dataset.tabPanel === now); });
      group.querySelectorAll("[data-tab-link]").forEach((link) => {
        const on = link.dataset.tabLink === current, bar = link.parentElement;
        const moved = on && link.getAttribute("aria-current") !== "true";
        link.setAttribute("aria-current", String(on));
        // On a phone the bar scrolls sideways; keep the open tab in sight.
        if (moved && bar.scrollWidth > bar.clientWidth) {
          bar.scrollLeft = link.offsetLeft - bar.offsetLeft - (bar.clientWidth - link.offsetWidth) / 2;
        }
      });
    });
  }
  // Links into a panel must land below the bar, however many lines it takes.
  function clearTheBar() {
    const bar = document.querySelector(".tab-bar"), side = document.querySelector(".sidebar");
    if (!bar) return;
    const top = bar.closest("[data-desk]") ? (side && side.offsetWidth === innerWidth ? side.offsetHeight : 0)
      : (parseFloat(getComputedStyle(bar).top) || 0) + bar.offsetHeight;
    document.documentElement.style.scrollPaddingTop = `${top + 12}px`;
  }
  window.addEventListener("resize", clearTheBar);
  wide.addEventListener("change", () => { apply(); clearTheBar(); });
  function reveal(target) {
    if (!target) return false;
    document.dispatchEvent(new CustomEvent("coc:reveal", { detail: target }));
    let found = false;
    for (let panel = target.closest("[data-tab-panel]"); panel; panel = panel.parentElement?.closest("[data-tab-panel]")) {
      const group = panel.closest("[data-tabs]");
      if (group) { chosen.set(group.id, panel.dataset.tabPanel); found = true; }
    }
    apply();
    for (let node = target; node; node = node.parentElement) if (node instanceof HTMLDetailsElement) node.open = true;
    return found;
  }
  const byHash = (hash) => {
    let id = hash.slice(1);
    try { id = decodeURIComponent(id); } catch (_) {}
    return id ? document.getElementById(id) : null;
  };
  // The first thing inside a drawer is reached by its title, so the title stays in view.
  const landing = (target) =>
    target.parentElement?.matches(".keeper-tool-body") && !target.previousElementSibling ? target.closest("details") : target;
  /** Scroll to something that is showing. Inside the binder only the binder moves. */
  function bring(target, { smooth = true } = {}) {
    const spot = landing(target), sheet = wide.matches ? spot.closest(".desk-pages") : null;
    const behavior = smooth && !calm() ? "smooth" : "auto";
    if (sheet) sheet.scrollTo({ top: sheet.scrollTop + spot.getBoundingClientRect().top - sheet.getBoundingClientRect().top - 12, behavior });
    else spot.scrollIntoView({ block: "start", behavior });
  }
  function fromAddress() {
    const target = byHash(location.hash);
    apply();
    clearTheBar();
    if (target) { reveal(target); bring(target, { smooth: false }); }
  }
  document.addEventListener("click", (event) => {
    const link = event.target.closest?.('a[href*="#"]');
    if (!link || event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey || event.button) return;
    const url = new URL(link.href, location.href);
    if (url.pathname !== location.pathname || (url.search && url.search !== location.search)) return;
    if (link.dataset.tabLink) {
      event.preventDefault();
      const group = link.closest("[data-tabs]");
      chosen.set(group.id, link.dataset.tabLink);
      apply();
      history.replaceState(null, "", location.search + url.hash);
      if (group.dataset.desk) {
        // A new page starts at its top, but nothing jumps when its top is already in sight.
        const page = document.getElementById(link.dataset.tabLink), sheet = page.closest(".desk-pages");
        if (wide.matches) sheet.scrollTop = 0;
        else if (page.getBoundingClientRect().top < 0) page.scrollIntoView({ block: "start" });
      }
      return;
    }
    const target = byHash(url.hash);
    if (!target) return;
    event.preventDefault();
    reveal(target);
    history.replaceState(null, "", location.search + url.hash);
    bring(target);
    document.dispatchEvent(new CustomEvent("coc:arrive", { detail: { link, target } }));
    if (target.matches("input, textarea, select")) target.focus({ preventScroll: true });
  });
  document.addEventListener("keydown", (event) => {
    if (!event.target.dataset?.tabLink || !["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(event.key)) return;
    const links = Array.from(event.target.parentElement.querySelectorAll("[data-tab-link]")).filter((link) => link.offsetParent);
    const next = links[(links.indexOf(event.target) + (["ArrowRight", "ArrowDown"].includes(event.key) ? 1 : links.length - 1)) % links.length];
    event.preventDefault();
    next.click(); next.focus();
  });
  window.addEventListener("hashchange", fromAddress);
  window.CocTabs = { apply, reveal, bring };

  // ---- what is still missing: said in Chinese whatever language the browser speaks, and never inside a closed drawer.
  function missing(node) {
    const is = node.validity, number = node.type === "number";
    if (is.valueMissing) {
      if (node.type === "checkbox") return "这里要勾上才能继续。";
      return node.type === "radio" || node.tagName === "SELECT" ? "请选一项。" : node.type === "file" ? "请选一个文件。" : "这里还没填。";
    }
    if (is.badInput) return number ? "这里只能填数字。" : "这里没有填对。";
    if (is.rangeUnderflow) return `最少是 ${node.min}。`;
    if (is.rangeOverflow) return `最多是 ${node.max}。`;
    if (is.stepMismatch) return !node.step || Number.isInteger(Number(node.step)) ? "这里只能填整数。" : "这个数字填得太细了。";
    if (is.tooShort) return node.title || `至少 ${node.minLength} 个字，现在有 ${node.value.length} 个。`;
    if (is.tooLong) return `最多 ${node.maxLength} 个字，现在有 ${node.value.length} 个。`;
    return node.title || "这里没有填对。";
  }
  const spoken = new Set();
  let shown = false;
  document.addEventListener("invalid", (event) => {
    const node = event.target;
    if (!node.validity.customError) { node.setCustomValidity(missing(node)); spoken.add(node); }
    // The browser points at the first one; opening another tab for a later one would hide it.
    if (!shown) { shown = true; setTimeout(() => { shown = false; }); reveal(node); }
  }, true);
  const fixed = () => { spoken.forEach((node) => node.setCustomValidity("")); spoken.clear(); };
  document.addEventListener("input", fixed, true);
  document.addEventListener("change", fixed, true);

  // ---- times: saved in UTC, shown in the reader's own zone.
  window.CocTime = (root) => root.querySelectorAll("time[data-local]").forEach((node) => {
    const at = new Date(node.dateTime);
    delete node.dataset.local;
    if (!Number.isNaN(at.getTime())) {
      node.textContent = at.toLocaleString("zh-CN", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" });
    }
  });

  // ---- "write this into my action" buttons.
  document.addEventListener("click", (event) => {
    const button = event.target.closest?.("button[data-adopt-source][data-adopt-target]");
    if (!button) return;
    const { adoptSource, adoptTarget, adoptStatus, adoptStatusText, adoptMode, adoptTravelDestination: place } = button.dataset;
    const source = document.getElementById(adoptSource), target = document.getElementById(adoptTarget);
    if (!(source instanceof HTMLTextAreaElement) || !(target instanceof HTMLTextAreaElement)) return;
    const status = adoptStatus ? document.getElementById(adoptStatus) : null;
    const say = (text) => { if (status) status.textContent = text; };
    const field = (name) => target.form?.elements.namedItem(name);
    const secretly = Boolean(place) || button.dataset.adoptPrivateAction === "true";
    const privacy = secretly ? field("private_action") : null, travel = secretly ? field("travel_destination_scene_id") : null;
    if (secretly && (!privacy || privacy.disabled || (travel?.value && travel.value !== place))) {
      say("没有填进去。先看看“只让主持人知道”和已经选的地点。");
      return;
    }
    if (place) {
      const chosenAlready = Array.from(target.form.querySelectorAll("[data-compare-clue]")).some((node) => node.value) ||
        ["clue_id", "archived_clue_key", "npc_conversation_record_id", "show_to_npc_id", "pledge_to_npc_id", "favor_to_npc_id"]
          .some((name) => field(name)?.value);
      const open = Array.from(travel?.options || []).some((option) => option.value === place && !option.disabled);
      if (!travel || travel.disabled || !open || chosenAlready) {
        say("没有填进去。先清掉已经选的地点或线索。");
        return;
      }
    }
    let next = source.value;
    if (adoptMode === "append" && target.value) {
      next = target.value.includes(source.value) ? target.value : `${target.value}\n${source.value}`;
    }
    if (target.maxLength >= 0 && next.length > target.maxLength) {
      say("行动写得太长了，加不进去。先删掉一些。");
      target.focus();
      return;
    }
    target.value = next;
    if (place) { travel.value = place; travel.dispatchEvent(new Event("change", { bubbles: true })); }
    if (privacy) { privacy.checked = true; privacy.dispatchEvent(new Event("change", { bubbles: true })); }
    reveal(target);
    target.focus();
    target.setSelectionRange(target.value.length, target.value.length);
    target.dispatchEvent(new Event("input", { bubbles: true }));
    say(place ? "目的地填好了，点“交给主持人”才算数。" : adoptStatusText || "");
  });

  // ---- buttons that remove something ask once more, in place.
  document.addEventListener("click", (event) => {
    const button = event.target.closest?.("button[data-confirm]");
    if (!button || "sure" in button.dataset) return;
    event.preventDefault();
    const words = Array.from(button.childNodes);
    button.dataset.sure = "";
    button.textContent = button.dataset.confirm || "再点一次就删掉";
    setTimeout(() => { delete button.dataset.sure; button.replaceChildren(...words); }, 4000);
  });

  // ---- parts of a form that belong to one choice: data-when="field=value", "field=one|other" or "field!=value".
  const settle = () => {
    const parts = Array.from(document.querySelectorAll("[data-when]"));
    for (const part of parts) {
      const [, name, not, value] = part.dataset.when.match(/^(.+?)(!?)=(.*)$/);
      const field = part.closest("form")?.elements.namedItem(name);
      const chosen = field?.type === "checkbox" ? (field.checked ? field.value : "") : field?.value;
      part.hidden = Boolean(field) && value.split("|").includes(chosen) === Boolean(not);
    }
    for (const part of parts) {
      part.querySelectorAll("input, select, textarea").forEach((field) => { field.disabled = Boolean(field.closest("[data-when][hidden]")); });
    }
  };
  document.addEventListener("change", settle);
  document.addEventListener("coc:render", settle);

  document.addEventListener("coc:render", apply);
  document.addEventListener("DOMContentLoaded", () => { window.CocTime(document); fromAddress(); });
})();
