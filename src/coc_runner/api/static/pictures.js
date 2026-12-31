// Pictures: made small enough before they are sent, and opened large without leaving the table.
(() => {
  "use strict";
  const LONGEST = 2400, LIGHT = 1.5 * 1024 * 1024;

  // A phone photograph is many megabytes and says where it was taken. Redrawing it takes care of both.
  async function lighter(file) {
    const drawn = await createImageBitmap(file);
    const scale = Math.min(1, LONGEST / Math.max(drawn.width, drawn.height));
    if (scale === 1 && file.size <= LIGHT) return file;
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(drawn.width * scale);
    canvas.height = Math.round(drawn.height * scale);
    canvas.getContext("2d").drawImage(drawn, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((done) => canvas.toBlob(done, "image/webp", .88));
    if (!blob || blob.size >= file.size) return file;
    return new File([blob], file.name.replace(/\.[^.]*$/, "") + (blob.type === "image/webp" ? ".webp" : ".png"), { type: blob.type });
  }
  document.addEventListener("change", async (event) => {
    const input = event.target.closest?.("input[data-picture-file]"), file = input?.files?.[0];
    if (!file) return;
    const form = input.form, title = form.elements.namedItem("title"), buttons = form.querySelectorAll('button[type="submit"]');
    if (title && !title.value.trim()) title.placeholder = `不写就叫“${file.name.replace(/\.[^.]*$/, "")}”`;
    buttons.forEach((button) => { button.disabled = true; });
    try {
      const sent = await lighter(file);
      if (sent !== file && input.files[0] === file) {
        const box = new DataTransfer();
        box.items.add(sent);
        input.files = box.files;
      }
    } catch (_) { /* The server says what is wrong with it. */ }
    buttons.forEach((button) => { button.disabled = false; });
  });

  document.addEventListener("click", (event) => {
    const link = event.target.closest?.("a[data-picture]");
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey || typeof HTMLDialogElement !== "function") return;
    event.preventDefault();
    const dialog = document.createElement("dialog"), picture = document.createElement("img"), bar = document.createElement("form");
    const name = document.createElement("span"), close = document.createElement("button");
    dialog.className = "picture-view";
    picture.src = link.href;
    picture.alt = name.textContent = link.dataset.picture;
    bar.method = "dialog";
    close.className = "button-button secondary";
    close.textContent = "关上";
    bar.append(name, close);
    dialog.append(bar, picture);
    picture.addEventListener("click", () => dialog.classList.toggle("large"));
    dialog.addEventListener("click", (press) => { if (press.target === dialog) dialog.close(); });
    dialog.addEventListener("close", () => { dialog.remove(); link.focus(); });
    document.body.append(dialog);
    dialog.showModal();
  });
})();
