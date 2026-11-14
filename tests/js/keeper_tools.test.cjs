const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {script, scenario} = JSON.parse(fs.readFileSync(0, 'utf8'));
class Element {
  constructor(parentElement=null, details=false, tool=false) {
    Object.assign(this, {parentElement, details, tool, open:false, listeners:{}, scrolls:0});
  }
  matches(selector) { return selector === 'details' ? this.details : this.details && this.tool; }
  closest(selector) {
    for(let n=this;n;n=n.parentElement) if(selector === '[data-keeper-tool]' && n.tool) return n;
    return null;
  }
  addEventListener(type, callback) { (this.listeners[type] ||= []).push(callback); }
  fire(type, event={}) { for(const callback of this.listeners[type] || []) callback(event); }
  scrollIntoView() { this.scrolls++; }
}
const group = new Element(null,true,true), nested = new Element(group,true);
const form = new Element(nested), unrelated = new Element(null,true);
const input = {value:'未提交正文',checked:false}, window = new Element(), document = new Element();
window.location = new URL('http://127.0.0.1:8000/keeper?receipt=one#narration');
document.getElementById = id=>({narration:form,group,unrelated}[id] || null);
vm.runInNewContext(script, {document,window,URL});
const reset=()=>{ group.open=false;nested.open=false;form.scrolls=0;group.scrolls=0; };
const click=(href,extra={})=>{
  const link={href:new URL(href,window.location.href).href,target:'',hasAttribute:()=>false};
  document.fire('click',{button:0,target:{closest:()=>link},...extra});
};
if(scenario === 'initial') {
  assert(group.open && nested.open);assert.equal(form.scrolls,1);
} else if(scenario === 'group') {
  reset();click('#group');assert(group.open);assert(!nested.open);assert.equal(group.scrolls,1);
} else if(scenario === 'same_hash') {
  reset();click('#narration');assert(group.open && nested.open);assert.equal(form.scrolls,1);
  click('#narration');assert(group.open && nested.open);assert.equal(form.scrolls,2);
} else if(scenario === 'history') {
  reset();window.fire('hashchange');assert(group.open && nested.open);
  reset();window.fire('pageshow');assert(group.open && nested.open);
} else if(scenario === 'malformed') {
  for(const hash of ['#%E0%A4%A','#missing','#','']) {
    reset();window.location.hash=hash;window.fire('hashchange');assert(!group.open && !nested.open);
  }
} else if(scenario === 'scope') {
  reset();click('http://127.0.0.1:8001/keeper?receipt=one#narration');assert(!group.open);
  click('/elsewhere#narration');assert(!group.open);
  click('?receipt=another#narration');assert(!group.open);
  click('#unrelated');assert(!unrelated.open);
} else if(scenario === 'modified') {
  for(const extra of [{defaultPrevented:true},{ctrlKey:true},{metaKey:true},{altKey:true},{shiftKey:true},{button:1}]) {
    reset();click('#narration',extra);assert(!group.open);
  }
} else if(scenario === 'preserve') {
  reset();window.CocKeeperTools.reveal(form);
  assert(group.open && nested.open);assert.equal(form.scrolls,0);
  group.open=false;group.open=true;assert.equal(input.value,'未提交正文');assert.equal(input.checked,false);
  assert.equal(window.CocKeeperTools.reveal(null),false);
} else throw Error('Unknown scenario');
process.stdout.write('ok');
