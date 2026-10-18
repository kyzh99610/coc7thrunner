const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const {script, scenario} = JSON.parse(fs.readFileSync(0, 'utf8'));
class Element {
  constructor() { Object.assign(this, {listeners: {}, children: [], style: {}, dataset: {}, disabled: false,
    readOnly: false, type: 'text', value: '', defaultValue: '', textContent: ''}); }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  async fire(type, event = {}) {
    for (const fn of this.listeners[type] || []) fn(event);
    for (let i = 0; i < 20; i++) await Promise.resolve();
  }
  scrollIntoView() {}
}
class Form extends Element { constructor() { super(); this.method = 'post'; } }
const nodes = Object.fromEntries(['keeper-arrivals', 'keeper-arrivals-status', 'keeper-arrivals-check',
  'keeper-arrivals-pause', 'keeper-arrivals-items', 'keeper-arrivals-count', 'keeper-arrivals-waiting'].map(id=>[id,new Element()]));
nodes['keeper-arrivals'].dataset = {session: 's1', keeper: 'k1', version: '1'};
if(scenario==='completed') nodes['keeper-arrivals'].dataset.status='completed';
const form = new Form(), text = new Element(); text.value = '未提交的私密裁定'; text.selectionStart = 4;
const versionInput = new Element(); versionInput.type = 'hidden'; versionInput.value = '1';
const document = new Element(), window = new Element(); document.hidden = false; document.activeElement = text;
document.getElementById = id => nodes[id];
document.querySelectorAll = () => [text, versionInput];
document.createElement = () => new Element();
const jobs = new Map(); let nextId = 0, calls = 0, deferred = false, release = null;
const requests = [];
const body = (version=2) => ({session_id:'s1',keeper_id:'k1',state_version:version,read_only:true,changed:true,status:'active',
  pending_count:1,waiting_names:['周岚'],actions:[{action_id:'a1',actor_name:'林舟',location:'码头',audience:'仅本人和 Keeper',
    stage:'待 Keeper 裁定',text:'<script>不应执行</script>'}]});
let data = body(), code = 200, fail = false;
const context = {document, window, HTMLFormElement:Form, URL, AbortController, queueMicrotask,
  location:{origin:'http://127.0.0.1:8957',href:'http://127.0.0.1:8957/app/sessions/s1/keeper'},
  setTimeout:(fn,delay)=>{const id=++nextId;jobs.set(id,{fn,delay});return id;},clearTimeout:id=>jobs.delete(id),
  fetch:async(url,opts)=>{calls++;requests.push({url:String(url),opts});if(deferred) await new Promise(r=>release=r);
    if(fail) throw Error('offline'); return {status:code,ok:code===200,headers:{get:()=> 'application/json'},json:async()=>data};}};
vm.runInNewContext(script,context);
const check = () => nodes['keeper-arrivals-check'].fire('click');
const status = () => nodes['keeper-arrivals-status'].textContent;
const submitEvent = () => ({target:form,defaultPrevented:false,preventDefault(){this.defaultPrevented=true;},stopImmediatePropagation(){}});
(async () => {
if(scenario==='completed') {
  assert.equal(jobs.size,0);await check();assert.equal(calls,0);
  assert(nodes['keeper-arrivals-check'].disabled);assert(nodes['keeper-arrivals-pause'].disabled);
  await nodes['keeper-arrivals-pause'].fire('click');await window.fire('pageshow',{persisted:true});
  await document.fire('visibilitychange');assert.equal(calls,0);assert.equal(jobs.size,0);
  const event=submitEvent();await document.fire('submit',event);assert(!event.defaultPrevented);
} else if(scenario==='completed_transition') {
  data=body();data.status='completed';data.waiting_names=[];data.actions=[];data.pending_count=0;
  await check();assert(status().includes('本局已结束'));assert(status().includes('原输入仍在'));
  assert.equal(jobs.size,0);const count=calls;await check();assert.equal(calls,count);
  assert(!nodes['keeper-arrivals-waiting'].textContent.includes('尚待声明'));
  const event=submitEvent();await document.fire('submit',event);assert(event.defaultPrevented);
  assert.equal(text.value,'未提交的私密裁定');assert.equal(versionInput.value,'1');
  await window.fire('pagehide');await window.fire('pageshow',{persisted:true});assert.equal(calls,count);
} else if(scenario==='paused_status') {
  data=body();data.status='paused';data.waiting_names=[];
  await check();assert(status().includes('本局已暂停'));
  assert(!nodes['keeper-arrivals-waiting'].textContent.includes('尚待声明'));
  data={session_id:'s1',keeper_id:'k1',state_version:2,read_only:true,changed:false};
  await check();assert(status().includes('本局已暂停'));
  data=body(3);await check();assert(status().includes('新进展'));
  assert(nodes['keeper-arrivals-waiting'].textContent.includes('尚待声明'));
} else if(scenario==='updates') {
  await check();
  assert.equal(text.value,'未提交的私密裁定');assert.equal(text.selectionStart,4);assert.equal(document.activeElement,text);
  assert.equal(versionInput.value,'1');assert(status().includes('旧版本'));
  const card=nodes['keeper-arrivals-items'].children[0];
  assert.equal(card.children[2].textContent,'<script>不应执行</script>');
  assert.equal(card.children[3].href,'/app/sessions/s1/keeper#keeper-manual-narration');
  assert.equal(card.children[3].target,'_blank');assert.equal(card.children[3].rel,'noopener noreferrer');
  const event=submitEvent();await document.fire('submit',event);assert(event.defaultPrevented);
  assert(requests.every(r=>r.opts.method==='GET'&&r.opts.cache==='no-store'&&r.opts.redirect==='error'));
} else if(scenario==='authority') {
  code=403;await check();assert(nodes['keeper-arrivals-check'].disabled);assert(nodes['keeper-arrivals-pause'].disabled);
  const count=calls;await check();assert.equal(calls,count);
  const event=submitEvent();await document.fire('submit',event);assert(event.defaultPrevented);assert.equal(text.value,'未提交的私密裁定');
} else if(scenario==='invalid') {
  for(const mutate of [d=>d.session_id='wrong',d=>d.keeper_id='wrong',d=>d.read_only=false,
    d=>d.actions[0].text={},d=>d.state_version=0,d=>d.changed='true',d=>d.waiting_names=[{},{}]]) {
    data=body();mutate(data);await check();assert.equal(nodes['keeper-arrivals-items'].children.length,0);
    assert.equal(versionInput.value,'1');assert.equal(text.value,'未提交的私密裁定');
  }
} else if(scenario==='lifecycle') {
  document.hidden=true;await document.fire('visibilitychange');await check();assert.equal(calls,0);
  document.hidden=false;data=body(1);await document.fire('visibilitychange');assert.equal(calls,1);
  await nodes['keeper-arrivals-pause'].fire('click');assert.equal(jobs.size,0);
  data={session_id:'s1',keeper_id:'k1',state_version:1,read_only:true,changed:false};
  await nodes['keeper-arrivals-pause'].fire('click');assert.equal(calls,2);
  assert(status().includes('正在接收'));assert(!status().includes('已暂停'));
  await window.fire('pagehide');assert.equal(jobs.size,0);
  await window.fire('pageshow',{persisted:true});assert.equal(calls,3);
} else if(scenario==='bounded') {
  text.value=text.defaultValue;data={session_id:'s1',keeper_id:'k1',state_version:1,read_only:true,changed:false};
  for(let i=0;i<721;i++) await check();assert.equal(calls,721); // Manual check explicitly renews the budget.
  // Automatic timer execution must stop after a finite window.
  await nodes['keeper-arrivals-pause'].fire('click');await nodes['keeper-arrivals-pause'].fire('click');
  let fired=0;
  while([...jobs.values()].some(job=>job.delay===5000)&&fired<730) {
    const entry=[...jobs].find(([,job])=>job.delay===5000);jobs.delete(entry[0]);entry[1].fn();
    for(let j=0;j<20;j++) await Promise.resolve();fired++;
  }
  assert(fired<=720);assert.equal(jobs.size,0);assert(status().includes('已暂停'));
} else if(scenario==='single_flight') {
  deferred=true;await check();await check();assert.equal(calls,1);release();
  for(let i=0;i<30;i++) await Promise.resolve();assert.equal(calls,1);
} else if(scenario==='dirty_navigation') {
  let event=submitEvent();await window.fire('beforeunload',event);assert(event.defaultPrevented);
  const post=submitEvent();post.defaultPrevented=true;await document.fire('submit',post);
  event=submitEvent();await window.fire('beforeunload',event);assert(event.defaultPrevented);
  text.value=text.defaultValue;event=submitEvent();await window.fire('beforeunload',event);assert(!event.defaultPrevented);
} else throw Error('unknown scenario');
console.log('OK '+scenario);
})().catch(error => { console.error(error); process.exitCode = 1; });
