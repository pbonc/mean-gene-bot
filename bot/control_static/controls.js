// Controls panel: counter, raffle status, GameWatch. textContent only.
(() => {
  const panel = document.querySelector('#panel-controls');
  const message = document.querySelector('#controls-message');
  const el = (tag, text, cls) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; };
  const button = (text, handler, cls) => { const b = el('button', text, cls); b.type = 'button'; b.addEventListener('click', handler); return b; };
  let games = null;

  async function call(path, options) {
    const response = await fetch(path, options);
    if (response.status === 401) { location.replace('/control/login'); throw new Error('expired'); }
    return response;
  }
  async function post(path, body, confirmText) {
    if (confirmText && !confirm(confirmText)) return;
    try {
      const response = await call(path, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf}, body: JSON.stringify(body)});
      const data = await response.json();
      message.textContent = data.message || data.error || 'Failed.';
      await load(true);
    } catch { message.textContent = 'Request failed.'; }
  }

  function counterCard(c) {
    const card = el('article');
    card.append(el('h2', 'Counter'));
    card.append(el('p', c.title ? `${c.title}: ${c.value}${c.active ? '' : ' (stopped)'}` : 'No counter has been started.'));
    const title = el('input'); title.placeholder = 'New counter title'; title.maxLength = 80;
    const amount = el('input'); amount.type = 'number'; amount.step = 1; amount.placeholder = 'Whole number';
    const whole = () => /^-?\d+$/.test(amount.value) ? parseInt(amount.value, 10) : null;
    const row1 = el('div', undefined, 'strip'); row1.append(button('Start', () => title.value.trim() && post('/control/api/counter/start', {value: title.value.trim()})));
    const row2 = el('div', undefined, 'strip');
    row2.append(button('-1', () => post('/control/api/counter/add', {value: -1})), button('+1', () => post('/control/api/counter/add', {value: 1})),
      button('+2', () => post('/control/api/counter/add', {value: 2})),
      button('Set', () => whole() !== null && post('/control/api/counter/set', {value: whole()})),
      button('Add', () => whole() !== null && whole() !== 0 && post('/control/api/counter/add', {value: whole()})));
    const row3 = el('div', undefined, 'strip');
    row3.append(button('Stop', () => post('/control/api/counter/stop', {})), button('Reset', () => post('/control/api/counter/reset', {}, 'Clear the counter title and value?'), 'danger'));
    card.append(title, row1, amount, row2, row3);
    return card;
  }

  function raffleCard(r) {
    const card = el('article');
    card.append(el('h2', 'Raffle'));
    card.append(el('p', r ? `${r.open ? 'OPEN' : 'closed'} · ${r.picks} picks from ${r.players} players` +
      (r.open ? ` · ${r.entries_per_chat} entry/chat · limit ${r.entry_limit ?? 'none'}` : '') + (r.winner ? ` · winner ${r.winner}` : '') : 'Raffle unavailable.'));
    card.append(el('small', 'Read-only here; open and close from chat so the announcements go out.'));
    return card;
  }

  function gamewatchCard(g) {
    const card = el('article');
    card.append(el('h2', 'GameWatch'));
    if (!g) { card.append(el('p', 'GameWatch unavailable.')); return card; }
    if (!g.watches.length) card.append(el('p', 'Idle.'));
    for (const w of g.watches) {
      const row = el('div', undefined, 'problem');
      row.append(el('span', `${w.number}: ${w.text}${w.tts ? ' (TTS)' : ''}`), button('Stop', () => post('/control/api/gamewatch/stop', {number: w.number}), 'danger'));
      card.append(row);
    }
    const list = el('div');
    const strip = el('div', undefined, 'strip');
    strip.append(button('List games', async () => {
      try {
        const response = await call('/control/api/gamewatch/games');
        const data = await response.json();
        if (!response.ok) { message.textContent = data.error || 'Failed.'; return; }
        games = data.games; renderGames(list);
      } catch { message.textContent = 'Request failed.'; }
    }), button('Stop all', () => post('/control/api/gamewatch/stop', {}, 'Stop all watched games?'), 'danger'));
    card.append(strip, list);
    if (games) renderGames(list);
    return card;
  }
  function renderGames(list) {
    list.replaceChildren(...(games.length ? games : [{text: 'No games are live or about to start.'}]).map(game => {
      const row = el('div', undefined, 'problem');
      row.append(el('span', game.text));
      if (game.number !== undefined && !game.watching) {
        row.append(button('Watch', () => post('/control/api/gamewatch/start', {number: game.number})), button('Watch + TTS', () => post('/control/api/gamewatch/start', {number: game.number, tts: true})));
      }
      return row;
    }));
  }

  async function load(force) {
    if (panel.hidden) return;
    if (!force && panel.contains(document.activeElement) && document.activeElement.tagName === 'INPUT') return;
    try {
      const data = await (await call('/control/api/controls')).json();
      panel.replaceChildren(data.counter ? counterCard(data.counter) : el('article', 'Counter unavailable.'), raffleCard(data.raffle), gamewatchCard(data.gamewatch));
    } catch { /* keep last view */ }
  }
  function sync() { panel.hidden = (location.hash.slice(1) || 'dashboard') !== 'controls'; message.hidden = panel.hidden; load(true); }
  addEventListener('hashchange', sync); sync();
  setInterval(load, 8000);
})();
