// SRX panel: queue, playback controls, Splice pool. textContent only.
(() => {
  const panel = document.querySelector('#panel-srx');
  const el = (tag, text, cls) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; };
  const label = s => s ? `#${s.number ?? '?'} ${s.title ?? ''}${s.artist ? ' - ' + s.artist : ''}` : '';
  const message = document.querySelector('#srx-message');

  async function call(path, options) {
    const response = await fetch(path, options);
    if (response.status === 401) { location.replace('/control/login'); throw new Error('expired'); }
    return response;
  }
  async function act(action, body = {}, confirmText) {
    if (confirmText && !confirm(confirmText)) return;
    try {
      const response = await call('/control/api/srx/' + action, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf}, body: JSON.stringify(body)});
      const data = await response.json();
      message.textContent = data.message || data.error || 'Failed.';
      if (data.state) render(data.state);
    } catch { message.textContent = 'Request failed.'; }
  }
  const button = (text, handler, cls) => { const b = el('button', text, cls); b.type = 'button'; b.addEventListener('click', handler); return b; };

  function render(s) {
    const now = el('div', undefined, 'srx-now');
    now.append(el('strong', s.now ? 'Now: ' + label(s.now) : 'Nothing playing'));
    if (s.now && s.now.requester) now.append(el('small', ' requested by ' + s.now.requester));
    now.append(el('small', ` · ${s.running ? 'running' : 'stopped'}${s.paused ? ' · paused' : ''}`));
    const controls = el('div', undefined, 'strip');
    controls.append(button('Start', () => act('start')), button(s.paused ? 'Resume' : 'Pause', () => act('pause')),
      button('Skip', () => act('skip', {}, 'Skip the current song?')), button('Stop', () => act('stop'), 'danger'));

    const queue = el('div', undefined, 'srx-queue');
    queue.append(el('h2', `Queue (${s.queue.length})`));
    if (!s.queue.length) queue.append(el('p', 'Queue is empty.'));
    for (const q of s.queue) {
      const row = el('div', undefined, 'problem');
      row.append(el('strong', String(q.index + 1)), el('span', label(q)), el('small', q.auto ? 'splice filler' : q.requester || ''));
      const actions = el('span', undefined, 'row-actions');
      if (q.index > 0) actions.append(button('Top', () => act('top', {number: q.number, index: q.index})));
      actions.append(button('Remove', () => act('remove', {number: q.number, index: q.index}), 'danger'));
      row.append(actions);
      queue.append(row);
    }

    const splice = el('div', undefined, 'srx-splice');
    splice.append(el('h2', `Splice: ${s.splice.enabled ? 'ON' : 'off'} (${s.splice.pool.length} in pool)`));
    const sc = el('div', undefined, 'strip');
    sc.append(button(s.splice.enabled ? 'Turn off' : 'Turn on', () => act(s.splice.enabled ? 'splice_off' : 'splice_on')),
      button('Clear pool', () => act('splice_clear', {}, 'Empty the whole Splice pool?'), 'danger'));
    splice.append(sc);
    for (const p of s.splice.pool) {
      const row = el('div', undefined, 'problem');
      row.append(el('span', label(p)), el('small', p.plays + ' plays'));
      const actions = el('span', undefined, 'row-actions');
      actions.append(button('Remove', () => act('splice_remove', {number: p.number}), 'danger'));
      row.append(actions);
      splice.append(row);
    }
    panel.replaceChildren(now, controls, searchBox, queue, splice);
  }

  // Persistent catalog search so typing is never interrupted by refreshes.
  const searchBox = el('div', undefined, 'srx-search');
  const search = el('input'); search.type = 'search'; search.placeholder = 'Search the SRX catalog (title, artist or number)';
  const results = el('div');
  searchBox.append(el('h2', 'Catalog search'), search, results);
  async function runSearch() {
    if (!search.value.trim()) { results.replaceChildren(); return; }
    try {
      const data = await (await call('/control/api/srx/search?q=' + encodeURIComponent(search.value))).json();
      if (!data.results.length) { results.replaceChildren(el('p', 'No matches.')); return; }
      results.replaceChildren(...data.results.map(r => {
        const row = el('div', undefined, 'problem');
        row.append(el('span', label(r)), el('small', [r.queued ? 'queued' : '', r.cooldown ? 'cooldown' : '', r.splice ? 'in splice' : ''].filter(Boolean).join(' · ')));
        const actions = el('span', undefined, 'row-actions');
        if (!r.queued) actions.append(button('Queue', () => act('queue', {number: r.number}).then(runSearch)), button('Play next', () => act('queue_next', {number: r.number}).then(runSearch)));
        if (!r.splice) actions.append(button('+ Splice', () => act('splice_add', {number: r.number}).then(runSearch)));
        row.append(actions);
        return row;
      }));
    } catch { results.replaceChildren(el('p', 'Search failed.')); }
  }
  let searchTimer;
  search.addEventListener('input', () => { clearTimeout(searchTimer); searchTimer = setTimeout(runSearch, 300); });

  async function load() {
    if (panel.hidden) return;
    try {
      const response = await call('/control/api/srx');
      if (!response.ok) { panel.replaceChildren(el('p', 'SRX unavailable.')); return; }
      render(await response.json());
    } catch { /* keep last view */ }
  }
  function sync() { panel.hidden = (location.hash.slice(1) || 'dashboard') !== 'srx'; message.hidden = panel.hidden; load(); }
  addEventListener('hashchange', sync); sync();
  setInterval(load, 5000);
})();
