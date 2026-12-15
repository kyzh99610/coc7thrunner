const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const { script, scenario } = JSON.parse(fs.readFileSync(0, "utf8"));

// A small DOM double exercises the shipped script, without a browser or HTTP server.
class Node {
  constructor(id = "") {
    Object.assign(this, { id, dataset: {}, attributes: [], children: [], listeners: {},
      textContent: "", hidden: false, disabled: false, readOnly: false, labels: [], type: "text" });
  }
  get childNodes() { return this.children; }
  append(...nodes) { for (const node of nodes) node.parent = this; this.children.push(...nodes); }
  replaceChildren(...nodes) { for (const node of nodes) node.parent = this; this.children = nodes; }
  addEventListener(type, callback) { (this.listeners[type] ||= []).push(callback); }
  async fire(type, event = {}) {
    for (const callback of this.listeners[type] || []) await callback(event);
    for (let i = 0; i < 8; i++) await Promise.resolve();
  }
  setAttribute(name, value) { this[name] = value; }
  getAttribute(name) { return this[name] || null; }
  hasAttribute(name) { return this[name] !== undefined; }
  querySelectorAll(selector) {
    const flat = this.children.flatMap(node => [node, ...node.querySelectorAll("*")]);
    if (selector === "*") return flat;
    if (selector === "form input, form textarea, form select") return flat.filter(node => node.form);
    if (selector === "[data-live-draft-action]") return flat.filter(node => node.dataset.liveDraftAction);
    if (selector === "details[open][id]") return [];
    if (selector === "form") return flat.filter(node => node instanceof Form);
    if (selector === "textarea") return flat.filter(node => node instanceof Textarea);
    if (selector === "[data-adopt-travel-destination]") return flat.filter(node => node.dataset.adoptTravelDestination);
    if (selector === "form[data-preserve-action-submit]") return flat.filter(node => node instanceof Form && node.hasAttribute("data-preserve-action-submit"));
    const input = /^input\[name="([a-z_]+)"\]$/.exec(selector);
    if (input) return flat.filter(node => node.name === input[1]);
    return [];
  }
  querySelector(selector) {
    if (selector.startsWith("#")) return this.querySelectorAll("*").find(node => node.id === selector.slice(1)) || null;
    return this.querySelectorAll(selector)[0] || null;
  }
  contains(node) { return this.querySelectorAll("*").includes(node); }
  cloneNode(deep = false) {
    const node = new this.constructor(this.id);
    Object.assign(node, { dataset: {...this.dataset}, textContent: this.textContent, value: this.value });
    if (deep) node.append(...this.children.map(child => child.cloneNode(true)));
    return node;
  }
  closest(selector) {
    if (selector === "details") return this.parent instanceof Details ? this.parent : null;
    if (selector === "[data-adopt-source][data-adopt-target]" && this.dataset.adoptSource && this.dataset.adoptTarget) return this;
    return null;
  }
  replaceWith(node) { this.parent.children[this.parent.children.indexOf(this)] = node; node.parent = this.parent; }
  scrollIntoView() {}
  dispatchEvent() {}
}
class Form extends Node {
  get elements() { return { namedItem: name => this.children.find(child => child.name === name) || null }; }
}
class Textarea extends Node {}
class Details extends Node {}
const origin = "http://127.0.0.1:8876";
const path = "/app/sessions/session-1/investigator/player-1";

function build(version, { draft = "", retain = false, form = true, confirmation = false, revision = "", turnToken = "", demoToken = "", archiveKey = "" } = {}) {
  const root = new Node("investigator-live-workspace");
  root.dataset = { session: "session-1", viewer: "player-1", version: String(version), preserveDraft: "false" };
  if (revision) root.dataset.visibleRevision = revision;
  for (const id of ["investigator-live-reading", "investigator-live-character"]) {
    const node = new Node(id); node.textContent = "visible revision " + version; node.parent = root; root.append(node);
  }
  if (form) {
    const action = new Form(); action.action = origin + path + "/action";
    const text = new Textarea("action-text");
    Object.assign(text, { name: "action_text", value: draft, selectionStart: 4, form: action });
    text.dataset.liveRetain = String(retain);
    const checkbox = new Node(); Object.assign(checkbox, { name: "confirmed", type: "checkbox", checked: confirmation, form: action });
    const privacy = new Node(); Object.assign(privacy, { name: "private_action", type: "checkbox", checked: false, form: action });
    action.append(text, checkbox, privacy); root.append(action);
    if (archiveKey) {
      const selected = new Node("archived-clue-selection");
      Object.assign(selected, { name: "archived_clue_key", value: archiveKey, type: "select-one", form: action });
      selected.dataset.liveRetain = "true"; action.append(selected);
    }
    if (turnToken || demoToken) {
      action.setAttribute("data-preserve-action-submit", ""); action.setAttribute("method", "post");
      for (const [name, value] of [["expected_player_turn_token", turnToken], ["expected_demo_round_token", demoToken]]) {
        if (!value) continue;
        const token = new Node(); Object.assign(token, { name, value, type: "hidden", form: action }); action.append(token);
      }
    }
  }
  return root;
}

function setup({ actionUrl = false, recovered = false, query = "", revision = "", turnToken = "", demoToken = "", archiveKey = "" } = {}) {
  const workspace = build(1, { draft: recovered ? "recovered draft" : "", retain: recovered, revision, turnToken, demoToken, archiveKey });
  const document = new Node(); document.hidden = false; document.activeElement = null;
  const window = new Node(); const controls = new Node("investigator-live-controls");
  controls.dataset.liveUrl = path + "/live";
  const fixed = new Map([workspace, controls, ...["status", "check", "apply", "pause", "drafts", "retained", "rejoin"]
    .map(name => new Node("investigator-live-" + name))].map(node => [node.id, node]));
  fixed.get("investigator-live-rejoin").hidden = true;
  document.getElementById = id => fixed.get(id) || workspace.querySelector("#" + id);
  let nextRoot = build(2), response = null, calls = 0, requests = [];
  let release = null, deferred = false;
  const jobs = new Map(); let nextId = 0;
  document.createElement = tag => {
    if (tag !== "template") { const node = tag === "textarea" ? new Textarea() : new Node(); node.focus = () => { document.activeElement = node; }; return node; }
    return { set innerHTML(_) {}, content: {
      querySelector: selector => selector === "#investigator-live-workspace" ? nextRoot : null,
      querySelectorAll: () => [],
    } };
  };
  workspace.querySelectorAll("*").forEach(node => { node.focus = () => { document.activeElement = node; }; });
  nextRoot.querySelectorAll("*").forEach(node => { node.focus = () => { document.activeElement = node; }; });
  const context = { document, window, location: { origin, href: origin + path + (actionUrl ? "/action" : "") + query },
    URL, AbortController, HTMLTextAreaElement: Textarea, HTMLFormElement: Form, HTMLDetailsElement: Details,
    Event: class {},
    setTimeout: (callback, delay) => { const id = ++nextId; jobs.set(id, { callback, delay }); return id; },
    clearTimeout: id => jobs.delete(id),
    fetch: async (url, options) => {
      calls++; requests.push({ url: String(url), options });
      if (deferred) await new Promise(resolve => { release = resolve; });
      return response || { status: 200, ok: true, headers: { get: () => "application/json" },
        json: async () => ({ session_id: "session-1", viewer_id: "player-1", state_version: Number(nextRoot.dataset.version),
          changed: true, read_only: true, html: "scoped workspace" }) };
    },
  };
  vm.runInNewContext(script, context, { timeout: 1000 });
  return { workspace, document, jobs, requests, window,
    node: name => fixed.get("investigator-live-" + name),
    text: () => workspace.querySelector("#action-text"),
    setRoot: root => { nextRoot = root; root.querySelectorAll("*").forEach(node => { node.focus = () => { document.activeElement = node; }; }); },
    setResponse: value => { response = value; }, setDeferred: value => { deferred = value; }, release: () => release(),
    calls: () => calls,
    tick: async delay => { const job = [...jobs].find(([, value]) => value.delay === delay); assert.ok(job, "scheduled timer"); jobs.delete(job[0]); await job[1].callback(); },
    submit: async () => { const event = { target: workspace.children.find(node => node instanceof Form), prevented: false,
      preventDefault() { this.prevented = true; }, stopImmediatePropagation() {} }; await document.fire("submit", event); return event; },
  };
}

function travelWorkspace(version, controls = {}) {
  const root = build(version, {turnToken: "b".repeat(24)});
  const form = root.querySelector("form");
  const select = new Node();
  Object.assign(select, {name:"travel_destination_scene_id", type:"select-one", form, value:"",
    options:[{value:"new-route", disabled:Boolean(controls.disabled)}]});
  form.append(select);
  const box = new Details();
  const preview = new Textarea("place-draft"); preview.value = "我想前往沿海值班点，先核对路径。";
  const button = new Node();
  Object.assign(button.dataset, {adoptTravelDestination:"new-route", adoptSource: preview.id,
    adoptTarget:"investigator-action-text", adoptMode:"append"});
  button.click = () => { button.wasClicked = true; };
  box.append(preview, button); root.querySelector("#investigator-live-reading").append(box);
  return {root, button};
}

async function clickPreview(env) {
  const display = env.workspace.querySelectorAll("[data-adopt-travel-destination]")[0];
  const event = {target:display, prevented:false, preventDefault() {this.prevented=true;}, stopImmediatePropagation() {}};
  await env.document.fire("click", event);
  return event;
}

const cases = {
  async new_travel_destination_review() {
    const env = setup({turnToken: "a".repeat(24)});
    const text = env.text(); text.value = "不要删除已经写好的私密调查方向。";
    const latest = travelWorkspace(2); env.setRoot(latest.root);
    await env.tick(5000);
    assert.equal(env.text(), text);
    assert.equal(env.workspace.querySelectorAll("[data-adopt-travel-destination]")[0].dataset.liveTravelReview, "true");
    assert.equal((await clickPreview(env)).prevented, true);
    assert.notEqual(env.text(), text);
    assert.equal(env.text().value, text.value);
    assert.equal(env.text().form.elements.namedItem("private_action").checked, true);
    assert.equal(env.workspace.dataset.version, "2");
    assert.equal(latest.button.wasClicked, true);
    assert.equal(env.text().form.elements.namedItem("confirmed").checked, false);
    assert.ok(env.requests.every(request => request.options.method === "GET"));
  },
  async new_travel_destination_conflicts() {
    for (const conflict of ["already-chosen", "edited-check", "disabled-place"]) {
      const env = setup({turnToken: "a".repeat(24)});
      const oldText = env.text(); oldText.value = "保留旧选择，不先更换地点。";
      const latest = travelWorkspace(2, {disabled: conflict === "disabled-place"}); env.setRoot(latest.root);
      await env.tick(5000);
      if (conflict === "already-chosen") {
        const other = new Node(); Object.assign(other, {name:"clue_id", value:"my-evidence", form:oldText.form});
        oldText.form.append(other);
      } else if (conflict === "edited-check") oldText.form.elements.namedItem("confirmed").checked = true;
      const event = await clickPreview(env);
      assert.equal(event.prevented, conflict !== "disabled-place");
      assert.equal(env.text(), oldText);
      assert.equal(env.workspace.dataset.version, "1");
      assert.equal(latest.button.wasClicked, undefined);
      assert.ok(env.requests.every(request => request.options.method === "GET"));
    }
  },
  async preselected_archive_reference() {
    const token = "a".repeat(24), key = "b".repeat(64);
    const env = setup({ turnToken: token, archiveKey: key });
    const selection = env.workspace.querySelector("#archived-clue-selection");
    for (const version of [2, 3]) {
      env.setRoot(build(version, { turnToken: token })); await env.node("check").fire("click");
      assert.equal(env.workspace.querySelector("#archived-clue-selection"), selection);
      assert.equal(selection.value, key);
      assert.equal(env.text().value, "");
    }
    assert.equal((await env.submit()).prevented, false);
    assert.ok(env.requests.every(request => request.options.method === "GET"));
  },
  async detached_form_action() {
    const token = "a".repeat(24), env = setup({ turnToken: token });
    env.text().value = "同伴提交后保留的原文字";
    const root = build(2, { turnToken: token }), form = root.querySelector("form");
    const attribute = form.getAttribute.bind(form);
    form.action = "";
    form.getAttribute = name => name === "action" ? path + "/action" : attribute(name);
    env.setRoot(root); await env.tick(5000);
    assert.match(env.node("status").textContent, /行动声明仍可继续提交/);
    assert.equal((await env.submit()).prevented, false);
    assert.ok(env.requests.every(request => request.options.method === "GET"));
  },
  async peer_declarations_keep_draft_submittable() {
    for (const demoToken of ["", "b".repeat(24)]) {
      const turnToken = "a".repeat(24), env = setup({ turnToken, demoToken });
      const text = env.text(), form = text.form;
      text.value = "仍由我决定的私密调查行动"; form.children[2].checked = true;
      env.document.activeElement = text;
      for (const version of [2, 3, 4]) {
        env.setRoot(build(version, { turnToken, demoToken }));
        await env.node("check").fire("click");
        assert.equal(env.text(), text); assert.equal(env.document.activeElement, text);
        assert.equal(text.value, "仍由我决定的私密调查行动"); assert.equal(text.selectionStart, 4);
        assert.equal(form.children[2].checked, true);
        assert.equal(env.workspace.dataset.version, "1");
        assert.equal(env.node("apply").hidden, false);
        assert.match(env.node("status").textContent, /行动声明仍可继续提交/);
      }
      const otherForm = new Form(); otherForm.action = origin + path + "/attribute-check";
      env.workspace.append(otherForm);
      const event = { target: otherForm, prevented: false, preventDefault() { this.prevented = true; }, stopImmediatePropagation() {} };
      await env.document.fire("submit", event); assert.equal(event.prevented, true);
      assert.equal((await env.submit()).prevented, false);
      assert.ok(env.requests.every(request => request.options.method === "GET"));
    }
  },
  async meaningful_changes_still_block_declaration() {
    const token = "a".repeat(24), demo = "b".repeat(24);
    for (const options of [
      { turnToken: "c".repeat(24), demoToken: demo },
      { turnToken: token, demoToken: "c".repeat(24) },
      { turnToken: token }, { demoToken: demo }, {}, { form: false },
    ]) {
      const env = setup({ turnToken: token, demoToken: demo }); env.text().value = "需要保留的原文字";
      env.setRoot(build(2, { turnToken: token, demoToken: demo })); await env.tick(5000);
      env.setRoot(build(3, options)); await env.node("check").fire("click");
      assert.equal((await env.submit()).prevented, true);
      assert.equal(env.text().value, "需要保留的原文字");
    }
    for (const target of [origin + path + "/attribute-check", "http://external.invalid" + path + "/action", origin + path + "/action?replay=1", "http://["]) {
      const env = setup({ turnToken: token }); env.text().value = "仍未提交";
      const root = build(2, { turnToken: token }); root.querySelector("form").action = target;
      env.setRoot(root); await env.tick(5000);
      assert.equal((await env.submit()).prevented, true);
    }
    const getOnly = setup({ turnToken: token }); getOnly.text().value = "不能把其他方法当作提交";
    const getRoot = build(2, { turnToken: token }); getRoot.querySelector("form").setAttribute("method", "get");
    getOnly.setRoot(getRoot); await getOnly.tick(5000); assert.equal((await getOnly.submit()).prevented, true);
    const locked = setup({ turnToken: token }); locked.text().value = "不能绕过失效权限";
    locked.setRoot(build(2, { turnToken: token })); await locked.tick(5000);
    locked.setResponse({ status: 403 }); await locked.node("check").fire("click");
    assert.equal((await locked.submit()).prevented, true);
  },
  async peer_declarations_reconnect() {
    const token = "a".repeat(24), env = setup({ turnToken: token });
    env.text().value = "网络中断后仍保留的私密声明";
    env.text().form.children[2].checked = true;
    env.setRoot(build(2, { turnToken: token })); await env.tick(5000);
    env.setResponse({ status: 503, ok: false, headers: { get: () => "text/html" } });
    await env.node("check").fire("click"); assert.match(env.node("status").textContent, /连接暂不可用/);
    env.setResponse({ status: 200, ok: true, headers: { get: () => "application/json" },
      json: async () => ({ session_id: "session-1", viewer_id: "player-1", read_only: true, state_version: 2, changed: false }) });
    await env.node("check").fire("click");
    assert.match(env.node("status").textContent, /连接已恢复.*行动声明仍可继续提交/);
    assert.equal(env.text().value, "网络中断后仍保留的私密声明");
    assert.equal(env.text().form.children[2].checked, true);
    assert.equal((await env.submit()).prevented, false);
    assert.equal(env.calls(), 3);
    assert.ok(env.requests.every(request => request.options.method === "GET"));
  },
  async private_action_retention() {
    for (const recovered of [false, true]) {
      const env = setup({ actionUrl: recovered });
      const form = env.workspace.children.find(node => node instanceof Form);
      if (recovered) {
        const draft = new Textarea("private-error-draft"); draft.value = "私密的未提交行动"; draft.readOnly = true;
        draft.dataset = { liveDraftAction: path + "/action", liveDraftName: "action_text", liveDraftPrivate: "true" };
        env.workspace.append(draft); env.workspace.dataset.preserveDraft = "true";
        const button = new Node(); button.dataset = { adoptSource: draft.id, adoptTarget: "action-text" };
        button.closest = () => button;
        await env.document.fire("click", { target: button });
        assert.equal(form.children[2].checked, true, "adopting an error draft keeps it private");
      } else {
        env.text().value = "私密的未提交行动";
        form.children[1].checked = true;
        form.children[2].checked = true;
      }
      await env.tick(5000); await env.node("apply").fire("click");
      const replacement = env.workspace.children.find(node => node instanceof Form);
      assert.equal(replacement.children[2].checked, false);
      const card = env.node("drafts").children[0];
      const adopt = card.children.find(node => node.textContent === "填回未提交文字");
      assert.ok(adopt);
      await adopt.fire("click");
      assert.equal(env.text().value, "私密的未提交行动");
      assert.equal(replacement.children[2].checked, true);
      assert.equal(replacement.children[1].checked, false, "not a confirmation or automatic submission");
      assert.ok(env.requests.every(request => request.options.method === "GET"));
    }
    const publicDraft = setup(); publicDraft.text().value = "可以公开的文字";
    await publicDraft.tick(5000); await publicDraft.node("apply").fire("click");
    const form = publicDraft.workspace.children.find(node => node instanceof Form);
    form.children[2].checked = true;
    await publicDraft.node("drafts").children[0].children[1].fire("click");
    assert.equal(form.children[2].checked, true, "restoring public text never widens a chosen private audience");
  },
  async comparison_retention() {
    const env = setup(), form = env.text().form;
    const extra = new Node();
    Object.assign(extra, {name:"comparison_clue_2", value:"only-known-here", type:"select-one", form,
                          selectedOptions:[{textContent:"夜班手记"}]});
    extra.setAttribute("data-compare-clue", "");
    form.append(extra);
    env.text().value = "根据两张班表推测，时间不对。";
    await env.tick(5000);
    await env.node("apply").fire("click");
    const card = env.node("drafts").children[0];
    await card.children.find(node => node.textContent === "填回未提交文字").fire("click");
    assert.equal(env.text().form.elements.namedItem("private_action").checked, true);
    assert.equal(env.text().form.elements.namedItem("comparison_clue_2"), null);
    assert.ok(env.requests.every(request => request.options.method === "GET"));
  },
  async private_travel_retention() {
    const env = setup();
    const form = env.text().form;
    const destination = new Node();
    Object.assign(destination, {name:"travel_destination_scene_id", value:"public-place", type:"select-one", form});
    form.append(destination);
    env.text().value = "仅我与 Keeper 知道的前往计划";
    assert.equal(form.children[2].checked, false);
    await env.tick(5000);
    await env.node("apply").fire("click");
    const card = env.node("drafts").children[0];
    await card.children.find(node => node.textContent === "填回未提交文字").fire("click");
    assert.equal(env.text().value, "仅我与 Keeper 知道的前往计划");
    assert.equal(env.text().form.children[2].checked, true);
    assert.ok(!env.text().form.children.some(node => node.name === "travel_destination_scene_id"));
    assert.ok(env.requests.every(request => request.options.method === "GET"));
  },
  async invisible_prompt() {
    const first = "a".repeat(64), second = "b".repeat(64);
    const env = setup({ revision: first });
    const text = env.text(); text.value = "继续调查，不替别人行动。";
    env.document.activeElement = text;
    env.node("apply").hidden = true;
    env.setResponse({ status: 200, ok: true, headers: { get: () => "application/json" },
      json: async () => ({ session_id: "session-1", viewer_id: "player-1", read_only: true,
        state_version: 2, visible_revision: first, changed: false }) });
    await env.tick(5000);
    assert.equal(env.text(), text); assert.equal(text.value, "继续调查，不替别人行动。");
    assert.equal(text.selectionStart, 4); assert.equal(env.document.activeElement, text);
    assert.equal(env.workspace.dataset.version, "1"); assert.equal(env.node("apply").hidden, true);
    await env.node("check").fire("click");
    const url = new URL(env.requests[1].url);
    assert.equal(url.searchParams.get("since"), "2");
    assert.equal(url.searchParams.get("since_view"), first);
    env.setRoot(build(3, { revision: second }));
    env.setResponse({ status: 200, ok: true, headers: { get: () => "application/json" },
      json: async () => ({ session_id: "session-1", viewer_id: "player-1", read_only: true,
        state_version: 3, visible_revision: second, changed: true, html: "scoped workspace" }) });
    await env.node("check").fire("click");
    assert.equal(env.text(), text); assert.equal(text.selectionStart, 4);
    assert.equal(env.node("apply").hidden, false); assert.equal((await env.submit()).prevented, true);
    await env.node("apply").fire("click");
    assert.equal(env.workspace.dataset.version, "3");
    assert.equal(env.workspace.dataset.visibleRevision, second);
    assert.equal(env.node("drafts").children[0].children[0].children[0].value, "继续调查，不替别人行动。");
    assert.ok(env.requests.every(request => request.options.method === "GET"));
    const allowed = setup({ revision: first });
    allowed.text().value = "另一个玩家收到提示，不影响我的行动。";
    allowed.setResponse({ status: 200, ok: true, headers: { get: () => "application/json" },
      json: async () => ({ session_id: "session-1", viewer_id: "player-1", read_only: true,
        state_version: 2, visible_revision: first, changed: false }) });
    await allowed.tick(5000);
    assert.equal((await allowed.submit()).prevented, false);
  },
  async visible_revision_validation() {
    const revision = "a".repeat(64);
    for (const data of [
      { state_version: 2, changed: false },
      { state_version: 2, changed: false, visible_revision: "invalid" },
      { state_version: 2, changed: false, visible_revision: "b".repeat(64) },
      { state_version: 0, changed: false, visible_revision: revision },
      { state_version: 2, changed: true, visible_revision: revision, html: "mismatched root" },
    ]) {
      const env = setup({ revision }); const text = env.text(); text.value = "未提交文字";
      env.setResponse({ status: 200, ok: true, headers: { get: () => "application/json" },
        json: async () => ({ session_id: "session-1", viewer_id: "player-1", read_only: true, ...data }) });
      await env.tick(5000);
      assert.equal(env.workspace.dataset.version, "1"); assert.equal(env.text(), text);
      assert.equal(text.value, "未提交文字");
      assert.match(env.node("status").textContent, /暂时无法|连接/);
    }
  },
  async scoped_receipt_selector() {
    const revision = "a".repeat(64);
    const env = setup({ revision, query: "?demo_result=san-check-resolved&receipt_action_id=saved&viewer_role=keeper" });
    env.setRoot(build(2, { revision }));
    env.setResponse({ status: 200, ok: true, headers: { get: () => "application/json" },
      json: async () => ({ session_id: "session-1", viewer_id: "player-1", read_only: true,
        state_version: 2, visible_revision: revision, changed: true, html: "scoped workspace" }) });
    await env.tick(5000);
    const url = new URL(env.requests[0].url);
    assert.equal(url.searchParams.get("since_view"), revision);
    assert.equal(url.searchParams.get("demo_result"), "san-check-resolved");
    assert.equal(url.searchParams.get("receipt_action_id"), "saved");
    assert.equal(url.searchParams.has("viewer_role"), false);
    assert.equal(env.workspace.dataset.version, "2");
  },
  async saved_receipt_selector() {
    for (const result of ["action-submitted", "rule-check-recorded", "san-check-resolved", "chase-action-recorded",
                         "luck-spent", "push-check-requested", "push-check-resolved"]) {
      const env = setup({ query: "?demo_result=" + result + "&receipt_action_id=action-saved&viewer_role=keeper&action_text=unsent" });
      await env.tick(5000);
      const url = new URL(env.requests[0].url);
      assert.equal(url.pathname, path + "/live");
      assert.equal(url.searchParams.get("demo_result"), result);
      assert.equal(url.searchParams.get("receipt_action_id"), "action-saved");
      assert.equal(url.searchParams.size, 3);
      assert.equal(env.requests[0].options.method, "GET");
    }
    for (const result of ["attack-declared", "first-aid-recorded", "npc-defense-resolved"]) {
      const eventEnv = setup({ query: "?demo_result=" + result + "&receipt_event_id=event-saved&receipt_action_id=ignored&viewer_role=keeper" });
      await eventEnv.tick(5000);
      const eventUrl = new URL(eventEnv.requests[0].url);
      assert.equal(eventUrl.searchParams.get("demo_result"), result);
      assert.equal(eventUrl.searchParams.get("receipt_event_id"), "event-saved");
      assert.equal(eventUrl.searchParams.size, 3);
      assert.equal(eventEnv.requests[0].options.method, "GET");
    }
    for (const options of [
      { query: "?demo_result=keeper-narration-recorded&receipt_action_id=action-saved" },
      { query: "?demo_result=san-check-resolved" },
      { query: "?demo_result=san-check-resolved&receipt_action_id=" + "x".repeat(97) },
      { actionUrl: true, query: "?demo_result=san-check-resolved&receipt_action_id=action-saved" },
      { query: "?demo_result=attack-declared" },
      { query: "?demo_result=attack-declared&receipt_event_id=" + "x".repeat(97) },
      { actionUrl: true, query: "?demo_result=attack-declared&receipt_event_id=event-saved" },
      { query: "?demo_result=attack-declared&receipt_action_id=event-saved" },
      { query: "?demo_result=first-aid-recorded&receipt_event_id=" + "x".repeat(97) },
      { actionUrl: true, query: "?demo_result=first-aid-recorded&receipt_event_id=event-saved" },
      { query: "?demo_result=npc-defense-resolved&receipt_event_id=" + "x".repeat(97) },
      { actionUrl: true, query: "?demo_result=npc-defense-resolved&receipt_event_id=event-saved" },
      { query: "?demo_result=npc-defense-resolved&receipt_action_id=event-saved" },
    ]) {
      const env = setup(options); await env.tick(5000);
      assert.equal(new URL(env.requests[0].url).searchParams.size, 1);
    }
  },
  async dirty() {
    const env = setup(); const text = env.text(); text.value = "unsent investigation";
    env.document.activeElement = text;
    await env.tick(5000);
    assert.equal(env.text(), text); assert.equal(text.value, "unsent investigation");
    assert.equal(text.selectionStart, 4); assert.equal(env.document.activeElement, text);
    assert.equal(env.workspace.dataset.version, "1");
    assert.equal(env.workspace.querySelector("#investigator-live-reading").textContent, "visible revision 2");
    assert.equal(env.workspace.querySelector("#investigator-live-character").textContent, "visible revision 2");
    assert.equal((await env.submit()).prevented, true);
    await env.node("apply").fire("click");
    assert.equal(env.workspace.dataset.version, "2"); assert.equal(env.text().value, "");
    const card = env.node("drafts").children[0];
    assert.equal(card.children[0].children[0].value, "unsent investigation");
    await card.children[1].fire("click"); assert.equal(env.text().value, "unsent investigation");
    assert.equal(env.calls(), 1); assert.equal(env.requests[0].options.method, "GET");
    await card.children[2].fire("click"); assert.equal(env.node("retained").hidden, true);
  },
  async focus_and_clean() {
    const clean = setup(); await clean.tick(5000); assert.equal(clean.workspace.dataset.version, "2");
    const focused = setup(); focused.document.activeElement = focused.text();
    await focused.tick(5000); assert.equal(focused.workspace.dataset.version, "1");
    assert.equal(focused.node("apply").hidden, false);
  },
  async recovered_post() {
    const env = setup({ actionUrl: true, recovered: true }); await env.tick(5000);
    assert.equal(env.calls(), 1); assert.equal(env.workspace.dataset.version, "1");
    await env.node("apply").fire("click");
    assert.equal(env.node("drafts").children[0].children[0].children[0].value, "recovered draft");
    const readonly = setup({ actionUrl: true });
    const draft = new Textarea(); draft.value = "unsent error-page text"; draft.readOnly = true;
    draft.dataset = { liveDraftAction: path + "/action", liveDraftName: "action_text" };
    readonly.workspace.append(draft); readonly.workspace.dataset.preserveDraft = "true";
    await readonly.tick(5000); await readonly.node("apply").fire("click");
    assert.equal(readonly.node("drafts").children[0].children[0].children[0].value, "unsent error-page text");
  },
  async parameters_and_pause() {
    const env = setup(); env.text().value = "waiting draft";
    env.workspace.children.find(node => node instanceof Form).children[1].checked = true;
    env.setRoot(build(2, { form: false })); await env.tick(5000); await env.node("apply").fire("click");
    assert.equal(env.text(), null); assert.equal(env.node("drafts").children.length, 2);
    env.setRoot(build(3)); await env.node("check").fire("click"); await env.node("apply").fire("click");
    assert.equal(env.workspace.children.find(node => node instanceof Form).children[1].checked, false);
    await env.node("drafts").children[0].children[1].fire("click"); assert.equal(env.text().value, "waiting draft");
  },
  async authorization_and_invalid_scope() {
    const env = setup(); env.text().value = "private draft";
    assert.equal(env.node("rejoin").hidden, true);
    env.setResponse({ status: 403 }); await env.tick(5000);
    assert.equal(env.node("check").disabled, true); assert.equal((await env.submit()).prevented, true);
    assert.equal(env.text().value, "private draft"); assert.equal(env.jobs.size, 0);
    assert.equal(env.node("rejoin").hidden, false);
    const invalid = setup(); invalid.setResponse({ status: 200, ok: true, headers: { get: () => "application/json" },
      json: async () => ({ session_id: "other-session", viewer_id: "player-1", read_only: true, changed: true }) });
    await invalid.tick(5000); assert.equal(invalid.workspace.dataset.version, "1");
    for (let i = 0; i < 3; i++) await invalid.node("check").fire("click");
    assert.equal(invalid.jobs.size, 0); assert.equal(invalid.node("pause").textContent, "继续同步");
    assert.equal(invalid.node("rejoin").hidden, true);
  },
  async stored_save_unreadable() {
    const env = setup(); env.text().value = "尚未交给 Keeper 的行动";
    const privacy = env.workspace.querySelector('input[name="private_action"]'); privacy.checked = true;
    env.setResponse({ status: 409, ok: false, headers: { get: () => "application/json" },
      json: async () => ({ detail: { code: "stored_session_unreadable", message: "not displayed" } }) });
    await env.tick(5000);
    assert.match(env.node("status").textContent, /请联系主持人检查存档/);
    assert.equal(env.node("rejoin").hidden, true);
    assert.equal(env.text().value, "尚未交给 Keeper 的行动");
    assert.equal(privacy.checked, true);
    assert.equal((await env.submit()).prevented, true);
    assert.match(env.node("status").textContent, /请联系主持人检查存档/);
    await env.node("check").fire("click");
    assert.equal(env.calls(), 1); assert.equal(env.jobs.size, 0);
  },
  async foreground_single_flight() {
    const env = setup(); env.setDeferred(true);
    const flight = env.node("check").fire("click");
    await env.node("check").fire("click"); assert.equal(env.calls(), 1);
    env.document.hidden = true; await env.document.fire("visibilitychange");
    assert.equal(env.requests[0].options.signal.aborted, true);
    env.release(); await flight; await env.document.fire("settled");
    assert.equal(env.workspace.dataset.version, "1"); assert.equal(env.jobs.size, 0);
    env.setDeferred(false); env.document.hidden = false; await env.document.fire("visibilitychange");
    assert.equal(env.calls(), 2); assert.equal(env.workspace.dataset.version, "2");
    await env.window.fire("pagehide"); assert.equal(env.jobs.size, 0);
  },
  async bounded() {
    const env = setup();
    env.setResponse({ status: 200, ok: true, headers: { get: () => "application/json" },
      json: async () => ({ session_id: "session-1", viewer_id: "player-1", read_only: true, state_version: 1, changed: false }) });
    for (let i = 0; i < 720; i++) await env.tick(5000);
    assert.equal(env.calls(), 720); assert.equal(env.jobs.size, 0);
    assert.equal(env.node("pause").textContent, "继续同步");
    await env.node("check").fire("click"); assert.equal(env.calls(), 721);
  },
};
if (!cases[scenario]) throw new Error("Unknown script scenario");
cases[scenario]().then(() => console.log(scenario + " passed")).catch(error => { console.error(error); process.exitCode = 1; });
