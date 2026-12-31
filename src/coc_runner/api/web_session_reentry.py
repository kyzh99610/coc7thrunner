from __future__ import annotations


def render_session_reentry(*, invalid_code: bool = False) -> str:
    error = (
        '<p class="notice warn" role="alert">这个码不对，或已经换过了。请向主持人要新的。</p>'
        if invalid_code else ""
    )
    return f"""
    <section class="surface" id="session-reentry">
      <h2>用角色码重新入团</h2>
      <p>换了浏览器？输入你的加入码，
      用码回到自己的页面。</p>
      {error}
      <form method="post" action="/app/join" class="form-stack">
        <label>角色加入码
          <input name="code" type="password" autocomplete="off" spellcheck="false"
                 minlength="64" maxlength="64" required title="加入码不完整，请整段复制。" />
        </label>
        <button class="button-button" type="submit">回到我的页面</button>
      </form>
      <p class="helper">
      别把码发给别人。几个人共用一台电脑时，请各用一个浏览器。
      没有码就找主持人要。</p>
    </section>
    """
