// The Ask panel (ask.html). The server keeps every conversation and hands the student's
// question to their agent (ask.py); this shows one of them and what the next question is
// about. What the panel had open is kept for the tab, so another page shows it as it was,
// and a conversation goes on being about what it was about.
//
// Other scripts use libraryAsk: about(files, {fill}) opens the panel on files, each {path
// (from the compendium folder), title, selection, mark (the line of the review mark it quotes), heading (its id, when the selection is a heading's name), problem (the {number, id} of the one it is
// about, which problem() gives for a part of the page)}, and follows(files, fill) goes on in the
// conversation there when it is about them already; show(c) opens it on a conversation; send(text, files, c, agent, {aside}) asks without opening it, and with aside ('answer' or one of the jobs of ask.py) keeps out of the list of conversations,
// and gives the conversation, which stop() stops and forget() marks as seen; chooser() gives another part of the page the list of models; attach() keeps a file for a question, and detach() removes it; permission() fills in what an agent asks to be allowed; moment() gives when something is, in words; into() shows what
// comes back in the page, and render() a text already there; close() closes the panel. Events on document: "ask-open" as it opens; "asked" gives the conversations as they
// change; and "asked-changed", before the page reloads to show what an agent changed, lets it renew itself instead
// (preventDefault).
window.libraryAsk = (() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const page = JSON.parse($('#ask-page').textContent), API = '/_library/ask/', KEY = 'compendium.ask:v2:' + page.dataset;
  const panel = $('#ask'), log = $('.ask-log'), box = $('.ask-box write-box'), refsBox = $('.ask-refs'), who = $('.ask-who');
  const sendBtn = $('.ask-send'), connectBtn = $('.ask-connect'), wide = matchMedia('(min-width: 1101px)');
  document.body.append(panel);

  const svg = (d, s = 1.4) => `<svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="${s}" stroke-linecap="round" stroke-linejoin="round"><path d="${d}"/></svg>`;
  const LEFT = 'm10 4-4 4 4 4', RIGHT = 'm6 4 4 4-4 4';
  const CROSS = 'm4 4 8 8M12 4l-8 8', BIN = 'M2.8 4.2h10.4M6 4.2V2.6h4v1.6M4 4.2l.6 9.2h6.8l.6-9.2M6.8 6.8v4M9.2 6.8v4', PLUS = 'M8 3v10M3 8h10', SMALLER = 'M2.5 6H6V2.5M10 2.5V6h3.5M2.5 10H6v3.5M10 13.5V10h3.5', LARGER = 'M6 2.5H2.5V6M10 2.5h3.5V6M6 13.5H2.5V10M10 13.5h3.5V10', UP = 'm4.5 9.75 3.5-3.5 3.5 3.5', SHIELD = 'M8 1.8 13 3.6v4c0 3.2-2 5.4-5 6.6-3-1.2-5-3.4-5-6.6v-4zM5.8 8l1.6 1.6 2.9-3.1', ARROW = 'M2.5 8h11m-4.5-4.5L13.5 8 9 12.5', CHECK = 'm3 8.5 3.2 3.2L13 5', COPY = 'M6.5 5.5h6a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1h-6a1 1 0 0 1-1-1v-6a1 1 0 0 1 1-1ZM10.5 5.5v-2a1 1 0 0 0-1-1h-6a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2', PENCIL = 'M10.75 3 13 5.25 5.5 12.75l-3 .75.75-3ZM9.25 4.5l2.25 2.25', PLANE = 'M2.75 2.75 14 8 2.75 13.25 4.5 8ZM4.5 8h4', CLIP = 'm13.2 7.4-5.3 5.3a3.3 3.3 0 0 1-4.7-4.7l5.6-5.6A2.2 2.2 0 0 1 12 5.5l-5.6 5.6a1.1 1.1 0 0 1-1.6-1.6l5.2-5.1', BOOK = 'M8 13.4c-1.4-1-3.4-1.3-5.8-1.2V3C4.6 2.9 6.6 3.2 8 4.2c1.4-1 3.4-1.3 5.8-1.2v4M8 4.2v9.2M12.2 9.4v4.8M9.8 11.8h4.8', GAUGE = 'm8 9.5 2.6-2.6M2.4 12.7a6.5 6.5 0 1 1 11.2 0';
  function make(tag, props = {}, ...children) {
    const e = Object.assign(document.createElement(tag), props);
    e.append(...children.filter(c => c != null));
    return e;
  }
  const iconButton = (name, d, props = {}) => {
    const b = make('button', { type: 'button', className: 'icon-btn', title: name, innerHTML: svg(d), ...props });
    b.setAttribute('aria-label', name);
    return b;
  };

  // ----- the server -----
  // A page whose session has ended (login.py) says so, whichever part of it asked.
  const RELOAD = 'You are signed out. Reload the page to sign in again.', fetched = window.fetch;
  window.fetch = async (...given) => {
    const reply = await fetched(...given);
    if (reply.status === 401) say('You are signed out.', Object.assign(make('button', { type: 'button', textContent: 'Reload' }), { onclick: () => location.reload() }));
    return reply;
  };
  const signedOut = async () => { try { return (await fetch(API + 'conversations')).status === 401; } catch { return false; } };  // a stream that closes does not tell why

  async function call(action, body) {
    let reply, data = {};
    try {
      reply = await fetch(API + action, body && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    } catch { throw new Error('Compendium isn’t responding.'); }
    try { data = await reply.json(); } catch {}
    if (!reply.ok) throw new Error(data.error || 'Compendium answered with status ' + reply.status + '.');
    return data;
  }

  // ----- what the tab keeps -----
  // open: whether the panel is, and large: whether it is expanded; c: the conversation in it, or null for a new one; refs: what
  // the next question is about; draft: its text; pending: the conversations asked here whose
  // answers have not been seen; offered: the row whose conversation is ready to send in the box.
  const read = () => {
    let kept = null;
    try { kept = JSON.parse(sessionStorage.getItem(KEY)); } catch {}
    return { open: false, large: false, c: null, refs: [], draft: '', pending: [], edits: {}, offered: null, ...kept };
  };
  let state = read();
  const keep = () => { try { sessionStorage.setItem(KEY, JSON.stringify(state)); } catch {} };
  const sent = refs => refs.map(({ path, selection = '', mark, heading, problem }) => ({ path, selection, mark, heading, problem }));  // as the site takes them
  const pageRefs = () => page.path ? [{ path: page.path, title: page.title }] : [];

  // ----- the agents on this computer -----
  let agents = null;
  const usable = () => agents ? agents.agents.filter(a => a.usable) : [];
  // The model last chosen on this page, else in this browser, {agent, model, effort}, for Ask or an aside with a choice of its own (chooser), when its agent can still be used.
  const chosen = {};
  const remembered = (where = 'ask') => {
    let was = chosen[where];
    try { was ??= JSON.parse(localStorage.getItem(KEY + ':chosen:' + where)); } catch {}
    return usable().some(a => a.id === was?.agent) ? was : null;
  };
  const remember = (choice, where = 'ask') => { chosen[where] = choice; try { localStorage.setItem(KEY + ':chosen:' + where, JSON.stringify(choice)); } catch {} };
  // The agent last chosen, else the one of the last question, in any tab.
  const asked = agent => conversations.find(c => c.listed && (!agent || c.agent === agent));
  const last = () => { const id = remembered()?.agent || asked()?.agent; return usable().some(a => a.id === id) ? id : agents?.default; };
  async function findAgents(again) {
    if (!again) {
      try { agents = JSON.parse(sessionStorage.getItem(KEY + ':agents')); } catch {}
      if (usable().length) return;
    }
    try { agents = await call('agents'); } catch { return; }
    try { sessionStorage.setItem(KEY + ':agents', JSON.stringify(agents)); } catch {}
  }
  // of: what the choice is for, the conversation in view or another part of the page (chooser), {agent, model, effort} as last asked with, and own, the same as chosen for it since.
  const agentNow = (of = view) => agents?.agents.find(a => a.id === (of.own?.agent || of.agent || last()));
  // The models each agent offers, listed by the agent itself once in a tab.
  const models = {};
  async function findModels(agent) {
    if (models[agent]) return;
    models[agent] = { models: [], current: '', loading: true };
    let found = { models: [], current: '' };
    try {
      const key = KEY + ':models:' + agent;
      const kept = JSON.parse(sessionStorage.getItem(key));
      if (kept) found = kept;
      else {
        found = await call('models?agent=' + agent);
        if (found.models.length) sessionStorage.setItem(key, JSON.stringify(found));
      }
    } catch {}
    models[agent] = found;
    foot();
    Object.values(others).forEach(o => o.show());
    if (opened?.pop === picker && browsing === agent) list();
  }
  // What a new conversation starts with: what was last chosen, or what the agent was last asked with.
  const earlier = (agent, of) => of?.agent === agent ? of : remembered()?.agent === agent ? remembered() : asked(agent);
  // The model of the next question: chosen for it, or the conversation's, or the one before;
  // '' leaves it to the agent, which uses its own default.
  function modelFor(agent, of = null) {
    const id = (of?.own?.agent === agent ? of.own : earlier(agent, of))?.model || '';
    const known = models[agent]?.models;
    return !known?.length || known.some(m => m.id === id) ? id : '';
  }
  // Its effort, likewise, when the model has it.
  function effortFor(agent, of = null) {
    const effort = (of?.own?.agent === agent ? of.own : earlier(agent, of))?.effort || '';
    const known = models[agent], model = known?.models.find(m => m.id === (modelFor(agent, of) || known.current));
    return !model || model.efforts.includes(effort) ? effort : '';
  }

  // ----- an answer -----
  let refitting = 0;
  const refit = () => { clearTimeout(refitting); refitting = setTimeout(() => $$('.ask-said, .ask-mine', panel).forEach(e => fitContent(e)), 60); };
  const isDark = () => document.documentElement.dataset.theme ? document.documentElement.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  const tellTheme = f => f.contentWindow?.postMessage({ theme: isDark() ? 'dark' : 'light' }, '*');
  addEventListener('message', e => {
    const f = $$('.ask-said iframe.activity-frame').find(x => x.contentWindow === e.source);
    if (!f || !e.data) return;
    if (e.data.activityReady) tellTheme(f);
    if (typeof e.data.activityHeight === 'number') f.style.height = e.data.activityHeight + 'px';
  });
  new MutationObserver(() => $$('.ask-said iframe.activity-frame').forEach(tellTheme)).observe(document.documentElement, { attributeFilter: ['data-theme'] });

  // The server renders the text there is so far. A part that has not changed keeps its
  // elements, so a drawing stays and text can be selected while the rest arrives.
  const source = new WeakMap();
  const plain = e => e.outerHTML.replace(/ask-[0-9a-f]{32}-/g, '');
  // The text of an answer with its corrected diagrams, each given as [old lines, new lines].
  const redraw = (text, pairs) => pairs.reduce((all, [old, now]) => all.replaceAll(old, () => now), text);
  async function render(answer) {
    if (answer.busy) { answer.again = true; return; }
    answer.busy = true;
    do {
      answer.again = false;
      const text = answer.text;
      let html;
      try { html = answer.html = shownBefore?.said[text] ?? (await call('render', { text, writing: answer.over === false })).html; } catch { answer.body.textContent = text; break; }
      const fresh = [...make('div', { innerHTML: html }).children];
      fresh.forEach((e, i) => {
        const old = answer.body.children[i], now = plain(e);
        if (old && source.get(old) === now) return;
        source.set(e, now);
        for (const a of $$('p > a[data-file]', e)) {
          if (a.parentElement.textContent.trim() !== a.textContent.trim()) continue;
          a.className = 'ask-made';
          a.insertAdjacentHTML('beforeend', svg(ARROW).replace('<svg', '<svg width="16" height="16"'));
        }
        if (old) old.replaceWith(e); else answer.body.append(e);
      });
      if (answer.at != null) $$('.ask-chats:empty', answer.body).forEach(e => offer(e, answer.at));
      readyChoices(answer.body);
      while (answer.body.children.length > fresh.length) answer.body.lastElementChild.remove();
      fitContent(answer.body);
      follow();
      if (answer.again) await new Promise(done => setTimeout(done, 250));
    } while (answer.again);
    answer.busy = false;
  }

  // ----- the conversations an answer offers -----
  // Each row opens a new conversation with its prompt in the box, ready to send, and once that is
  // sent the conversation itself, which names the row it is from. A row, like state.offered, is
  // {c, item, title, prompt, about, choice}: the conversation that offers it and its place there,
  // and the agent, model and effort of that conversation. What the student changes before sending
  // is kept for the tab, in edits: the prompt (text) and what answers it (choice).
  const editKey = row => row.c + ':' + row.item, edited = row => state.edits[editKey(row)] || {};
  function edit(row, change) { state.edits[editKey(row)] = { ...edited(row), ...change }; keep(); }
  async function begun(row, text, about, { agent, model, effort }) {
    const reply = await send(text, about, null, agent, { model, effort, title: row.title, from: { c: row.c, item: row.item } });
    delete state.edits[editKey(row)];
    return reply;
  }
  function offer(list, at) {
    const c = view.c, rows = JSON.parse(list.dataset.chats).map((x, i) => ({
      c, item: `${at}-${i}`, title: x.course ? `${x.course}: ${x.title}` : x.title, prompt: x.prompt,
      about: x.path ? [{ path: x.path, title: x.course, chosen: true }] : [],
      name: make('span', {}, make('b', { textContent: x.course || x.title }), x.course ? make('small', { textContent: x.title }) : null) }));
    const now = () => ({ agent: view.agent, model: modelFor(view.agent, view), effort: effortFor(view.agent, view) });
    const started = row => conversations.find(x => x.from?.c === c && x.from.item === row.item), left = () => rows.filter(row => !started(row));
    const buttons = rows.map(row => {
      const b = make('button', { type: 'button' });
      b.onclick = () => {
        const chat = started(row);
        if (chat) { showOne(chat.id); return; }
        const { name, ...offered } = row, draft = edited(row).text ?? row.prompt;
        Object.assign(state, { c: null, refs: row.about, draft, offered: { ...offered, choice: now() } });
        open();
      };
      return b;
    });
    const all = make('button', { type: 'button', className: 'btn btn-small' });
    all.onclick = async () => {
      const choice = now();
      all.disabled = true;
      try {
        for (const row of left()) await begun(row, edited(row).text?.trim() || row.prompt, row.about, edited(row).choice || choice);
        keep();
      } catch (e) { say(e.message, null, true); }
      await look();
      all.disabled = false;
    };
    list.renew = () => {
      rows.forEach((row, i) => {
        const chat = started(row), is = !chat ? 'new' : chat.asks ? 'asks' : chat.state !== 'idle' ? chat.state : chat.done ? 'done' : 'unfinished';
        if (buttons[i].dataset.is === is) return;
        buttons[i].dataset.is = is;
        buttons[i].replaceChildren(row.name, make('span', { className: 'ask-chat-state', innerHTML: is === 'new' ? svg(ARROW) : is === 'done' ? svg(CHECK, 1.75) : '' }, { new: '', running: 'Working', asks: 'Waiting for you', waiting: 'Waiting', done: 'Done', unfinished: 'Not finished' }[is]));
      });
      const n = left().length;
      all.hidden = n < 2;
      all.textContent = n === rows.length ? 'Start all' : `Start the other ${n}`;
    };
    list.append(make('div', {}, ...buttons), all);
    list.renew();
  }

  // ----- the conversation shown -----
  // shownBefore: the panel as it was when the page reloaded itself, {c, title, log, said, top}, so that
  // nothing in it moves: said has each answer by its text, and top is how far the student had scrolled.
  const SHOWN = KEY + ':shown';
  let shownBefore = null;
  // about: the files its questions named; said: its answers; n: how many of its events are shown; wait: the limit it stopped at, {at, resets};
  // asks: what its agent wants the student to allow. quiz: what it asks them, {id, questions, given, at}, given
  // the answer to each, {picked, typed, skipped}, and at the number of the one shown.
  const REMARK = 400;  // characters
  const empty = c => ({ c, n: 0, from: null, own: null, answer: null, said: [], about: new Set(), agent: '', model: '', effort: '', state: 'idle', limit: null, wait: null, asks: null, quiz: null });
  let view = empty(null), stream = null, stuck = true;
  // Where a question starts: at the pages it is about, when it has any.
  const topOf = q => q?.previousElementSibling?.matches('.ask-about') ? q.previousElementSibling : q;
  // The last question stays in view while its answer comes in under it, until the student scrolls.
  function follow() {
    if (!stuck) { if (shownBefore?.top != null) log.scrollTop = shownBefore.top; return; }
    const q = topOf($$('.ask-mine', log).pop());
    log.scrollTop = Math.min(log.scrollHeight - log.clientHeight, q ? q.offsetTop - log.offsetTop - 12 : 1e6);
  }
  for (const e of ['wheel', 'touchmove', 'pointerdown', 'keydown']) log.addEventListener(e, () => { stuck = false; if (shownBefore) shownBefore.top = null; }, { passive: true });

  // Opens what a question is about: a page at the section or passage, or in a tab of its own a file that is no page.
  function opener(r) {
    const a = make('a', { textContent: r.title || nameOf(r.path) });
    a.href = API + 'open?file=' + encodeURIComponent(r.path) + (r.heading ? '#' + encodeURIComponent(r.heading) : r.selection && r.path.endsWith('.md') ? '#about=' + encodeURIComponent([...r.selection].slice(0, 1000).join('')) : '');
    if (!r.path.startsWith('Terms/')) a.target = '_blank';
    a.onclick = e => {
      if (a.target || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      if (!wide.matches) setOpen(false);
      if (r.path !== page.path) return;
      e.preventDefault();
      document.dispatchEvent(new CustomEvent('ask-about', { detail: r }));
    };
    return a;
  }
  // A page a question is about. A section is shown by its own name, without the headings it is under.
  function chip(r, remove) {
    const q = r.selection && make('q', { className: 'ask-words' });
    if (q) WriteBox.show(r.selection.split(' › ').pop().replace(/\n\s*\n/g, '\n'), q);
    return make('span', { className: 'ask-ref' }, opener(r), remove, q);
  }
  const nameOf = path => path.startsWith('.compendium/photos/') ? 'Photo of your work' : (path.includes('/Class Notes/') ? 'Notes of ' : '') + path.split('/').pop().replace(/\.\w+$/, '').replace(/^\d{4}-\d\d-\d\d (?=.)/, '');
  const note = (text, error, to = log) => to.append(make('p', { className: 'ask-note' + (error ? ' is-error' : ''), textContent: text }));

  // A button that copies the text it is given, and shows that it did.
  function copier(name, text) {
    const b = iconButton(name, COPY, { onclick: async () => {
      try { await navigator.clipboard.writeText(text()); } catch { say('The browser did not allow copying.', null, true); return; }
      b.innerHTML = svg(CHECK, 1.75);
      setTimeout(() => { b.innerHTML = svg(COPY); }, 1500);
    } });
    return b;
  }
  // Change a question where it is. Sending it answers it again, in place of what came after it.
  function editQuestion(mine, text) {
    if (working() || $('.ask-mine form', log)) return;
    const was = [...mine.childNodes], field = make('write-box', { value: text });
    field.setAttribute('aria-label', 'Your message');
    const close = () => { mine.replaceChildren(...was); mine.classList.remove('is-edited'); };
    const form = make('form', {}, field, field.keys, make('div', { className: 'ask-foot' }, ...field.tools,
      make('button', { type: 'button', className: 'btn btn-quiet btn-small', textContent: 'Cancel', style: 'margin-left: auto', onclick: close }),
      make('button', { type: 'submit', className: 'btn btn-primary btn-small', textContent: 'Send' })));
    form.onsubmit = async e => {
      e.preventDefault();
      if (!field.value.trim() || working()) return;
      try { await send(field.value.trim(), [], view.c, view.agent, { edit: +mine.dataset.n }); } catch (err) { say(err.message, null, true); return; }
      stuck = true;
      listen();
    };
    field.addEventListener('keydown', e => {
      if (e.key === 'Escape') { e.stopPropagation(); close(); }
      else if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); }
    });
    mine.replaceChildren(form);
    mine.classList.add('is-edited');
    field.toEnd();
  }
  const moment = at => {
    return (Math.abs(at * 1000 - Date.now()) < 864e5 ? '' : `on ${dates.day(at * 1000, { weekday: 'long' })} `) + 'at ' + dates.time(at * 1000);
  };
  // On the box, while a used-up limit holds the conversation: when it resets, and whether it resumes by itself then.
  function limited() {
    const { wait } = view, past = wait && wait.resets * 1000 <= Date.now(), is = wait ? `${wait.at ? 'Resumes' : past ? 'Reset' : 'Resets'} ${moment(wait.resets)}` : '';
    if (held.dataset.is === is) return;
    held.dataset.is = is;
    held.hidden = !wait;
    if (!wait) return;
    const does = wait.at ? 'cancel' : 'resume', button = make('button', { type: 'button', textContent: wait.at ? 'Cancel' : past ? 'Resume' : 'Resume at reset' });
    button.onclick = async () => {
      button.disabled = true;
      try { await call(does, { c: view.c }); } catch (e) { button.disabled = false; say(e.message, null, true); return; }
      if (does === 'resume' && !state.pending.includes(view.c)) { state.pending.push(view.c); keep(); }
      stuck = true;
      listen();
      look();
    };
    held.replaceChildren(make('div', { innerHTML: svg(GAUGE) }, make('b', { textContent: 'Usage limit reached' }), make('small', { textContent: is })), button);
  }
  // Fills an element with what the agent of conversation c wants the student to allow: ask, its event.
  function permission(to, c, ask) {
    const answer = async as => {
      $$('button', to).forEach(b => { b.disabled = true; });
      try { await call('allow', { c, id: ask.allow, answer: as }); }
      catch (e) { $$('button', to).forEach(b => { b.disabled = false; }); say(e.message, null, true); }
    };
    const button = (kind, textContent, as) => make('button', { type: 'button', className: `btn ${kind} btn-small`, textContent, onclick: () => answer(as) });
    const split = make('span', { className: 'ask-split' }, button('btn-primary', 'Allow once', 'once'));
    if ('always' in ask) {
      const always = make('button', { type: 'button', innerHTML: svg(SHIELD), onclick: () => { menu.hidePopover(); answer('always'); } },
        make('span', { textContent: ask.always ? 'Always allow ' : 'Always allow commands like this' }, ask.always ? make('code', { textContent: ask.always }) : null));
      const menu = make('div', { className: 'ask-always', popover: 'auto' }, always);
      const more = make('button', { type: 'button', className: 'btn btn-primary btn-small', title: 'Always allow', innerHTML: svg(UP, 1.6), popoverTargetElement: menu });
      more.setAttribute('aria-label', 'Always allow');
      menu.addEventListener('toggle', e => {
        if (e.newState !== 'open') return;
        const at = more.getBoundingClientRect(), { clientWidth, clientHeight } = document.documentElement;
        menu.style.left = Math.max(to.getBoundingClientRect().left, Math.min(at.right, clientWidth - 12) - menu.offsetWidth) + 'px';
        menu.style.bottom = clientHeight - at.top + 6 + 'px';
        always.focus({ preventScroll: true });
      });
      menu.addEventListener('keydown', e => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); menu.hidePopover(); } });
      addEventListener('scroll', () => menu.isConnected && menu.hidePopover(), { passive: true });
      split.classList.add('has-more');
      split.append(more, menu);
    }
    to.replaceChildren(make('b', { textContent: ask.wants }), make('code', { textContent: ask.what }), make('div', {}, button('', 'Don’t allow', 'no'), split));
  }
  const wanted = $('.ask-allow', panel);
  function allowing() {
    const { asks } = view, id = asks ? asks.allow : '';
    if ((wanted.dataset.id || '') === id) return;
    wanted.dataset.id = id;
    wanted.hidden = !asks;
    wanted.replaceChildren();
    if (asks) permission(wanted, view.c, asks);
  }
  // ----- what the agent asks -----
  // One question at a time, over the box, which then takes the student's own answer: state.draft is kept until all are answered.
  const quiz = $('.ask-quiz', panel);
  const answerOf = q => { const a = q.given[q.at]; return a.picked.length > 0 || !!box.value.trim(); };
  function closeQuiz() {
    if (!view.quiz) return;
    view.quiz = null;
    box.value = state.draft || '';
  }
  function goTo(q, at) {
    q.given[q.at].typed = box.value.trim();
    q.at = at;
    box.value = q.given[at].typed;
    foot();
  }
  // On to the next question without an answer, or send them all.
  async function next(q) {
    q.given[q.at].typed = box.value.trim();
    const after = q.given.map((_, i) => (q.at + 1 + i) % q.given.length), open = after.find(i => { const a = q.given[i]; return !a.picked.length && !a.typed && !a.skipped; });
    if (open != null) { goTo(q, open); return; }
    q.sending = true;
    foot();
    try {
      await call('answer', { c: view.c, id: q.id, answers: q.given.map(({ picked, typed }) => ({ picked, typed })), about: sent(state.refs) });
      state.refs = [];
      keep();
      refs();
      stuck = true;
      if (!stream || stream.readyState === EventSource.CLOSED) listen();
    } catch (e) { q.sending = false; note(e.message, true); foot(); }
  }
  function choose(q, i) {
    const a = q.given[q.at];
    if (q.sending) return;
    if (q.questions[q.at].several) { a.picked = a.picked.includes(i) ? a.picked.filter(x => x !== i) : [...a.picked, i].sort((x, y) => x - y); foot(); return; }
    a.picked = [i];
    box.value = '';
    next(q);
  }
  function skip(q) {
    Object.assign(q.given[q.at], { picked: [], skipped: true });
    box.value = '';
    next(q);
  }
  function quizzing() {
    const q = view.quiz, is = q ? JSON.stringify([q.id, q.at, q.given[q.at].picked, !!q.sending]) : '';
    if ((quiz.dataset.is || '') === is) return;
    const focused = quiz.contains(document.activeElement) && [...quiz.querySelectorAll('button')].indexOf(document.activeElement);
    quiz.dataset.is = is;
    quiz.hidden = !q;
    quiz.replaceChildren();
    if (!q) { if (focused !== false) box.focus(); return; }
    const { question, options, several } = q.questions[q.at], many = q.questions.length, { picked } = q.given[q.at];
    const asks = make('b', { id: 'ask-quiz-now' });
    WriteBox.show(question, asks);
    const step = (name, icon, to) => iconButton(name, icon, { onclick: () => goTo(q, to), disabled: to < 0 || to >= many });
    quiz.append(make('div', {}, asks,
      many > 1 ? make('span', {}, step('Previous question', LEFT, q.at - 1), `${q.at + 1} of ${many}`, step('Next question', RIGHT, q.at + 1)) : '',
      make('button', { type: 'button', className: 'btn btn-quiet btn-small', textContent: 'Skip', title: 'Leave this to the agent', onclick: () => skip(q) })));
    quiz.append(make('div', { className: 'ask-choices' }, ...options.map((o, i) => {
      const on = picked.includes(i), label = make('span'), key = i < 9 ? make('i', { textContent: i + 1, ariaHidden: 'true' }) : '';
      WriteBox.show(o.label, label);
      const b = make('button', { type: 'button', onclick: () => choose(q, i) }, several ? make('em', { innerHTML: on ? svg(CHECK, 2.25) : '' }) : '',
        make('span', {}, label, o.about ? make('small', { textContent: o.about }) : ''), on && !several ? make('em', { innerHTML: svg(CHECK, 1.75) }) : key);
      b.setAttribute('role', several ? 'checkbox' : 'radio');
      b.setAttribute('aria-checked', on);
      return b;
    })));
    if (q.sending) quiz.querySelectorAll('button').forEach(b => { b.disabled = true; });
    follow();
    if (focused !== false) (quiz.querySelectorAll('button')[focused] || quiz.querySelector('.ask-choices button') || box).focus();
  }
  // The number of a choice picks it, with Alt while typing.
  panel.addEventListener('keydown', e => {
    const n = /^(?:Digit|Numpad)([1-9])$/.exec(e.code)?.[1], q = view.quiz, typing = e.target.closest('write-box, input, textarea');
    if (!n || !q || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey !== !!typing || !q.questions[q.at].options[n - 1]) return;
    e.preventDefault();
    e.stopPropagation();
    if (!e.repeat) choose(q, n - 1);
  }, true);

  // A message of the student's in the log, and the place for what the agent does and says after it.
  function reply(e, words, acts, doing) {
    const mine = make('div', { className: 'ask-mine' }, words);
    if (e.about.length) log.append(make('div', { className: 'ask-about' }, ...e.about.map(r => chip({ ...r, title: titles[r.path] }))));
    log.append(mine, make('div', { className: 'ask-acts is-mine' }, ...acts(mine)));
    refit();
    const steps = make('details', { className: 'ask-steps more is-working' }, make('summary', {}, make('span', { textContent: doing })), make('ol'));
    const body = make('div', { className: 'ask-said' });
    view.answer = { text: '', over: false, at: view.n, steps: new Map(), box: steps, body, before: view.answer };
    view.said.push(view.answer);
    log.append(make('div', { className: 'ask-answer' }, steps, body));
  }
  // The steps of an answer as they stay, and a button to copy it.
  function finish(a) {
    a.box.classList.remove('is-working');
    $('summary span', a.box).textContent = a.steps.size === 1 ? '1 step' : a.steps.size + ' steps';
    a.box.hidden = !a.steps.size;
    a.over = true;
  }
  const copyAnswer = a => { if (a.text.trim()) a.body.parentElement.append(make('div', { className: 'ask-acts' }, copier('Copy', () => a.text.trim()))); };
  // The questions with the student's answers.
  const answered = answers => make('div', { className: 'ask-words ask-answers' }, ...answers.map(a => {
    const question = make('small'), answer = make('div', { textContent: 'Skipped' });
    WriteBox.show(a.question, question);
    if (a.answer) WriteBox.show(a.answer, answer); else answer.className = 'is-skipped';
    return make('div', {}, question, answer);
  }));
  const asText = answers => answers.map(a => `${a.question}\n${a.answer || 'Skipped'}`).join('\n\n');

  function put(e) {
    if (e.asked) { view.quiz = { id: e.asked, questions: e.questions, given: e.questions.map(() => ({ picked: [], typed: '', skipped: false })), at: 0 }; box.value = ''; return; }
    if (e.answered) {
      const a = view.answer;
      closeQuiz();
      if (!a) return;
      finish(a);
      copyAnswer(a);
      reply(e, answered(e.answers), () => [copier('Copy', () => asText(e.answers))], 'Reading your answer');
      return a;
    }
    if (e.allow || e.allowed) { view.asks = e.allow ? e : null; return; }
    if ('resume' in e) { view.wait.at = e.resume; return; }
    if (e.named) { $('#ask-title').textContent = e.named; return; }
    if ('ask' in e) {
      view.wait = null;
      closeQuiz();
      if (!view.n) log.replaceChildren();
      if ('edit' in e) {  // in place of that question and all after it
        const old = topOf($(`.ask-mine[data-n="${e.edit}"]`, log));
        while (old?.nextSibling) old.nextSibling.remove();
        old?.remove();
      }
      if (!log.childElementCount) { $('#ask-title').textContent = e.title || e.ask; view.from = e.from; back(); }
      view.agent = e.agent;
      view.model = e.model;
      view.effort = e.effort;
      e.about.forEach(r => view.about.add(r.path));
      const words = e.answers ? answered(e.answers) : make('div', { className: 'ask-words' }), n = view.n;
      if (!e.answers) WriteBox.show(e.ask, words);
      view.answer = null;
      reply(e, words, mine => {
        mine.dataset.n = n;
        return [copier('Copy', () => e.answers ? asText(e.answers) : e.ask), iconButton('Edit', PENCIL, { className: 'icon-btn ask-edit', onclick: () => editQuestion(mine, e.ask) })];
      }, 'Reading your ' + (e.answers ? 'answer' : 'question'));
    }
    const a = view.answer;
    if (!a) return;
    if (e.text) a.text += e.text;
    if (e.step && (a.steps.has(e.step) || !a.before?.steps.has(e.step))) {  // one from before the student answered is over
      let li = a.steps.get(e.step);
      if (!li) {
        // A remark on the way to the answer goes among the steps. A long text is an answer already.
        if (a.text.trim() && a.text.length < REMARK) { $('ol', a.box).append(make('li', { textContent: a.text.trim() })); a.text = ''; render(a); }
        li = make('li');
        a.steps.set(e.step, li);
        $('ol', a.box).append(li);
      }
      li.textContent = e.title;
      li.classList.toggle('is-failed', e.state === 'failed');
      $('summary span', a.box).textContent = e.title;
    }
    if (e.fix) $('summary span', a.box).textContent = 'Fixing ' + [...e.fix.map(nameOf), ...e.diagrams ? [e.diagrams === 1 ? 'a diagram' : e.diagrams + ' diagrams'] : []].join(', ');
    if (e.redrawn) for (let x = a; x; x = x.before) {  // it may be from before the student answered
      const text = redraw(x.text, e.redrawn);
      if (text !== x.text) { x.text = text; render(x); }
    }
    if (e.limit) view.limit = e.limit;
    if (e.end || e.error) {
      view.asks = null;
      if (e.end !== 'done') closeQuiz();  // one that is done can have ended with its questions
      finish(a);
      if (e.end === 'stopped') note('Agent stopped. Earlier changes still apply.', false, a.body.parentElement);
      if (e.broken) note(`Compendium cannot open ${e.broken.map(nameOf).join(' or ')} yet. Ask for a fix, or try another model.`, true, a.body.parentElement);
      if (e.resetsAt) view.wait = { at: 0, resets: e.resetsAt };
      else if (e.error) note(e.error, true, a.body.parentElement);
      copyAnswer(a);
      view.answer = null;
    }
    return a;
  }

  function listen() {
    stream?.close();
    stream = null;
    if (!view.c || !state.open) return;
    const mine = view, from = stream = new EventSource(API + 'events?' + new URLSearchParams({ c: view.c, after: view.n }));
    from.onmessage = e => {
      if (mine !== view) { from.close(); return; }
      const { events, state: now } = JSON.parse(e.data), touched = new Set(), known = view.about.size;
      for (const x of events) { const a = put(x); if (a) touched.add(a); view.n++; }
      touched.forEach(a => { if (a.text) render(a); });
      if (view.about.size !== known) refs();
      view.state = now;
      if (now === 'idle') { from.close(); seen(); }
      foot();
      follow();
    };
    from.onerror = async () => {
      if (from.readyState !== EventSource.CLOSED || await signedOut()) return;
      if (mine === view && !view.n) { state.c = null; keep(); show(); }  // it was deleted
    };
  }

  // Show what comes back to the question at event n of conversation c in an element of the page.
  // on gets the state and the text so far, and at the end the event that ended it.
  function into(body, c, n, on) {
    const answer = { text: '', body, over: false }, steps = new Set(), from = new EventSource(API + 'events?' + new URLSearchParams({ c, after: n }));
    from.onmessage = e => {
      const { events, state: now } = JSON.parse(e.data);
      let last = null;
      for (const x of events) {
        if (x.text) answer.text += x.text;
        if (x.redrawn) answer.text = redraw(answer.text, x.redrawn);
        if (x.step && !steps.has(x.step)) { steps.add(x.step); if (answer.text.length < REMARK) answer.text = ''; }
        if (x.end || x.error) { last = x; answer.over = true; from.close(); break; }
      }
      if (answer.text) render(answer);
      on(now, last, answer.text);
    };
    from.onerror = async () => { if (from.readyState === EventSource.CLOSED) on('idle', { error: await signedOut() ? RELOAD : 'This conversation is gone.' }, ''); };
    return () => from.close();
  }

  // The way back to the conversation that offered this one.
  function back() {
    const from = conversations.find(c => c.id === (view.from || state.offered)?.c), b = $('.ask-back');
    b.hidden = !from;
    b.title = from ? `Back to “${from.title}”` : '';
    b.setAttribute('aria-label', b.title);
  }
  // Show the conversation state.c, or a new one.
  function show() {
    if (state.c && state.offered) { state.offered = null; box.value = state.draft = ''; keep(); }
    closeQuiz();
    view = { ...empty(state.c), own: state.c && state.c === view.c ? view.own : null };
    if (state.offered) view.own = edited(state.offered).choice || state.offered.choice;
    if (shownBefore?.c !== state.c) shownBefore = null;
    stuck = shownBefore?.top == null;
    back();
    log.innerHTML = shownBefore?.log || '';
    follow();
    $('#ask-title').textContent = state.c ? shownBefore?.title || '' : state.offered?.title || 'New conversation';
    if (!state.c) starts();
    refs();
    foot();
    listen();
    seen();
  }
  function starts() {
    const n = state.refs.length, marks = n && state.refs.every(r => r.mark);
    const own = !state.offered && state.refs.length === (page.path ? 1 : 0) && (!page.path || state.refs[0].path === page.path);
    const offers = marks ? n > 1 ? ['Are these right?', 'Fix these in my notes'] : ['Is this right?', 'Fix this in my notes'] : own && page.starts;
    if (offers?.length) log.replaceChildren(make('div', { className: 'ask-starts' }, ...offers.map(t => make('button', { type: 'button', className: 'ask-start', textContent: t }))));
    else log.replaceChildren();
  }

  // ----- the box -----
  let titles = {};
  function refs() {
    for (const r of state.refs) if (r.title) titles[r.path] = r.title;
    try {
      titles = { ...JSON.parse(sessionStorage.getItem(KEY + ':titles')), ...titles };
      sessionStorage.setItem(KEY + ':titles', JSON.stringify(titles));
    } catch {}
    const chips = state.refs.map((r, i) => {
      const x = make('button', { type: 'button', title: 'Remove', innerHTML: svg(CROSS) });
      x.setAttribute('aria-label', 'Remove ' + r.title);
      x.onclick = () => { state.refs.splice(i, 1); if (r.path.startsWith('.compendium/attachments/')) call('forget', { file: r.path }).catch(() => {}); keep(); refs(); if (!view.c) starts(); box.focus(); };
      return chip(r, x);
    });
    const add = (text, act, title, icon = PLUS) => {
      const b = make('button', { type: 'button', className: 'ask-ref is-add', title: title || '', innerHTML: svg(icon) }, make('span', { textContent: text }));
      b.onclick = act;
      return b;
    };
    if (page.path && !view.about.has(page.path) && !state.refs.some(r => r.path === page.path)) {
      chips.push(add(page.title, () => { state.refs.push(...pageRefs()); keep(); refs(); box.focus(); }, 'Add this page'));
    }
    const files = add('Add', () => togglePop(shelf, '.is-files', showFiles), 'Add from your compendium', BOOK);
    files.setAttribute('aria-label', files.title);
    files.classList.add('is-files');
    files.setAttribute('aria-expanded', opened?.pop === shelf);
    refsBox.replaceChildren(...chips, files);
  }
  const working = () => view.state === 'running';
  const held = $('.ask-limit', panel);
  function foot() {
    allowing();
    quizzing();
    limited();
    const asked = view.quiz, answers = !!asked && !asked.sending && answerOf(asked), none = agents && !usable().length, busy = working() && !answers;
    const agent = agentNow();
    const does = busy ? 'Stop' : none ? 'Copy' : 'Send';
    if (sendBtn.title !== does) {
      sendBtn.innerHTML = none && !busy ? does : busy ? '<svg viewBox="0 0 16 16" aria-hidden="true" fill="currentColor"><rect x="3" y="3" width="10" height="10" rx="1.75"/></svg>' : svg(PLANE);
      sendBtn.title = does;
      sendBtn.setAttribute('aria-label', does);
    }
    sendBtn.classList.toggle('btn-primary', !busy);
    sendBtn.disabled = !busy && !answers && (!!asked || !box.value.trim());
    panel.classList.toggle('is-answering', working());
    connectBtn.hidden = !none;
    box.placeholder = asked ? asked.questions[asked.at].options.length ? 'Or type your own answer' : 'Type your answer' : view.c ? 'Reply' : 'Ask a question or request a task';
    who.replaceChildren();
    using.hidden = none || !agent;
    if (using.hidden) { if (opened?.pop === picker) setPop(null); return; }
    findModels(agent.id);
    const { id, model } = answering(agent);
    named(using, agent, view);
    if (view.limit?.used >= 80) {
      const m = view.limit.minutes, span = !m ? '' : m === 10080 ? 'weekly ' : m >= 1440 ? `${Math.round(m / 1440)}-day ` : m >= 60 ? `${Math.round(m / 60)}-hour ` : `${m}-minute `;
      who.append(make('small', { textContent: `You’ve used ${view.limit.used}% of your plan’s ${span}allowance` }));
    }
    if (agent.id === 'opencode' && id.startsWith('opencode/')) who.append(make('small', { textContent: 'OpenCode’s free models may train on what you send.' }));
  }
  // ----- what opens above the box -----
  // One at a time: the models (picker), the files to add (shelf) or how to connect an agent. by
  // is the selector of the button that opens it. A list has a field that filters it, and the keys
  // move through its rows from there.
  const using = $('.ask-using', panel), picker = $('.ask-models'), shelf = $('.ask-files'), guide = $('.ask-agents');
  let opened = null, at = -1;  // {pop, by, of}, of when it chooses for another part of the page, and the row the keys are on
  // Whose a model is, by the words in its name.
  const logos = JSON.parse($('#ask-makers').textContent), MAKERS = {
    claude: /claude|opus|sonnet|haiku|fable/, openai: /gpt|codex|\bo\d/, gemini: /gemini/, gemma: /gemma/, deepseek: /deepseek/, qwen: /qwen|qwq/, meta: /llama/,
    mistral: /mi[sx]tral|devstral|codestral|magistral/, kimi: /kimi/, zai: /\bglm/, grok: /grok/, minimax: /minimax/, nvidia: /nemotron/, microsoft: /\bphi/, xiaomimimo: /mimo/,
  };
  // What a button that chooses the model says: whose it is, its name and the effort chosen.
  function named(b, agent, of) {
    const { model } = answering(agent, of), effort = EFFORTS[effortFor(agent.id, of)], name = `${model?.name} ${model?.id}`.toLowerCase();
    const maker = model && Object.keys(MAKERS).find(m => MAKERS[m].test(name));
    b.innerHTML = maker ? logos[maker] : '';
    b.append(make('b', { textContent: model?.name || agent.name }), ...(model && effort ? [make('span', { textContent: effort })] : []));
    b.title = `${model ? [model.name, ...(effort ? [effort] : []), 'through ' + agent.name].join(', ') : 'Through ' + agent.name}. Choose another`;
  }
  function setPop(pop, by, of = null) {
    if (opened) { opened.pop.hidden = true; if (opened.of) { opened.pop.classList.remove('is-apart'); opened.pop.removeAttribute('style'); $('.ask-box').prepend(opened.pop); } $(opened.by)?.setAttribute('aria-expanded', 'false'); }
    opened = pop ? { pop, by, of } : null;
    if (!pop) return;
    pop.hidden = false;
    const button = $(by), box = button?.closest('.ask-foot') && $('.ask-box').getBoundingClientRect();
    button?.setAttribute('aria-expanded', 'true');
    if (box) {
      const top = button.getBoundingClientRect().top;
      pop.style.setProperty('--under', box.bottom - top + 'px');
      pop.style.setProperty('--over', top - box.top + 'px');
    }
    const find = $('.ask-find input', pop);
    if (find) find.value = '';
  }
  new ResizeObserver(() => panel.style.setProperty('--room', log.offsetHeight + 'px')).observe(log);
  const togglePop = (pop, by, fill) => { if (opened?.pop === pop) setPop(null); else { setPop(pop, by); fill(); } };
  const rows = () => opened ? $$('[role="option"]', opened.pop) : [];
  function move(i) {
    rows()[at]?.classList.remove('is-at');
    const to = rows()[at = i];
    $('.ask-find input', opened.pop).setAttribute('aria-activedescendant', to?.id || '');
    to?.classList.add('is-at');
    to?.scrollIntoView({ block: 'nearest' });
  }
  function option(id, name, about, chosen, act, badge) {
    const o = make('div', { id, className: 'ask-option', onclick: act },
      make('span', {}, make('b', { textContent: name }), badge ? make('i', { textContent: badge }) : null, about ? make('small', { textContent: about }) : null),
      chosen ? make('span', { className: 'ask-check', innerHTML: svg(CHECK, 1.75) }) : null);
    o.setAttribute('role', 'option');
    o.setAttribute('aria-selected', !!chosen);
    return o;
  }
  // Whether text has every word typed in a popover's field.
  function matcher(pop) {
    const words = $('.ask-find input', pop).value.toLowerCase().split(/\s+/).filter(Boolean);
    return Object.assign(text => words.every(w => text.toLowerCase().includes(w)), { any: words.length > 0 });
  }
  document.addEventListener('keydown', e => {
    if (!opened || !opened.pop.contains(e.target) && !e.target.closest?.('.ask-box') && e.target !== $(opened.by)) return;
    const n = rows().length;
    if (e.key === 'Escape') { const by = opened.by; e.stopPropagation(); setPop(null); $(by)?.focus(); return; }
    if (!e.target.matches('.ask-find input')) return;
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { if (n) move((at + (e.key === 'ArrowDown' ? 1 : n - 1)) % n); }
    else if (e.key === 'Enter') rows()[at]?.click();
    else return;
    e.preventDefault();
  }, true);
  document.addEventListener('pointerdown', e => { if (opened && !opened.pop.contains(e.target) && !$(opened.by)?.contains(e.target)) setPop(null); });

  // What answers: a tab for each agent, and the models it offers.
  let browsing = '';  // the agent whose models are listed
  const EFFORTS = { low: 'Low', medium: 'Medium', high: 'High', xhigh: 'Extra', max: 'Max' };
  const answering = (agent, of = view) => {
    const offered = models[agent.id] || { models: [], current: '' }, id = modelFor(agent.id, of) || offered.current;
    return { offered, id, model: offered.models.find(m => m.id === id) };
  };
  function list() {
    const of = opened?.of || view, agent = agents.agents.find(a => a.id === browsing), now = agentNow(of), { offered, id } = answering(agent, of);
    const fits = matcher(picker), found = offered.models.filter(m => fits(`${m.name} ${m.group}`)), options = $('.ask-options', picker);
    $('.ask-tabs', picker).replaceChildren(...usable().map(a => {
      const b = make('button', { type: 'button', textContent: a.name, onclick: () => browse(a.id) });
      b.setAttribute('aria-pressed', a.id === browsing);
      return b;
    }));
    $('.ask-tabs', picker).hidden = usable().length < 2;
    $('.ask-find', picker).hidden = !offered.models.length && !offered.loading;
    let group = '';
    options.replaceChildren(...found.flatMap((m, i) => {
      const head = m.group && m.group !== group ? [make('p', { textContent: m.group })] : [];
      group = m.group;
      return [...head, option('ask-model-' + i, m.name, m.about, now.id === browsing && m.id === id, () => pick(m.id), m.id === offered.current && 'Default')];
    }));
    if (offered.loading) options.append(make('p', { textContent: 'Asking ' + agent.name + ' for its models' }));
    else if (!offered.models.length) options.append(option('ask-model-0', agent.name, 'With the model set in ' + agent.name, false, () => pick('')));
    else if (!found.length) options.append(make('p', { textContent: 'No models match' }));
    $('.ask-pop-note', picker).textContent = of.c && browsing !== of.agent ? 'Choosing one starts a new conversation.' : '';
    const model = offered.models.find(m => m.id === id), effort = effortFor(browsing, of) || model?.effort;
    $('.ask-effort', picker).hidden = !model?.efforts.length;
    $('.ask-effort div', picker).replaceChildren(...(model?.efforts || []).map(e => {
      const b = make('button', { type: 'button', textContent: EFFORTS[e], onclick: () => { pick(id, e); $(`.ask-effort [data-effort="${e}"]`).focus(); } });
      b.dataset.effort = e;
      b.setAttribute('aria-pressed', e === effort);
      return b;
    }));
    move(fits.any ? 0 : Math.max(0, found.findIndex(m => m.id === id)));
  }
  function browse(agent) {
    browsing = agent;
    $('input', picker).value = '';
    findModels(agent);
    list();
    $('input', picker).focus();
  }
  function pick(model, effort) {
    const of = opened?.of || view, own = of.own = { agent: browsing, model, effort: effort ?? effortFor(browsing, of) };
    if (of !== view) of.chosen();
    else if (state.offered) edit(state.offered, { choice: own });
    else {
      remember(own);
      if (view.c && browsing !== view.agent) {  // another agent cannot go on in this conversation
        const about = [...view.about].map(path => ({ path, title: titles[path] || nameOf(path) }));
        Object.assign(state, { c: null, refs: state.refs.length ? state.refs : about });
        keep();
        show();
      }
      Object.values(others).forEach(o => o.show());
    }
    foot();
    list();  // still open, to set the effort too
    $('input', picker).focus();
  }
  using.addEventListener('click', () => togglePop(picker, '#ask .ask-using', () => browse(agentNow().id)));
  $('input', picker).addEventListener('input', list);
  // Lets another part of the page choose what works on its asides. It is one choice with Ask's, except for those in APART:
  // each of these starts from what was last chosen for it, else what did the last of them, else what Ask uses. by finds its button, or several that each have an id. Gives choice(), a promise of
  // what to send with, null without an agent, and name(), what that is called.
  const others = {}, APART = ['inbox', 'answer', 'exam'];
  function chooser(aside, by) {
    const apart = APART.includes(aside);
    const of = others[aside] = {
      own: null,
      chosen: () => {
        remember(of.own, apart ? aside : 'ask');
        Object.values(others).forEach(o => o.show());
      },
      show() {
        const buttons = $$(by);
        if (!buttons.length || !agents) return;
        const was = apart && (remembered(aside) || conversations.find(c => c.job && c.aside === aside && usable().some(a => a.id === c.agent))), agent = was?.agent || last();
        of.own = agent ? { agent, model: was ? was.model : modelFor(agent), effort: was ? was.effort : effortFor(agent) } : null;
        for (const b of buttons) b.hidden = !of.own;
        if (!of.own) return;
        findModels(of.own.agent);
        for (const b of buttons) named(b, agentNow(of), of);
      },
    };
    document.addEventListener('click', e => {
      const b = e.target.closest(by);
      if (!b) return;
      if (opened?.pop === picker) { setPop(null); return; }
      setPop(picker, b.id ? '#' + b.id : by, of);
      document.body.append(picker);
      // The way its arrow points, unless there is little room there and more the other way.
      const at = b.getBoundingClientRect(), above = at.top, below = innerHeight - at.bottom, down = b.classList.contains('opens-down');
      const up = down ? below < 300 && above > below : above >= 300 || above > below;
      picker.classList.add('is-apart');
      Object.assign(picker.style, { left: Math.max(12, Math.min(at.left, b.parentElement.lastElementChild.getBoundingClientRect().right - picker.offsetWidth)) + 'px', right: 'auto',
        top: up ? 'auto' : at.bottom + 8 + 'px', bottom: up ? document.documentElement.clientHeight - at.top + 8 + 'px' : 'auto',
        maxHeight: `min(27rem, 55dvh, ${(up ? above : below) - 20}px)` });
      browse(of.own.agent);
    });
    const found = findAgents().then(of.show);
    return {
      choice: async () => (await found, of.own) && { agent: of.own.agent, model: modelFor(of.own.agent, of), effort: effortFor(of.own.agent, of) },
      name: () => { const agent = of.own && agentNow(of); return agent ? answering(agent, of).model?.name || agent.name : ''; },
      show: of.show,
    };
  }

  box.addEventListener('input', () => {
    if (view.quiz) { const q = view.quiz, a = q.given[q.at]; if (box.value.trim() && !q.questions[q.at].several) a.picked = []; foot(); return; }
    state.draft = box.value; 
    if (state.offered) edit(state.offered, { text: box.value });
    keep();
    foot();
  });
  box.addEventListener('keydown', e => {
    if (e.key !== 'Enter' || e.shiftKey || e.isComposing) return;
    e.preventDefault();
    if (!sendBtn.disabled && sendBtn.title !== 'Stop') submit();
  });
  box.after(box.keys);
  $('.ask-foot').prepend(...box.tools);
  $('.ask-box').addEventListener('submit', e => { e.preventDefault(); submit(); });

  async function submit() {
    const text = box.value.trim();
    if (view.quiz && !view.quiz.sending && answerOf(view.quiz)) { next(view.quiz); return; }
    if (working()) { try { await call('stop', { c: view.c }); } catch (e) { note(e.message, true); } return; }
    if (!text) return;
    if (agents && !usable().length) {
      const files = state.refs.map(r => r.path + (r.mark ? ':' + r.mark : '') + (r.problem ? ` (problem ${r.problem.number}, #${r.problem.id})` : '') + (r.selection ? '\n> ' + r.selection.replace(/\n/g, '\n> ') : ''));
      try { await navigator.clipboard.writeText([text, files.length ? 'About:\n' + files.join('\n') : ''].filter(Boolean).join('\n\n')); } catch { box.select(); return; }
      say('Copied. Paste it to your agent.', null, true);
      return;
    }
    sendBtn.disabled = true;
    try {
      const row = state.offered, { c } = row ? await begun(row, text, state.refs, view.own) : await send(text, state.refs, view.c, view.agent);
      Object.assign(state, { c, refs: [], draft: '', offered: null });
      keep();
      box.value = '';
      if (view.c) { stuck = true; listen(); refs(); } else show();
    } catch (e) { note(e.message, true); log.scrollTop = 1e6; }
    foot();
  }
  // Ask, and give the conversation, c, and the number of the question's event in it, n. A question to the agent used last starts one without c. more adds fields to the request (docs/library.md).
  async function send(text, about, c = null, agent = '', more = {}) {
    if (!agent) { if (!agents) await findAgents(); agent = last(); }
    if (!agent) throw new Error('Connect an agent first.');
    const here = !!c && c === view.c, model = modelFor(agent, here && view), effort = effortFor(agent, here && view);
    const reply = await call('send', { c, agent, model, effort, text, about: sent(about), ...more });
    if (here) view.own = null;  // the conversation's own now
    if (!more.aside) state.pending = [...state.pending.filter(c => c !== reply.c), reply.c];
    keep();
    look();
    return reply;
  }

  // ----- opening and closing -----
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  let leftOpen = true;  // while the panel opens as the last page left it, without moving
  function setOpen(open) {
    state.open = open;
    keep();
    if (panel.hidden === !open) return;
    panel.hidden = !open;
    if (open) document.dispatchEvent(new Event('ask-open'));
    if (open && !leftOpen && !still.matches) panel.animate([{ opacity: 0, translate: '2rem 0' }, {}], { duration: 220, easing: 'ease-out' });
    $$('.ask-btn').forEach(b => { b.setAttribute('aria-expanded', open); b.setAttribute('aria-pressed', open); });
    if (!open) { stream?.close(); stream = null; }
    status();
  }
  function setLarge(large) {
    state.large = large;
    keep();
    const b = $('.ask-size'), name = large ? 'Back to the side' : 'Expand';
    panel.classList.toggle('is-large', large);
    b.innerHTML = svg(large ? SMALLER : LARGER);
    b.title = name;
    b.setAttribute('aria-label', name);
    refit();
  }
  // The panel's width, kept for this browser. Dragging its edge or the arrow keys there change it,
  // and a double click goes back to the usual width.
  const edge = $('.ask-edge', panel), WIDTH = KEY + ':width';
  function resize(width) {
    if (width) document.body.style.setProperty('--width', width + 'px'); else document.body.style.removeProperty('--width');
    refit();
  }
  function keepWidth() {
    try { if (document.body.style.getPropertyValue('--width')) localStorage.setItem(WIDTH, panel.offsetWidth); else localStorage.removeItem(WIDTH); } catch {}
  }
  edge.addEventListener('pointerdown', e => {
    if (e.button) return;
    e.preventDefault();
    edge.setPointerCapture(e.pointerId);
    edge.classList.add('is-held');
    const from = e.clientX, was = panel.offsetWidth, move = m => resize(was + from - m.clientX);
    edge.addEventListener('pointermove', move);
    edge.addEventListener('lostpointercapture', () => { edge.removeEventListener('pointermove', move); edge.classList.remove('is-held'); keepWidth(); }, { once: true });
  });
  edge.addEventListener('dblclick', () => { resize(0); keepWidth(); });
  edge.addEventListener('keydown', e => {
    const by = { ArrowLeft: 16, ArrowRight: -16 }[e.key];
    if (!by) return;
    e.preventDefault();
    resize(panel.offsetWidth + by);
    keepWidth();
  });
  async function open({ focus = true } = {}) {
    // A conversation not begun yet is about the page it begins on, unless files were chosen for it.
    if (!state.c && !state.draft && !state.refs.some(r => r.chosen)) state.refs = pageRefs();
    setOpen(true);
    box.value = state.draft;
    show();
    if (focus) box.toEnd();
    if (!agents) { await findAgents(); foot(); }
  }
  function close() { setOpen(false); $('.ask-btn')?.focus({ preventScroll: true }); }
  // A new conversation about files, or about the page.
  function about(files, { fill = '' } = {}) {
    Object.assign(state, { c: null, offered: null, refs: files ? files.map(r => ({ ...r, chosen: true })) : pageRefs(), draft: fill });
    open();
  }
  // A question about what is open goes on in the conversation about it.
  function follows(files, fill = '') {
    if (!state.open || !(state.c ? files.every(r => view.about.has(r.path)) : files.every(r => state.refs.some(x => x.path === r.path)))) return about(files, { fill });
    state.refs = [...state.refs.filter(r => !files.some(f => f.path === r.path)), ...files.map(r => ({ ...r, chosen: true }))];
    if (fill) { box.value = state.draft = fill; }
    keep();
    refs();
    foot();
    box.focus({ preventScroll: true });
  }

  // ----- earlier conversations, files, agents -----
  let conversations = [];
  async function past() {
    stream?.close();
    view = empty(null);
    back();
    foot();
    $('#ask-title').textContent = 'Earlier conversations';
    try { conversations = (await call('conversations')).conversations; } catch (e) { log.replaceChildren(); note(e.message, true); return; }
    const when = at => dates.day(at * 1000);
    const own = conversations.filter(c => c.listed);
    log.replaceChildren(own.length ? make('ul', { className: 'ask-past' }, ...own.map(c => {
      const go = make('button', { type: 'button' }, make('b', { textContent: c.title }), make('small'));
      go.renew = () => {
        const now = conversations.find(x => x.id === c.id) || c, working = !now.asks && now.state === 'running';
        go.classList.toggle('is-working', working);
        go.lastChild.textContent = now.asks ? 'Waiting for you' : working ? 'Working' : now.state === 'waiting' ? 'Resumes ' + moment(now.resume) : state.pending.includes(c.id) ? 'Answer ready' : when(now.at);
      };
      go.renew();
      go.onclick = () => { Object.assign(state, { c: c.id, refs: [] }); keep(); show(); };
      const x = iconButton('Delete this conversation', BIN);
      x.onclick = async () => {
        const name = agents?.agents.find(a => a.id === c.agent)?.name || 'your agent';
        if (!await askNear({ title: 'Delete this conversation?', note: `It’s also deleted from ${name}. This can’t be undone.`, action: 'Delete', danger: true })) return;
        row.hidden = true;  // the agent can take seconds to delete its copy
        let left;
        try { ({ left } = await call('delete', { c: c.id })); } catch (e) { row.hidden = false; say(e.message, null, true); return; }
        if (state.c === c.id) { state.c = null; keep(); }
        if ($('.ask-past', log)) await past();
        if (left) say(`The conversation is deleted from Compendium, but ${left} couldn’t delete its copy.`, null, true);
      };
      const row = make('li', {}, go, x);
      return row;
    })) : make('p', { textContent: 'None yet.' }));
    log.scrollTop = 0;
  }
  let files = [];
  async function showFiles() {
    const field = $('.ask-find input', shelf), options = $('.ask-options', shelf);
    options.replaceChildren();
    field.focus();
    try { files = (await call('files')).files; } catch (e) { options.append(make('p', { textContent: e.message })); return; }
    const near = (state.refs[0]?.path || page.path || '').split('/').slice(0, 3).join('/');
    files.sort((a, b) => (near && b.path.startsWith(near)) - (near && a.path.startsWith(near)));
    listFiles();
  }
  function listFiles(keepAt) {
    const fits = matcher(shelf), found = files.filter(f => fits(`${f.title} ${f.about}`)), options = $('.ask-options', shelf), top = options.scrollTop;
    options.replaceChildren(...found.map((f, i) => option('ask-file-' + i, f.title, f.about, state.refs.some(r => r.path === f.path), () => {
      const had = state.refs.length;
      state.refs = state.refs.filter(r => r.path !== f.path);
      if (state.refs.length === had) state.refs.push({ path: f.path, title: f.title, chosen: true });
      added();
      listFiles(i);
    })));
    if (!found.length) options.append(make('p', { textContent: files.length ? 'No files match' : 'No files yet' }));
    if (keepAt != null) options.scrollTop = top;
    move(keepAt ?? 0);
  }
  function added() { keep(); refs(); if (!view.c) starts(); }
  // Keeps a file of the student's own for a question, and gives its {path, name}; detach() removes one that was in none.
  async function attach(file) {
    const reply = await fetch(API + 'attach?file=' + encodeURIComponent(file.name), { method: 'POST', body: file }).catch(() => null), data = await reply?.json().catch(() => ({})) || {};
    if (!reply?.ok) throw new Error(data.error || 'Compendium could not attach the file.');
    return { path: data.path, name: file.name };
  }
  const detach = ({ path }) => { call('forget', { file: path }).catch(() => {}); };
  // Files of the student's own, chosen, pasted or dropped on the box: they stay with the conversation.
  async function addOwn(own) {
    for (const f of own) {
      try {
        const { path, name: title } = await attach(f);
        state.refs.push({ path, title, chosen: true });
      } catch (e) { say(e.message, null, true); }
    }
    added();
    box.focus();
  }
  const own = $('.ask-foot input[type="file"]'), hasFiles = e => e.dataTransfer?.types.includes('Files');
  box.tools[0].before(iconButton('Attach from your computer', CLIP, { onclick: () => own.click() }));
  own.onchange = () => { addOwn([...own.files]).then(() => { own.value = ''; }); };
  $('.ask-find input', shelf).addEventListener('input', () => listFiles());
  box.addEventListener('paste', e => { if (e.clipboardData.files.length) { e.preventDefault(); addOwn([...e.clipboardData.files]); } });
  for (const [name, over] of [['dragover', true], ['dragleave', false], ['drop', false]]) {
    panel.addEventListener(name, e => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      $('.ask-field').classList.toggle('is-over', over);
      if (name === 'drop') addOwn([...e.dataTransfer.files]);
    });
  }

  function connect() {
    const code = text => text.split('`').map((t, i) => i % 2 ? make('code', { textContent: t }) : t);
    const again = make('button', { type: 'button', className: 'btn btn-primary btn-small', textContent: 'Check again' });
    again.onclick = async () => {
      again.disabled = true;
      await findAgents(true);
      foot();
      if (usable().length) { setPop(null); box.focus(); } else connect();
    };
    guide.replaceChildren(
      make('p', { textContent: 'Compendium uses your account with an agent installed on this computer.' }),
      make('ul', {}, ...(agents?.agents || []).map(a => make('li', {}, make('b', { textContent: a.name }), make('small', {}, ...code(a.usable ? 'Ready' : a.reason))))),
      again);
    again.focus();
  }

  // ----- messages -----
  // At the foot of the page, or above the box for what was done in the panel (here).
  const toast = make('p', { className: 'toast ask-changed' });
  toast.setAttribute('role', 'status');
  let toasted = 0;
  function say(text, button, here) {
    clearTimeout(toasted);
    toast.classList.toggle('is-fixed', !here);
    (here ? $('.ask-box') : document.body).append(toast);
    toast.replaceChildren(text, ...(button ? [button] : []));
    if (!button) toasted = setTimeout(() => toast.replaceChildren(), 4000);
  }

  // ----- what is being worked on -----
  // While something is, the server tells the list of conversations as it changes.
  let watching = null, before = null;
  // What the server shows at this address, without what changes by itself: a document's
  // drawings arrive later than its text.
  async function shown() {
    try {
      const reply = await fetch(location.pathname + location.search);
      if (!reply.ok) return null;  // the page's file is gone
      const text = await reply.text(), m = /<script type="application\/json" id="reader-data">(.*?)<\/script>/s.exec(text);
      return m ? m[1] : text;
    } catch { return null; }
  }
  // Shows what has changed on this page since the agents began. It waits for the student while
  // a reload would interrupt them: in a dialog, in a quiz, or writing outside the panel.
  async function renew() {
    const was = await before, is = await shown();
    before = watching && is;
    if (!was || !is || was === is || !document.dispatchEvent(new CustomEvent('asked-changed', { cancelable: true }))) return;
    const writing = document.activeElement?.matches('input, textarea, [contenteditable]') && !panel.contains(document.activeElement);
    const reload = () => {
      state.again = document.activeElement === box ? 'box' : 'panel';
      keep();
      const said = Object.fromEntries(view.said.filter(a => a.over && a.html).map(a => [a.text, a.html]));
      try { sessionStorage.setItem(SHOWN, JSON.stringify({ c: view.c, title: $('#ask-title').textContent, log: log.innerHTML, said, top: stuck ? null : log.scrollTop })); } catch {}
      location.reload();
    };
    if (writing || $('dialog[open]') || document.body.dataset.screen === 'session') {
      say('This page has changed.', Object.assign(make('button', { type: 'button', textContent: 'Reload' }), { onclick: reload }));
    } else reload();
  }
  // The conversations as they are now. The one shown follows what another tab did with it.
  function hear(now) {
    const c = view.c, was = conversations.some(x => x.id === c), is = now.find(x => x.id === c);
    conversations = now;
    back();
    $$('.ask-chats, .ask-past button', log).forEach(e => e.renew?.());
    if (c && state.open) {
      if (was && !is) { state.c = null; keep(); show(); }
      else if (is && is.asked > view.n && (!stream || stream.readyState === EventSource.CLOSED)) listen();
    }
    status();
  }
  async function look() {
    try { hear((await call('conversations')).conversations); } catch { return; }
    if (conversations.some(c => c.state !== 'idle')) { watch(); return; }
    if (state.pending.length) status();
    if (before && !watching) renew();  // they were done while the page was hidden
  }
  function watch() {
    if (watching || document.hidden) return;
    before ??= shown();
    watching = new EventSource(API + 'events');
    watching.onerror = e => { if (e.target.readyState === EventSource.CLOSED) { if (watching === e.target) watching = null; signedOut(); } };
    let busy = null;  // those not done: once one of them is, this page may have changed
    watching.onmessage = e => {
      const { events, state: now } = JSON.parse(e.data), left = events.filter(c => c.state !== 'idle').map(c => c.id);
      hear(events);
      const over = busy === null ? !left.length : busy.some(c => !left.includes(c));
      busy = left;
      if (!over) return;
      if (now === 'idle') { watching.close(); watching = null; }
      renew();
    };
  }
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) { watching?.close(); watching = null; } else look();
  });
  const isShown = c => state.open && view.c === c;
  function seen() { if (state.open && view.state === 'idle' && view.n) forget(view.c); status(); }
  // The latest conversation asked here that waits for the student: with an answer to see, or something to allow.
  const ready = () => conversations.find(c => state.pending.includes(c.id) && (c.asks ? !isShown(c.id) : c.state === 'idle'));
  function forget(c) { if (state.pending.includes(c)) { state.pending = state.pending.filter(x => x !== c); keep(); status(); } }
  function status() {
    const done = ready(), c = done || conversations.find(c => c.state === 'running' && c.listed), other = !!c && !isShown(c.id);
    const mark = (b, name, on) => {
      b.classList.toggle('is-working', on && !done);
      b.classList.toggle('is-ready', on && !!done);
      b.title = name + (!on ? (name === 'Ask' ? '  ?' : '') : done?.asks ? `: “${done.title}” is waiting for you` : done ? ': an answer is ready' : `: working on “${c.title}”`);
      b.setAttribute('aria-label', on ? b.title : name);
    };
    $$('.ask-btn').forEach(b => mark(b, 'Ask', other && !state.open));
    mark($('.ask-history'), 'Earlier conversations', other && state.open);
    document.dispatchEvent(new CustomEvent('asked', { detail: conversations }));
  }

  // ----- clicks and keys -----
  document.addEventListener('keydown', e => {
    if (e.target.matches?.('[data-folder]') && ['Enter', ' '].includes(e.key)) { e.preventDefault(); e.target.click(); }
  }, true);  // the panel keeps its keys to itself
  document.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) {
      const file = e.target.closest('[data-folder]');
      if (file) { call('folder', { link: file.dataset.link }).catch(error => say(error.message)); return; }
      // The page a link in it opens is seen beside the panel.
      if (state.large && e.target.closest('#ask a[href]:not([target])')) setLarge(false);
      return;
    }
    if (b.matches('.ask-btn')) {
      if (state.open) { close(); return; }
      const done = ready();
      if (done) Object.assign(state, { c: done.id, refs: [] });
      open();
    }
    else if (b.matches('.ask-close')) close();
    else if (b.matches('.ask-back')) showOne((view.from || state.offered).c);
    else if (b.matches('.ask-size')) setLarge(!state.large);
    else if (b.matches('.ask-new')) about(null);
    else if (b.matches('.ask-history')) past();
    else if (b.matches('.ask-connect')) togglePop(guide, '.ask-connect', connect);
    else if (b.matches('.ask-start, #ask .ask-for')) { box.value = state.draft = b.textContent; keep(); foot(); box.focus(); }
    else if (b.dataset.ask) about([{ path: b.dataset.ask, title: b.dataset.title, selection: b.dataset.selection || '' }]);
    else if ('askNew' in b.dataset) about(null, { fill: b.dataset.fill });
  });
  panel.addEventListener('keydown', e => {
    if (e.key === 'Escape') close();
    e.stopPropagation();  // the page's own shortcuts stay out of it
  });
  // "?" opens the panel, or goes to its box. Text selected in a document takes the key first.
  addEventListener('keydown', e => {
    if (e.key !== '?' || e.defaultPrevented || e.repeat || e.isComposing || e.ctrlKey || e.metaKey || e.altKey || $('dialog[open], :popover-open')) return;
    if (e.target.closest?.('input, textarea, select, [contenteditable], [role="textbox"]')) return;
    e.preventDefault();
    if (state.open) box.focus(); else $('.ask-btn').click();
  });
  addEventListener('resize', refit);
  function begin() {
    state = read();
    setLarge(state.large);
    try { resize(+localStorage.getItem(WIDTH)); } catch {}
    const { again } = state;  // where the student was in the panel, when the page reloaded itself
    delete state.again;
    try { shownBefore = again && JSON.parse(sessionStorage.getItem(SHOWN)); sessionStorage.removeItem(SHOWN); } catch {}
    if (state.open && (again || wide.matches)) open({ focus: again === 'box' }); else setOpen(false);
    leftOpen = false;
    look();
  }
  addEventListener('pageshow', e => { if (e.persisted) begin(); });
  begin();
  const showOne = c => { Object.assign(state, { c, refs: [] }); keep(); open(); look(); };
  const problemOf = node => {
    const { number, id } = (node.closest ? node : node.parentElement).closest('section.problem')?.dataset || {};
    return id && { number: +number, id };
  };
  return { page: pageRefs()[0], problem: problemOf, show: showOne, close: () => setOpen(false), into, render: (body, text) => render({ text, body }), about, follows, send, stop: c => call('stop', { c }), chooser, permission, moment, attach, detach, forget, say, conversations: () => conversations };
})();
