// The live table: pages update in place, and nothing a person is typing is ever lost.
//
//   submit    -> POST in the background, then patch the page with the fresh one
//   watch     -> one waiting request per visible tab; the page patches itself when the table moves
//   patch     -> keeps focus, scroll, open drawers and unsent text; everything else follows the server
//   drafts    -> unsent text is kept in this browser until it is submitted
//
// Without scripts every form still works as an ordinary page load.
(() => {
  "use strict";
  const main = () => document.getElementById("main-content");
  const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
  const parse = (html) => new DOMParser().parseFromString(html, "text/html");

  // ---------------------------------------------------------------- messages
  const make = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  };
  function tray() {
    let node = document.getElementById("toasts");
    if (!node) {
      node = make("div", "toasts");
      node.id = "toasts";
      node.setAttribute("role", "status");
      node.setAttribute("aria-live", "polite");
      document.body.append(node);
    }
    return node;
  }
  function toast(text, { tone = "", sticky = false, action = null } = {}) {
    if (!text) return null;
    const node = make("div", `toast ${tone}`.trim());
    node.append(make("p", "", text));
    const close = () => node.remove();
    if (action) {
      const button = make("button", "button-button secondary", action.label);
      button.type = "button";
      button.addEventListener("click", () => action.run(button));
      node.append(button);
    }
    const dismiss = make("button", "toast-close", "×");
    dismiss.type = "button";
    dismiss.setAttribute("aria-label", "关掉这条提示");
    dismiss.addEventListener("click", close);
    node.append(dismiss);
    tray().append(node);
    while (tray().children.length > 4) tray().firstElementChild.remove();
    if (!sticky) {
      let timer = setTimeout(close, 5000 + text.length * 60);
      node.addEventListener("pointerenter", () => clearTimeout(timer));
      node.addEventListener("pointerleave", () => { timer = setTimeout(close, 2500); });
    }
    return node;
  }

  // ---------------------------------------------------------------- fields
  // Hidden values that change as the table moves on. Every other hidden value says what a form is about.
  const MOVING = /version|token|expected|revision|fingerprint|_at$|round_number|request_id|_order$|workcopy_id/;
  const isPost = (form, button) => (button?.getAttribute("formmethod") || form.getAttribute("method") || "get").toLowerCase() === "post";
  const actionOf = (form, button) => new URL(button?.getAttribute("formaction") || form.getAttribute("action") || location.href, location.href);
  const formKey = (form) => [
    actionOf(form).pathname,
    ...Array.from(form.querySelectorAll('input[type="hidden"][name]'))
      .filter((node) => !MOVING.test(node.name)).map((node) => `${node.name}=${node.value}`),
  ].join("&");
  const isChoice = (node) => node.type === "checkbox" || node.type === "radio";
  const fieldKey = (key, node) => `${key}\n${node.name}${isChoice(node) ? `=${node.value}` : ""}`;
  const fillable = (node) => Boolean(node.name) && !node.readOnly &&
    !["hidden", "submit", "button", "reset", "file", "password", "fieldset"].includes(node.type);
  const firstChoice = (select) => {
    const options = Array.from(select.options);
    return (options.find((option) => option.defaultSelected) || options.find((option) => !option.disabled) || options[0])?.value ?? "";
  };
  const changed = (node) => isChoice(node) ? node.checked !== node.defaultChecked
    : node.nodeName === "SELECT" ? node.value !== firstChoice(node) : node.value !== node.defaultValue;
  // A tick that vouches for what is on screen does not survive the screen changing.
  const vouches = (node) => node.type === "checkbox" && /_confirmed$/.test(node.name);
  const mine = (node) => fillable(node) && changed(node) && !vouches(node);
  const forms = () => Array.from(main().querySelectorAll("form")).filter((form) => isPost(form));
  const written = (node) => node.nodeName === "TEXTAREA" || node.type === "text";
  /** Every field a person can fill in, as [key, node]. A key means the same thing before and after an update. */
  function* fields() {
    for (const form of forms()) {
      const key = formKey(form);
      for (const node of form.elements) if (fillable(node)) yield [fieldKey(key, node), node, key];
    }
  }

  /** The server now holds what was sent, so those fields are no longer unsent text. */
  function settle(form, sent) {
    for (const node of form.elements) {
      if (node.type === "file") node.value = "";
      if (!fillable(node)) continue;
      if (isChoice(node)) { if (node.checked === sent.getAll(node.name).includes(node.value)) node.defaultChecked = node.checked; }
      else if (node.value !== sent.get(node.name)) continue;
      else if (node.nodeName === "SELECT") Array.from(node.options).forEach((option) => { option.defaultSelected = option.selected; });
      else node.defaultValue = node.value;
    }
  }

  function capture() {
    const kept = new Map();
    for (const [key, node] of fields()) {
      if (mine(node)) kept.set(key, { node, value: node.value, checked: node.checked, text: written(node) });
    }
    return kept;
  }
  function putBack(kept) {
    if (!kept.size) return;
    const now = new Map(), stayed = new Set();
    for (const [key, node] of fields()) { now.set(key, node); stayed.add(node); }
    for (const [key, item] of kept) {
      const node = now.get(key);
      if (stayed.has(item.node)) continue;
      if (node) {
        if (isChoice(node)) node.checked = item.checked; else node.value = item.value;
      } else if (item.text && item.value.trim().length > 1) {
        toast(`这段字原来的地方不能填了：「${item.value.slice(0, 80)}${item.value.length > 80 ? "……" : ""}」`, {
          sticky: true, tone: "warn",
          action: { label: "复制全文", run: async (button) => {
            try { await navigator.clipboard.writeText(item.value); button.textContent = "已复制"; }
            catch (_) { button.replaceWith(Object.assign(make("textarea"), { value: item.value, readOnly: true, rows: 4 })); }
          } },
        });
      }
    }
  }

  // ---------------------------------------------------------------- patch
  const alike = (a, b) => {
    if (a.nodeName !== b.nodeName || (a.id || "") !== (b.id || "")) return false;
    if (a.nodeType !== 1) return true;
    if (a.nodeName === "FORM") return formKey(a) === formKey(b);
    if (["INPUT", "SELECT", "TEXTAREA"].includes(a.nodeName)) {
      return a.name === b.name && a.type === b.type && (!isChoice(a) || a.value === b.value);
    }
    // Plain list entries hold nothing worth keeping, so a different one is a new one.
    return !["LI", "ARTICLE", "TR"].includes(a.nodeName) || Boolean(a.querySelector("form, details"));
  };
  function patchChildren(from, to, fresh) {
    const free = new Set(Array.from(from.childNodes).filter((node) => !node.dataset || !("own" in node.dataset)));
    const next = Array.from(to.childNodes);
    const pairs = new Map();
    const claim = (test) => {
      for (const node of next) {
        if (pairs.has(node)) continue;
        for (const old of free) if (test(old, node)) { pairs.set(node, old); free.delete(old); break; }
      }
    };
    claim((old, node) => Boolean(node.id) && old.id === node.id && old.nodeName === node.nodeName);
    claim((old, node) => old.isEqualNode(node));
    claim(alike);
    free.forEach((node) => node.remove());
    let cursor = from.firstChild;
    const skipOwn = () => { while (cursor?.dataset && "own" in cursor.dataset) cursor = cursor.nextSibling; };
    for (const node of next) {
      skipOwn();
      const old = pairs.get(node);
      if (old) {
        if (old === cursor) cursor = cursor.nextSibling; else from.insertBefore(old, cursor);
        patch(old, node, fresh);
      } else {
        const added = document.importNode(node, true);
        from.insertBefore(added, cursor);
        if (added.nodeType === 1) fresh.push(added);
      }
    }
  }
  function patch(from, to, fresh) {
    if (from.nodeType !== 1) {
      if (from.nodeValue !== to.nodeValue) from.nodeValue = to.nodeValue;
      return;
    }
    if (from.isEqualNode(to) && !from.querySelector("input, textarea, select") && !("value" in from)) return;
    const isField = ["INPUT", "SELECT", "TEXTAREA"].includes(from.nodeName);
    const keep = isField && mine(from);
    const typed = keep ? from.value : null;
    for (const { name } of Array.from(from.attributes)) {
      if (!to.hasAttribute(name) && !(name === "open" && from.nodeName === "DETAILS")) from.removeAttribute(name);
    }
    for (const { name, value } of Array.from(to.attributes)) {
      if (from.getAttribute(name) !== value && !(name === "open" && from.nodeName === "DETAILS")) from.setAttribute(name, value);
    }
    if (from.nodeName === "INPUT") {
      if (!from.name) return;
      if (!keep && from.type !== "file") { if (isChoice(from)) from.checked = to.checked; else from.value = to.value; }
      return;
    }
    if (from.nodeName === "TEXTAREA") {
      if (from.defaultValue !== to.defaultValue) from.defaultValue = to.defaultValue;
      if (!keep) from.value = to.value; else if (from.value !== typed) from.value = typed;
      return;
    }
    if (from.hasAttribute("data-keep")) return;
    patchChildren(from, to, fresh);
    if (from.nodeName === "SELECT") {
      from.value = keep && Array.from(from.options).some((option) => option.value === typed && !option.disabled) ? typed : firstChoice(to);
    }
  }

  const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  function point(nodes) {
    if (calm()) return;
    for (const node of nodes) {
      if (!node.isConnected || !node.matches("li, article, section, .declaration, .notice-panel, .feedback-panel")) continue;
      node.animate([{ backgroundColor: "var(--fresh)" }, { backgroundColor: "transparent" }], { duration: 2200, easing: "ease-out" });
    }
  }
  const notices = (root) => Array.from(root.querySelectorAll("[data-flash]"), (node) => {
    node.remove();
    return node.textContent.trim();
  });
  const attention = () => { try { return JSON.parse(main().dataset.attention || "[]"); } catch (_) { return []; } };

  /** Bring the page to what the server just rendered. */
  function show(html, { mine: own = false } = {}) {
    const page = parse(html);
    const next = page.getElementById("main-content");
    if (!next) throw new Error("not a page");
    window.CocTime?.(next);
    const messages = notices(next);
    const known = new Set(attention().map(([id]) => id));
    const kept = capture();
    const focused = document.activeElement;
    const place = focused?.form && main().contains(focused) && focused.name
      ? { key: fieldKey(formKey(focused.form), focused), from: focused.selectionStart, to: focused.selectionEnd } : null;
    const fresh = [];
    patch(main(), next, fresh);
    const side = document.querySelector(".sidebar-body"), nextSide = page.querySelector(".sidebar-body");
    if (side && nextSide) patchChildren(side, nextSide, []);
    title.base = page.title;
    putBack(kept);
    drafts.restore({ quiet: true });
    if (place && document.activeElement !== focused) {
      for (const [key, node] of fields()) {
        if (key !== place.key) continue;
        node.focus({ preventScroll: true });
        if (place.from != null) try { node.setSelectionRange(place.from, place.to); } catch (_) {}
      }
    }
    document.dispatchEvent(new CustomEvent("coc:render", { detail: { fresh } }));
    // Someone else's update must not repeat what this page already said once.
    if (own) {
      tray().querySelectorAll(".news").forEach((node) => node.remove());  // Answered just now.
      messages.forEach((text) => toast(text, { tone: "success" }));
    }
    const news = attention().filter(([id]) => !known.has(id));
    if (!own) point(fresh);
    if (news.length) announce(news.map(([, text]) => text));
    title.paint();
  }

  // ---------------------------------------------------------------- getting someone's attention
  const setting = {
    get: (name, fallback) => { try { return localStorage.getItem(`coc-${name}`) ?? fallback; } catch (_) { return fallback; } },
    set: (name, value) => { try { localStorage.setItem(`coc-${name}`, value); } catch (_) {} },
  };
  const title = {
    base: document.title, waiting: false,
    paint() { document.title = (this.waiting ? "● " : "") + this.base; },
  };
  const away = () => document.hidden || !document.hasFocus();
  const back = () => { if (!away() && title.waiting) { title.waiting = false; title.paint(); } };
  window.addEventListener("focus", back);
  document.addEventListener("visibilitychange", back);
  let audio = null;
  function chime() {
    if (setting.get("sound", "on") !== "on") return;
    try {
      audio = audio || new AudioContext();
      [[660, 0], [880, 0.16]].forEach(([pitch, delay]) => {
        const tone = audio.createOscillator(), volume = audio.createGain(), start = audio.currentTime + delay;
        tone.frequency.value = pitch;
        volume.gain.setValueAtTime(0.0001, start);
        volume.gain.exponentialRampToValueAtTime(0.12, start + 0.02);
        volume.gain.exponentialRampToValueAtTime(0.0001, start + 0.7);
        tone.connect(volume).connect(audio.destination);
        tone.start(start); tone.stop(start + 0.75);
      });
    } catch (_) {}
  }
  function announce(texts) {
    const unsent = Array.from(capture().values()).some((item) => item.text && item.value.trim());
    toast(texts.slice(-3).join("；") + (unsent ? "。你写的字没动，看一眼再交。" : ""), { tone: "news" });
    if (away()) { title.waiting = true; chime(); }
  }

  // ---------------------------------------------------------------- loading and submitting
  const lost = (status) => [401, 403, 404].includes(status);
  let sending = null, turn = 0;
  async function refresh(url = location.pathname + location.search, options = {}) {
    const ticket = ++turn;
    const response = await fetch(url, { headers: { Accept: "text/html" }, credentials: "same-origin", cache: "no-store" });
    if (lost(response.status)) { leave(); return false; }
    if (!response.ok) throw new Error(String(response.status));
    const now = new URL(response.url || url, location.href);
    if (response.redirected && now.origin === location.origin && now.pathname !== location.pathname) {  // This page is over; go where it sends us.
      drafts.pause(); location.assign(now); return false;
    }
    const html = await response.text();
    if (ticket === turn) show(html, options);
    return true;
  }
  function goTo(id) {
    let target = null;
    try { target = id && document.getElementById(decodeURIComponent(id)); } catch (_) {}
    if (!target) return;
    window.CocTabs?.reveal(target);
    const box = target.getBoundingClientRect();
    if (box.bottom < 90 || box.top > innerHeight - 60) window.CocTabs?.bring(target);
  }
  /** A result nobody can see is no result: go to a die, repeat anything else as a message. True when the page is where it should be. */
  function showResult() {
    const result = main().querySelector("[data-result]");
    if (!result) return false;
    const box = result.getBoundingClientRect();
    if (box.bottom > 60 && box.top < innerHeight - 60) return true;  // In view already: going anywhere would hide it.
    if (result.matches(".roll-result")) {
      result.scrollIntoView({ block: "center", behavior: calm() ? "auto" : "smooth" });
      return true;
    }
    const heading = result.querySelector("h2")?.textContent || "";
    const lines = Array.from(result.querySelectorAll("li, p"), (node) => node.textContent.trim()).filter(Boolean);
    toast([heading, ...lines].join("\n"), { tone: "success", sticky: lines.length > 3 });
    return false;
  }
  const reasonIn = (html) => {
    const page = parse(html);
    const box = page.querySelector("#main-content .detail-error, #main-content [role=alert], .detail-error, [role=alert]") || page.querySelector("main, body");
    const parts = Array.from(box?.querySelectorAll("p, li") || [], (node) => node.textContent.trim()).filter(Boolean);
    return parts.slice(0, 3).join(" ") || box?.textContent.trim().slice(0, 200) || "没有成功，请再试一次。";
  };
  function explain(form, key, text) {
    const home = form && main().contains(form) ? form : forms().find((item) => formKey(item) === key);
    if (!home) { toast(text, { tone: "danger", sticky: true }); return; }
    home.querySelectorAll(":scope > .form-error").forEach((node) => node.remove());
    const note = make("p", "form-error", text);
    note.dataset.own = "";
    note.setAttribute("role", "alert");
    home.append(note);
    window.CocTabs?.reveal(note);
    note.scrollIntoView({ block: "nearest", behavior: calm() ? "auto" : "smooth" });
  }
  async function submit(form, button, again = false) {
    if (sending && !again) return;
    sending = form;
    turn += 1;
    const key = formKey(form), action = actionOf(form, button), live = Boolean(main().dataset.watch);
    const data = new FormData(form);
    if (button?.name) data.append(button.name, button.value);
    const files = (button?.getAttribute("formenctype") || form.enctype) === "multipart/form-data";
    form.querySelectorAll(":scope > .form-error").forEach((node) => node.remove());
    form.setAttribute("aria-busy", "true");
    button?.setAttribute("aria-busy", "true");
    try {
      let response;
      try {
        response = await fetch(action, {
          method: "POST", body: files ? data : new URLSearchParams(data), credentials: "same-origin", cache: "no-store",
          headers: { Accept: "text/html", "X-CoC-Table": "1" },
        });
      } catch (_) {
        explain(form, key, "没连上，不确定有没有交上。你写的字还在，连上后看一眼桌面再决定要不要重交。");
        return;
      }
      const place = response.headers.get("X-CoC-Location");
      if (place) {
        const target = new URL(place, action);
        drafts.forget(key);
        if (target.pathname !== location.pathname) { drafts.pause(); location.assign(target); return; }
        HTMLFormElement.prototype.reset.call(form);
        history.replaceState(null, "", target.pathname + target.search);
        try {
          await refresh(undefined, { mine: true });
          if (!showResult()) goTo(target.hash.slice(1));
        } catch (_) { toast("已经交上了，只是画面还没更新，稍等一下。", { tone: "warn" }); }
        return;
      }
      if (!/text\/html/.test(response.headers.get("content-type") || "")) throw new Error("unexpected answer");
      const html = await response.text();
      if (response.status === 403 && response.headers.get("X-CoC-Reason") === "local_web_capability_invalid" && !again) {
        // The page outlived its pass and nothing was done, so get a new pass and try once more.
        await refresh();
        const home = main().contains(form) ? form : forms().find((item) => formKey(item) === key);
        if (home) return await submit(home, button?.isConnected ? button : home.querySelector('button[type="submit"]'), true);
      }
      if (response.ok || "autosave" in form.dataset) settle(form, data);
      if (response.ok) {
        drafts.forget(key);
        show(html, { mine: true });
        if (action.hash) goTo(action.hash.slice(1)); else if (!("autosave" in form.dataset)) scrollTo({ top: 0 });
        return;
      }
      if (live) {
        await refresh(undefined, { mine: true }).catch(() => {});
        explain(form, key, reasonIn(html));
      } else {
        show(html, { mine: true });
        const alert = main().querySelector(".detail-error, [role=alert]");
        if (alert) { window.CocTabs?.reveal(alert); alert.scrollIntoView({ block: "center" }); }
        else explain(form, key, reasonIn(html));
      }
    } catch (_) {
      explain(form, key, "没有收到确认。请看一眼桌面上的最新情况，再决定要不要重交。");
    } finally {
      form.removeAttribute("aria-busy");
      button?.removeAttribute("aria-busy");
      if (sending === form) sending = null;
    }
  }
  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (event.defaultPrevented || !(form instanceof HTMLFormElement) || !main()?.contains(form)) return;
    if (!isPost(form, event.submitter) || form.hasAttribute("data-full-load") || event.submitter?.hasAttribute("data-full-load") || form.getAttribute("target")) return;
    if (actionOf(form, event.submitter).origin !== location.origin) return;
    event.preventDefault();
    submit(form, event.submitter);
  });

  // ---------------------------------------------------------------- watching the table
  let composing = false, watching = false, wake = () => {}, waiting = null, failures = 0;
  document.addEventListener("compositionstart", () => { composing = true; });
  document.addEventListener("compositionend", () => { composing = false; });
  const status = (state, text) => {
    const lamp = document.getElementById("table-link");
    if (lamp) { lamp.dataset.state = state; lamp.lastElementChild.textContent = text; }
    document.body.classList.toggle("is-offline", state === "off");
  };
  function leave() {
    watching = false;
    status("off", "已离座");
    if (document.getElementById("left-table")) return;
    const node = toast("你在这台设备上已经不是这个角色了。写的字还在，请重新加入。", { sticky: true, tone: "danger" });
    node.id = "left-table";
    const link = make("a", "button-link secondary", "重新加入");
    link.href = main().dataset.rejoin || "/app/sessions";
    node.insertBefore(link, node.lastElementChild);
  }
  const pause = (ms) => Promise.race([sleep(ms), new Promise((done) => { wake = done; })]);
  async function watch() {
    if (watching || !main()?.dataset.watch) return;
    watching = true;
    status("on", "实时更新中");
    while (watching) {
      try {
        const hidden = document.hidden;
        if (hidden) await pause(10000);
        waiting = new AbortController();
        const answer = await fetch(`${main().dataset.watch}?since=${main().dataset.version}&wait=${document.hidden ? 0 : 15}`, {
          headers: { Accept: "application/json" }, credentials: "same-origin", cache: "no-store", signal: waiting.signal });
        if (lost(answer.status)) { leave(); return; }
        if (!answer.ok) throw new Error(String(answer.status));
        const { version } = await answer.json();
        if (failures > 1) toast("又连上了。", { tone: "success" });
        failures = 0;
        status("on", "实时更新中");
        if (version === Number(main().dataset.version)) continue;
        while (composing || sending) await sleep(150);
        if (version !== Number(main().dataset.version)) await refresh();
        if (version !== Number(main()?.dataset.version)) await sleep(400);
      } catch (error) {
        if (error?.name === "AbortError") continue;
        failures += 1;
        if (failures === 2) status("off", "断开了，正在重连");
        await pause(Math.min(1000 * failures, 8000));
      }
    }
  }
  document.addEventListener("visibilitychange", () => { waiting?.abort(); wake(); });
  window.addEventListener("online", () => wake());
  window.addEventListener("pagehide", () => { watching = false; waiting?.abort(); wake(); });
  window.addEventListener("pageshow", (event) => { if (event.persisted) { refresh().catch(() => {}); watch(); } });

  // ---------------------------------------------------------------- drafts
  const drafts = (() => {
    const slot = () => `coc-draft:${location.pathname}`;
    const secret = /code|token|password|key/;
    const eligible = (node) => written(node) && fillable(node) && !secret.test(node.name) && node.form && isPost(node.form) && !node.closest("[data-no-draft]");
    const read = () => { try { return JSON.parse(localStorage.getItem(slot()) || "{}"); } catch (_) { return {}; } };
    const write = (entries) => {
      try {
        if (Object.keys(entries).length) localStorage.setItem(slot(), JSON.stringify(entries));
        else localStorage.removeItem(slot());
      } catch (_) {}
    };
    let timer = null, off = false;
    const save = () => {
      clearTimeout(timer); timer = null;
      if (off || !main()) return;
      const entries = read(), now = Date.now();
      for (const [key, node] of fields()) {
        if (!eligible(node)) continue;
        if (changed(node) && node.value.trim()) entries[key] = { text: node.value, at: now };
        else delete entries[key];
      }
      for (const [key, item] of Object.entries(entries)) if (now - item.at > 14 * 864e5) delete entries[key];
      write(entries);
    };
    const restore = ({ quiet = false } = {}) => {
      const entries = read();
      let last = null;
      for (const [key, node] of fields()) {
        const saved = eligible(node) && entries[key];
        if (!saved || changed(node) || saved.text === node.value) continue;
        node.value = saved.text;
        node.dispatchEvent(new Event("input", { bubbles: true }));
        last = node;
      }
      if (last && !quiet) toast("上次没交的字还在，已经放回来了。", {
        action: { label: "去看看", run: () => { window.CocTabs?.reveal(last); last.scrollIntoView({ block: "center" }); last.focus(); } },
      });
    };
    document.addEventListener("input", (event) => {
      if (!event.target.form) return;
      event.target.form.querySelectorAll(":scope > .form-error").forEach((node) => node.remove());
      if (!timer) timer = setTimeout(save, 400);
    });
    window.addEventListener("pagehide", save);
    return {
      restore,
      pause: () => { off = true; },
      forget: (key) => {
        clearTimeout(timer); timer = null;
        const entries = read();
        for (const name of Object.keys(entries)) if (name.startsWith(`${key}\n`)) delete entries[name];
        write(entries);
      },
    };
  })();

  // ---------------------------------------------------------------- keys and preferences
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || !(event.ctrlKey || event.metaKey) || event.isComposing) return;
    const form = event.target.closest?.("form");
    if (!form || !isPost(form)) return;
    const buttons = Array.from(form.elements).filter((node) => node.type === "submit" && !node.disabled && node.offsetParent);
    const button = buttons.find((node) => "primary" in node.dataset) || buttons[0];
    if (!button) return;
    event.preventDefault();
    HTMLFormElement.prototype.requestSubmit.call(form, button);
  });
  const levels = { simple: "简洁", full: "完整" };
  const themes = { auto: "跟随系统", light: "浅色", dark: "深色" };
  function preferences() {
    const theme = setting.get("theme", "auto"), sound = setting.get("sound", "on"), detail = setting.get("detail", "simple");
    document.documentElement.dataset.detail = detail in levels ? detail : "simple";
    document.querySelectorAll("[data-toggle-detail] b").forEach((node) => { node.textContent = levels[document.documentElement.dataset.detail]; });
    if (theme === "auto") delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = theme;
    document.querySelectorAll("[data-toggle-theme] b").forEach((node) => { node.textContent = themes[theme] || themes.auto; });
    document.querySelectorAll("[data-toggle-sound] b").forEach((node) => { node.textContent = sound === "on" ? "开" : "关"; });
  }
  document.addEventListener("click", (event) => {
    const theme = event.target.closest?.("[data-toggle-theme]"), sound = event.target.closest?.("[data-toggle-sound]");
    if (event.target.closest?.("[data-toggle-detail]")) {
      setting.set("detail", document.documentElement.dataset.detail === "full" ? "simple" : "full");
      preferences();
      document.dispatchEvent(new CustomEvent("coc:detail"));
      return;
    }
    if (theme) {
      const names = Object.keys(themes);
      setting.set("theme", names[(names.indexOf(setting.get("theme", "auto")) + 1) % names.length]);
    } else if (sound) {
      setting.set("sound", setting.get("sound", "on") === "on" ? "off" : "on");
      chime();
    } else return;
    preferences();
  });

  window.Coc = { refresh, toast };
  document.addEventListener("DOMContentLoaded", () => {
    if (!main()) return;
    preferences();
    notices(main()).forEach((text) => toast(text, { tone: "success" }));
    drafts.restore();
    document.dispatchEvent(new CustomEvent("coc:render", { detail: { fresh: [] } }));
    watch();
  });
})();
