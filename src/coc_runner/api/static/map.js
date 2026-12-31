// The investigation map: lines between cards, and the open card's relations lit up.
(() => {
  "use strict";
  const SVG = "http://www.w3.org/2000/svg";
  function draw() {
    const board = document.querySelector("[data-map-board]");
    if (!board) return;
    const cards = Array.from(board.querySelectorAll(".map-card"));
    const pairs = cards.flatMap((card) => card.dataset.mapLinks.split(" ").filter(Boolean)
      .map((id) => [card, document.getElementById(id)])).filter(([, other]) => other);
    const open = cards.find((card) => card.open);
    const near = new Set(open ? [open, ...pairs.flatMap(([a, b]) => (a === open ? [b] : b === open ? [a] : []))] : []);
    board.toggleAttribute("data-focused", Boolean(open));
    cards.forEach((card) => card.classList.toggle("near", near.has(card)));

    let lines = board.querySelector(":scope > svg");
    if (!lines) {
      lines = document.createElementNS(SVG, "svg");
      lines.setAttribute("aria-hidden", "true");
      board.prepend(lines);
    }
    lines.replaceChildren();
    // Stacked columns (a phone) read top to bottom; lines would only cross the text.
    const columns = Array.from(board.querySelectorAll(".map-column"));
    if (new Set(columns.map((column) => column.offsetTop)).size > 1) return;
    const frame = board.getBoundingClientRect();
    const at = (card) => {
      const box = card.querySelector("summary").getBoundingClientRect();
      return { left: box.left - frame.left, right: box.right - frame.left, y: box.top - frame.top + box.height / 2 };
    };
    for (const [one, two] of pairs) {
      const a = at(one), b = at(two), same = Math.abs(a.left - b.left) < 2;
      const [from, to] = a.left <= b.left ? [a, b] : [b, a];
      const start = from.right, end = same ? to.right : to.left;
      const bend = same ? [start + 26, end + 26] : [start + (end - start) / 2, start + (end - start) / 2];
      const path = document.createElementNS(SVG, "path");
      path.setAttribute("d", `M ${start} ${from.y} C ${bend[0]} ${from.y} ${bend[1]} ${to.y} ${end} ${to.y}`);
      if (one === open || two === open) path.setAttribute("class", "on");
      lines.append(path);
    }
  }
  document.addEventListener("toggle", (event) => { if (event.target.matches?.(".map-card")) draw(); }, true);
  document.addEventListener("coc:render", draw);
  document.addEventListener("DOMContentLoaded", draw);
  window.addEventListener("resize", draw);
})();
