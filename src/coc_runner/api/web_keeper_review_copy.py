from __future__ import annotations

from dataclasses import dataclass
from html import escape


@dataclass(frozen=True, slots=True)
class KeeperReviewWorkingCopy:
    """Unsubmitted text echoed only into the authenticated Keeper response."""

    draft_id: str
    final_text: str
    editor_notes: str
    offline_refresh: bool = False


def render_keeper_review_working_copy(
    copy: KeeperReviewWorkingCopy | None, *, pending_draft_ids: set[str],
) -> str:
    if copy is None:
        return ""
    available = copy.draft_id in pending_draft_ids
    status = (
        "这是最新桌面状态。请重新检查原草稿、接收者与规则影响，再填回文字；不会自动再次提交。"
        if available else
        "这条草稿已结束、失效或不在当前审稿区。文字仍可复制，但不能填回其他草稿或再次批准。"
    )
    if available and copy.offline_refresh:
        status = "已按当前桌面重建原声明的离线草稿。下方仍是你未提交的旧文字；请重新核对回执与接收人，再决定是否填回。"
    restore_label = "填回原声明的新草稿" if copy.offline_refresh else "填回同一草稿的文字"
    restore = (
        f'<button type="button" class="button-button secondary" data-review-copy-restore>{restore_label}</button>'
        if available else ""
    )
    return f"""
    <section id="keeper-review-working-copy" class="surface" data-review-copy
        data-draft-id="{escape(copy.draft_id, quote=True)}" data-offline-refresh="{'true' if copy.offline_refresh else 'false'}">
      <h2>未提交的审稿文字已保留</h2>
      <p>{status}</p>
      <p class="helper">仅在本页保留，未写入历史或行为记忆；关闭或刷新页面会丢失这份副本。</p>
      <label>未提交的正文<textarea rows="6" readonly data-review-copy-text>{escape(copy.final_text)}</textarea></label>
      <label>未提交的审阅说明<textarea rows="3" readonly data-review-copy-notes>{escape(copy.editor_notes)}</textarea></label>
      <div class="toolbar">{restore}
        <button type="button" class="button-button ghost" data-review-copy-discard>不再保留这份副本</button>
      </div>
      <p class="helper" data-review-copy-status role="status" aria-live="polite"></p>
      <noscript>本页副本不会自动填回。请手动复制到同一草稿，重新核对后再提交。</noscript>
    </section>
    """


KEEPER_REVIEW_COPY_SCRIPT = r"""
(() => {
  const forms = Array.from(document.querySelectorAll('.keeper-review-form'));
  const copy = document.querySelector('[data-review-copy]');
  if (!forms.length && !copy) return;
  let leaving = false;
  const field = (form, name) => form.elements.namedItem(name);
  const dirty = form => ['final_text', 'editor_notes'].some(name => {
    const input = field(form, name);
    return input && input.value !== input.defaultValue;
  });
  const copyPending = () => copy && !copy.hidden;
  const status = (form, text) => {
    const output = form.querySelector('[data-review-status]');
    if (output) output.textContent = text;
  };
  const clearConfirmation = (form, preserveAudience = false) => {
    const checked = field(form, 'review_context_confirmed');
    if (checked) checked.checked = false;
    const audience = field(form, 'audience_expansion_confirmed');
    if (audience && !preserveAudience) audience.checked = false;
  };
  const block = event => {
    event.preventDefault();
    event.stopImmediatePropagation();
  };
  forms.forEach(form => {
    form.addEventListener('input', event => {
      if (event.target.name !== 'review_context_confirmed') {
        clearConfirmation(form, event.target.name === 'audience_expansion_confirmed');
      }
    });
    const reset = form.querySelector('[data-review-reset]');
    reset?.addEventListener('click', () => {
      for (const name of ['final_text', 'editor_notes']) {
        const input = field(form, name);
        input.value = input.defaultValue;
      }
      clearConfirmation(form);
      if (copy && copy.dataset.draftId === form.dataset.draftId) copy.dataset.restored = 'false';
      status(form, '已放弃本页编辑，回到原草稿。没有撤回或修改已保存记录。');
    });
  });
  copy?.querySelector('[data-review-copy-restore]')?.addEventListener('click', () => {
    const form = forms.find(item => item.dataset.draftId === copy.dataset.draftId);
    if (!form) return;
    field(form, 'final_text').value = copy.querySelector('[data-review-copy-text]').value;
    field(form, 'editor_notes').value = copy.querySelector('[data-review-copy-notes]').value;
    clearConfirmation(form);
    copy.dataset.restored = 'true';
    copy.querySelector('[data-review-copy-status]').textContent = copy.dataset.offlineRefresh === 'true'
      ? '已填回原声明的新草稿；请重新核对回执、正文和接收人。没有提交。'
      : '已填回同一草稿；请核对最新桌面与正文，再选择采用修改后文本。没有提交。';
    form.scrollIntoView({ block: 'center', behavior: 'smooth' });
    field(form, 'final_text').focus();
  });
  copy?.querySelector('[data-review-copy-discard]')?.addEventListener('click', () => {
    copy.replaceChildren();
    copy.hidden = true;
  });
  document.addEventListener('submit', event => {
    if (event.defaultPrevented) return;
    const target = event.target;
    const reviewing = forms.includes(target);
    const refreshing = reviewing && event.submitter?.name === 'decision' && event.submitter.value === 'refresh-copy';
    if (reviewing && !refreshing) {
      const text = field(target, 'final_text');
      if (event.submitter?.value === 'approve' && text.value.trim() !== text.defaultValue.trim()) {
        block(event);
        status(target, '正文已修改。“原样批准”不会采用改动；请改用“采用修改后文本”，或先放弃本页编辑。');
        return;
      }
      if (!field(target, 'review_context_confirmed')?.checked) {
        block(event);
        status(target, '请先确认已核对当前桌面、原草稿和可见范围。');
        return;
      }
    }
    const otherEdits = forms.some(form => form !== target && dirty(form));
    const otherCopy = copyPending() && (
      !reviewing || copy.dataset.draftId !== target.dataset.draftId || copy.dataset.restored !== 'true'
    );
    if (otherEdits || otherCopy) {
      block(event);
      const text = '还有未提交的审稿文字。请先处理其他草稿或明确放弃副本，再执行这项操作。';
      if (reviewing) status(target, text);
      else window.alert(text);
      return;
    }
    leaving = true;
    // A later submit handler may cancel navigation; keep unsaved-text protection active.
    queueMicrotask(() => { if (event.defaultPrevented) leaving = false; });
  }, true);
  window.addEventListener('beforeunload', event => {
    if (!leaving && (forms.some(dirty) || copyPending())) {
      event.preventDefault();
      event.returnValue = '';
    }
  });
  window.addEventListener('pageshow', () => { leaving = false; });
})();
"""
