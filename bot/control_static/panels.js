// Health and Logs panels. Uses textContent only (no innerHTML).
(() => {
  const el = (tag, text, cls) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; };
  const duration = s => { const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60); return h ? `${h}h ${m}m` : `${m}m`; };
  const getJson = async url => {
    const response = await fetch(url);
    if (response.status === 401) { location.replace('/control/login'); throw new Error('expired'); }
    if (!response.ok) throw new Error('HTTP ' + response.status);
    return response.json();
  };

  const health = document.querySelector('#panel-health');
  async function loadHealth() {
    if (health.hidden) return;
    try {
      const data = await getJson('/control/api/health');
      const strip = el('div', undefined, 'strip');
      const chip = (label, value, ok) => strip.append(el('span', `${label}: ${value}`, 'chip ' + (ok === true ? 'ok' : ok === false ? 'bad' : '')));
      chip('Uptime', duration(data.uptime_seconds));
      const es = data.eventsub;
      const failed = Object.entries(es.subscriptions).filter(([, v]) => v !== 'ok');
      chip('EventSub', es.connected ? (failed.length ? failed.length + ' sub(s) failing' : 'connected') : 'disconnected', es.connected && !failed.length);
      if (data.music) chip('Music', data.music.playing ? (data.music.paused ? 'paused' : 'playing') : 'idle', null), chip('Queue', data.music.queued);
      chip('Errors', data.problems.errors, data.problems.errors === 0);
      chip('Warnings', data.problems.warnings);
      const nodes = [strip];
      if (failed.length) nodes.push(el('p', 'EventSub failures (HTTP 403 usually means a missing token scope): ' + failed.map(([k, v]) => `${k} → ${v}`).join(', ')));
      if (es.last_error) nodes.push(el('p', 'Last EventSub error: ' + es.last_error));
      const list = el('div', undefined, 'problems');
      list.append(el('h2', 'Recent problems (this log: ' + (data.problems.file || 'none') + ')'));
      if (!data.problems.groups.length) list.append(el('p', 'No warnings or errors logged.'));
      for (const g of data.problems.groups) {
        const row = el('div', undefined, 'problem ' + g.level);
        row.append(el('strong', '×' + g.count), el('span', g.message), el('small', `${g.first} → ${g.last}`));
        list.append(row);
      }
      nodes.push(list);
      health.replaceChildren(...nodes);
    } catch { health.replaceChildren(el('p', 'Health unavailable.')); }
  }

  const logs = document.querySelector('#panel-logs');
  const out = document.querySelector('#log-output');
  const level = document.querySelector('#log-level');
  const query = document.querySelector('#log-query');
  const auto = document.querySelector('#log-auto');
  const info = document.querySelector('#log-info');
  async function loadLogs() {
    if (logs.hidden) return;
    try {
      const params = new URLSearchParams({level: level.value, q: query.value, limit: 300});
      const data = await getJson('/control/api/logs?' + params);
      info.textContent = data.file ? `${data.file} · ${data.total} matching, showing last ${data.entries.length}` : 'No log file found.';
      out.replaceChildren(...data.entries.map(e => el('div', `${e.time.slice(11)} ${e.level} ${e.message}`, 'log ' + e.level.toLowerCase())));
      out.scrollTop = out.scrollHeight;
    } catch { info.textContent = 'Logs unavailable.'; }
  }
  let timer;
  for (const control of [level, auto]) control.addEventListener('change', loadLogs);
  query.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(loadLogs, 300); });
  document.querySelector('#log-refresh').addEventListener('click', loadLogs);

  function sync() {
    const key = location.hash.slice(1) || 'dashboard';
    health.hidden = !(key === 'dashboard' || !document.querySelector(`nav a[href="#${key}"]`));
    logs.hidden = key !== 'logs';
    loadHealth(); loadLogs();
  }
  addEventListener('hashchange', sync); sync();
  setInterval(() => { loadHealth(); if (auto.checked) loadLogs(); }, 10000);
})();
