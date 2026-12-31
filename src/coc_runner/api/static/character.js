// The character form: weapons are filled in cell by cell, and the summary follows what is typed.
// The server does all the counting. Without scripts the same form works through its buttons.
(() => {
  "use strict";
  const form = () => document.querySelector("form.character-form");
  const make = (tag, className = "", text = "") => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  };

  // ---- weapons and skills: one line of text per entry underneath, labelled boxes on top.
  function cells(box) {
    const mark = box.dataset.mark || "|", most = Number(box.dataset.most || 12), small = mark === "=";
    const columns = JSON.parse(box.dataset.cells), name = box.closest("label").firstChild.textContent.trim();
    const holder = make("div", "cells");
    holder.dataset.own = "";
    holder.setAttribute("role", "group");
    holder.setAttribute("aria-label", name);
    const rows = box.value.split("\n").filter((line) => line.trim()).map((line) => {
      const parts = line.split(small ? "=" : /[|｜]/).map((part) => part.trim());
      return columns.map((_, index) => parts[index] ?? "");
    });
    const write = () => {
      box.value = rows.filter((row) => row.some(Boolean)).map((row) => row.join(small ? "=" : " | ")).join("\n");
      box.dispatchEvent(new Event("input", { bubbles: true }));
    };
    function control(kind, value, hint) {
      if (kind === "yesno") {
        const node = make("select");
        node.append(new Option("不会", "否"), new Option("会", "是"));
        node.value = value === "是" ? "是" : "否";
        return node;
      }
      const node = make("input");
      node.type = kind === "number" ? "number" : "text";
      if (kind === "number") { node.min = 0; node.inputMode = "numeric"; }
      if (kind.endsWith("-skills")) { node.setAttribute("list", kind); node.autocomplete = "off"; }
      node.value = value;
      node.placeholder = hint;
      return node;
    }
    function draw(focus = -1) {
      holder.replaceChildren();
      rows.forEach((row, index) => {
        const line = make("div", small ? "cells-row small" : "cells-row");
        columns.forEach(([label, kind, hint], at) => {
          const wrap = make("label", "", small ? "" : label), node = control(kind, row[at], hint);
          if (small) node.setAttribute("aria-label", label);
          if (kind === "yesno") row[at] = node.value;
          node.addEventListener(node.nodeName === "SELECT" ? "change" : "input", (event) => {
            event.stopPropagation();
            row[at] = node.value.replaceAll(mark, "／").trim();
            write();
          });
          wrap.append(node);
          line.append(wrap);
        });
        const gone = make("button", "button-button ghost", small ? "×" : "不带了");
        if (small) gone.setAttribute("aria-label", "去掉这一项");
        gone.type = "button";
        gone.addEventListener("click", () => { rows.splice(index, 1); write(); draw(); });
        line.append(gone);
        holder.append(line);
      });
      const add = make("button", "button-button secondary", box.dataset.add);
      add.type = "button";
      add.addEventListener("click", () => {
        rows.push(columns.map(([label, kind]) => (kind !== "yesno" ? "" : columns.length > 5 ? "是" : "否")));
        draw(rows.length - 1);
      });
      if (rows.length < most) {
        const known = JSON.parse(box.dataset.common || "[]").map((line) => line.split("|").map((part) => part.trim()));
        if (known.length) {
          const pick = make("select"), line = make("label", "cells-common");
          pick.setAttribute("aria-label", "加一件常见的");
          pick.append(new Option("＋ 从常见的里挑", ""), ...known.map((row, index) => new Option(`${row[0]}（${row[3]}）`, index)));
          pick.addEventListener("change", (event) => {
            event.stopPropagation();
            if (pick.value === "") return;
            rows.push([...known[pick.value]]);
            write();
            draw();
          });
          line.append(pick);
          holder.append(line);
        }
        holder.append(add);
      }
      if (focus >= 0) holder.querySelectorAll(".cells-row")[focus]?.querySelector("input")?.focus();
    }
    draw();
    return holder;
  }
  function build() {
    document.querySelectorAll(".cells[data-own]").forEach((node) => node.remove());
    document.querySelectorAll("[data-cells]").forEach((box) => {
      box.hidden = true;
      box.closest("label").after(cells(box));
    });
  }

  // ---- the summary, the points left and the age losses come back from the server.
  let timer = null, run = 0, changed = false;
  async function recount() {
    const target = form();
    if (!target) return;
    const mine = ++run, body = new URLSearchParams(new FormData(target));
    body.set("intent", "recount");
    let page;
    try {
      const answer = await fetch(target.dataset.recount, { method: "POST", credentials: "same-origin", cache: "no-store", body });
      page = new DOMParser().parseFromString(await answer.text(), "text/html");
    } catch (_) { return; }
    if (mine !== run || target !== form()) return;
    target.querySelectorAll("[data-live]").forEach((box) => {
      const fresh = page.querySelector(`[data-live="${box.dataset.live}"]`);
      if (fresh && !box.contains(document.activeElement) && fresh.innerHTML !== box.innerHTML) box.replaceChildren(...fresh.childNodes);
    });
    target.querySelectorAll("[data-fill]").forEach((box) => {
      const fresh = page.querySelector(`[name="${box.name}"]`);
      if (fresh && box !== document.activeElement && (!box.value || fresh.dataset.fill === "always")) box.value = fresh.value;
    });
  }
  function touch(event) {
    if (!form()?.contains(event.target)) return;
    changed = true;
    clearTimeout(timer);
    timer = setTimeout(recount, 350);
  }
  document.addEventListener("input", touch);
  document.addEventListener("change", touch);
  // A press sends the whole form: an answer that is still on its way would be about the page before it.
  document.addEventListener("submit", (event) => {
    if (event.target !== form()) return;
    clearTimeout(timer); run += 1;
    if (event.submitter?.value === "save") changed = false;
  }, true);
  // Enter in a one-line box would press the first button of the form.
  document.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.ctrlKey && !event.metaKey && event.target.nodeName === "INPUT" && form()?.contains(event.target)) {
      event.preventDefault();
    }
  });
  // A new card saves itself. Changes to a finished card do not, so say so before they are lost.
  window.addEventListener("beforeunload", (event) => {
    if (changed && form() && !form().dataset.autosave) event.preventDefault();
  });
  document.addEventListener("coc:render", build);
})();
