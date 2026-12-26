// The form of a term (term_form.py): its courses, each with its weekly classes. What a class was is kept, so that
// a change to it can say from when it applies. New courses can come from a photo or the text of a timetable.
(() => {
  const root = document.querySelector('.taken'), form = root.closest('form'), data = JSON.parse(root.dataset.term), word = data.word;
  const make = (tag, props = {}, ...children) => { const e = Object.assign(document.createElement(tag), props); e.append(...children); return e; };
  const draw = d => `<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="${d}"/></svg>`;
  const CROSS = 'm4 4 8 8m0-8-8 8', UNDO = 'M5.5 3 2.5 6l3 3M2.5 6h7a3.75 3.75 0 0 1 0 7.5H6', DOWN = 'm5 6.5 3 3 3-3';
  const SHORT = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'], DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
  const act = (text, onclick) => make('button', { type: 'button', className: 'act', textContent: text, onclick });
  const input = (className, value, placeholder, label = placeholder) => { const e = make('input', { className: 'input ' + className, value, placeholder, maxLength: 200 }); e.setAttribute('aria-label', label); return e; };
  const first = () => form.elements.first.value, last = () => form.elements.last.value;
  // Whether classes were held already, so that a change can apply from a day.
  const begun = () => data.version && !data.fresh && first() && first() <= data.today;
  const near = () => last() && last() < data.today ? '' : data.today;  // the day a change is likely from: today, or the start when the term is over

  // ----- from when something applies -----
  // A choice between the start of the term and a day, under what it is about. texts() gives what each means.
  function since(label, texts, classes = 'since') {
    const start = make('button', { type: 'button', textContent: `Start of ${word}` }), day = make('button', { type: 'button' }), note = make('p');
    const box = make('div', { className: classes }, make('div', { className: 'choice' }, make('span', { textContent: label }), make('div', { className: 'seg' }, start, day)), note);
    box.day = near();
    box.show = () => {
      start.setAttribute('aria-pressed', !box.day);
      day.setAttribute('aria-pressed', !!box.day);
      day.innerHTML = draw(DOWN);
      day.prepend(box.day ? forms.said(box.day) : 'A later day');
      note.textContent = texts()[box.day ? 1 : 0];
    };
    start.onclick = () => { box.day = ''; box.show(); };
    day.onclick = async () => {
      const chosen = await forms.day(day, { value: box.day, near: box.day || data.today, min: first(), max: last() });
      if (chosen) { box.day = chosen; box.show(); }
    };
    return box;
  }

  // ----- a class -----
  function classRow({ days = [], start = '', end = '', room = '' } = {}, was = null) {
    const row = make('div', { className: 'time' }), picked = make('div', { className: 'days' });
    SHORT.forEach((name, n) => {
      const b = make('button', { type: 'button', textContent: name, onclick: () => { b.setAttribute('aria-pressed', b.getAttribute('aria-pressed') !== 'true'); told(); } });
      b.setAttribute('aria-pressed', days.includes(n));
      b.setAttribute('aria-label', DAYS[n]);
      picked.append(b);
    });
    const timed = text => forms.clock(text) ? dates.clock(text) : text, hours = [input('', timed(start), 'Start'), input('', timed(end), 'End')], place = input('room', room, 'Room');
    const cross = make('button', { type: 'button', className: 'icon-btn' });
    row.append(picked, make('div', { className: 'span' }, hours[0], '–', hours[1]), place, cross);
    const read = () => ({ days: [...picked.children].flatMap((b, n) => b.getAttribute('aria-pressed') === 'true' ? [n] : []), start: forms.clock(hours[0].value) || hours[0].value.trim(), end: forms.clock(hours[1].value) || hours[1].value.trim(), room: place.value.trim().replace(/\s+/g, ' ') });
    const before = was === null ? null : read();
    let gone = false, box = null;
    function texts() {
      if (!before) return ['This adds past classes too.', 'This adds no classes before that date.'];
      if (gone) return ['This removes past classes too.', 'Earlier classes stay on your schedule.'];
      const now = read(), off = before.days.filter(d => !now.days.includes(d)), on = now.days.filter(d => !before.days.includes(d));
      if (off.length === 1 && on.length === 1 && JSON.stringify({ ...now, days: 0 }) === JSON.stringify({ ...before, days: 0 }))
        return [`Every ${DAYS[off[0]]} class this ${word} moves to ${DAYS[on[0]]}.`, `Classes before this day stay on ${DAYS[off[0]]}.`];
      return ['This changes past classes too.', 'Earlier classes stay unchanged.'];
    }
    const differs = () => gone || JSON.stringify(before) !== JSON.stringify(read()) && (before || read().days.length || read().start);
    // What it says beneath a class that is not as it was. A course that is new says it for all its classes.
    function told() {
      const wanted = begun() && row.closest('.course')?.was && differs();
      if (!wanted) { box?.remove(); return; }
      box ??= since('Applies from', texts);
      box.show();
      if (!box.isConnected) row.after(box);
    }
    function mark() {
      row.classList.toggle('is-gone', gone);
      row.querySelectorAll('input, .days button').forEach(e => { e.disabled = gone; });
      cross.innerHTML = draw(gone ? UNDO : CROSS);
      cross.title = gone ? 'Undo' : 'Remove';
      cross.setAttribute('aria-label', gone ? 'Undo' : 'Remove this class');
      told();
    }
    cross.onclick = () => { if (before) { gone = !gone; mark(); } else { box?.remove(); row.remove(); } };
    row.addEventListener('input', told);
    hours.forEach(h => h.addEventListener('change', () => { const time = forms.clock(h.value); if (time) h.value = dates.clock(time); }));
    row.gather = () => ({ ...read(), was, gone, since: box?.isConnected ? box.day : '' });
    row.told = told;
    // Puts back what was made of it, as gather() gave it.
    row.restore = t => {
      [...picked.children].forEach((b, n) => b.setAttribute('aria-pressed', t.days.includes(n)));
      [hours[0].value, hours[1].value, place.value] = [timed(t.start), timed(t.end), t.room];
      if (t.gone !== gone) cross.click();
    };
    // What is wrong with it (forms.js).
    row.problems = () => {
      const now = read(), [from, to] = hours, set = text => /^\d\d:\d\d$/.test(text), p = (controls, text) => [{ controls, text, under: row }];
      if (gone || row.closest('.is-off') || !before && !now.days.length && !now.start && !now.end && !now.room) return [];
      const found = now.days.length ? [] : p([picked], 'Choose the days');
      if (!set(now.start) || !set(now.end)) found.push(...p([[from, now.start], [to, now.end]].filter(([, text]) => !set(text)).map(([e]) => e), `Give the start and end, such as ${dates.clock('09:00')}–${dates.clock('10:30')}`));
      else if (now.start >= now.end) found.push(...p([to], 'The class must end after it starts'));
      return found;
    };
    mark();
    return row;
  }

  // ----- a course -----
  function course(c = {}) {
    const code = input('', c.code || '', 'Code'), name = input('', c.name || '', 'Course name'), box = make('div', { className: 'course' }), unplanned = new Set();
    const known = c.unused !== undefined;  // it is in the record
    box.was = known ? c.code : '';
    const rows = c.times?.length ? c.times.map((t, n) => classRow(t, known ? n : null)) : known ? [] : [classRow()];
    const also = (c.kept || []).map(text => make('p', { className: 'rhythm', textContent: text }));
    for (const p of c.planned || []) {
      const cross = make('button', { type: 'button', className: 'icon-btn' }), line = make('div', { className: 'planned' }, make('p', { textContent: `From ${forms.said(p.date)}: ${p.text}` }), cross);
      const mark = () => { const off = unplanned.has(p.date); line.classList.toggle('is-gone', off); cross.innerHTML = draw(off ? UNDO : CROSS); cross.title = off ? 'Undo' : 'Remove'; cross.setAttribute('aria-label', off ? 'Undo' : 'Remove this change'); };
      cross.onclick = () => { unplanned.has(p.date) ? unplanned.delete(p.date) : unplanned.add(p.date); mark(); };
      mark();
      also.push(line);
    }
    const drop = act('Drop', () => { dropped(near() || last()); }), remove = act('Delete', () => { box.remove(); offer(); });
    const acts = make('div', { className: 'acts' }, act('Add time', () => { const row = classRow(); acts.before(row); row.classList.add('is-fresh'); }), make('span'));
    const can = () => acts.lastChild.replaceChildren(...known && begun() ? [drop] : [], ...!known || c.unused ? [remove] : []);
    let end = null, joined = null;
    function dropped(day) {
      box.classList.toggle('is-off', !!day);
      box.querySelectorAll('input, .days button').forEach(e => { e.disabled = !!day; });
      box.querySelectorAll('.time .icon-btn, .planned .icon-btn').forEach(e => { e.disabled = !!day; });
      end?.remove();
      end = null;
      acts.hidden = !!day;
      if (!day) { box.querySelectorAll('.time.is-gone :is(input, .days button)').forEach(e => { e.disabled = true; }); return; }
      const at = make('input', { type: 'date', className: 'input', value: day, min: c.added || first(), max: last() });
      at.dataset.day = 'Choose a date';
      at.setAttribute('aria-label', 'Last day in this course');
      end = make('div', { className: 'last' }, make('div', { className: 'choice' }, make('span', { textContent: 'Last day in this course' }), at), act('Don’t drop', () => dropped('')),
        make('p', { textContent: `Your notes and files stay in ${data.name}.` }));
      box.append(end);
      forms.days(end);
    }
    box.append(make('div', { className: 'names' }, code, name), ...rows, ...also, acts);
    box.told = () => {
      box.querySelectorAll('.time').forEach(r => r.told());
      can();
      if (known) return;
      if (begun()) { joined ??= since('In this course from', () => ['You joined at the first class.', 'You joined this course on the selected date.']); joined.show(); acts.before(joined); } else joined?.remove();
    };
    box.problems = () => {
      const rows = [...box.querySelectorAll('.time')], blank = !known && !code.value.trim() && rows.every(r => { const t = r.gather(); return !t.days.length && !t.start && !t.end && !t.room; });
      return blank ? [] : [...name.value.trim() ? [] : [{ controls: [name], text: 'The course name is required', under: name.parentElement }], ...rows.flatMap(r => r.problems())];
    };
    box.gather = () => ({ was: box.was, code: code.value, name: name.value, since: joined?.isConnected ? joined.day : '', dropped: end?.querySelector('input').value || '', unplanned: [...unplanned], times: [...box.querySelectorAll('.time')].map(r => r.gather()) });
    if (c.dropped) dropped(c.dropped);
    if (c.made) {
      [code.value, name.value] = [c.made.code, c.made.name];
      rows.forEach((row, n) => { const t = c.made.times.find(t => t.was === n); if (t) row.restore(t); });
      acts.before(...c.made.times.filter(t => t.was === null).map(t => classRow(t)));
    }
    return box;
  }

  // ----- the list -----
  const adding = make('button', { type: 'button', className: 'btn btn-small', textContent: 'Add course', onclick: () => { const c = course(); adding.before(c); c.told(); c.classList.add('is-fresh'); c.querySelector('input').focus({ preventScroll: true }); offer(); } });
  const courses = () => [...root.querySelectorAll('.course')];
  function list(all, note = '') {
    root.querySelectorAll(':scope > :not(h2)').forEach(e => e.remove());
    if (note) root.append(make('p', { className: 'note', textContent: note }));
    root.append(...all.map(course), adding);
    courses().forEach(c => c.told());
    offer();
  }
  // The button that saves is the page's main one once there are courses.
  const quiet = form.querySelector('[data-without]'), main = form.querySelector('[data-with]');
  function offer(reading = false) {
    const none = !courses().length && !root.contains(adding);
    quiet.hidden = !none || reading;
    main.hidden = !quiet.hidden;
    main.disabled = reading;
  }
  for (const name of ['first', 'last']) form.elements[name].addEventListener('change', () => courses().forEach(c => c.told()));
  form.gather = values => ({ ...values, version: data.version, today: data.today, courses: courses().map(c => c.gather()) });

  form.problems = () => {
    const { first: from, last: to } = form.elements, found = courses().flatMap(c => c.problems());
    if (to.value && !from.value) found.push({ controls: [from], text: 'Required' });
    if (from.value && to.value && to.value <= from.value) found.push({ controls: [to], text: 'Must be after the first day' });
    return found;
  };
  // The field of a course that the server names, the later one when two have the same (term_edit.py).
  form.find = at => {
    const [, kind, text] = /^(code|name):(.*)$/.exec(at) || [];
    return kind && courses().map(c => c.querySelectorAll('.names input')[kind === 'code' ? 0 : 1]).findLast(e => (kind === 'code' ? e.value.replace(/\s+/g, '') : e.value.trim().replace(/\s+/g, ' ')) === text);
  };

  // ----- reading a timetable -----
  const kept = { text: '', files: [] };
  function ask(problem = '') {
    root.querySelectorAll(':scope > :not(h2)').forEach(e => e.remove());
    if (problem) root.append(make('p', { className: 'notice', textContent: problem }));
    root.append(forms.give(kept, { label: 'Add a photo of your timetable, or paste it as text', hint: true, button: 'Read timetable', using: 'Choose what reads your timetable', aside: 'timetable', send: read }),
      make('p', { className: 'instead' }, 'No timetable? ', act('Add your courses yourself', () => list([{}]))));
    offer();
  }
  async function read(choice) {
    if (!choice) { forms.say('No agent is ready to read it. Add your courses yourself.'); return; }
    const reading = forms.read('timetable', kept, choice);
    root.querySelectorAll(':scope > :not(h2)').forEach(e => e.remove());
    root.append(forms.busy('Reading your timetable', 'You can fill out the rest of the form now.', () => { reading.stop(); ask(); }));
    offer(true);
    const found = await reading.reply;
    if (!found) return;
    if (found.courses) {
      forms.forget(kept);
      return list(found.courses, 'Correct anything your agent got wrong.');
    }
    const from = kept.files.length ? kept.files.map(f => f.name).join(' and ') : 'the text you added';
    ask(found.error || `Your agent couldn’t find any courses in ${from}. Try ${kept.files.length ? 'a sharper photo, or paste the timetable as text' : 'a photo of your timetable'}.`);
  }

  // What is not saved yet, which setup keeps (setup.js).
  form.draft = () => ({ kept, courses: root.contains(adding) ? courses().map(c => c.gather()) : null });
  form.restore = was => {
    Object.assign(kept, was.kept);
    if (was.courses) list(was.courses.map(c => c.was ? { ...data.courses.find(d => d.code === c.was), made: c } : c)); else ask();
  };

  if (data.courses.length || form.hasAttribute('data-plain')) list(data.courses.length ? data.courses : [{}]); else ask();
})();
