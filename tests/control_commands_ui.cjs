// Offline DOM/fetch harness: no browser, listener, or application services.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
class Element {
  constructor() { this.value = ''; this.children = []; this.events = {}; this.disabled = false; }
  addEventListener(name, callback) { this.events[name] = callback; }
  append(child) { this.children.push(child); }
  replaceChildren() { this.children = []; }
  setAttribute() {}
}
class Select extends Element {
  get value() { return this.children?.some(child => child.value === this.selected) ? this.selected : ''; }
  set value(value) { this.selected = value; }
}
const elements = new Map();
const element = selector => {
  if (!elements.has(selector)) elements.set(selector, ['#command-list', '#command-category'].includes(selector) ? new Select() : new Element());
  return elements.get(selector);
};
let revision = 'a'.repeat(64), responseText = '<script>sample</script>', postStatus = 200;
let posted, listCalls = 0, listStatus = 200, releaseList, delayList = false;
let inventoryEnabled = false;
const context = vm.createContext({
  document: {querySelector: element, querySelectorAll: () => [], createElement: () => new Element()},
  location: {hash: '#commands', replace: () => {}},
  addEventListener: () => {}, setInterval: () => {},
  fetch: async (url, options) => {
    if (url === '/control/api/status') return {status: 200, ok: true, json: async () => ({csrf:'token', status:{meangene:'unknown',channels:[],services:[]}})};
    if (options) {
      posted = {url, ...options, body:JSON.parse(options.body)};
      if (postStatus === 200) { responseText = posted.body.response; revision = 'b'.repeat(64); }
      if (postStatus === 409) { responseText = 'Concurrent edit'; revision = 'c'.repeat(64); }
      return {status:postStatus, ok:postStatus === 200, json:async () => ({error:postStatus === 503 ? 'Could not save custom commands. No changes were applied.' : 'Invalid response'})};
    }
    ++listCalls;
    if (delayList) await new Promise(resolve => { releaseList = resolve; });
    const custom = [{name:'hello',response:responseText},{name:'other',response:'World'}];
    return {status:listStatus, ok:listStatus === 200, json:async () => ({csrf:'token',revision,commands:custom,
      registry_available:inventoryEnabled,
      ...(inventoryEnabled ? {inventory:[...custom.map(row => ({...row,kind:'custom',category:'Custom Text',editable:true})),
        {name:'song',aliases:['np'],owner:'SongCog',category:'Songs/Media',kind:'builtin',editable:false},
        {name:'unknown',aliases:[],owner:null,category:'Other',kind:'builtin',editable:false}]} : {})})};
  }
});
const settle = () => new Promise(resolve => setImmediate(resolve));
async function select() {
  element('#command-list').value = 'hello';
  element('#command-list').events.change();
}
async function submit(text) {
  element('#command-response').value = text;
  await element('#command-form').events.submit({preventDefault(){}});
}
(async () => {
  vm.runInContext(fs.readFileSync('bot/control_static/dashboard.js','utf8'), context);
  await settle();
  assert.equal(element('#commands').hidden, false);
  assert.equal(element('#command-list').children.length, 2);
  await select();
  assert.equal(element('#command-response').value, '<script>sample</script>');
  element('#command-search').value = 'WORLD';
  element('#command-search').events.input();
  assert.equal(element('#command-list').children.length, 1);
  assert.equal(element('#command-list').children[0].value, 'other');
  assert.equal(element('#command-list').value, '');
  assert.equal(element('#command-save').disabled, true);
  element('#command-search').value = '';
  element('#command-search').events.input();
  await select();
  await submit('Edited response');
  assert.equal(posted.url, '/control/api/commands/hello');
  assert.equal(posted.headers['X-CSRF-Token'], 'token');
  assert.equal(posted.body.revision, 'a'.repeat(64));
  assert.deepEqual(Object.keys(posted.body).sort(), ['response','revision']);
  assert.equal(element('#command-message').textContent, 'Response saved.');
  assert.equal(element('#command-response').value, 'Edited response');
  postStatus = 409;
  const before = listCalls;
  await submit('Stale edit');
  assert.equal(listCalls, before + 1);
  assert.match(element('#command-message').textContent, /Commands changed.*review/);
  assert.equal(element('#command-response').value, 'Concurrent edit');
  for (const [status, message] of [[400,/Invalid response/],[401,/Session expired/],[403,/Security check failed/],[503,/Could not save/]]) {
    postStatus = status;
    await submit('Retry draft');
    assert.match(element('#command-message').textContent, message);
    assert.equal(element('#command-response').value, 'Retry draft');
  }
  delayList = true;
  const pending = element('#commands-refresh').events.click();
  assert.equal(element('#command-session').textContent, 'Loading commands...');
  assert.equal(element('#command-list').disabled, true);
  assert.equal(element('#command-search').disabled, true);
  assert.equal(element('#command-type').disabled, true);
  assert.equal(element('#command-category').disabled, true);
  await select(); // Even a queued change event cannot re-enable saving while loading.
  assert.equal(element('#command-save').disabled, true);
  releaseList(); await pending; delayList = false;
  assert.equal(element('#command-list').disabled, false);
  assert.equal(element('#command-type').disabled, false);
  assert.equal(element('#command-category').disabled, false);
  assert.equal(element('#command-save').disabled, false);
  postStatus = 409; listStatus = 503;
  await submit('Conflicting draft');
  assert.match(element('#command-message').textContent, /unavailable/);
  assert.equal(element('#command-list').value, '');
  assert.equal(element('#command-response').disabled, true);
  assert.equal(element('#command-save').disabled, true);
  listStatus = 200;
  await element('#commands-refresh').events.click();
  await select();
  assert.equal(element('#command-response').value, 'Concurrent edit');
  assert.equal(element('#command-save').disabled, false);
  inventoryEnabled = true;
  await element('#commands-refresh').events.click();
  assert.deepEqual(element('#command-category').children.map(row => row.value), ['', 'Custom Text', 'Other', 'Songs/Media']);
  for (const query of ['SONG', 'NP']) {
    element('#command-search').value = query;
    element('#command-search').events.input();
    assert.deepEqual(element('#command-list').children.map(row => row.value), ['builtin:song']);
  }
  element('#command-list').value = 'builtin:song';
  element('#command-list').events.change();
  assert.equal(element('#command-save').disabled, true);
  assert.equal(element('#command-response').disabled, true);
  assert.equal(element('#command-editor').hidden, true);
  assert.match(element('#command-details').textContent, /SongCog.*np/);
  const previousPost = posted;
  await submit('Cannot edit Python');
  assert.equal(posted, previousPost);
  element('#command-search').value = '';
  for (const [kind, category, expected] of [
    ['builtin', '', ['builtin:song', 'builtin:unknown']],
    ['builtin', 'Songs/Media', ['builtin:song']],
    ['builtin', 'Other', ['builtin:unknown']],
    ['custom', 'Songs/Media', []],
    ['custom', 'Custom Text', ['hello', 'other']]
  ]) {
    element('#command-type').value = kind;
    element('#command-type').events.change();
    element('#command-category').value = category;
    element('#command-category').events.change();
    assert.deepEqual(element('#command-list').children.map(row => row.value), expected);
  }
  const create = () => element('#command-create-form').events.submit({preventDefault(){}});
  async function test_existing_edit_with_inventory() {
    await select();
    postStatus = 200;
    const editRevision = revision;
    await submit('Edited with inventory');
    assert.equal(posted.url, '/control/api/commands/hello');
    assert.deepEqual(posted.body, {response:'Edited with inventory', revision:editRevision});
    assert.equal(element('#command-response').value, 'Edited with inventory');
    assert.equal(element('#command-editor').hidden, false);
    assert.equal(element('#command-save').disabled, false);
    assert.equal(element('#command-message').textContent, 'Response saved.');
    console.log('test_existing_edit_with_inventory passed');
  }
  await test_existing_edit_with_inventory();
  element('#command-create-name').value = '!New';
  element('#command-create-response').value = 'New response';
  postStatus = 200;
  const createRevision = revision;
  await create();
  assert.equal(posted.url, '/control/api/commands');
  assert.equal(posted.headers['X-CSRF-Token'], 'token');
  assert.deepEqual(posted.body, {name:'!New', response:'New response', revision:createRevision});
  assert.equal(element('#command-create-name').value, '');
  assert.equal(element('#command-create-response').value, '');
  assert.equal(element('#command-message').textContent, 'Custom text command created.');
  for (const [status, message] of [[400,/Invalid response/],[401,/Session expired/],[403,/Security check failed/],[503,/Could not save/],[409,/Commands changed.*review/]]) {
    postStatus = status;
    element('#command-create-name').value = 'draft';
    element('#command-create-response').value = 'Keep draft';
    await create();
    assert.match(element('#command-message').textContent, message);
    assert.equal(element('#command-create-name').value, 'draft');
    assert.equal(element('#command-create-response').value, 'Keep draft');
  }
  for (const [status, message] of [[401, /Session expired/], [403, /Security check failed/], [503, /unavailable/]]) {
    listStatus = status;
    await element('#commands-refresh').events.click();
    assert.equal(element('#command-session').textContent, 'Commands not loaded');
    assert.match(element('#command-message').textContent, message);
    assert.equal(element('#command-editor').hidden, true);
    assert.equal(element('#command-save').disabled, true);
    assert.equal(element('#command-create').disabled, true);
  }
  listStatus = 200;
  inventoryEnabled = false;
  await element('#commands-refresh').events.click();
  assert.equal(element('#command-create').disabled, true);
  const beforeDisabled = posted;
  await create();
  assert.equal(posted, beforeDisabled);
  const html = fs.readFileSync('bot/control_static/index.html', 'utf8');
  assert.ok(html.includes('<p>Control Center</p>'));
  assert.ok(!html.includes('Control Center ? Sprint 1'));
  assert.ok(!html.includes('Sign in / check session'));
  assert.equal(element('#command-session').textContent, 'Signed in · Commands loaded');
  assert.ok(html.includes('Create Custom Text Command'));
  element('#command-type').value = '';
  element('#command-category').value = '';
  vm.runInContext(`commandRows = Array.from({length: 5003}, (_, i) => ({
    name: 'item' + String(i).padStart(5, '0'), kind: i % 2 ? 'custom' : 'builtin',
    category: i % 3 ? 'SFX' : 'Songs/Media', owner: 'Owner' + i, aliases: ['alias' + i], response: ''
  })); updateCommandCategories(); filterCommands();`, context);
  assert.equal(element('#command-list').children.length, 50);
  assert.match(element('#command-count').textContent, /Showing 1–50 of 5003/);
  element('#command-next').events.click();
  assert.equal(element('#command-list').children.length, 50);
  assert.match(element('#command-count').textContent, /Showing 51–100/);
  element('#command-list').value = 'builtin:item00050';
  element('#command-list').events.change();
  assert.equal(element('#command-editor').hidden, true);
  element('#command-search').events.input(); // Same query still returns to page one.
  assert.match(element('#command-count').textContent, /Page 1 of 101/);
  assert.match(element('#command-count').textContent, /5003 total/);
  assert.equal(element('#command-list').value, '');
  assert.equal(element('#command-save').disabled, true);
  vm.runInContext('commandPage = 999; filterCommands();', context);
  assert.equal(element('#command-list').children.length, 3);
  assert.equal(element('#command-next').disabled, true);
  element('#command-search').value = 'alias42';
  element('#command-type').value = 'builtin';
  element('#command-category').value = 'Songs/Media';
  element('#command-search').events.input();
  assert.deepEqual(element('#command-list').children.map(row => row.value), [42,420,426,4200,4206,4212,4218,4224,4230,4236,4242,4248,4254,4260,4266,4272,4278,4284,4290,4296].map(i => 'builtin:item' + String(i).padStart(5, '0')));
  assert.match(element('#command-count').textContent, /Page 1 of 1/);
  for (const query of ['ITEM00042', 'ALIAS42', 'OWNER42']) {
    element('#command-search').value = query;
    element('#command-search').events.input();
    assert.ok(element('#command-list').children.some(row => row.value === 'builtin:item00042'));
  }
  element('#command-search').value = 'no such command';
  element('#command-search').events.input();
  assert.equal(element('#command-list').children.length, 0);
  assert.equal(element('#command-count').textContent, '0 matching commands (5003 total)');
  assert.equal(element('#command-previous').disabled, true);
  assert.equal(element('#command-next').disabled, true);
  assert.equal(vm.runInContext(`(() => {
    const ties = [
      {name:'Same', kind:'builtin', owner:'B', aliases:['b']},
      {name:'Same', kind:'builtin', owner:'A', aliases:['z']},
      {name:'Same', kind:'builtin', owner:'A', aliases:['a']},
      {name:'Same', kind:'custom', response:'b'},
      {name:'Same', kind:'custom', response:'a'}, {name:'same', kind:'builtin'}
    ];
    const all = [...commandRows, ...ties];
    const sorted = rows => rows.slice().sort(compareCommands);
    return JSON.stringify(sorted(all)) === JSON.stringify(sorted(all.slice().reverse())) &&
      sorted(ties)[0].aliases[0] === 'a';
  })()`, context), true);
  console.log('Sprint 4: 5,003-row pagination, bounds, search, composed filters, tie sorting, session copy and selection passed.');
  console.log('Commands UI: existing 9 scenarios plus inventory, canonical/alias search, type/category filters, read-only enforcement, creation, creation errors/conflicts, and unavailable registry passed.');
})().catch(error => { console.error(error); process.exitCode = 1; });
