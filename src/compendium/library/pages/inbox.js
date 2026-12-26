// The Inbox page: adding files, taking one out, and having the student's agent sort them, and transcribe the notes among them.
(() => {
  const WORDS = {
    transcribe: { all: 'Sort and transcribe everything in my Inbox.', some: 'Sort and transcribe only these files in my Inbox.' },
    sort: { all: 'Sort everything in my Inbox, without transcribing it.', some: 'Sort only these files in my Inbox, without transcribing them.' },
  };
  const root = document.querySelector('[data-tabs]'), said = libraryAsk.say;

  async function post(url, options) {
    let reply, data = {};
    try { reply = await fetch(url, { method: 'POST', ...options }); } catch { throw new Error('Compendium isn’t responding.'); }
    try { data = await reply.json(); } catch {}
    if (!reply.ok) throw new Error(data.error || 'Compendium answered with status ' + reply.status + '.');
    return data;
  }
  const request = body => post('/inbox', { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

  // ----- the page, renewed -----
  // Each tab's section changes when what it holds has. What was open in it stays open, a report that
  // is new opens, and a row that is no longer in it slides out first.
  const named = d => d.dataset.key || d.querySelector('summary b')?.textContent, last = {};
  const rowed = e => e.dataset.path || JSON.stringify({ ...e.dataset });
  const rows = section => [...section.querySelectorAll('.files > [data-path], .classes > li')];
  let renewing = Promise.resolve();
  const renew = () => renewing = renewing.then(renewNow);
  async function renewNow() {
    let page;
    try { page = new DOMParser().parseFromString(await (await fetch('/inbox')).text(), 'text/html'); } catch { return; }
    for (const old of root.children) {
      const now = page.getElementById(old.id), html = now?.innerHTML;
      if (!now || html === last[old.id]) continue;
      last[old.id] = html;
      const open = new Map([...old.querySelectorAll('details')].map(d => [named(d), d.open])), kept = new Set(rows(now).map(rowed));
      if (!old.hidden) await Promise.all(rows(old).filter(e => !kept.has(rowed(e))).map(slideOut));
      const read = agentRun.read(old);
      const back = picking.leave(old);
      old.replaceChildren(...now.childNodes);
      old.querySelectorAll('details').forEach(d => { d.open = open.get(named(d)) ?? d.matches('.batch'); });
      agentRun.latest(old, read);
      const tab = `main .tabs [href="#${old.id}"]`;
      document.querySelector(tab).innerHTML = page.querySelector(tab).innerHTML;
      back();
    }
    const badge = page.querySelector('.topbar .tabs .badge'), old = document.querySelector('.topbar .tabs .badge');
    if (badge && old) old.textContent = badge.textContent;
    else if (badge) document.querySelector('.topbar .tabs [href="/inbox"]').append(badge);
    else old?.remove();
    picking.offer();
    show();
  }

  const still = matchMedia('(prefers-reduced-motion: reduce)');
  async function slideOut(row) {
    if (still.matches || document.hidden) return;
    const { paddingTop, paddingBottom } = getComputedStyle(row), height = row.offsetHeight + 'px';
    row.style.overflow = 'hidden';
    await row.animate([
      { height, paddingTop, paddingBottom },
      { height, paddingTop, paddingBottom, opacity: 0, transform: 'translateX(2.5rem)', offset: .55 },
      { height: 0, paddingTop: 0, paddingBottom: 0, opacity: 0, transform: 'translateX(2.5rem)' },
    ], { duration: 550, easing: 'ease-in-out', fill: 'forwards' }).finished.catch(() => {});
  }

  // ----- the jobs -----
  // The page shows how far they are, and this renews it.
  let known = '', timer = 0;
  const using = libraryAsk.chooser('inbox', '.process .ask-using');
  // What to ask for: everything, or while selecting, or when another job comes first, the files, as others may be added until it begins.
  const wanted = as => {
    const picked = picking.picked();
    if (!picked && !root.querySelector('.at-work, .up-next')) return [WORDS[as].all, [{ path: 'Inbox', title: 'Inbox' }]];
    return [WORDS[as].some, (picked || [...root.querySelectorAll('.adds [data-path]')]).map(({ dataset: { path } }) => ({ path: 'Inbox/' + path, title: path }))];
  };
  const label = () => root.querySelectorAll('[data-process]').forEach(b => { b.disabled = picking.picked()?.length === 0; });
  document.addEventListener('picked', label);
  function show() {
    using.show();
    agentRun.show(root.querySelector('.at-work'));
    agentJobs.seen();
  }
  document.addEventListener('asked', e => {
    const runs = e.detail.filter(c => c.job);
    using.show();
    const now = JSON.stringify(runs.map(c => [c.id, c.state, c.resume, c.error, c.asks]));
    if (now === known) return;
    known = now;
    clearInterval(timer);
    if (runs.some(c => c.state === 'running')) timer = setInterval(() => { if (!document.hidden) renew(); }, 3000);
    renew();
  });
  document.addEventListener('asked-changed', e => { e.preventDefault(); renew(); });

  // ----- clicks -----
  document.addEventListener('click', async e => {
    const b = e.target.closest('button');
    if (!b || b.closest('#ask, .ask-dialog')) return;
    try {
      if (b.dataset.add) document.querySelector(`[data-pick="${b.dataset.add}"]`).click();
      else if ('show' in b.dataset) await request({ action: 'show' });
      else if ('stop' in b.dataset) await libraryAsk.stop(b.dataset.stop);
      else if (b.dataset.process) {
        root.querySelectorAll('[data-process]').forEach(x => { x.disabled = true; });
        try {
          if (await agentRun.begin(...wanted(b.dataset.process), 'inbox', await using.choice())) {
            picking.stop();
            renew();
          }
        } finally { label(); }
      } else if (b.dataset.class) {
        const kind = b.dataset.class, on = !('off' in b.dataset), classes = picking.rows().map(row => ({ ...row.dataset })), n = classes.length;
        const mark = on => request({ action: 'class', kind, on, classes }).finally(renew), what = n > 1 ? `${n} classes` : classes[0].name;
        picking.stop();
        await mark(on);
        offerUndo({
          text: `${what} ${kind === 'No notes' ? n > 1 ? 'are ignored' : 'is ignored' : kind === 'No new material' ? 'had nothing to note' : `${n > 1 ? 'are' : 'is'} under ${on ? 'Missed classes' : 'Notes to add'}`}.`,
          undo: async () => { await mark(!on); return n > 1 ? `${what} are back where they were.` : `${what} is back where it was.`; },
        });
      } else if ('remove' in b.dataset) {
        const own = b.closest('[data-path]'), files = (own ? [own] : picking.rows()).map(row => ({ name: row.dataset.path, version: row.dataset.version }));
        b.closest('.choices')?.hidePopover();
        const n = files.length, title = `Delete ${n === 1 ? files[0].name : `these ${n}`} from the Inbox?`;
        if (!await askNear({ title, items: n === 1 ? [] : files.map(f => f.name), note: 'This can’t be undone here.', action: 'Delete', danger: true })) return;
        if (!own) picking.stop();
        try { for (const file of files) await request({ action: 'remove', ...file }); } finally { renew(); }
      }
    } catch (error) { said(error.message); }
  });
  // ----- adding -----
  // Files, each {name, file}: name has the folders it is in.
  async function add(all) {
    const files = all.filter(f => !f.name.split('/').some(p => p.startsWith('.')));
    for (const [i, f] of files.entries()) {
      if (files.length > 1) said(`Adding ${i + 1} of ${files.length}`);
      try { await post('/inbox?file=' + encodeURIComponent(f.name), { body: f.file }); }
      catch (error) { said(error.message); break; }
    }
    renew();
  }
  for (const input of document.querySelectorAll('[data-pick]')) {
    input.addEventListener('change', async () => {
      await add([...input.files].map(file => ({ name: file.webkitRelativePath || file.name, file })));
      input.value = '';
    });
  }
  // Files and folders dropped on the tab.
  const tab = document.getElementById('files');
  async function inside(entry) {
    if (entry.isFile) return [{ name: entry.fullPath.slice(1), file: await new Promise((done, failed) => entry.file(done, failed)) }];
    const reader = entry.createReader(), found = [];
    for (let some; (some = await new Promise((done, failed) => reader.readEntries(done, failed))).length;) found.push(...some);  // it gives some at a time
    return (await Promise.all(found.map(inside))).flat();
  }
  for (const [name, over] of [['dragover', true], ['dragleave', false], ['drop', false]]) {
    tab.addEventListener(name, async e => {
      if (!e.dataTransfer.types.includes('Files') || name === 'dragleave' && tab.contains(e.relatedTarget)) return;
      e.preventDefault();
      tab.classList.toggle('is-over', over);
      if (name !== 'drop') return;
      const entries = [...e.dataTransfer.items].map(item => item.webkitGetAsEntry()).filter(Boolean);  // gone once this returns
      try { await add((await Promise.all(entries.map(inside))).flat()); } catch { said('The files could not be read.'); }
    });
  }
})();
