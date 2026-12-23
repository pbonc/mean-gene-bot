// Playlists panel: ordered SRX playlists. textContent only.
(() => {
  const panel = document.querySelector('#panel-playlists');
  const message = document.querySelector('#playlists-message');
  const el = (tag, text, cls) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; };
  const label = s => `#${s.number ?? '?'} ${s.title ?? ''}${s.artist ? ' - ' + s.artist : ''}`;
  const button = (text, handler, cls) => { const b = el('button', text, cls); b.type = 'button'; b.addEventListener('click', handler); return b; };
  let state = {playlists: [], active: null};
  let target = '';

  async function call(path, options) {
    const response = await fetch(path, options);
    if (response.status === 401) { location.replace('/control/login'); throw new Error('expired'); }
    return response;
  }
  async function act(action, body, confirmText) {
    if (confirmText && !confirm(confirmText)) return;
    try {
      const response = await call('/control/api/playlists/' + action, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf}, body: JSON.stringify(body)});
      const data = await response.json();
      message.textContent = data.message || data.error || 'Failed.';
      if (data.state) { state = data.state; render(); }
    } catch { message.textContent = 'Request failed.'; }
  }

  // Persistent pieces so typing is never interrupted by a re-render.
  const code = el('input'); code.placeholder = 'Code (e.g. met)'; code.maxLength = 12;
  const name = el('input'); name.placeholder = 'Name (e.g. Metallica)'; name.maxLength = 60;
  const createBox = el('div', undefined, 'strip');
  createBox.append(code, name, button('Create', async () => {
    await act('create', {code: code.value.trim(), name: name.value.trim()});
    if (message.textContent === 'Created.') { target = code.value.trim().toLowerCase(); code.value = name.value = ''; render(); }
  }));
  const select = el('select'); select.setAttribute('aria-label', 'Add songs to');
  select.addEventListener('change', () => { target = select.value; });
  const search = el('input'); search.type = 'search'; search.placeholder = 'Search the catalog to add songs';
  const results = el('div');
  const searchBox = el('div', undefined, 'srx-search');
  searchBox.append(el('h2', 'Add songs'), select, search, results);

  async function runSearch() {
    if (!search.value.trim() || !target) { results.replaceChildren(); return; }
    try {
      const data = await (await call('/control/api/srx/search?q=' + encodeURIComponent(search.value))).json();
      const pl = state.playlists.find(p => p.code === target);
      const have = new Set(pl ? pl.songs.map(s => s.number) : []);
      results.replaceChildren(...data.results.map(r => {
        const row = el('div', undefined, 'problem');
        row.append(el('span', label(r)));
        const actions = el('span', undefined, 'row-actions');
        actions.append(have.has(r.number) ? el('small', 'in playlist') : button('Add', async () => { await act('add', {code: target, number: r.number}); runSearch(); }));
        row.append(actions);
        return row;
      }));
    } catch { results.replaceChildren(el('p', 'Search failed.')); }
  }
  let timer;
  search.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(runSearch, 300); });

  function render() {
    if (!state.playlists.some(p => p.code === target)) target = state.playlists.length ? state.playlists[0].code : '';
    select.replaceChildren(...state.playlists.map(p => { const o = el('option', `${p.code} - ${p.name}`); o.value = p.code; return o; }));
    select.value = target;
    const blocks = [el('h2', `Playlists (${state.playlists.length})`),
      el('p', state.active ? `Autoplay follows "${state.active}" in order.` : 'Autoplay is random.', 'hint'), createBox];
    if (!state.playlists.length) blocks.push(el('p', 'No playlists yet. Create one above.'));
    for (const p of state.playlists) {
      const box = el('div', undefined, 'srx-queue');
      box.append(el('h2', `${p.code} - ${p.name} (${p.songs.length})`));
      const strip = el('div', undefined, 'strip');
      strip.append(button('Queue all', () => act('play', {code: p.code}, `Queue all ${p.songs.length} songs from ${p.name}?`)),
        state.active === p.code ? button('Stop autoplay', () => act('autoplay_off', {code: p.code})) : button('Use for autoplay', () => act('autoplay_on', {code: p.code})),
        button('Rename', () => { const n = prompt('New name', p.name); if (n) act('rename', {code: p.code, name: n}); }),
        button('Delete', () => act('delete', {code: p.code}, `Delete playlist ${p.code}?`), 'danger'));
      box.append(strip);
      p.songs.forEach((s, i) => {
        const row = el('div', undefined, 'problem');
        row.append(el('strong', String(i + 1)), el('span', label(s)));
        const actions = el('span', undefined, 'row-actions');
        if (i > 0) actions.append(button('Up', () => act('move', {code: p.code, number: s.number, offset: -1})));
        if (i < p.songs.length - 1) actions.append(button('Down', () => act('move', {code: p.code, number: s.number, offset: 1})));
        actions.append(button('Remove', () => act('remove', {code: p.code, number: s.number}), 'danger'));
        row.append(actions);
        box.append(row);
      });
      blocks.push(box);
    }
    panel.replaceChildren(blocks[0], blocks[1], createBox, searchBox, ...blocks.slice(3));
    runSearch();
  }

  async function load() {
    try {
      const response = await call('/control/api/playlists');
      if (!response.ok) { panel.replaceChildren(el('p', 'Playlists unavailable.')); return; }
      state = await response.json();
      render();
    } catch { /* keep last view */ }
  }
  function sync() {
    const hidden = (location.hash.slice(1) || 'dashboard') !== 'playlists';
    panel.hidden = message.hidden = hidden;
    if (!hidden) load();
  }
  addEventListener('hashchange', sync); sync();
})();
