const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('bot/overlay_static/fishing/fishing.js', 'utf8');
const css = fs.readFileSync('bot/overlay_static/fishing/fishing.css', 'utf8');
const start = source.indexOf('  function applyBoatAppearance(');
const end = source.indexOf('  function boat(a)', start);
const context = vm.createContext({});
vm.runInContext(source.slice(start, end), context);
function element() {
  const classes = new Set(['boat', 'moving', 'tier-4']);
  classes.remove = (...items) => items.forEach(item => classes.delete(item));
  classes.toggle = (item, on) => on ? classes.add(item) : classes.delete(item);
  return {classList: classes};
}
for (let tier = 1; tier <= 9; tier++) {
  for (const sheriff of [false, true]) {
    const el = element();
    context.applyBoatAppearance(el, {boat_tier: 9, selected_boat_tier: tier, sheriff_cosmetic: sheriff, display_name: 'DeputyDawg777'});
    assert.deepEqual([...el.classList].filter(c => /^tier-/.test(c)), [`tier-${tier}`]);
    assert.equal(el.classList.has('sheriff-boat'), sheriff);
    assert.equal(el.classList.has('sheriff-yacht'), sheriff && tier === 4);
    assert(el.classList.has('moving'));
    assert(css.includes(`.boat.tier-${tier} .boat-model .boat-art`));
  }
}
const legacy = element();
context.applyBoatAppearance(legacy, {boat_tier: 4, display_name: ' DeputyDawg777 '});
assert(legacy.classList.has('sheriff-yacht'));
context.applyBoatAppearance(legacy, {boat_tier: 9, selected_boat_tier: 1, sheriff_cosmetic: false, display_name: 'DeputyDawg777'});
assert(!legacy.classList.has('sheriff-yacht'));
assert(!legacy.classList.has('sheriff-boat'));
// The replacement has one shared model, with no legacy geometry beneath it.
assert.equal((css.match(/\.boat-model\{--c:/g) || []).length, 1);
assert(!/\.boat\.tier-\d \.boat-art\s*\{/.test(css));
assert(!/\.(compact|afk) \.(person|rod|fishing-line)\s*\{/.test(css));
assert(!css.includes('sheriffLightbar'));
assert(!css.includes('sheriff-yacht:'));
assert(css.includes('transform:scale(1.4423077,1.5151515)'));
assert(css.includes('animation:boatCastLeft .65s'));
assert(css.includes('animation:boatLineLeft 1.25s'));
assert(css.includes('.boat.sunk { animation:sink .9s forwards!important; }'));
assert(css.includes('animation:bob 2.3s'));
assert(css.includes('animation-name:bobLeft'));
assert(css.includes('.compact .boat { width:104px; height:66px; }'));
assert(css.includes('.afk .boat { width:150px; height:100px; }'));
for (let tier = 1; tier <= 9; tier++) {
  assert(css.includes(`.boat.sheriff-boat.tier-${tier} .boat-model .boat-siren`));
  assert(css.includes(`.boat.sheriff-boat.tier-${tier} .boat-model .boat-sheriff-label`));
}
// Sheriff cosmetics must never replace hull geometry or Tier 6's twin motors.
const rules = [...css.replace(/\/\*[\s\S]*?\*\//g, '').matchAll(/([^{}]+)\{([^{}]*)\}/g)];
for (const [, selector] of rules) {
  if (selector.includes('.sheriff-boat')) {
    assert(!/\.boat-(art|details|gear)(?:[:\s]|$)/.test(selector), selector);
  }
}
assert(css.includes('box-shadow:7px 1px #26323a'));
assert(css.includes('height:24px;')); // Connected T-top supports.
assert(css.includes('repeating-linear-gradient(-45deg, transparent 0 3px, #172632 3px 4px)'));
assert(source.includes('class="boat-model"'));
assert(source.includes('class="boat-gear"'));
assert(source.includes('class="boat-siren"'));
assert(source.includes('class="boat-sheriff-label">SHERIFF'));
assert(source.includes('msg.kind==="boat_selected"&&el)applyBoatAppearance(el,p)'));
assert(source.includes('m.type==="fishing_state"'));
assert(source.includes('m.type==="fishing_event"'));
console.log('Fishing renderer: all 9 hulls, Sheriff variants, legacy state and selected events passed.');

// Execute the complete renderer with DOM and websocket boundaries replaced.
// This exercises the real onmessage -> snapshot/event -> hull path in both modes.
for (const mode of ['compact', 'afk']) {
  class Element {
    constructor() {
      this.classList = element().classList;
      this.classList.clear();
      this.dataset = {};
      this.style = {setProperty() {}};
      this.children = [];
    }
    set className(value) { this.classList.clear(); value.split(/\s+/).forEach(c => this.classList.add(c)); }
    appendChild(child) { this.children.push(child); child.parent = this; }
    remove() { if (this.parent) this.parent.children = this.parent.children.filter(child => child !== this); }
    addEventListener() {}
    querySelector() { return null; }
  }
  const elements = new Map();
  const get = id => { if (!elements.has(id)) elements.set(id, new Element()); return elements.get(id); };
  const body = new Element();
  body.classList.contains = name => body.classList.has(name);
  body.classList.add(mode);
  let socket;
  const runtime = vm.createContext({
    document: {body, getElementById: get, createElement: () => new Element()},
    WebSocket: class { constructor() { socket = this; } send(value) { this.sent = JSON.parse(value); } },
    location: {protocol: 'http:', host: 'offline.invalid'},
    addEventListener() {}, setTimeout() {}, requestAnimationFrame() {},
    innerWidth: 1920, innerHeight: 1080,
    crypto: {getRandomValues(values) { values.fill(0); return values; }},
  });
  vm.runInContext(source, runtime);
  socket.onopen();
  assert.deepEqual(socket.sent, {type: 'request_fishing_state'});
  const send = message => socket.onmessage({data: JSON.stringify(message)});
  const state = angler => send({type: 'fishing_state', version: 1, enabled: true, weather: 'sunny', anglers: [angler]});
  for (const sheriff of [false, true]) {
    for (let tier = 1; tier <= 9; tier++) {
      const angler = {user_id:'42', active:true, boat_tier:9, selected_boat_tier:tier, sheriff_cosmetic:sheriff, display_name:'DeputyDawg777'};
      state(angler);
      assert(get('fishingPower').innerHTML.includes('Lifetime Gold unlocks boats; select with !fish boat.'));
      const hull = get('boats').children[0];
      assert(hull.classList.has(`tier-${tier}`));
      assert.equal(hull.classList.has('sheriff-boat'), sheriff);
      const selected = tier === 9 ? 1 : tier + 1;
      const event = {type:'fishing_event', version:1, kind:'boat_selected', event_id:`${sheriff}-${tier}`, payload:{...angler, selected_boat_tier:selected}};
      send(event);
      assert(hull.classList.has(`tier-${selected}`));
      assert(!hull.classList.has(`tier-${tier}`));
      assert.equal(hull.classList.has('sheriff-yacht'), sheriff && selected === 4);
      send({...event, payload:angler}); // Duplicate event must not undo selection.
      assert(hull.classList.has(`tier-${selected}`));
    }
  }
  state({user_id:'42',active:true,boat_tier:4,display_name:' DeputyDawg777 '});
  assert(get('boats').children[0].classList.has('sheriff-yacht'));
  send({type:'fishing_event',kind:'boat_selected',event_id:'absent',payload:{user_id:'absent',boat_tier:9,selected_boat_tier:9}});
  send({type:'fishing_state',enabled:false,weather:'sunny',anglers:[]});
  assert.equal(get('boats').children.length, 0);
}
console.log('Fishing renderer: full compact/AFK websocket dispatch, snapshots, selections and deduplication passed.');
