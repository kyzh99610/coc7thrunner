// Inviting people to the table, and sitting down through an invitation link.
(() => {
  "use strict";
  document.addEventListener("click", async (event) => {
    const button = event.target.closest?.("[data-invite-code]");
    if (!button) return;
    const link = new URL(button.dataset.invitePath, location.href);
    link.hash = `code=${button.dataset.inviteCode}`;
    try {
      await navigator.clipboard.writeText(link.href);
      window.Coc.toast(`已复制${button.dataset.inviteName}的加入链接，只发给本人。`, { tone: "success" });
    } catch (_) {
      window.Coc.toast("浏览器不让自动复制，请展开加入码手动复制。", { tone: "warn" });
    }
  });
  document.addEventListener("DOMContentLoaded", () => {
    const code = new URLSearchParams(location.hash.slice(1)).get("code") || "";
    const input = document.querySelector('form input[name="code"]');
    if (!/^[0-9a-f]{64}$/.test(code) || !input) return;
    history.replaceState(null, "", location.pathname + location.search);
    input.value = code;
    window.Coc.toast("加入码已经填好，点按钮就能入座。", { tone: "success" });
    input.form.querySelector('button[type="submit"], button:not([type])')?.focus();
  });
})();
