const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const {script, scenario} = JSON.parse(fs.readFileSync(0, 'utf8'));
class Element {
  constructor(props={}) { Object.assign(this,{listeners:{},dataset:{},value:'',hidden:false,checked:false},props); }
  addEventListener(type,fn) { (this.listeners[type] ||= []).push(fn); }
  fire(type,event={}) { for(const fn of this.listeners[type] || []) { fn(event);if(event.stopped) break; } }
  scrollIntoView() {} focus() { this.focused = true; } replaceChildren() { this.cleared = true; }
}
const document = new Element(), window = new Element(), copy = new Element(), output = new Element();
const restore = new Element(), discard = new Element(), form = new Element({method:'post'});
const inputs = Object.fromEntries(['narration_text','npc_outcome_stance','beat_outcome_override_reason',
  'expected_state_version','operator_id','visibility_scope','recipient_actor_id','npc_outcome_id',
  'confirmed_beat_id','resolve_player_action__a1','narration_recipient__i1','narration_confirmed',
  'audience_expansion_confirmed','npc_outcome_confirmed','npc_outcome_present',
  'beat_outcome_confirmed','beat_outcome_override_confirmed'].map(name=>[name,new Element({name})]));
for(const name of ['expected_state_version','operator_id']) Object.assign(inputs[name],{type:'hidden',value:'8'});
for(const name of ['visibility_scope','recipient_actor_id','npc_outcome_id','confirmed_beat_id'])
  Object.assign(inputs[name],{tagName:'SELECT',value:'old-selection'});
for(const [name,input] of Object.entries(inputs)) if(name.endsWith('confirmed') || name.includes('__') || name==='npc_outcome_present')
  Object.assign(input,{type:'checkbox',checked:true});
form.elements = Object.values(inputs);form.elements.namedItem = name=>inputs[name] ?? null;
const fields = ['narration_text','npc_outcome_stance','beat_outcome_override_reason'].map(name=>new Element({
  dataset:{narrationCopyField:name},value:name==='narration_text'?'\n 保留正文 <script>只是文字</script>\n':'保留说明',
}));
copy.querySelector = selector=>({'[data-narration-copy-status]':output,'[data-narration-copy-restore]':restore,
  '[data-narration-copy-discard]':discard}[selector]);
copy.querySelectorAll = ()=>fields;
document.querySelector = selector=>selector==='[data-narration-copy]'?copy:(scenario==='no_form'?null:form);
const jobs=[];vm.runInNewContext(script,{document,window,queueMicrotask:fn=>jobs.push(fn)});
const event = target=>({target,defaultPrevented:false,preventDefault(){this.defaultPrevented=true;},
  stopImmediatePropagation(){this.stopped=true;}});
const submit = target=>{const e=event(target);document.fire('submit',e);while(jobs.length)jobs.shift()();return e;};
const unload = ()=>{const e=event(window);window.fire('beforeunload',e);return e.defaultPrevented;};
if(scenario==='restore') {
  restore.fire('click');assert.equal(inputs.narration_text.value,fields[0].value);assert(inputs.narration_text.focused);
  for(const input of form.elements) { if(input.type==='checkbox') assert.equal(input.checked,false);
    if(input.tagName==='SELECT') assert.equal(input.value,''); }
  assert.equal(inputs.expected_state_version.value,'8');assert.equal(inputs.operator_id.value,'8');assert(unload());
} else if(scenario==='overwrite') {
  inputs.narration_text.value='另写的新正文';restore.fire('click');assert.equal(inputs.narration_text.value,'另写的新正文');
  assert(output.textContent.includes('未覆盖'));assert(submit(form).defaultPrevented);
} else if(scenario==='unresolved' || scenario==='no_form') {
  assert(submit(form).defaultPrevented);assert(submit(new Element({method:'post'})).defaultPrevented);
  assert(!submit(new Element({method:'get'})).defaultPrevented);assert(unload());
} else if(scenario==='adopted') {
  restore.fire('click');assert(submit(new Element({method:'post'})).defaultPrevented);assert(unload());
  assert(!submit(form).defaultPrevented);assert(!unload());
} else if(scenario==='discard') {
  restore.fire('click');discard.fire('click');assert(copy.hidden);assert(copy.cleared);
  assert.equal(inputs.narration_text.value,fields[0].value);assert(!submit(form).defaultPrevented);
} else if(scenario==='navigation') {
  assert(unload());restore.fire('click');assert(!submit(form).defaultPrevented);assert(!unload());
  window.fire('pageshow');assert(unload());
} else if(scenario==='canceled') {
  restore.fire('click');document.addEventListener('submit',e=>e.preventDefault());assert(submit(form).defaultPrevented);assert(unload());
} else if(scenario==='missing_field') {
  delete inputs.npc_outcome_stance;restore.fire('click');assert.equal(inputs.narration_text.value,'');assert(submit(form).defaultPrevented);
} else throw Error('unknown scenario');
process.stdout.write('ok');
