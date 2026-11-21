const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const {script, scenario} = JSON.parse(fs.readFileSync(0, 'utf8'));
class Node {
  constructor() { this.listeners = {}; this.children = {}; this.dataset = {}; this.hidden = false; }
  addEventListener(type, callback) { (this.listeners[type] ||= []).push(callback); }
  fire(type, event = {}) { for (const cb of this.listeners[type] || []) cb(event); }
  querySelector(selector) { return this.children[selector] || null; }
  replaceChildren() { this.children = {}; }
  scrollIntoView() {}
  focus() { this.focused = true; }
}
function form(id) {
  const node = new Node(); node.dataset.draftId = id;
  const fields = {};
  for (const name of ['final_text', 'editor_notes', 'review_context_confirmed', 'audience_expansion_confirmed']) {
    fields[name] = Object.assign(new Node(), {name, value: name === 'final_text' ? '原草稿' : '', checked: false});
    fields[name].defaultValue = fields[name].value;
  }
  node.elements = {namedItem: name => fields[name]};
  node.field = name => fields[name];
  node.children['[data-review-reset]'] = new Node();
  node.children['[data-review-status]'] = new Node();
  return node;
}
const a = form('a'), b = form('b');
const copy = new Node(); copy.dataset.draftId = 'a';
for (const name of ['restore', 'discard', 'text', 'notes', 'status']) copy.children[`[data-review-copy-${name}]`] = new Node();
copy.children['[data-review-copy-text]'].value = '未提交的修改';
copy.children['[data-review-copy-notes]'].value = '未提交的说明';
const document = new Node(), window = new Node();
document.querySelectorAll = () => [a, b];
document.querySelector = () => ['restore', 'other_edits', 'navigation'].includes(scenario) ? copy : null;
let alerts = 0;
window.alert = () => { alerts++; };
const microtasks = [];
vm.runInNewContext(script, {document, window, queueMicrotask: cb => microtasks.push(cb)}, {timeout: 1000});
function event(target, decision = 'edit') {
  return {target, submitter: {name: 'decision', value: decision}, defaultPrevented: false,
    preventDefault() {this.defaultPrevented = true;},
    stopImmediatePropagation() {this.propagationStopped = true;}};
}
function submit(target, decision) { const e = event(target, decision); document.fire('submit', e); return e; }
function unload() { const e = event(null); window.fire('beforeunload', e); return e; }
if (scenario === 'restore') {
  a.field('review_context_confirmed').checked = true;
  a.field('audience_expansion_confirmed').checked = true;
  copy.children['[data-review-copy-restore]'].fire('click');
  assert.equal(a.field('final_text').value, '未提交的修改');
  assert.equal(a.field('editor_notes').value, '未提交的说明');
  assert.equal(a.field('review_context_confirmed').checked, false);
  assert.equal(a.field('audience_expansion_confirmed').checked, false);
  assert.equal(b.field('final_text').value, '原草稿');
  assert.equal(copy.dataset.restored, 'true');
  assert.equal(submit(a).defaultPrevented, true);
  a.field('review_context_confirmed').checked = true;
  assert.equal(submit(a).defaultPrevented, false);
  assert.equal(unload().defaultPrevented, false);
} else if (scenario === 'audience') {
  a.field('review_context_confirmed').checked = true;
  a.field('audience_expansion_confirmed').checked = true;
  a.field('final_text').value = '新的安全正文';
  a.fire('input', {target:a.field('final_text')});
  assert.equal(a.field('review_context_confirmed').checked, false);
  assert.equal(a.field('audience_expansion_confirmed').checked, false);
  a.field('audience_expansion_confirmed').checked = true;
  a.fire('input', {target:a.field('audience_expansion_confirmed')});
  assert.equal(a.field('audience_expansion_confirmed').checked, true);
  assert.equal(a.field('review_context_confirmed').checked, false);
  a.field('review_context_confirmed').checked = true;
  a.fire('input', {target:a.field('review_context_confirmed')});
  assert.equal(a.field('audience_expansion_confirmed').checked, true);
  assert.equal(submit(a).defaultPrevented, false);
  a.children['[data-review-reset]'].fire('click');
  assert.equal(a.field('review_context_confirmed').checked, false);
  assert.equal(a.field('audience_expansion_confirmed').checked, false);
} else if (scenario === 'approve') {
  a.field('review_context_confirmed').checked = true;
  a.field('final_text').value = '修改后的正文';
  assert.equal(submit(a, 'approve').defaultPrevented, true);
  assert.match(a.children['[data-review-status]'].textContent, /原样批准/);
  assert.equal(unload().defaultPrevented, true);
  assert.equal(submit(a, 'edit').defaultPrevented, false);
} else if (scenario === 'other_edits') {
  b.field('final_text').value = '其他草稿的编辑';
  a.field('review_context_confirmed').checked = true;
  assert.equal(submit(a).defaultPrevented, true);
  assert.equal(submit(new Node()).defaultPrevented, true);
  assert.equal(alerts, 1);
  b.children['[data-review-reset]'].fire('click');
  assert.equal(b.field('final_text').value, '原草稿');
  assert.equal(submit(a).defaultPrevented, true); // unhandled retained copy still protected
  copy.children['[data-review-copy-discard]'].fire('click');
  assert.equal(copy.hidden, true);
  assert.equal(submit(a).defaultPrevented, false);
} else if (scenario === 'navigation') {
  assert.equal(unload().defaultPrevented, true);
  assert.equal(submit(new Node()).defaultPrevented, true);
  copy.children['[data-review-copy-discard]'].fire('click');
  assert.equal(unload().defaultPrevented, false);
  a.field('editor_notes').value = '新备注';
  a.field('review_context_confirmed').checked = true;
  a.fire('input', {target: a.field('editor_notes')});
  assert.equal(a.field('review_context_confirmed').checked, false);
  assert.equal(unload().defaultPrevented, true);
} else if (scenario === 'back') {
  a.field('final_text').value = '修改后的正文';
  a.field('review_context_confirmed').checked = true;
  assert.equal(submit(a).defaultPrevented, false);
  assert.equal(unload().defaultPrevented, false);
  window.fire('pageshow');
  assert.equal(unload().defaultPrevented, true);
} else if (scenario === 'canceled_navigation') {
  a.field('final_text').value = '修改后的正文';
  a.field('review_context_confirmed').checked = true;
  const e = submit(a);
  e.preventDefault(); // a later page handler canceled the accepted submission
  for (const cb of microtasks) cb();
  assert.equal(unload().defaultPrevented, true);
} else if (scenario === 'refresh_copy') {
  a.field('final_text').value = '保留这条审稿正文';
  assert.equal(submit(a, 'edit').defaultPrevented, true);
  assert.equal(submit(a, 'refresh-copy').defaultPrevented, false);
  assert.equal(a.field('review_context_confirmed').checked, false);
  assert.equal(unload().defaultPrevented, false);
  b.field('editor_notes').value = '其他草稿的编辑';
  assert.equal(submit(a, 'refresh-copy').defaultPrevented, true);
} else if (scenario === 'blocked_propagation') {
  a.field('final_text').value = '修改后的正文';
  a.field('review_context_confirmed').checked = true;
  const e = submit(a, 'approve');
  assert.equal(e.defaultPrevented, true);
  assert.equal(e.propagationStopped, true);
} else { throw new Error('Unknown behavior scenario'); }
