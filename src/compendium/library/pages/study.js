// How you study (study_page.py): a box in which the student says it, the list their agent makes from that, and the
// same box beneath the list for a change. The list is written in and crossed out in place, and saved with the form.
(() => {
  const root = document.querySelector('[data-study]');
  if (!root) return;  // the file could not be read, which the page says
  const form = root.closest('form'), data = JSON.parse(root.dataset.study), kept = { text: '', files: [] };
  const make = (tag, props = {}, ...children) => { const e = Object.assign(document.createElement(tag), props); e.append(...children); return e; };
  const draw = d => `<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="${d}"/></svg>`;
  const CROSS = 'm4 4 8 8m0-8-8 8', UNDO = 'M5.5 3 2.5 6l3 3M2.5 6h7a3.75 3.75 0 0 1 0 7.5H6';
  const change = form.querySelector('[data-change]'), save = form.querySelector('[data-save]');
  const act = (text, onclick) => make('button', { type: 'button', className: 'act', textContent: text, onclick });
  const notice = text => make('p', { className: 'notice', textContent: text });

  // ----- the list -----
  function line(text = '') {
    const words = make('textarea', { value: text, rows: 1, placeholder: 'Such as “Explain with worked examples.”' }), field = make('span', { className: 'words' }, words);
    const cross = make('button', { type: 'button', className: 'icon-btn' }), row = make('div', { className: 'line' }, field, cross);
    const grow = () => { field.dataset.text = words.value || words.placeholder; };
    words.setAttribute('aria-label', 'Line of the list');
    words.oninput = grow;
    words.onkeydown = e => {
      if (e.key !== 'Enter' || e.isComposing) return;
      e.preventDefault();
      if (words.value.trim() && !words.readOnly) add(row);
    };
    row.cross = gone => {
      row.classList.toggle('is-gone', gone);
      words.disabled = gone;
      cross.innerHTML = draw(gone ? UNDO : CROSS);
      cross.title = gone ? 'Undo' : 'Remove';
      cross.setAttribute('aria-label', cross.title);
    };
    cross.onclick = () => { if (words.value.trim()) row.cross(!row.matches('.is-gone')); else row.remove(); };
    row.hold = held => { words.readOnly = cross.disabled = held; };
    row.text = () => row.matches('.is-gone') ? '' : words.value.trim().replace(/\s+/g, ' ');
    row.cross(false);
    grow();
    return row;
  }
  function add(after) {
    const row = line();
    after ? after.after(row) : more.before(row);
    row.classList.add('is-fresh');
    row.querySelector('textarea').focus({ preventScroll: true });
  }
  const more = make('div', { className: 'add' }, act('Add line', () => add())), panel = make('div', { className: 'panel lines' }, more);
  const rows = () => [...panel.querySelectorAll('.line')], lines = () => rows().map(r => r.text()).filter(Boolean);
  function fill(all) {
    const had = lines();
    rows().forEach(r => r.remove());
    more.before(...all.map(text => { const row = line(text); if (had.length && !had.includes(text)) row.classList.add('is-fresh'); return row; }));
  }
  form.gather = () => ({ version: data.version, lines: lines() });
  // What is not saved yet, which setup keeps (setup.js).
  form.draft = () => ({ kept, lines: panel.isConnected ? rows().map(r => r.text()).filter(Boolean) : null });
  form.restore = was => {
    Object.assign(kept, was.kept);
    if (!was.lines) return say();
    fill(was.lines);
    rows().forEach(r => r.classList.remove('is-fresh'));
    list();
  };

  // ----- what the page shows -----
  // parts stand in the page, under a title and a lead for the list or for the box alone.
  function show(list, parts, { buttons = false, held = false } = {}) {
    document.querySelector('.narrow .lead').textContent = data.leads[list ? 'list' : 'say'];
    if (data.setup) document.querySelector('.narrow h1').textContent = list ? 'Check the list' : data.title;
    root.replaceChildren(...parts);
    change.hidden = !buttons || !data.agent;
    save.hidden = !buttons;
    more.hidden = held;
    rows().forEach(r => r.hold(held));
    root.querySelector('.notice')?.scrollIntoView({ block: 'nearest' });
  }
  const box = (label, button, send) => make('div', { className: 'said' }, forms.give(kept, { label, rows: 3, button, using: 'Choose what makes your list', aside: 'study', send }));
  const list = (problem = '') => show(true, [...problem ? [notice(problem)] : [], panel], { buttons: true });
  function say(problem = '') {
    show(false, [...problem ? [notice(problem)] : [], box(data.leads.say, 'Create list', create),
      ...problem ? [make('p', { className: 'instead' }, act('Add lines yourself', () => { list(); if (!rows().length) add(); }))] : []]);
  }
  function ask(problem = '') {
    const cancel = make('button', { type: 'button', textContent: 'Cancel', onclick: () => { list(); change.focus(); } });
    show(true, [panel, make('div', { className: 'what' }, make('b', { textContent: 'What should change?' }), cancel), ...problem ? [notice(problem)] : [], box('What should change?', 'Update', update)]);
    root.querySelector('.give textarea').focus({ preventScroll: true });
    root.lastChild.scrollIntoView({ block: 'nearest' });
  }

  // ----- the agent -----
  async function made(choice, busy, back, parts) {
    if (!choice) { forms.say('No agent is ready to make the list.'); return null; }
    const had = lines(), reading = forms.read('study', kept, choice, { lines: had });
    show(!!parts.length, [...parts, make('div', { className: 'said' }, forms.busy(busy, '', () => { reading.stop(); back(); }))], { held: true });
    const found = await reading.reply;
    if (!found) return null;
    if (!found.lines) { back(found.error || 'Your agent’s reply was not a list. Try again, or choose another agent below.'); return null; }
    return found.lines;
  }
  const done = () => { forms.forget(kept); kept.text = ''; };
  async function create(choice) {
    const found = await made(choice, 'Creating your list', say, []);
    if (!found) return;
    if (!found.length) return say('Your agent couldn’t identify a preference. Describe how you want it to explain a topic or write practice questions.');
    done();
    fill(found);
    list();
  }
  async function update(choice) {
    const found = await made(choice, 'Updating your list', ask, [panel]);
    if (!found) return;
    const had = lines().length;
    done();
    if (found.length) { fill(found); return list(); }
    rows().forEach(r => r.cross(true));
    list(had ? 'Your agent proposed an empty list. Saving will remove every line.' : 'Your agent found no preferences to add.');
  }

  change.onclick = () => ask();
  fill(data.lines);
  if (data.list) { list(); if (!data.lines.length) more.before(line()); } else say();
})();
