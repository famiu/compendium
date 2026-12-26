// ----- finding a row -----
// The field above a tab's rows leaves those that hold what is typed.
function findRows(field) {
  const section = field.closest('section'), groups = [...section.querySelectorAll('.mat-group')];
  const words = field.value.toLowerCase().split(/\s+/).filter(Boolean);
  let found = 0, none = section.querySelector('.none');
  for (const row of section.querySelectorAll('.made, .mat, .notes > li')) {
    const group = row.closest('.mat-group')?.querySelector('summary').textContent || '';
    row.hidden = !words.every(w => (row.textContent + ' ' + group).toLowerCase().includes(w));
    found += !row.hidden;
  }
  for (const g of groups) {
    g.dataset.open ??= g.open;  // as it was, for when the field is empty again
    g.hidden = !g.querySelector('.mat:not([hidden])');
    g.open = words.length ? true : g.dataset.open === 'true';
    if (!words.length) delete g.dataset.open;
  }
  if (!none) section.append(none = Object.assign(document.createElement('p'), { className: 'empty none', textContent: 'Nothing by that name.' }));
  none.hidden = found > 0;
}
document.addEventListener('input', e => { if (e.target.matches('.tabbed .find')) findRows(e.target); });

// ----- transcribing the notes -----
// The box above the notes shows how far the agent is. This renews it, and the notes under it as they are done.
(() => {
  const section = document.getElementById('notes');
  if (!section?.querySelector('.waits')) return;
  const using = libraryAsk.chooser('inbox', '.waits .ask-using');  // one choice for both, as both transcribe
  const box = () => section.querySelector('.waits');
  let known = '', timer = 0, renewing = Promise.resolve();
  const show = () => { using.show(); if (box()?.matches('.at-work')) agentRun.show(box()); };
  const renew = () => renewing = renewing.then(renewNow);
  async function renewNow() {
    let now;
    try { now = new DOMParser().parseFromString(await (await fetch(location.pathname)).text(), 'text/html').getElementById('notes'); } catch { return; }
    if (!now) return;
    const old = box(), next = now.querySelector('.waits'), list = section.querySelector('.notes'), rows = now.querySelector('.notes');
    if (old?.source !== next?.outerHTML) {
      const open = [...old?.querySelectorAll('details') || []].map(d => d.open), place = old && agentRun.read(old), same = old?.className === next?.className;
      if (next) next.source = next.outerHTML;
      if (old && next) old.replaceWith(next); else if (next) section.prepend(next); else old?.remove();
      if (next && same) next.querySelectorAll('details').forEach((d, i) => { d.open = !!open[i]; });
      if (next) agentRun.latest(next, place);
    }
    if (list.innerHTML !== rows.innerHTML) {
      list.innerHTML = rows.innerHTML;
      const had = section.querySelector('.find'), field = now.querySelector('.find');
      if (had) findRows(had); else if (field) list.before(field);
    }
    show();
  }
  document.addEventListener('asked', e => {
    const runs = e.detail.filter(c => c.job), now = JSON.stringify(runs.map(c => [c.id, c.state, c.resume, c.error, c.asks]));
    show();
    if (now === known) return;
    known = now;
    clearInterval(timer);
    if (runs.some(c => c.aside === 'notes' && c.state === 'running')) timer = setInterval(() => { if (!document.hidden) renew(); }, 3000);
    renew();
  });
  document.addEventListener('asked-changed', e => { if (box()?.matches('.at-work')) { e.preventDefault(); renew(); } });
  section.addEventListener('click', async e => {
    const b = e.target.closest('button');
    if (!b) return;
    try {
      if (b.dataset.stop) await libraryAsk.stop(b.dataset.stop);
      else if (b.dataset.transcribe) {
        b.disabled = true;
        try {
          if (await agentRun.begin('Transcribe the notes in Class Notes/Originals/ of this course that are not transcribed yet.', [{ path: b.dataset.transcribe, title: b.dataset.title }], 'notes', await using.choice())) await renew();
        } finally { b.disabled = false; }
      }
    } catch (error) { libraryAsk.say(error.message); }
  });
  show();
})();

// ----- what can be done with the files selected -----
document.addEventListener('click', async e => {
  const button = e.target.closest('.choices [data-do]');
  if (!button) return;
  const rows = picking.rows(), n = rows.length, what = rows[0].closest('.pickable').dataset.what, title = row => row.dataset.title;
  if (button.dataset.do === 'ask') {
    picking.stop();
    libraryAsk.about(rows.map(row => ({ path: row.dataset.file, title: title(row) })));
    return;
  }
  button.closest('.choices').hidePopover();
  if (!await askNear({
    title: n === 1 ? `Delete ${title(rows[0])}?` : `Delete ${n} items?`, action: 'Delete', danger: true,
    // A material is every file by its name: the slides, their PDF and the text version.
    items: what === 'materials' ? rows.flatMap(row => JSON.parse(row.dataset.files)) : n === 1 ? [] : rows.map(title),
    note: `${what === 'materials' ? 'These files are' : n === 1 ? 'It is' : 'They are'} deleted from your compendium. This can’t be undone here.`,
  })) return;
  // Each row names its file and the version of it the page was made from, so that a file changed
  // since then is not deleted.
  let r, data = {};
  try {
    r = await fetch(location.pathname, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'delete', from: what, files: rows.map(row => ({ path: row.dataset.path, version: row.dataset.version })) }) });
    try { data = await r.json(); } catch {}
  } catch { data = { error: 'Compendium isn’t responding.' }; }
  if (r?.ok) { location.reload(); return; }
  askNear({ title: data.error || 'Compendium answered with status ' + r.status + '.' });
});
