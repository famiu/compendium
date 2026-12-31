// How you study (study_page.py): the questions, all answered at once, and the instructions their agent makes from the
// answers, under each question. Those are written in and crossed out in place, a group at a time can be given to the
// agent again, and all are saved with the form.
(() => {
  const root = document.querySelector('[data-study]');
  if (!root) return;  // the file could not be read, which the page says
  const form = root.closest('form'), data = JSON.parse(root.dataset.study), save = form.querySelector('[data-save]');
  const make = (tag, props = {}, ...children) => { const e = Object.assign(document.createElement(tag), props); e.append(...children); return e; };
  const draw = d => `<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="${d}"/></svg>`;
  const CROSS = 'm4 4 8 8m0-8-8 8', UNDO = 'M5.5 3 2.5 6l3 3M2.5 6h7a3.75 3.75 0 0 1 0 7.5H6', WARN = 'M8 2.5 14.2 13.2H1.8zM8 6.5v3M8 11.4v.1', ASKS = 'M14.25 8a6.25 6.25 0 1 1-12.5 0 6.25 6.25 0 0 1 12.5 0zM6.2 6.4a1.8 1.8 0 1 1 2.6 1.6c-.5.3-.8.6-.8 1.2M8 11.3v.1', USING = 'Choose what writes your instructions';
  const act = (text, onclick) => make('button', { type: 'button', className: 'act', textContent: text, onclick });
  const notice = text => make('p', { className: 'notice', textContent: text });
  const asks = text => make('p', { className: 'unsure', innerHTML: `${draw(ASKS)}<span>${text}</span>` });
  const was = answer => { const el = make('blockquote', { className: 'was' }); el.append(make('small', { textContent: 'Your answer' }), answer); return el; };
  const such = text => `Such as “${text}”`;
  let listed = false, made = false, busy = false, asking = null;  // asking: the group whose box is open

  // ----- an instruction -----
  function line(group, text = '') {
    const words = make('textarea', { value: text, rows: 1, placeholder: such(group.line) }), field = make('span', { className: 'words' }, words);
    const cross = make('button', { type: 'button', className: 'icon-btn' }), row = make('div', { className: 'line' }, field, cross);
    const grow = () => { field.dataset.text = words.value || words.placeholder; };
    words.setAttribute('aria-label', 'Instruction');
    words.oninput = () => { grow(); row.against = []; settle(); };
    words.onkeydown = e => {
      if (e.key !== 'Enter' || e.isComposing) return;
      e.preventDefault();
      if (words.value.trim() && !words.readOnly) group.add(row);
    };
    // made is the text an agent wrote for it since the page was opened, and against the made of the ones that contradict
    // it, which cross it out for as long as any of them stays (settle).
    row.made = '';
    row.against = [];
    row.cross = (gone, clash = false) => {  // clash says why it is crossed out
      row.querySelector('.why')?.remove();
      if (clash) field.after(make('p', { className: 'why', innerHTML: draw(WARN) + 'Contradicts a new instruction' }));
      row.classList.toggle('is-gone', gone);
      words.disabled = gone;
      cross.innerHTML = draw(gone ? UNDO : CROSS);
      cross.title = gone ? 'Undo' : 'Remove';
      cross.setAttribute('aria-label', cross.title);
    };
    cross.onclick = () => { row.against = []; if (words.value.trim()) row.cross(!row.matches('.is-gone')); else row.remove(); settle(); };
    row.hold = held => { words.readOnly = cross.disabled = held; };
    row.clashes = () => !!row.querySelector('.why');
    row.now = () => ({ text: words.value, gone: row.matches('.is-gone'), clash: row.clashes(), made: row.made, against: row.against });
    row.words = () => words.value.trim().replace(/\s+/g, ' ');
    row.text = () => row.matches('.is-gone') ? '' : row.words();
    row.cross(false);
    grow();
    return row;
  }

  // ----- a question and its instructions -----
  //   answer  what was said in the box of all the questions, and then in the group's own
  //   about   what the page says of the last answer: "unclear" when nothing came of it, "covered" when another line
  //           says it already, "same" when a change left the lines as they were
  const ABOUT = {
    unclear: 'Your agent couldn’t tell from this answer what to do differently. What would you like it to do?',
    covered: 'Another instruction on this page already covers your answer.',
    same: 'Your agent couldn’t tell what to change. Describe what it should do differently.',
  };
  function group({ key, question, answer: example, line: sample, lines }) {
    const said = make('div'), under = make('div'), el = make('section', { className: 'panel lines group' }, make('h2', { textContent: question }), said, under);
    const g = { key, question, example, line: sample, el, answer: '', about: '' };
    const kept = { text: '', files: [] };
    g.rows = () => [...el.querySelectorAll('.line')];
    g.lines = () => g.rows().map(r => r.text()).filter(Boolean);
    g.fill = all => {
      const had = new Map(g.rows().map(r => [r.text(), r.made]));
      g.rows().forEach(r => { if (!r.clashes()) r.remove(); });
      under.before(...all.map(text => {
        const row = line(g, text), fresh = listed && !had.has(text);
        row.made = fresh ? text : had.get(text) || '';
        row.classList.toggle('is-fresh', fresh);
        return row;
      }));
    };
    g.add = after => {
      const row = line(g);
      after ? after.after(row) : under.before(row);
      row.classList.add('is-fresh');
      row.querySelector('textarea').focus({ preventScroll: true });
    };
    // problem is what went wrong with the last answer, over the box to try again.
    g.show = (problem = '') => {
      const open = asking === g, has = g.rows().length > 0, change = has ? 'Tell your agent what to change' : g.about === 'unclear' ? 'Answer again' : 'Answer';
      said.replaceChildren(...g.about && !open ? [...g.about === 'same' ? [] : [was(g.answer)], g.about === 'covered' ? make('p', { className: 'already', textContent: ABOUT.covered }) : asks(ABOUT[g.about])] : []);
      if (!open) {
        const tell = data.agent && key !== 'other' ? [act(change, () => ask(g))] : [], add = act('Add instruction', () => g.add());
        under.className = 'group-acts';
        under.replaceChildren(...has ? [add, ...tell] : [...tell, add]);
        for (const b of [add, ...tell]) b.disabled = busy;
        return;
      }
      const label = has ? 'What should change?' : question;
      const box = forms.give(kept, { label, rows: 2, button: has ? 'Update' : 'Create', using: USING, aside: 'study', files: false, send: choice => redo(g, choice) });
      if (!has) box.querySelector('textarea').placeholder = such(example);
      under.className = 'asking';
      under.replaceChildren(make('div', { className: 'what' }, make('b', { textContent: has ? label : 'Your answer' }), make('button', { type: 'button', textContent: 'Cancel', onclick: () => { kept.text = ''; ask(null); g.focus(); } })), ...problem ? [notice(problem)] : [], box);
    };
    g.wait = stop => {
      under.className = 'asking';
      under.replaceChildren(forms.busy('Updating your instructions', '', stop));
    };
    g.focus = () => under.querySelector('.act')?.focus({ preventScroll: true });
    g.kept = kept;
    g.unsent = () => !!kept.text.trim() && kept.text.trim() !== g.answer;  // typed, and not given to the agent
    g.fill(lines);
    return g;
  }
  const groups = data.groups.map(group), questions = groups.filter(g => g.key !== 'other');
  const all = () => Object.fromEntries(groups.map(g => [g.key, g.lines()]));
  // Crosses out what a new instruction contradicts while that one stays, and takes it back once it is gone.
  function settle() {
    const rows = groups.flatMap(g => g.rows()), there = new Set(rows.filter(r => r.text()).map(r => r.made));
    for (const r of rows) {
      const clash = r.against.some(made => there.has(made));
      if (clash !== r.clashes()) r.cross(clash, clash);
    }
  }

  function ask(g) {
    const was = asking;
    if (g && g.about === 'unclear' && !g.kept.text) g.kept.text = g.answer;
    asking = g;
    was?.show();
    if (!g) return;
    g.show();
    g.el.querySelector('.give textarea').focus({ preventScroll: true });
    g.el.querySelector('.asking').scrollIntoView({ block: 'nearest' });
  }

  // ----- the agent -----
  // Has it make the lines of what was said, {group: text}, from the ones given, {group: lines}. The student can stop it,
  // which calls stopped(), and change no instruction until then, since what it finds is about those.
  // Gives what it found, {error} to show, or null once stopped.
  async function agent(choice, said, given, wait, stopped) {
    if (!choice) return { error: 'No agent is ready to write your instructions.' };
    const reading = forms.read('study', { text: '', files: [] }, choice, { said, groups: given });
    const done = held => { busy = held; save.hidden = held || !listed; groups.forEach(g => g.rows().forEach(r => r.hold(held))); };
    done(true);
    wait(() => { reading.stop(); done(false); stopped(); });
    const found = await reading.reply;
    if (!found) return null;
    done(false);
    return found.lines || found.error ? found : { error: 'Your agent’s reply couldn’t be used. Try again, or choose another agent below.' };
  }
  async function redo(g, choice) {
    const text = g.kept.text.trim(), had = g.lines(), others = groups.filter(o => o !== g);
    const again = problem => { others.forEach(o => o.show()); g.show(problem); };
    // What only this group contradicts is given to the agent too, since that can end with its new instructions.
    const mine = g.rows().map(r => r.made), open = r => r.text() || (r.clashes() && r.against.every(m => mine.includes(m)) ? r.words() : '');
    const given = Object.fromEntries(groups.map(o => [o.key, o === g ? had : o.rows().map(open).filter(Boolean)]));
    const found = await agent(choice, { [g.key]: text }, given, stop => { g.wait(stop); others.forEach(o => o.show()); }, again);
    if (!found) return;
    if (found.error) { again(found.error); return; }
    const lines = found.lines[g.key], same = lines.join('\n') === had.join('\n');
    g.answer = text;
    g.about = !same ? '' : found.covered.includes(g.key) ? 'covered' : had.length ? 'same' : 'unclear';
    if (!lines.length) g.rows().forEach(r => r.cross(true)); else if (!same) g.fill(lines);
    if (g.about !== 'same') g.kept.text = '';
    asking = null;
    const made = g.rows().filter(r => r.text() && !had.includes(r.text())).map(r => r.made);
    for (const r of others.flatMap(o => o.rows())) if ((r.text() || r.clashes()) && found.conflicts.includes(r.words())) r.against = [...r.against, ...made];
    settle();
    groups.forEach(o => o.show());
    g.focus();
  }

  // ----- what the page shows -----
  function list() {
    document.querySelector('.narrow .lead').textContent = made ? data.leads.made : data.leads.list;
    if (data.setup && made) document.querySelector('.narrow h1').textContent = 'Check your agents’ instructions';
    groups.forEach(g => g.show());
    root.replaceChildren(...groups.filter(g => g.key !== 'other' || g.rows().length).map(g => g.el));
    listed = true;
    save.hidden = false;
  }
  // All the questions at once.
  function start(problem = '') {
    const { foot, go } = forms.sender({ button: 'Create instructions', using: USING, aside: 'study', send: create });
    const ready = () => { go.disabled = !questions.some(g => g.answer.trim()); };
    const fields = questions.map(g => {
      const text = make('textarea', { className: 'input', rows: 2, placeholder: such(g.example), value: g.answer });
      text.oninput = () => { g.answer = text.value; ready(); };
      return make('label', { className: 'field is-whole' }, make('span', { textContent: g.question }), text);
    });
    ready();
    root.replaceChildren(make('div', { className: 'panel questions' }, make('div', { className: 'fields' }, ...fields), ...problem ? [notice(problem)] : [], foot),
      ...problem ? [make('p', { className: 'instead' }, act('Write the instructions yourself', list))] : []);
    root.querySelector('.notice')?.scrollIntoView({ block: 'nearest' });
  }
  async function create(choice) {
    const answered = questions.filter(g => g.answer.trim());
    const found = await agent(choice, Object.fromEntries(answered.map(g => [g.key, g.answer.trim()])), all(), stop => {
      root.querySelectorAll('textarea').forEach(t => { t.readOnly = true; });
      root.querySelector('.sends').replaceWith(forms.busy('Creating your instructions', '', stop));
      root.querySelectorAll('.notice, .instead').forEach(e => e.remove());
    }, start);
    if (!found) return;
    if (found.error) { start(found.error); return; }
    for (const g of answered) {
      g.answer = g.answer.trim();
      g.fill(found.lines[g.key]);
      g.about = g.rows().length ? '' : found.covered.includes(g.key) ? 'covered' : 'unclear';
    }
    made = true;
    list();
    scrollTo(0, 0);
  }

  form.gather = () => ({ version: data.version, groups: all() });
  // A change that was typed and not yet given to the agent would be lost, also in a box that another took the place of.
  form.addEventListener('submit', () => { if (!asking?.unsent()) { const g = questions.find(q => q.unsent()); if (g) ask(g); } });
  form.problems = () => {
    if (!asking?.unsent()) return [];
    const box = asking.el.querySelector('.give');
    return [{ controls: [box.querySelector('textarea')], text: `Press ${box.querySelector('.btn').textContent} or Cancel before you save`, under: box }];
  };
  // What is not saved yet, which setup keeps (setup.js).
  form.draft = () => ({ listed, made, asking: asking?.key || '', groups: groups.map(g => ({ answer: g.answer, about: g.about, text: g.kept.text, lines: g.rows().map(r => r.now()).filter(l => l.text.trim()) })) });
  form.restore = was => {
    groups.forEach((g, n) => {
      const { answer, about, text, lines } = was.groups[n];
      Object.assign(g, { answer, about });
      g.kept.text = text;
      g.fill(lines.map(l => l.text));
      g.rows().forEach((r, n) => { const { gone, clash, made, against } = lines[n]; Object.assign(r, { made, against }); r.cross(gone, clash); });
    });
    made = was.made;
    if (!was.listed) { start(); return; }
    list();
    if (was.asking) ask(groups.find(g => g.key === was.asking));
  };

  if (data.list) list(); else start();
})();
