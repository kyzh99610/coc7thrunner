from __future__ import annotations


def render_session_reentry(*, invalid_code: bool = False) -> str:
    error = (
        '<p class="notice warn" role="alert">未能验证此角色码。请核对当前存档和主持人提供的有效码，'
        '或向主持人索取新的加入方式。</p>'
        if invalid_code else ""
    )
    return f"""
    <section class="surface" id="session-reentry">
      <h2>用角色码重新入团</h2>
      <p>换了浏览器、程序目录或本地地址？输入已保存的主持人恢复码或调查员加入码，
      找回当前存档中对应的工作区，无需修改旧的加入地址。</p>
      {error}
      <form method="post" action="/app/join" class="form-stack">
        <label>角色加入码
          <input name="code" type="password" autocomplete="off" spellcheck="false"
                 minlength="64" maxlength="64" required />
        </label>
        <button class="button-button" type="submit">找回我的工作区</button>
      </form>
      <p class="helper">只验证已有权限，不创建团、不重置角色码、不修改游戏记录。
      加入码属于私人凭证；不要转发主持人恢复码。不同调查员请使用不同浏览器配置文件。
      没有有效码时请联系主持人；如果整个本地存档尚未搬来，请先在启动器恢复存档。</p>
    </section>
    """
