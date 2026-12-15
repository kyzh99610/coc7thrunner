const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { script, scenario } = JSON.parse(fs.readFileSync(0, "utf8"));
class Element { closest() { return this; } }
class Button extends Element {
  constructor(attrs) { super(); this.attrs = attrs; }
  getAttribute(key) { return this.attrs[key] || ""; }
}
class TextArea extends Element {
  constructor(value, maxLength = 1200) { super(); this.value = value; this.maxLength = maxLength; this.events = []; }
  focus() { this.focused = true; }
  setSelectionRange(start, end) { this.selection = [start, end]; }
  dispatchEvent(event) { this.events.push(event.type); }
}
const handlers = new Map();
const source = new TextArea("GO TO THE INN");
const target = new TextArea("KEEP MY OWN PLAN");
const status = { textContent: "idle" };
const nodes = { source, target, status };
const trigger = new Button({
  "data-adopt-source": "source", "data-adopt-target": "target", "data-adopt-mode": "append",
  "data-adopt-status": "status", "data-adopt-status-text": "NOT SUBMITTED",
});
const travel = { value: "", options: [{value: "inn"}], events: [], dispatchEvent(e) { this.events.push(e.type); } };
const privateChoice = { checked: false, events: [], dispatchEvent(e) { this.events.push(e.type); } };
if (scenario.startsWith("travel_")) {
  trigger.attrs["data-adopt-private-action"] = "true";
  if (!scenario.startsWith("travel_private")) trigger.attrs["data-adopt-travel-destination"] = "inn";
  const controls = { travel_destination_scene_id: travel, private_action: privateChoice };
  target.form = {
    elements: { namedItem: name => controls[name] },
    querySelectorAll: selector => selector === "[data-compare-clue]" && scenario === "travel_comparison"
      ? [{value:"second-evidence"}] : [],
  };
  if (scenario === "travel_unknown") travel.options = [];
  if (scenario === "travel_existing") travel.value = "my-other-destination";
  if (scenario === "travel_reference") controls.clue_id = {value:"known-clue"};
  if (scenario === "travel_length") target.maxLength = 16;
  if (scenario === "travel_private_existing") travel.value = "my-other-destination";
  if (scenario === "travel_private_ready") delete controls.travel_destination_scene_id;
  if (scenario === "travel_private_no_privacy") delete controls.private_action;
}
if (scenario === "maxlength") target.maxLength = 16;
if (scenario === "replace") trigger.attrs["data-adopt-mode"] = "";
if (scenario === "missing_target") delete nodes.target;
const document = {
  addEventListener(type, callback) { handlers.set(type, callback); },
  getElementById(id) { return nodes[id] || null; },
};
vm.runInNewContext(script, {
  document, Element, HTMLButtonElement: Button, HTMLTextAreaElement: TextArea,
  HTMLFormElement: class {}, Event: class { constructor(type) { this.type = type; } },
  window: { requestAnimationFrame() { throw Error("Must not submit a form"); } },
  fetch() { throw Error("Must not call transport"); },
});
handlers.get("click")({ target: trigger });
if (scenario === "travel_ready") {
  assert.equal(target.value, "KEEP MY OWN PLAN\nGO TO THE INN");
  assert.equal(travel.value, "inn"); assert.equal(privateChoice.checked, true);
  assert.deepEqual(travel.events, ["change"]); assert.deepEqual(privateChoice.events, ["change"]);
  assert(status.textContent.includes("尚未提交"));
} else if (scenario === "travel_private_ready") {
  assert.equal(target.value, "KEEP MY OWN PLAN\nGO TO THE INN");
  assert.equal(privateChoice.checked, true);
  assert.deepEqual(travel.events, []); assert.deepEqual(privateChoice.events, ["change"]);
} else if (scenario.startsWith("travel_")) {
  assert.equal(target.value, "KEEP MY OWN PLAN"); assert.equal(privateChoice.checked, false);
  assert.equal(travel.value, scenario.endsWith("_existing") ? "my-other-destination" : "");
  assert.deepEqual(travel.events, []); assert.deepEqual(target.events, []);
} else if (scenario === "maxlength") {
  assert.equal(target.value, "KEEP MY OWN PLAN");
  assert.notEqual(status.textContent, "NOT SUBMITTED");
  assert.deepEqual(target.events, []);
} else if (scenario === "missing_target") {
  assert.equal(target.value, "KEEP MY OWN PLAN");
  assert.equal(status.textContent, "idle");
} else if (scenario === "replace") {
  assert.equal(target.value, source.value);
} else {
  const expected = "KEEP MY OWN PLAN\nGO TO THE INN";
  assert.equal(target.value, expected);
  assert.equal(status.textContent, "NOT SUBMITTED");
  assert.deepEqual(target.events, ["input"]);
  if (scenario === "duplicate") {
    handlers.get("click")({ target: trigger });
    assert.equal(target.value, expected);
  }
}
