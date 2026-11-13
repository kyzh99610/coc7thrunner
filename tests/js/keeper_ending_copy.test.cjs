const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const {script, scenario} = JSON.parse(fs.readFileSync(0, 'utf8'));
class Element {
  constructor(props={}) { Object.assign(this, {listeners:{}, dataset:{}, hidden:false, value:'', defaultValue:'', checked:false}, props); }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  fire(type, event={}) { for(const fn of this.listeners[type] || []) { fn(event); if(event.stopped) break; } }
  scrollIntoView() {} focus() { this.focused=true; } replaceChildren() { this.cleared=true; }
}
class Form extends Element { getAttribute(key) { return key==='method' ? 'post' : null; } }
const document = new Element(), window = new Element(), output = new Element();
const copy = new Element({dataset:{endingConclusionId:'ending-original'}}), restore = new Element(), discard = new Element();
const inputs = Object.fromEntries(['public_epilogue', 'keeper_note', 'override_reason'].map(name=>[name,
  new Element({name, tagName:'TEXTAREA', value:name==='public_epilogue'?'模组原始尾声':'', defaultValue:name==='public_epilogue'?'模组原始尾声':''})]));
Object.assign(inputs, {
  conclusion_id:new Element({type:'hidden',value:'ending-original'}),
  expected_state_version:new Element({type:'hidden',value:'8'}),
  operator_id:new Element({type:'hidden',value:'keeper-current'}),
  resolution_confirmed:new Element({type:'checkbox',checked:true}),
  override_confirmed:new Element({type:'checkbox',checked:true}),
});
const form = new Form(), other = new Form();
form.elements = Object.values(inputs); form.elements.namedItem = name=>inputs[name] ?? null;
other.elements = [new Element({type:'hidden',name:'conclusion_id',value:'ending-other'})];
other.elements.namedItem = name=>other.elements.find(e=>e.name===name) ?? null;
const fields = ['public_epilogue','keeper_note','override_reason'].map(name=>new Element({
  dataset:{endingCopyField:name}, value:'\n 保留的 '+name+' <script>只是文字</script>\n',
}));
const privateSection = {open:false};
const privateName = 'personal_epilogue__e8b083e69fa5e59198';
if (scenario === 'personal') {
  inputs[privateName] = new Element({tagName:'TEXTAREA',closest: () => privateSection});
  fields.push(new Element({dataset:{endingCopyField:privateName},value:'仅对这位调查员可见'}));
}
copy.querySelector = key=>({'[data-ending-copy-status]':output,'[data-ending-copy-restore]':restore,
  '[data-ending-copy-discard]':discard}[key]);
copy.querySelectorAll = ()=>fields;
document.querySelector = ()=>copy;
document.querySelectorAll = ()=>scenario==='no_form'?[other]:[other, form];
const jobs=[];
vm.runInNewContext(script,{document,window,HTMLFormElement:Form,queueMicrotask:fn=>jobs.push(fn)});
const event = target=>({target,defaultPrevented:false,preventDefault(){this.defaultPrevented=true;},stopImmediatePropagation(){this.stopped=true;}});
const submit = target=>{const e=event(target);document.fire('submit',e);while(jobs.length)jobs.shift()();return e;};
const unload = ()=>{const e=event(window);window.fire('beforeunload',e);return e.defaultPrevented;};
if(scenario==='restore' || scenario==='personal') {
  restore.fire('click');
  for(const field of fields) assert.equal(inputs[field.dataset.endingCopyField].value,field.value);
  assert.equal(inputs.resolution_confirmed.checked,false);assert.equal(inputs.override_confirmed.checked,false);
  assert.equal(inputs.expected_state_version.value,'8');assert.equal(inputs.operator_id.value,'keeper-current');
  assert.equal(inputs.conclusion_id.value,'ending-original');assert.equal(other.elements[0].value,'ending-other');
  assert(inputs.public_epilogue.focused);assert(unload());
  if (scenario==='personal') assert(privateSection.open);
} else if(scenario==='overwrite' || scenario==='blank_edit') {
  const edit = scenario==='overwrite'?'我在当前表单另写了结局':'';
  inputs.public_epilogue.value=edit;restore.fire('click');
  assert.equal(inputs.public_epilogue.value,edit);assert.equal(inputs.keeper_note.value,'');
  assert(output.textContent.includes('未覆盖'));assert(submit(form).defaultPrevented);
} else if(scenario==='unresolved' || scenario==='no_form') {
  if(scenario==='no_form') restore.fire('click');
  assert.equal(inputs.public_epilogue.value,'模组原始尾声');
  assert(submit(form).defaultPrevented);
  assert(submit(other).defaultPrevented);assert(unload());
} else if(scenario==='adopted') {
  restore.fire('click');assert(submit(other).defaultPrevented);assert(unload());
  assert(!submit(form).defaultPrevented);assert(!unload());
} else if(scenario==='discard') {
  discard.fire('click');assert(copy.hidden && copy.cleared);assert(!submit(other).defaultPrevented);
} else if(scenario==='navigation') {
  assert(unload());restore.fire('click');assert(!submit(form).defaultPrevented);assert(!unload());
  window.fire('pageshow');assert(unload());
} else if(scenario==='canceled') {
  restore.fire('click');document.addEventListener('submit',e=>e.preventDefault());
  assert(submit(form).defaultPrevented);assert(unload());
} else if(scenario==='missing_field') {
  delete inputs.override_reason;restore.fire('click');assert.equal(inputs.public_epilogue.value,'模组原始尾声');
  assert(output.textContent.includes('字段已变化'));assert(submit(form).defaultPrevented);
} else if(scenario==='method_shadow') {
  other.method = new Element({name:'method'});assert(submit(other).defaultPrevented);
  assert(!submit(new Element({method:'post'})).defaultPrevented);assert(unload());
} else throw new Error('unknown scenario');
process.stdout.write('ok');
