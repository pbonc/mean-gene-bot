let csrf = '';
const cards = document.querySelector('#cards');
const names = {'dashboard':'Dashboard','commands':'Commands','srx':'SRX','playlists':'Playlists','controls':'Controls','wheel':'Wheel','raffle':'Raffle','audio-media':'Audio/Media','logs':'Logs','settings':'Settings'};
function page() {
  const key = location.hash.slice(1) || 'dashboard';
  document.querySelector('#title').textContent = names[key] || 'Dashboard';
  const dashboard = !names[key] || key === 'dashboard';
  cards.hidden = !dashboard;
  document.querySelector('#commands').hidden = key !== 'commands';
  if (key === 'commands') loadCommands();
  document.querySelector('#notice').textContent = dashboard ? 'Observed runtime evidence; no provider health probes.' : key === 'controls' ? 'Counter, raffle status and GameWatch.' : key === 'srx' ? 'Live SRX queue, playback and Splice. Actions run the same code as chat commands.' : key === 'playlists' ? 'Ordered SRX playlists. Songs play in the order added.' : key === 'logs' ? 'Read-only tail of the current log. Secrets are masked.' : key === 'commands' ? 'Browse built-in commands (read-only) and create or edit custom text commands.' : 'Sprint 1 placeholder · Read-only. No controls are available on this page.';
  document.querySelectorAll('nav a').forEach(a => a.setAttribute('aria-current', a.hash === '#' + key ? 'page' : 'false'));
}
async function refresh() {
  try {
    const response = await fetch('/control/api/status');
    if (response.status === 401) { location.replace('/control/login'); return; }
    if (!response.ok) throw new Error();
    const data = await response.json(); csrf = data.csrf;
    document.querySelector('#status').textContent = `MeanGene: ${data.status.meangene} · Channel: ${data.status.channels.join(', ') || 'unknown'}`;
    cards.replaceChildren();
    for (const service of data.status.services) {
      const card = document.createElement('article');
      for (const [tag, value] of [['h2', service.name], ['strong', service.state.replaceAll('_',' ')], ['p', service.detail]]) {
        const element = document.createElement(tag); element.textContent = value; card.append(element);
      }
      if (service.reconnect) {
        const button = document.createElement('button'); button.textContent = 'Reconnect'; button.disabled = true;
        const reason = document.createElement('p'); reason.textContent = service.reconnect.reason;
        card.append(button, reason);
      }
      cards.append(card);
    }
  } catch { document.querySelector('#status').textContent = 'MeanGene: unknown · Channel: unknown · Status unavailable'; cards.replaceChildren(); }
}
document.querySelector('#logout').addEventListener('click', async () => {
  try {
    const response = await fetch('/control/logout', {method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:'{}'});
    if (response.ok || response.status === 401) location.replace('/control/login');
    else document.querySelector('#notice').textContent = 'Sign out failed. Refresh and retry.';
  } catch { document.querySelector('#notice').textContent = 'Sign out unavailable. Refresh and retry.'; }
});


let commandRows = [], commandRevision = '', commandRequest = 0, savingCommand = false, loadingCommands = false;
const commandList = document.querySelector('#command-list');
const commandResponse = document.querySelector('#command-response');
const commandSave = document.querySelector('#command-save');
const commandMessage = document.querySelector('#command-message');
const commandSearch = document.querySelector('#command-search');
const commandType = document.querySelector('#command-type');
const commandCategory = document.querySelector('#command-category');
const commandCreate = document.querySelector('#command-create');
let registryAvailable = false;
const commandRefresh = document.querySelector('#commands-refresh');
function selectCommand() {
  const row = commandRows.find(item => (item.kind === 'builtin' ? 'builtin:' + item.name : item.name) === commandList.value);
  document.querySelector('#command-name').textContent = row ? '!' + row.name : 'Select a command';
  commandResponse.value = row ? row.response || '' : '';
  document.querySelector('#command-details').textContent = row ? `${row.category || 'Custom Text'} · ${row.kind === 'builtin' ? 'Built-in · Read-only' : 'Custom text · Editable'} · Owner: ${row.owner || 'unknown'} · Aliases: ${(row.aliases || []).join(', ') || 'none'}` : '';
  const readOnly = row && row.kind === 'builtin';
  document.querySelector('#command-editor').hidden = !row || readOnly;
  commandResponse.disabled = !row || readOnly || savingCommand || loadingCommands;
  commandSave.disabled = !row || readOnly || savingCommand || loadingCommands;
}
const COMMAND_PAGE_SIZE = 50;
let commandPage = 0;
// Explicit UTF-16 lexical comparison, independent of locale and source order.
const compareText = (a, b) => a < b ? -1 : a > b ? 1 : 0;
function commandSortKey(row) {
  return [row.name.toLowerCase(), row.name, row.kind || 'custom',
    row.category || 'Custom Text', row.owner || '',
    JSON.stringify([...(row.aliases || [])].sort(compareText)), row.response || '',
    String(row.editable === true)];
}
function compareCommands(a, b) {
  const left = commandSortKey(a), right = commandSortKey(b);
  for (let i = 0; i < left.length; i++) {
    const order = compareText(left[i], right[i]);
    if (order) return order;
  }
  return 0; // Remaining ties have identical displayed and editable data.
}
function inventoryPage(rows, query, kind, category, page) {
  const matching = rows.filter(item =>
    (!kind || (item.kind || 'custom') === kind) &&
    (!category || (item.category || 'Custom Text') === category) &&
    [item.name, item.response || '', ...(item.aliases || []), item.owner || '', item.category || 'Custom Text']
      .join(' ').toLowerCase().includes(query.toLowerCase())).sort(compareCommands);
  const pages = Math.max(1, Math.ceil(matching.length / COMMAND_PAGE_SIZE));
  page = Math.max(0, Math.min(page, pages - 1));
  return {rows: matching.slice(page * COMMAND_PAGE_SIZE, (page + 1) * COMMAND_PAGE_SIZE),
    total: matching.length, page, pages};
}
function filterCommands() {
  if (savingCommand) return;
  const selected = commandList.value;
  const result = inventoryPage(commandRows, commandSearch.value, commandType.value, commandCategory.value, commandPage);
  commandPage = result.page;
  commandList.replaceChildren();
  for (const row of result.rows) {
    const option = document.createElement('option');
    option.value = row.kind === 'builtin' ? 'builtin:' + row.name : row.name;
    option.textContent = `!${row.name} · ${row.kind === 'builtin' ? 'Built-in · Read-only' : 'Custom text · Editable'} · ${row.category || 'Custom Text'} · Owner: ${row.owner || 'unknown'} · Aliases: ${(row.aliases || []).join(', ') || 'none'}`;
    commandList.append(option);
  }
  document.querySelector('#command-count').textContent = result.total
    ? `Showing ${commandPage * COMMAND_PAGE_SIZE + 1}–${commandPage * COMMAND_PAGE_SIZE + result.rows.length} of ${result.total} matching commands (${commandRows.length} total) · Page ${commandPage + 1} of ${result.pages}`
    : `0 matching commands (${commandRows.length} total)`;
  document.querySelector('#command-previous').disabled = commandPage === 0;
  document.querySelector('#command-next').disabled = commandPage + 1 === result.pages;
  commandList.value = selected;
  selectCommand();
}
for (const [selector, step] of [['#command-previous', -1], ['#command-next', 1]]) {
  document.querySelector(selector).addEventListener('click', () => {
    if (savingCommand || loadingCommands) return;
    commandPage += step;
    filterCommands();
  });
}
function updateCommandCategories() {
  const selected = commandCategory.value;
  const categories = [...new Set(commandRows.map(row => row.category || 'Custom Text'))].sort();
  commandCategory.replaceChildren();
  for (const category of ['', ...categories]) {
    const option = document.createElement('option');
    option.value = category; option.textContent = category || 'All categories';
    commandCategory.append(option);
  }
  commandCategory.value = categories.includes(selected) ? selected : '';
}
function commandFailure(status, data) {
  if (status === 401) return 'Session expired. Sign in again using the login page.';
  if (status === 403) return 'Security check failed. Refresh the page and sign in again if needed.';
  return data.error || 'Commands unavailable. Refresh and retry.';
}
async function loadCommands(message = '') {
  if (savingCommand) return;
  const request = ++commandRequest;
  loadingCommands = true; commandCreate.disabled = true;
  document.querySelector('#command-session').textContent = 'Loading commands...';
  commandList.disabled = true; commandSearch.disabled = true; commandType.disabled = true; commandCategory.disabled = true; commandRefresh.disabled = true;
  commandSave.disabled = true; commandResponse.disabled = true;
  try {
    const response = await fetch('/control/api/commands');
    const data = await response.json();
    if (request !== commandRequest) return;
    if (!response.ok) throw new Error(commandFailure(response.status, data));
    csrf = data.csrf; commandRows = data.inventory || data.commands; registryAvailable = data.registry_available === true; commandRevision = data.revision;
    document.querySelector('#command-session').textContent = 'Signed in · Commands loaded';
    updateCommandCategories();
    loadingCommands = false;
    filterCommands();
    commandMessage.textContent = message || (commandRows.length ? 'Select a command. Built-in commands are read-only.' : 'No commands.');
  } catch (error) {
    if (request !== commandRequest) return;
    document.querySelector('#command-session').textContent = 'Commands not loaded';
    commandRows = []; commandRevision = ''; filterCommands();
    commandMessage.textContent = error.message || 'Commands unavailable. Refresh and retry.';
  } finally {
    if (request === commandRequest) {
      loadingCommands = false;
      commandCreate.disabled = !registryAvailable || !commandRevision;
      commandList.disabled = false; commandSearch.disabled = false; commandType.disabled = false; commandCategory.disabled = false; commandRefresh.disabled = false;
    }
  }
}
function resetCommandFilters() {
  if (savingCommand || loadingCommands) return;
  commandPage = 0;
  filterCommands();
}
commandSearch.addEventListener('input', resetCommandFilters);
commandType.addEventListener('change', resetCommandFilters);
commandCategory.addEventListener('change', resetCommandFilters);
commandList.addEventListener('change', selectCommand);
commandRefresh.addEventListener('click', () => loadCommands());
document.querySelector('#command-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (savingCommand || !commandRevision || !commandList.value || commandSave.disabled) return;
  savingCommand = true; commandCreate.disabled = true; ++commandRequest;
  commandSave.disabled = true; commandResponse.disabled = true;
  commandList.disabled = true; commandSearch.disabled = true; commandType.disabled = true; commandCategory.disabled = true; commandRefresh.disabled = true;
  let reloadMessage = '';
  try {
    const response = await fetch('/control/api/commands/' + encodeURIComponent(commandList.value), {
      method: 'POST', headers: {'Content-Type':'application/json', 'X-CSRF-Token':csrf},
      body: JSON.stringify({response:commandResponse.value, revision:commandRevision})
    });
    const data = await response.json();
    if (response.ok) reloadMessage = 'Response saved.';
    else if (response.status === 409) reloadMessage = 'Commands changed. Latest responses loaded; review and reapply your edit before saving.';
    else commandMessage.textContent = commandFailure(response.status, data);
  } catch { commandMessage.textContent = 'Save could not be confirmed. Refresh commands before retrying.'; }
  finally {
    savingCommand = false;
    commandList.disabled = false; commandSearch.disabled = false; commandType.disabled = false; commandCategory.disabled = false; commandRefresh.disabled = false;
    commandResponse.disabled = false; commandSave.disabled = false;
    commandCreate.disabled = !registryAvailable || !commandRevision;
  }
  if (reloadMessage) await loadCommands(reloadMessage);
});
document.querySelector('#command-create-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (savingCommand || loadingCommands || !commandRevision || commandCreate.disabled) return;
  savingCommand = true; ++commandRequest; commandCreate.disabled = true;
  commandList.disabled = true; commandSearch.disabled = true; commandType.disabled = true; commandCategory.disabled = true; commandRefresh.disabled = true;
  commandSave.disabled = true; commandResponse.disabled = true;
  let reloadMessage = '';
  try {
    const response = await fetch('/control/api/commands', {
      method:'POST', headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},
      body:JSON.stringify({name:document.querySelector('#command-create-name').value,
        response:document.querySelector('#command-create-response').value, revision:commandRevision})
    });
    const data = await response.json();
    if (response.ok) {
      reloadMessage = 'Custom text command created.';
      document.querySelector('#command-create-name').value = '';
      document.querySelector('#command-create-response').value = '';
    } else if (response.status === 409) {
      reloadMessage = 'Commands changed. Latest responses loaded; review your new command and retry.';
    } else commandMessage.textContent = commandFailure(response.status, data);
  } catch { commandMessage.textContent = 'Creation could not be confirmed. Refresh commands before retrying.'; }
  finally {
    savingCommand = false; commandCreate.disabled = !registryAvailable || !commandRevision;
    commandList.disabled = false; commandSearch.disabled = false; commandType.disabled = false; commandCategory.disabled = false; commandRefresh.disabled = false;
    selectCommand();
  }
  if (reloadMessage) await loadCommands(reloadMessage);
});
addEventListener('hashchange', page); page(); refresh(); setInterval(refresh, 10000);
