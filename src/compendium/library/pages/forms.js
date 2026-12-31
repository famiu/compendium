// What the pages that hold a form share (forms.css).
//   form[data-post="/settings/…"]  is sent as JSON, {name: value}, to that address; its page may add to it with
//     form.gather(values), and what comes back may name the page to go to, "go"
//     Once it is saved it gets the event "posted"
//   input[type=date][data-day]     is chosen from a small calendar; data-day is what it says without a day,
//     and with data-none the day can be taken out again
//   What is wrong in a form is said at the field, for all of them at once, and goes as it is put right. That is each
//     [required] field left empty, and what form.problems() gives, [{controls, text, under}]: text stands at the end of the
//     field, or after under. The server names the field it refuses, "at", which form.find(at) may give
//   [data-copy]                    copies the text beside it
//   forms.day(control, {value, min, max, none}) opens the calendar at a control and gives the day chosen,
//     "" for none and null when it was left; forms.clock(text) reads a time as typed, as HH:MM or null
//   forms.wrong(form, only) shows what is wrong, with one field alone or all of them, and gives whether anything is; forms.refused(form, error) shows what the
//     server refused at its field and gives whether it has one
//   forms.busy(title, about, stop) makes the box shown while an agent works, with Stop
//   forms.give(kept, {…}) makes the box (give.js) for what an agent is to read, text and photos, which stays in
//     kept, {text, files: [{name, photos}]}; forget(kept) empties it. With files: false it takes text alone
//   forms.sender({…}) makes what stands at the foot of that box, or under several: the model chosen and the button that sends
//   forms.read(what, kept, choice, more) has the agent read it (readings.py), with more for the server to know:
//     reply gives what comes back, {error} when it failed or null once stop() was called
const forms = (() => {
  const make = (tag, props) => Object.assign(document.createElement(tag), props), say = text => libraryAsk.say(text);
  const ARROW = d => `<svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="${d}"/></svg>`;

  async function post(url, body) {
    let reply, data = {};
    try { reply = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }); } catch { throw new Error('Compendium isn’t responding.'); }
    try { data = await reply.json(); } catch {}
    if (!reply.ok) throw Object.assign(new Error(data.error || 'Compendium answered with status ' + reply.status + '.'), { at: data.at });
    return data;
  }

  // ----- what is wrong -----
  const marks = new Map();  // what is marked, each by its first control
  const face = control => control.matches('select, .has-day') ? control.parentElement.querySelector('.picker') || control : control;  // what stands for it in the page
  function problems(form) {
    const empty = [...form.querySelectorAll('[required]:not(:disabled)')].filter(c => !c.value.trim()).map(c => ({ controls: [c], text: 'Required' }));
    return [...empty, ...(form.problems?.() || []).filter(p => !empty.some(e => e.controls[0] === p.controls[0]))];
  }
  function unmark(mark) {
    marks.delete(mark.controls[0]);
    mark.controls.map(face).forEach(c => { c.classList.remove('is-wrong'); c.removeAttribute('aria-invalid'); c.removeAttribute('aria-describedby'); });
    mark.note.remove();
  }
  function mark(form, { controls, text, under }, still) {
    const note = make('p', { className: 'wrong', textContent: text, id: 'wrong-' + crypto.getRandomValues(new Uint32Array(1))[0] });
    marks.set(controls[0], { form, controls, note, still });
    controls.map(face).forEach(c => { c.classList.add('is-wrong'); c.setAttribute('aria-invalid', 'true'); c.setAttribute('aria-describedby', note.id); });
    if (under) under.after(note); else controls[0].closest('.field').append(note);
  }
  function lead(form) {
    const first = [...marks.values()].filter(m => m.form === form).map(m => face(m.controls[0])).sort((a, b) => a.compareDocumentPosition(b) & 4 ? -1 : 1)[0];
    first.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
    first.focus({ preventScroll: true });
  }
  function wrong(form, only) {
    [...marks.values()].filter(m => m.form === form).forEach(unmark);
    const found = problems(form).filter(p => !only || p.controls[0] === only);
    found.forEach(p => mark(form, p));
    if (found.length) lead(form);
    return found.length > 0;
  }
  function refused(form, error) {
    const at = error.at && (form.find?.(error.at) || form.elements[error.at]);
    if (!at?.matches) return false;
    const was = at.value;
    mark(form, { controls: [at], text: error.message.replace(/^([^.]*)\.$/, '$1'), under: at.closest('.names') }, () => at.value === was);
    lead(form);
    return true;
  }
  // Takes a mark away once what it says is no longer so.
  function recheck() {
    for (const m of [...marks.values()]) {
      const now = m.controls[0].isConnected && !m.still && problems(m.form).find(p => p.controls[0] === m.controls[0]);
      if (m.still ? !m.controls[0].isConnected || !m.still() : !now) unmark(m);
      else if (now && now.text !== m.note.textContent) { unmark(m); mark(m.form, now); }
    }
  }
  for (const kind of ['input', 'change', 'click']) document.addEventListener(kind, () => { if (marks.size) recheck(); });
  document.querySelectorAll('form').forEach(f => { f.noValidate = true; });

  // ----- saving -----
  document.addEventListener('submit', async e => {
    const form = e.target.closest('form[data-post]');
    if (!form) return;
    e.preventDefault();
    if (form.inert || wrong(form)) return;
    form.inert = true;  // one at a time
    try {
      const values = Object.fromEntries([...new FormData(form)].filter(([, v]) => typeof v === 'string'));
      const { go } = await post(form.dataset.post, form.gather ? form.gather(values) : values);
      form.dispatchEvent(new Event('posted', { bubbles: true }));
      if (go) location.href = go; else location.reload();
    } catch (error) { form.inert = false; if (!refused(form, error)) say(error.message); }
  });
  addEventListener('pageshow', () => document.querySelectorAll('form[data-post]').forEach(f => { f.inert = false; }));

  document.addEventListener('click', async e => {
    const button = e.target.closest('[data-copy]');
    if (!button) return;
    const text = button.previousElementSibling;
    try { await navigator.clipboard.writeText(text.textContent); say('Copied'); } catch { getSelection().selectAllChildren(text); }
  });

  // ----- a day -----
  const iso = d => [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join('-');
  const read = text => { const [y, m, d] = text.split('-').map(Number); return new Date(y, m - 1, d); };
  const said = text => dates.day(read(text), { year: true });
  let shut = null;
  function day(control, { value = '', near = value, min = '', max = '', none = '' } = {}) {
    if (shut?.(null) === control) return Promise.resolve(null);  // a second press closes it
    return new Promise(done => {
      const menu = make('div', { className: 'day-menu' }), start = read(near || iso(new Date()));
      menu.setAttribute('role', 'dialog');
      menu.setAttribute('aria-label', 'Choose a day');
      let shown = new Date(start.getFullYear(), start.getMonth(), 1), at = iso(start);
      const close = chosen => {
        if (shut !== close) return;
        shut = null;
        menu.remove();
        control.setAttribute('aria-expanded', 'false');
        if (chosen !== null) control.focus({ preventScroll: true });
        done(chosen);
        return control;
      };
      function draw(focus) {
        const year = shown.getFullYear(), month = shown.getMonth(), blank = (shown.getDay() + 6) % 7, count = new Date(year, month + 1, 0).getDate(), today = iso(new Date());
        menu.innerHTML = `<div class="day-month"><b>${new Intl.DateTimeFormat('en', { month: 'long' }).format(shown)} ${year}</b><span><button type="button" class="icon-btn" data-by="-1" aria-label="Month before">${ARROW('M10 3.5 5.5 8l4.5 4.5')}</button>`
          + `<button type="button" class="icon-btn" data-by="1" aria-label="Month after">${ARROW('M6 3.5 10.5 8 6 12.5')}</button></span></div><div class="day-grid">${['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'].map(d => `<i>${d}</i>`).join('')}${'<i></i>'.repeat(blank)}`
          + Array.from({ length: count }, (_, n) => {
            const d = iso(new Date(year, month, n + 1));
            return `<button type="button" data-day="${d}" tabindex="${d === at ? 0 : -1}" aria-label="${said(d)}" aria-pressed="${d === value}"${d === today ? ' aria-current="date"' : ''}${min && d < min || max && d > max ? ' disabled' : ''}>${n + 1}</button>`;
          }).join('') + '</div>' + (none && value ? `<button type="button" class="day-none">${none}</button>` : '');
        if (focus) menu.querySelector(`[data-day="${at}"]`)?.focus({ preventScroll: true });
        const box = control.getBoundingClientRect(), { offsetWidth: w, offsetHeight: h } = menu, foot = parseFloat(getComputedStyle(document.body).paddingBottom) || 0;
        const above = box.bottom + 4 + h > innerHeight - 12 - foot && box.top - 4 - h > 12;
        menu.style.left = Math.max(12, Math.min(box.left, document.documentElement.clientWidth - w - 12)) + 'px';
        menu.style.top = (above ? box.top - 4 - h : box.bottom + 4) + 'px';
      }
      const turn = by => { shown = new Date(shown.getFullYear(), shown.getMonth() + by, 1); };
      menu.addEventListener('click', e => {
        const b = e.target.closest('button');
        if (!b) return;
        if (b.dataset.by) { turn(+b.dataset.by); draw(); menu.querySelector(`[data-by="${b.dataset.by}"]`).focus(); } else close(b.dataset.day || '');
      });
      menu.addEventListener('keydown', e => {
        const by = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key];
        if (e.key === 'Escape') { e.stopPropagation(); close(null); control.focus(); }
        if (e.key === 'Tab') { const all = [...menu.querySelectorAll('button:not([tabindex="-1"], :disabled)')], n = all.indexOf(document.activeElement); e.preventDefault(); all[(n + (e.shiftKey ? -1 : 1) + all.length) % all.length]?.focus(); }
        if (!by || !document.activeElement.dataset.day) return;
        e.preventDefault();
        const to = read(at);
        to.setDate(to.getDate() + by);
        at = iso(to);
        shown = new Date(to.getFullYear(), to.getMonth(), 1);
        draw(true);
      });
      (control.closest('dialog') || document.body).append(menu);
      shut = close;
      control.setAttribute('aria-expanded', 'true');
      draw(true);
    });
  }
  document.addEventListener('pointerdown', e => { if (shut && !e.target.closest('.day-menu') && !e.target.closest('[aria-expanded="true"]')) shut(null); }, true);
  document.addEventListener('scroll', e => { if (shut && !e.target.closest?.('.day-menu')) shut(null); }, true);
  addEventListener('resize', () => shut?.(null));

  // Puts a button in place of each date field under root, and brings those there up to date.
  function days(root = document) {
    for (const input of root.querySelectorAll('input[data-day]')) {
      if (!input.matches('.has-day')) {
        const button = make('button', { type: 'button', className: 'picker', innerHTML: '<span></span><svg viewBox="0 0 16 16" aria-hidden="true"><path d="m3.5 6 4.5 4.5L12.5 6"/></svg>' });
        button.setAttribute('aria-haspopup', 'dialog');
        button.setAttribute('aria-expanded', 'false');
        input.classList.add('has-day');
        input.after(button);
        button.addEventListener('click', async e => {
          e.preventDefault();
          const chosen = await day(button, { value: input.value, near: input.value || input.near?.() || '', min: input.min, max: input.max, none: input.dataset.none });
          if (chosen === null || chosen === input.value) return;
          input.value = chosen;
          input.dispatchEvent(new Event('change', { bubbles: true }));
          days(root);
        });
      }
      const button = input.nextElementSibling, name = input.closest('.field')?.querySelector('span')?.textContent || input.getAttribute('aria-label') || '';
      button.disabled = input.disabled;
      button.firstChild.textContent = input.value ? said(input.value) : input.dataset.day || 'Choose a date';
      button.firstChild.className = input.value ? '' : 'is-none';
      button.setAttribute('aria-label', `${name}: ${button.firstChild.textContent}`);
    }
  }

  // ----- a time -----
  function clock(text) {
    const m = /^\s*(\d{1,2})(?:\s*[:.h]?\s*(\d\d))?\s*(?:([ap])\.?m?\.?)?\s*$/i.exec(text);
    if (!m) return null;
    let hour = +m[1];
    if (m[3] && (hour < 1 || hour > 12)) return null;
    if (m[3]) hour = hour % 12 + (m[3].toLowerCase() === 'p' ? 12 : 0);
    return hour < 24 && +(m[2] || 0) < 60 ? `${String(hour).padStart(2, '0')}:${m[2] || '00'}` : null;
  }

  // What stands in place of a box while an agent works on what was in it, with a line that goes round it.
  function busy(title, about, stop) {
    const box = make('div', { className: 'busy', innerHTML: '<svg aria-hidden="true"><rect/><rect class="left" pathLength="100"/></svg>' }), text = make('div');
    text.setAttribute('role', 'status');
    text.append(make('b', { textContent: title }), ...about ? [make('p', { textContent: about })] : []);
    box.prepend(text, make('button', { type: 'button', className: 'btn btn-small', textContent: 'Stop', onclick: stop }));
    box.style.setProperty('--line', Math.max(1, Math.round(1.25 * devicePixelRatio)) / devicePixelRatio + 'px');  // whole pixels, or it blurs
    return box;
  }

  // button and using name the button that sends and the one that chooses the model, which is kept for aside;
  // send(choice) gets the choice, null without an agent.
  const choosers = {};
  function sender({ button, using, aside, send }) {
    const model = make('button', { type: 'button', className: 'ask-using', title: using, hidden: true }), go = make('button', { type: 'button', className: 'btn btn-primary btn-small', textContent: button, onclick: async () => { const choice = await choosers[aside].choice(); if (go.isConnected) send(choice); } });
    const foot = make('div', { className: 'sends' });
    model.setAttribute('aria-expanded', 'false');
    foot.append(model, go);
    choosers[aside] ??= libraryAsk.chooser(aside, '.sends .ask-using');
    queueMicrotask(choosers[aside].show);  // once it is in the page
    return { foot, go };
  }
  // label says what to write, and is shown in the empty box with hint; the rest is as for sender.
  function give(kept, { label, hint = false, rows = 2, files: takes = true, ...sending }) {
    const files = make('div', { className: 'files-in' }), text = make('textarea', { rows, placeholder: hint ? label : '' }), { foot, go } = sender(sending), box = make('div', { className: 'give' });
    text.setAttribute('aria-label', label);
    box.append(files, text, foot);
    if (takes) {
      const pick = make('input', { type: 'file', accept: 'image/*,.heic,.heif,.pdf', multiple: true, hidden: true }), clip = make('button', { type: 'button', className: 'icon-btn', title: 'Add a photo or PDF', innerHTML: document.querySelector('template[data-clip]').innerHTML });
      clip.dataset.clip = '';
      clip.setAttribute('aria-label', clip.title);
      foot.prepend(clip);
      box.append(pick);
    }
    giveBox(box, { kept, add: photo, forget: drop, changed: () => { go.disabled = !kept.text.trim() && !kept.files.length; } });
    return box;
  }
  async function photo(file) {
    const reply = await fetch('/_library/ask/photo', { method: 'POST', body: file }), got = await reply.json();
    if (!reply.ok) throw new Error(got.error);
    return { name: file.name || 'photo', photos: got.photos };
  }
  const drop = f => f.photos.forEach(photo => post('/_library/ask/forget', { photo }).catch(() => {}));
  const forget = kept => { kept.files.forEach(drop); kept.files = []; };

  function reading(what, kept, choice, more = {}) {
    const key = crypto.randomUUID?.() || Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('');
    let stopped = false;
    return {
      reply: post('/_library/read/' + what, { key, text: kept.text, photos: kept.files.flatMap(f => f.photos), ...choice, ...more }).catch(error => ({ error: error.message })).then(found => stopped ? null : found),
      stop() { stopped = true; post('/_library/read/' + what, { stop: key }).catch(() => {}); },
    };
  }

  days();
  return { post, say, wrong, refused, day, days, said, clock, busy, sender, give, forget, read: reading };
})();
