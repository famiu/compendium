// The agent's jobs (ask.py) at the foot of every page but the Inbox and the results of setup, which have them themselves: those under way or to come, and
// those that ended since the student last saw how they went. The browser remembers the jobs it saw under way, and
// of those that ended, which were seen: in the list, once it is closed, in the Inbox or under Reports. Seen ones stay in the list while
// another goes on. A job the student stopped is not told of.
//   agentJobs.rows(list, jobs)  fills an element with a row for each of the jobs, summaries of conversations as libraryAsk
//                               gives them, and keeps the rows that are as they were
//   agentJobs.seen()            the reports on this page were seen
const agentJobs = (() => {
  const make = (tag, props = {}, ...children) => { const e = Object.assign(document.createElement(tag), props); e.append(...children); return e; };
  const svg = (inside, width = 1.5) => `<svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round">${inside}</svg>`;
  const ICONS = {
    running: '<span class="job-spin"></span>',
    asks: svg('<path d="M8 1.8 13 3.6v4c0 3.2-2 5.4-5 6.6-3-1.2-5-3.4-5-6.6v-4z"/><path d="M6.6 6.3a1.45 1.45 0 1 1 2.1 1.3c-.5.25-.7.5-.7 1"/><path d="M8 10.6v.01" stroke-width="1.6"/>', 1.25),
    queued: svg('<circle cx="8" cy="8" r="5.5"/><path d="M8 5v3.2l2 1.3"/>', 1.4),
    paused: svg('<path d="M5.75 4v8M10.25 4v8"/>', 2),
    done: svg('<path d="m3.5 8.5 3 3 6-7"/>', 1.75),
    failed: svg('<circle cx="8" cy="8" r="5.75"/><path d="m6 6 4 4m0-4-4 4"/>'),
  };
  const STOP = '<svg viewBox="0 0 16 16" aria-hidden="true" fill="currentColor"><rect x="4" y="4" width="8" height="8" rx="1.4"/></svg>';
  const CANCEL = svg('<path d="m4.5 4.5 7 7m0-7-7 7"/>'), TO = svg('<path d="m6.5 4.5 3.5 3.5-3.5 3.5"/>'), DOWN = svg('<path d="m4.5 6.5 3.5 3.5 3.5-3.5"/>');

  // ----- the rows -----
  const kind = c => c.state === 'idle' ? c.error ? 'failed' : 'done' : c.state === 'waiting' ? 'paused' : c.state === 'queued' ? 'queued' : c.job.asks ? 'asks' : 'running';
  const about = (c, first) => {
    const is = kind(c), { moment } = libraryAsk;
    return is === 'running' ? c.job.doing || 'Starting' : is === 'queued' ? first === c ? 'Starts next' : 'Waiting' : is === 'paused' ? 'Usage limit reached, resumes ' + moment(c.resume)
      : (is === 'failed' ? 'Failed ' : 'Finished ') + moment(c.job.ended);
  };
  const act = (name, drawn, does) => {
    const b = make('button', { type: 'button', className: 'icon-btn', title: name, innerHTML: drawn, onclick: async () => {
      b.disabled = true;
      try { await does(); } catch (e) { b.disabled = false; libraryAsk.say(e.message); }
    } });
    return b;
  };
  function row(c, is) {
    const over = is === 'done' || is === 'failed', mark = make('span', { className: 'job-mark', innerHTML: ICONS[is] }), text = make('div', {}, make('b', { textContent: c.job.name }));
    const e = make(over ? 'a' : 'div', { className: `job is-${is}` }, mark, text);
    if (over) Object.assign(e, { href: '/reports#' + c.id, title: 'Open report' });
    if (is === 'asks') {
      const box = make('div', { className: 'ask-allow' });
      box.setAttribute('role', 'group');
      box.setAttribute('aria-label', 'Allow this?');
      libraryAsk.permission(box, c.id, c.job.asks);
      text.append(box);
      return e;
    }
    text.append(make('small'));
    e.append(over ? make('span', { className: 'job-to', innerHTML: TO }) : is === 'queued' ? act('Cancel', CANCEL, () => libraryAsk.stop(c.id)) : act('Stop', STOP, () => libraryAsk.stop(c.id)));
    if (!over) e.lastChild.setAttribute('aria-label', `${e.lastChild.title} ${c.job.name}`);
    return e;
  }
  function rows(list, jobs) {
    const had = new Map([...list.children].map(e => [e.dataset.is, e])), first = jobs.find(c => c.state === 'queued');
    const now = jobs.map(c => {
      const is = kind(c), key = [c.id, is, c.job.name, c.job.asks?.allow || ''].join(), e = had.get(key) || row(c, is), small = e.querySelector('small');
      e.dataset.is = key;
      if (small) small.textContent = small.title = about(c, first);
      return e;
    });
    if (now.length !== list.children.length || now.some((e, i) => e !== list.children[i])) {
      const at = document.activeElement, held = list.contains(at);
      list.replaceChildren(...now);
      if (held && at.isConnected) at.focus({ preventScroll: true });
    }
  }

  // ----- what this browser saw -----
  // {id: whether how it ended was seen}
  const KEY = 'compendium.jobs:' + JSON.parse(document.getElementById('ask-page').textContent).dataset, OPEN = KEY + ':open';
  const read = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } };
  const keep = known => { try { localStorage.setItem(KEY, JSON.stringify(known)); } catch {} };
  let all = [];
  // The jobs to show: under way, to come in their order, and ended, the latest first.
  function told() {
    const known = read(), before = JSON.stringify(known), at = c => ({ running: 0, waiting: 0, queued: 1, idle: 2 })[c.state], busy = all.filter(c => c.state !== 'idle');
    for (const c of busy) known[c.id] = false;
    const over = all.filter(c => c.state === 'idle' && c.id in known && (c.done || c.error));
    const listed = busy.length || over.some(c => !known[c.id]) ? [...busy, ...over] : [];
    for (const id of Object.keys(known)) if (!listed.some(c => c.id === id)) delete known[id];
    if (JSON.stringify(known) !== before) keep(known);
    return listed.sort((a, b) => at(a) - at(b) || (a.state === 'idle' ? b.job.ended - a.job.ended : a.at - b.at));
  }
  function saw(ids) {
    const known = read(), now = ids.filter(id => known[id] === false && all.some(c => c.id === id && c.state === 'idle'));
    if (now.length) keep({ ...known, ...Object.fromEntries(now.map(id => [id, true])) });
  }

  // ----- the pill and its list -----
  const pill = make('button', { type: 'button', className: 'jobs-pill' }), list = make('div', { className: 'jobs-rows' });
  const shut = make('button', { type: 'button', className: 'jobs-close', title: 'Close', innerHTML: 'Jobs' + DOWN }), panel = make('section', { className: 'jobs-list', hidden: true }, shut, list);
  const jobs = make('div', { className: 'jobs', hidden: true }, pill, panel), own = ['/inbox', '/setup/end'].includes(location.pathname);
  pill.setAttribute('aria-expanded', 'false');
  shut.setAttribute('aria-expanded', 'true');
  panel.setAttribute('aria-label', 'Jobs');
  document.body.append(jobs);
  function open(on) {
    panel.hidden = !on;
    pill.hidden = on;
    try { if (on) sessionStorage.setItem(OPEN, location.pathname); else sessionStorage.removeItem(OPEN); } catch {}
  }
  function draw() {
    const now = told();
    if (own) return;
    jobs.hidden = !now.length;
    if (!now.length) { open(false); list.replaceChildren(); return; }
    rows(list, now);
    const busy = now.filter(c => c.state !== 'idle'), kinds = now.map(kind);
    const is = ['asks', 'running', 'paused', 'queued'].find(k => kinds.includes(k)) || (kinds.includes('failed') ? 'failed' : 'done');
    const label = { asks: 'Permission needed', paused: 'Paused', failed: 'Failed', done: 'Done' }[is] || `${busy.length} job${busy.length > 1 ? 's' : ''}`;
    if (pill.dataset.is === is + label) return;
    pill.dataset.is = is + label;
    pill.className = `jobs-pill is-${is}`;
    pill.replaceChildren(make('span', { className: 'job-mark', innerHTML: ICONS[is] }), label);
  }
  function close(focus) {
    saw(told().map(c => c.id));
    open(false);
    draw();
    if (focus) pill.focus({ preventScroll: true });
  }
  pill.addEventListener('click', () => { panel.classList.add('is-opened'); open(true); shut.focus({ preventScroll: true }); });
  shut.addEventListener('click', () => close(true));
  panel.addEventListener('keydown', e => { if (e.key === 'Escape') { e.stopPropagation(); close(true); } });
  addEventListener('storage', e => { if (e.key === KEY) draw(); });
  document.addEventListener('asked', e => {
    if (!e.detail.length) return;  // not known yet
    all = e.detail.filter(c => c.job);
    if (!document.hidden) { seen(); draw(); }
  });
  // The list stays open while the page is made anew.
  try { if (sessionStorage.getItem(OPEN) === location.pathname) open(true); } catch {}
  function seen() {
    const reports = [...document.querySelectorAll('.reports .batch[data-run]')].filter(e => !e.closest('[hidden]')).map(e => e.dataset.run);
    if (reports.length) saw(reports);
  }
  return { rows, seen: () => { seen(); draw(); } };
})();
