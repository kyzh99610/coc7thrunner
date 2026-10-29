const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const { script, scenario } = JSON.parse(fs.readFileSync(0, 'utf8'));
const origin = 'http://127.0.0.1:8876';
const path = '/app/sessions/session-1/investigator/player-1';
const draft = '</textarea><script>not executable</script>私密的照护行动';

function setup({ marked = true, privateAction = true, action = origin + path + '/action' } = {}) {
  const feedback = { hidden: true }, message = { textContent: '' };
  const button = { disabled: false }, attributes = new Map();
  const workspace = { dataset: { session: 'session-1', viewer: 'player-1' } };
  class Form {
    constructor() {
      this.action = action; this.method = 'post';
      this.fields = new Map([['action_text', draft], ['expected_state_version', '7'],
        ['expected_player_turn_token', 'turn-7'], ['keep_action_draft', 'true'],
        ['npc_conversation_record_id', 'known-record']]);
      if (privateAction) this.fields.set('private_action', 'true');
    }
    hasAttribute(name) { return name === 'data-preserve-action-submit' && marked; }
    getAttribute(name) { return name === 'method' ? 'post' : null; }
    closest(selector) { assert.equal(selector, '#investigator-live-workspace'); return workspace; }
    querySelector(selector) { return selector === '[data-action-submit-feedback]' ? feedback : message; }
    querySelectorAll() { return [button]; }
    setAttribute(name, value) { attributes.set(name, value); }
  }
  const form = new Form(), handlers = {}, events = {}, jobs = new Map(), requests = [], destinations = [];
  let response = { status: 201, redirected: false };
  let receipt = { saved: true, session_id: 'session-1', viewer_id: 'player-1', receipt_action_id: 'action-saved' };
  let hold = false, release = null, rejectFetch = false, nextId = 0;
  const document = { addEventListener: (name, callback) => { handlers[name] = callback; } };
  const window = { addEventListener: (name, callback) => { events[name] = callback; } };
  const location = { origin, href: origin + path, assign: href => destinations.push(href) };
  const context = { document, window, location, URL, URLSearchParams, AbortController,
    HTMLFormElement: Form, FormData: class { constructor(value) { return value.fields; } },
    setTimeout: (callback, delay) => { const id = ++nextId; jobs.set(id, { callback, delay }); return id; },
    clearTimeout: id => jobs.delete(id),
    fetch: async (url, options) => {
      requests.push({ url, options });
      if (rejectFetch) throw new Error('connection lost');
      if (hold) await new Promise((resolve, reject) => {
        release = resolve; options.signal.addEventListener('abort', () => reject(new Error('aborted')), { once: true });
      });
      return { headers: { get: name => name === 'content-type' ? 'application/json' : '150' },
        ...response, text() { throw new Error('must not consume an HTML error body'); },
        json() { if (receipt instanceof Error) throw receipt; return receipt; } };
    },
  };
  vm.runInNewContext(script, context, { timeout: 1000 });
  return { form, feedback, message, button, attributes, requests, destinations, jobs,
    submit: async (prevented = false) => {
      const event = { target: form, defaultPrevented: prevented,
        preventDefault() { this.defaultPrevented = true; }, stopImmediatePropagation() {} };
      await handlers.submit(event); return event;
    },
    setResponse: value => { response = value; }, setReceipt: value => { receipt = value; },
    defer: () => { hold = true; }, release: () => release(),
    fail: () => { rejectFetch = true; }, hide: () => events.pagehide(),
    expire: () => { const job = [...jobs.values()][0]; assert.equal(job.delay, 15000); job.callback(); },
  };
}

function retained(env) {
  assert.equal(env.form.fields.get('action_text'), draft);
  assert.equal(env.form.fields.get('private_action'), 'true');
  assert.equal(env.form.fields.get('npc_conversation_record_id'), 'known-record');
  assert.equal(env.feedback.hidden, false);
  assert.match(env.message.textContent, /不能确认.*是否已保存/);
  assert.match(env.message.textContent, /不要重复提交/);
  assert.equal(env.destinations.length, 0);
  assert.equal(env.jobs.size, 0);
  assert.equal(env.attributes.get('aria-busy'), 'false');
}

const cases = {
  async successful_receipt() {
    for (const privateAction of [false, true]) {
      const env = setup({ privateAction });
      assert.equal((await env.submit()).defaultPrevented, true);
      assert.equal(env.requests.length, 1);
      const { url, options } = env.requests[0];
      assert.equal(url, origin + path + '/action');
      assert.equal(options.method, 'POST'); assert.equal(options.mode, 'same-origin');
      assert.equal(options.credentials, 'same-origin'); assert.equal(options.redirect, 'error');
      assert.equal(options.headers['X-CoC-Action-Receipt'], '1');
      assert.equal(options.body.get('action_text'), draft);
      assert.equal(options.body.get('private_action'), privateAction ? 'true' : null);
      assert.equal(options.body.get('expected_player_turn_token'), 'turn-7');
      assert.equal(options.body.get('expected_state_version'), '7');
      assert.equal(env.destinations.length, 1);
      const saved = new URL(env.destinations[0]);
      assert.equal(saved.pathname, path); assert.equal(saved.searchParams.size, 2);
      assert.equal(saved.hash, '#investigator-turn-status');
      assert.equal(saved.searchParams.get('receipt_action_id'), 'action-saved');
      await env.submit(); assert.equal(env.requests.length, 1);
    }
  },
  async rejected_or_ambiguous() {
    for (const status of [400, 401, 403, 404, 409, 413, 429, 500]) {
      const env = setup(); env.setResponse({ ok: false, status, redirected: false, url: env.form.action });
      await env.submit(); retained(env); assert.equal(env.button.disabled, true);
      await env.submit(); assert.equal(env.requests.length, 1);
    }
  },
  async receipt_scope() {
    for (const receipt of [null, {}, new Error('invalid JSON'),
      { saved: true, session_id: 'session-1', viewer_id: 'player-1' },
      { saved: true, session_id: 'session-1', viewer_id: 'player-1', receipt_action_id: 'x'.repeat(97) },
      { saved: true, session_id: 'session-1', viewer_id: 'player-1', receipt_action_id: '<script>' },
      { saved: false, session_id: 'session-1', viewer_id: 'player-1', receipt_action_id: 'saved' },
      { saved: true, session_id: 'session-2', viewer_id: 'player-1', receipt_action_id: 'saved' },
      { saved: true, session_id: 'session-1', viewer_id: 'player-2', receipt_action_id: 'saved' },
    ]) {
      const env = setup(); env.setReceipt(receipt); await env.submit(); retained(env);
    }
    for (const response of [{ status: 200 }, { status: 303 }, { status: 307 }, { status: 308 },
      { status: 201, redirected: true },
      ...[null, '0', '2049', 'bogus'].map(length => ({ status: 201,
        headers: { get: name => name === 'content-type' ? 'application/json' : length } })),
      { status: 201, headers: { get: () => 'text/html' } }]) {
      const env = setup(); env.setResponse(response); await env.submit(); retained(env);
    }
  },
  async network_failure() {
    const env = setup(); env.fail(); await env.submit(); retained(env);
    await env.submit(); assert.equal(env.requests.length, 1);
  },
  async edited_during_submission() {
    for (const [field, value] of [['action_text', draft + '这是尚未提交的修改。'],
      ['private_action', 'false'], ['npc_conversation_record_id', 'another-known-record']]) {
      const env = setup(); env.defer(); const flight = env.submit();
      const submitted = env.requests[0].options.body.toString();
      env.form.fields.set(field, value); env.release(); await flight;
      assert.equal(env.destinations.length, 0);
      assert.equal(env.feedback.hidden, false);
      assert.match(env.message.textContent, /提交时的行动已保存/);
      assert.match(env.message.textContent, /这些修改尚未提交/);
      assert.equal(env.form.fields.get(field), value);
      assert.equal(env.requests[0].options.body.toString(), submitted);
      assert.equal(env.button.disabled, true);
      assert.equal(env.jobs.size, 0);
      assert.equal(env.attributes.get('aria-busy'), 'false');
      await env.submit(); assert.equal(env.requests.length, 1);
    }
  },
  async timeout_and_single_flight() {
    const env = setup(); env.defer(); const flight = env.submit();
    await env.submit(); assert.equal(env.requests.length, 1);
    env.expire(); await flight; retained(env);
    assert.equal(env.requests[0].options.signal.aborted, true);
    await env.submit(); assert.equal(env.requests.length, 1);
  },
  async interrupted_page() {
    const env = setup(); env.defer(); const flight = env.submit();
    env.hide(); await flight; retained(env);
    assert.equal(env.requests.length, 1);
  },
  async other_forms_and_live_lock() {
    const native = setup({ marked: false }); assert.equal((await native.submit()).defaultPrevented, false);
    assert.equal(native.requests.length, 0);
    const locked = setup(); await locked.submit(true); assert.equal(locked.requests.length, 0);
    assert.equal(locked.button.disabled, false);
    await locked.submit(); assert.equal(locked.requests.length, 1);
  },
  async invalid_form_target() {
    for (const action of ['http://outside.invalid' + path + '/action', origin + path + '/action?leak=value',
      origin + path + '/action#replay', origin + path.replace('player-1', 'player-2') + '/action']) {
      const env = setup({ action }); await env.submit(); retained(env);
      assert.equal(env.requests.length, 0);
    }
  },
};
if (!cases[scenario]) throw new Error('Unknown scenario');
cases[scenario]().then(() => console.log(scenario + ' passed')).catch(error => { console.error(error); process.exitCode = 1; });
