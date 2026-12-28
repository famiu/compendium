// The steps of setup: Skip and the like, and the agents' page, go on without a form, and what was typed is kept.
(() => {
  const step = document.querySelector('[data-step]').dataset.step;
  // ----- what is not saved yet -----
  // It is kept in the browser until its step is saved, so that going back or closing the page loses nothing. A form and
  // the box of a job give with draft() what is not in a field of its own, and take it with restore().
  const KEYS = `compendium.setup:v2:${document.body.dataset.dataset}:`, KEY = KEYS + step, form = document.querySelector('form[data-post]'), holder = form || document.querySelector('.give[data-give]');
  const version = form?.elements.version?.value ?? form?.gather?.({}).version ?? '';  // of the files the page was made from
  const read = () => JSON.stringify({ version, fields: form ? [...new FormData(form)].filter(([, v]) => typeof v === 'string') : [], more: holder.draft?.() });
  let blank = null, saved = false;
  function keep() {
    if (!holder || saved) return;
    const now = read();
    try { if (now === blank) localStorage.removeItem(KEY); else localStorage.setItem(KEY, now); } catch {}
  }
  function forget(key = KEY) {
    saved = true;
    try { Object.keys(localStorage).filter(k => k.startsWith(key)).forEach(k => localStorage.removeItem(k)); } catch {}
  }
  if (holder) {
    blank = read();
    let was = null;
    try { was = JSON.parse(localStorage.getItem(KEY)); } catch {}
    if (was?.version === version) {
      for (const [name, value] of was.fields) {
        const field = form.elements[name];
        if (!field || field.value === value) continue;
        field.value = value;
        (field.length && !field.options ? [...field].find(r => r.checked) : field).dispatchEvent(new Event('change', { bubbles: true }));
      }
      if (form) forms.days(form);
      if (was.more) holder.restore(was.more);
    }
    for (const kind of ['input', 'change', 'click']) document.addEventListener(kind, () => setTimeout(keep));
    addEventListener('pagehide', keep);
    addEventListener('pageshow', () => { saved = false; });
    document.addEventListener('posted', () => forget());
  }

  async function go(body) {
    try { location.href = (await forms.post('/setup', body)).go; } catch (error) { forms.say(error.message); }
  }
  document.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    if ('next' in b.dataset) go({ next: step });
    else if ('plain' in b.dataset) go({ plain: true });
    else if ('done' in b.dataset) { forget(KEYS); go({ done: true }); }
  });
  document.addEventListener('given', e => { e.preventDefault(); forget(); go({ next: step }); });  // a job was begun (give.js)
  if (step === 'agent') document.addEventListener('agent-ready', () => go({ next: 'agent' }));
  if (step !== 'end') return;

  // ----- the jobs, as they go on -----
  const root = document.querySelector('.results');
  let known = null, timer = 0;
  function show(open) {
    // What the agent asks about the degree is in its report.
    root.querySelectorAll('.batch').forEach(d => { d.open = open?.get(d.dataset.run) ?? d.dataset.job === 'degree'; });
    agentRun.show(root.querySelector('.at-work'));
    agentJobs.seen();
  }
  async function renew() {
    let now;
    try { now = new DOMParser().parseFromString(await (await fetch(location.pathname)).text(), 'text/html').querySelector('.results'); } catch { return; }
    if (!now || now.innerHTML === known) return;
    known = now.innerHTML;
    const open = new Map([...root.querySelectorAll('.batch')].map(d => [d.dataset.run, d.open])), doing = root.querySelector('.doing[open]'), read = agentRun.read(root);
    root.className = now.className;
    root.replaceChildren(...now.childNodes);
    if (doing) root.querySelector('details.doing')?.setAttribute('open', '');
    show(open);
    agentRun.latest(root, read);
  }
  document.addEventListener('asked', e => {
    clearInterval(timer);
    if (e.detail.some(c => c.job && c.state === 'running')) timer = setInterval(() => { if (!document.hidden) renew(); }, 3000);
    renew();
  });
  document.addEventListener('asked-changed', e => { e.preventDefault(); renew(); });
  document.addEventListener('click', async e => {
    const b = e.target.closest('[data-stop]');
    if (!b) return;
    try { await libraryAsk.stop(b.dataset.stop); renew(); } catch (error) { forms.say(error.message); }
  });
  show();
})();
