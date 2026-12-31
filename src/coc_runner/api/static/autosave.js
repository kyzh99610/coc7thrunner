// Long forms that save themselves: form[data-autosave] posts its fields a moment after the last change.
// The server answers with the draft's id and revision, and the address becomes the draft's own.
(() => {
  "use strict";
  const form = () => document.querySelector("form[data-autosave]");
  const say = (text, tone = "") => {
    const node = document.getElementById("autosave-status");
    if (node) { node.textContent = text; node.dataset.tone = tone; }
  };
  const field = (name) => form().elements.namedItem(name);
  let dirty = false, timer = null, saving = null, stuck = false, passing = false, refused = false;

  async function send() {
    const target = form(), names = target.dataset;
    const answer = await fetch(names.autosave, {
      method: "POST", credentials: "same-origin", cache: "no-store", body: new URLSearchParams(new FormData(target)),
      headers: { Accept: "application/json", "X-CoC-Autosave": "1" },
    });
    const result = await answer.json().catch(() => ({}));
    if (!answer.ok) {
      stuck = answer.status === 409;
      throw new Error(result.message || "没存上，稍后会再试。");
    }
    field(names.autosaveId).value = result.id;
    field(names.autosaveRevision).value = result.revision;
    history.replaceState(null, "", names.autosaveHome + result.id + (names.autosaveQuery || "") + location.hash);
  }
  function save() {
    clearTimeout(timer); timer = null;
    if (saving) return saving.then(() => (dirty && !stuck ? save() : undefined));
    if (!form() || !dirty || stuck) return Promise.resolve();
    dirty = false;
    say("正在保存……");
    saving = send().then(() => {
      say(`${new Date().toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })} 自动保存了`);
    }, (error) => {
      dirty = true;
      say(error instanceof TypeError ? "没连上，稍后会再存。" : error.message, "bad");
      if (!stuck) later(10000);
    }).finally(() => { saving = null; });
    return saving;
  }
  function later(ms = 1500) { clearTimeout(timer); timer = setTimeout(save, ms); }
  function touch(event) {
    if (!form()?.contains(event.target)) return;
    dirty = true;
    if (!stuck) { say("还没保存"); later(); }
  }
  document.addEventListener("input", touch);
  document.addEventListener("change", touch);

  // A submit sends the whole form, so it must not race a save that is still on its way.
  document.addEventListener("submit", (event) => {
    const target = event.target;
    if (target !== form()) return;
    const button = event.submitter, action = button?.getAttribute("formaction") || "";
    const download = button?.hasAttribute("data-full-load");
    if (!passing && (saving || (download && dirty && !stuck))) {
      event.preventDefault();
      event.stopImmediatePropagation();
      save().finally(() => { passing = true; target.requestSubmit(button); passing = false; });
      return;
    }
    clearTimeout(timer); timer = null;
    const intent = button?.name === "intent" ? button.value : "";
    if (intent === "save" || /\/(save|copy|start|create)(#|$)/.test(action)) { refused = dirty; dirty = false; stuck = false; }
    else if (intent || /\/expand(#|$)/.test(action)) dirty = true;
  }, true);
  document.addEventListener("coc:render", () => {
    if (refused && document.querySelector("#main-content .detail-error")) dirty = true;
    refused = false;
    if (dirty && !stuck) later();
  });
  // Enter in a one-line box would press the first button on the page.
  document.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.ctrlKey && !event.metaKey && event.target.nodeName === "INPUT" && form()?.contains(event.target)) {
      event.preventDefault();
    }
  });
  document.addEventListener("click", (event) => {
    const link = event.target.closest?.("a[href]");
    if (!link || event.defaultPrevented || event.button || event.ctrlKey || event.metaKey || event.shiftKey || link.target || link.download) return;
    if (!form() || (!dirty && !saving) || stuck || new URL(link.href).pathname === location.pathname) return;
    event.preventDefault();
    save().finally(() => location.assign(link.href));
  });
  window.addEventListener("beforeunload", (event) => {
    if (form() && (dirty || saving)) event.preventDefault();
  });
})();
