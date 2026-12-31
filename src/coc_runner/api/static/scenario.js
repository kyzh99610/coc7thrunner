// The scenario editor: other entries are picked by title and small tables are filled in cell by cell.
// The plain text boxes underneath stay the real fields, so without scripts the form still works.
(() => {
  "use strict";
  const form = () => document.querySelector("form.scenario-form");
  const field = (name) => form().elements.namedItem(name);
  const keys = (kind) => (field(`${kind}_order`)?.value || "").split(",").filter(Boolean);
  const titleOf = (kind, key) => field(`${kind}_${key}_${kind === "npc" ? "name" : "title"}`)?.value.trim() || "还没起名";
  const make = (tag, className = "", text = "") => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  };
  const button = (className, text, run, label = "") => {
    const node = make("button", className, text);
    node.type = "button";
    if (label) node.setAttribute("aria-label", label);
    node.addEventListener("click", run);
    return node;
  };
  const labelOf = (box) => box.closest("label")?.firstChild?.textContent.trim() || "";
  const put = (box, value) => {
    if (box.value === value) return;
    box.value = value;
    box.dispatchEvent(new Event("input", { bubbles: true }));
  };
  function choice(kind, value, empty, label) {
    const node = make("select");
    node.dataset.names = kind;
    node.setAttribute("aria-label", label);
    node.append(new Option(empty, ""));
    for (const key of keys(kind)) node.append(new Option(`${key} · ${titleOf(kind, key)}`, key));
    if (value && !keys(kind).includes(value)) node.append(new Option("（已删掉，请重新选）", value));
    node.value = value;
    return node;
  }

  /** One list of entries, or several lists of which any one will do. */
  function picker(box) {
    const kind = box.dataset.refs, routes = box.dataset.shape === "routes", label = labelOf(box);
    const itself = box.name.startsWith(`${kind}_`) ? box.name.split("_")[1] : "";
    const holder = make("div", "refs");
    holder.dataset.own = "";
    holder.setAttribute("role", "group");
    holder.setAttribute("aria-label", label);
    let groups = box.value.split(/[;；]/).map((route) => route.split(/[,，、\s]+/).filter(Boolean)).filter((route) => route.length);
    if (!routes) groups = [groups.flat()];
    if (!groups.length) groups = [[]];
    const write = () => put(box, groups.filter((route) => route.length).map((route) => route.join(",")).join("；"));
    function draw(focus = -1) {
      holder.replaceChildren();
      groups.forEach((route, index) => {
        if (index) holder.append(make("p", "refs-or", "或者"));
        const line = make("div", "refs-line");
        route.forEach((key) => {
          const chip = make("span", "chip"), name = make("span");
          name.dataset.chip = `${kind}-${key}`;
          name.textContent = keys(kind).includes(key) ? titleOf(kind, key) : "（已删掉）";
          chip.append(name, button("", "×", () => {
            groups[index] = route.filter((other) => other !== key);
            if (!groups[index].length && groups.length > 1) groups.splice(index, 1);
            write(); draw(Math.min(index, groups.length - 1));
          }, `去掉${name.textContent}`));
          line.append(chip);
        });
        const left = keys(kind).filter((key) => key !== itself && !route.includes(key));
        if (left.length) {
          const add = choice(kind, "", route.length ? "＋ 还要" : "＋ 选一个", label);
          for (const option of Array.from(add.options)) if (option.value && !left.includes(option.value)) option.remove();
          add.addEventListener("change", () => { groups[index] = [...route, add.value]; write(); draw(index); });
          line.append(add);
        } else if (!route.length) line.append(make("span", "helper", "还没有可以选的。"));
        holder.append(line);
      });
      if (routes && groups.at(-1).length) {
        holder.append(button("button-button ghost", "＋ 或者另一组", () => { groups.push([]); draw(groups.length - 1); }));
      }
      if (focus >= 0) holder.querySelectorAll(".refs-line")[focus]?.querySelector("select, button")?.focus();
    }
    draw();
    return holder;
  }

  /** A small table kept as one line of text per row. */
  function table(box) {
    const columns = box.dataset.lines.split(","), mark = box.dataset.separator, most = Number(box.dataset.most), label = labelOf(box);
    const cut = mark === "," ? /[,，]/ : /[|｜]/;
    const holder = make("div", "lines");
    holder.dataset.own = "";
    holder.setAttribute("role", "group");
    holder.setAttribute("aria-label", label);
    const rows = box.value.split("\n").filter((line) => line.trim()).map((line) => {
      const parts = line.split(cut).map((part) => part.trim());
      return columns.map((_, index) => index === columns.length - 1 ? parts.slice(index).join(mark) : parts[index] ?? "");
    });
    const write = () => put(box, rows.filter((row) => row.some(Boolean)).map((row) => row.join(mark)).join("\n"));
    const cells = {
      scene: (value) => choice("scene", value, "哪个地点", "地点"),
      result: (value) => choice("result", value, "哪个决定", "重大结果"),
      day: (value) => Object.assign(make("input"), { type: "number", min: 1, max: 9999, value, placeholder: "第几天" }),
      time: (value) => Object.assign(make("input"), { type: "time", value: value.padStart(5, "0") }),
      minutes: (value) => Object.assign(make("input"), { type: "number", min: 1, max: 9999, value, placeholder: "多少分钟" }),
      text: (value) => Object.assign(make("textarea"), { rows: 2, value }),
    };
    const names = { scene: "地点", result: "重大结果", day: "第几天", time: "几点", minutes: "多少分钟", text: "内容" };
    function draw(focus = false) {
      holder.replaceChildren();
      rows.forEach((row, index) => {
        const line = make("div", "lines-row");
        columns.forEach((column, at) => {
          const cell = cells[column](row[at]);
          cell.dataset.cell = column;
          if (!cell.hasAttribute("aria-label")) cell.setAttribute("aria-label", names[column]);
          cell.addEventListener(cell.nodeName === "SELECT" ? "change" : "input", () => {
            row[at] = cell.value.replace(/\s*\n\s*/g, " ");
            write();
          });
          line.append(cell);
        });
        line.append(button("button-button ghost", "×", () => { rows.splice(index, 1); write(); draw(); }, "去掉这一行"));
        holder.append(line);
      });
      if (rows.length < most) {
        holder.append(button("button-button ghost", "＋ 加一行", () => {
          rows.push(columns.map((column) => (column === "day" ? "1" : ""))); draw(true);
        }));
      }
      if (focus) holder.querySelector(".lines-row:last-of-type input, .lines-row:last-of-type select")?.focus();
    }
    draw();
    return holder;
  }

  function build() {
    if (!form()) return;
    form().querySelectorAll(".refs[data-own], .lines[data-own]").forEach((node) => node.remove());
    form().querySelectorAll("[data-refs], [data-lines]").forEach((box) => {
      box.hidden = true;
      box.closest("label").after(box.dataset.refs ? picker(box) : table(box));
    });
    endings();
  }
  function endings() {
    const list = document.getElementById("ending-groups");
    const groups = new Set(Array.from(form().querySelectorAll("[data-ending-group]"), (node) => node.value.trim()).filter(Boolean));
    list?.replaceChildren(...Array.from(groups, (group) => new Option(group, group)));
  }
  function rename(kind, key) {
    const title = titleOf(kind, key);
    form().querySelectorAll(`[data-title-of="${kind}-${key}"], [data-chip="${kind}-${key}"]`).forEach((node) => { node.textContent = title; });
    form().querySelectorAll(`select[data-names="${kind}"] option[value="${key}"]`).forEach((node) => { node.textContent = `${key} · ${title}`; });
  }
  document.addEventListener("input", (event) => {
    const box = event.target;
    if (!form() || box.form !== form()) return;
    const entry = /^([a-z]+)_(\d+)_(?:title|name)$/.exec(box.name);
    if (entry) rename(entry[1], entry[2]);
    if (box.name === "title") document.querySelector(".page-head h1").textContent = box.value.trim() || "新剧本";
    if ("endingGroup" in box.dataset) endings();
  });
  document.addEventListener("change", (event) => {
    if (!/^scene_\d+_entry_policy$/.test(event.target.name || "") || event.target.value !== "clues") return;
    const needs = event.target.closest("label").nextElementSibling;
    if (needs instanceof HTMLDetailsElement) needs.open = true;
  });
  document.addEventListener("coc:render", build);
})();
