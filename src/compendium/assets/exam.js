// A document may have several exams. Each attempt has its own answers, saved separately
// so that writing one in another tab cannot put back an old copy of the others.
(() => {
  const all = (root, query) => [...root.querySelectorAll(query)];
  const read = key => {
    try { return JSON.parse(localStorage.getItem(key)); } catch { return null; }
  };
  const page = readerSite ? [readerSite.dataset, readerSite.reference] : [location.pathname];
  let chooser;

  function exam(section, index) {
    const key = 'compendium.exam:' + JSON.stringify([...page, section.dataset.id]);
    const duration = Number(section.dataset.time) * 60000;
    const body = section.querySelector('.exam-body'), problems = all(body, 'section.problem');
    const rows = all(document, '#toc li[data-exam]').filter(li => li.dataset.exam === section.dataset.id);
    const answers = problems.flatMap(problem => {
      const parts = all(problem, '.part');
      return (parts.length ? parts : [problem]).map(item => {
        const box = item.querySelector('.an'), forms = all(item, 'form.mcq, form.numeric');
        const id = problem.dataset.id + (item === problem ? '' : '/' + item.dataset.id);
        return { problem, item, box, forms, id, max: Number(item.dataset.marks) };
      });
    });
    const written = answers.some(a => a.box);
    // A page away from the site has nowhere to write an answer.
    const answerable = new Set(answers.filter(a => a.box || a.forms.length).map(a => a.problem)).size;
    const selector = written && Object.assign(document.createElement('button'), {
      type: 'button', id: 'exam-using-' + index, className: 'ask-using opens-down exam-using', hidden: true,
    });
    const view = examView(section, { practice, start, again: start, submit, quit, finish, selector, written });
    if (selector) {
      selector.setAttribute('aria-expanded', 'false');
      chooser ??= libraryAsk.chooser('exam', '.exam-using');
      chooser.show();
    }

    let state = read(key) || { stage: 'wait', attempt: 'practice' }, timer, saving = true;
    const answerKey = a => key + ':' + state.attempt + ':' + a.id;
    const current = () => state.stage === 'on' && (state.took != null || Date.now() >= state.ends) ? 'up' : state.stage;
    const value = a => a.box ? a.box.exam.read() : a.forms.map(f => f.exam.read());
    const filled = a => {
      const v = value(a);
      return a.box ? !!(v.text.trim() || v.photos.length) :
        v.some(x => Array.isArray(x) ? x.some(t => t.trim()) : x.picked != null);
    };
    const count = () => new Set(answers.filter(filled).map(a => a.problem)).size;
    function save(k, v) {
      try { localStorage.setItem(k, JSON.stringify(v)); }
      catch {
        if (saving) askNear({ title: 'Your browser could not save this exam.', note: 'Keep this page open until you finish.' });
        saving = false;
      }
    }

    function draw() {
      const stage = current(), marks = new Map();
      let pending = false;
      if (stage === 'done') for (const a of answers) {
        if (a.forms.length) marks.set(a.item, state.marks[a.id]);
        else if (a.box) {
          const v = value(a);
          if (!state.choice) continue;
          if (!filled(a)) marks.set(a.item, 0);
          else if (v.score != null) marks.set(a.item, v.score);
          else if (v.pending || !v.error) pending = true;
        }
      }
      view.draw({ stage, answered: count(), answerable, elapsed: state.elapsed, took: state.took, pending, marks });
      if (stage === 'on') view.tick((state.ends - Date.now()) / 1000);
    }

    function restore(a, stage) {
      const v = read(answerKey(a));
      if (a.box) {
        a.box.exam.mode(stage);
        a.box.exam.restore(v || { text: '', photos: [] });
      } else {
        const correct = a.forms.map((f, i) => f.exam.restore(v?.[i], stage));
        a.score = correct.includes(null) ? null : correct.every(Boolean) ? a.max : 0;
      }
    }

    function show() {
      const stage = current(), timed = stage === 'on' || stage === 'up';
      clearTimeout(timer);
      section.dataset.state = stage;
      body.inert = stage === 'wait';
      rows.forEach(li => { li.hidden = body.inert; });
      for (const d of all(body, 'details.reveal')) {
        d.inert = timed;
        d.open = stage === 'done' && d.dataset.kind === 'solution';
      }
      for (const a of answers) restore(a, stage);
      // The marks stay as they were when the exam was submitted, whatever changes in the document.
      if (stage === 'done' && !state.marks) {
        state.marks = Object.fromEntries(answers.filter(a => a.forms.length).map(a => [a.id, a.score]));
        save(key, state);
      }
      draw();
      document.dispatchEvent(new Event('exam-stage'));
      if (stage === 'on') tick();
      if (stage === 'up' && state.took == null) view.tick(0);
      if (stage === 'done' && state.choice) for (const a of answers) {
        if (a.box && filled(a)) a.box.exam.mark(a.max, state.choice, state.attempt);
      }
    }

    function tick() {
      const left = state.ends - Date.now();
      if (left <= 0) { show(); return; }
      view.tick(left / 1000);
      timer = setTimeout(tick, left % 1000 || 1000);
    }

    // Another tab started, ended or quit since this one last looked.
    const moved = (latest, from) => latest && ['attempt', 'stage', 'took'].some(k => latest[k] !== from[k]);
    function sync() {
      const latest = saving && read(key);
      if (latest) state = latest;
      show();
    }
    // Recheck the attempt after a dialog: another tab may already have submitted or quit.
    function change(next, before = state) {
      const commit = () => {
        const latest = saving && read(key);
        if (state !== before || moved(latest, before)) return sync();
        if (next.attempt !== before.attempt) for (const a of answers) {
          const old = read(answerKey(a));
          if (a.box && old) a.box.exam.discard(old);
          localStorage.removeItem(answerKey(a));
        }
        state = next;
        show();  // first, so that the marks of a submitted attempt are saved with it
        save(key, state);
        if (next.stage === 'done' || next.stage === 'wait') section.scrollIntoView({ block: 'start' });
      };
      if (navigator.locks) navigator.locks.request(key, commit);
      else commit();
    }
    function practice() { change({ ...state, stage: 'practice' }); }
    async function start() {
      const before = state, again = state.stage === 'done';
      if ((again || count()) && !await askNear({ title: again ? 'Take the exam again?' : 'Start the exam?',
        note: again ? 'This clears your answers and marks.' : 'This clears your practice answers.', action: 'Clear and start', danger: true })) return;
      const choice = written ? await chooser.choice() : null;
      change({ stage: 'on', attempt: crypto.randomUUID(), ends: Date.now() + duration, choice }, before);
    }
    async function quit() {
      const before = state;
      if (await askNear({ title: 'Quit this exam?', note: 'Nothing will be marked. Your answers stay in Practice.', action: 'Quit' }))
        change({ stage: 'wait', attempt: before.attempt }, before);
    }
    const used = at => (duration - Math.max(0, at.ends - Date.now())) / 1000;
    // Writing is over before the time is: what is on paper can still be added.
    async function finish() {
      const before = state;
      if (!await askNear({ title: 'Finish writing?', note: 'You won’t be able to change your answers on this page, but you can still add photos of work on paper.', action: 'Finish' })) return;
      if (current() === 'on') change({ ...before, took: used(before) }, before);
    }
    async function submit() {
      const before = state;
      if (answers.some(a => a.box?.exam.busy)) return askNear({ title: 'Wait for your photos to finish uploading.' });
      if (before.took == null && !await askNear({ title: 'Submit this exam?', note: answerable ? 'You have answered ' + count() + ' of ' + answerable + (answerable === 1 ? ' problem.' : ' problems.') : '', action: 'Submit' })) return;
      change({ ...before, stage: 'done', elapsed: before.took ?? used(before) }, before);
    }

    function changed(e) {
      const a = answers.find(x => x.item.contains(e.target));
      if (!a) return;
      const latest = saving && read(key);
      if (moved(latest, state)) return sync();
      if (current() !== section.dataset.state) return show();
      save(answerKey(a), value(a));
      draw();
    }
    body.addEventListener('choice-change', changed);
    body.addEventListener('written-change', changed);
    body.addEventListener('input', e => { if (e.target.matches('.numeric input')) changed(e); });
    // Background tabs can miss a timer tick. Check the deadline before accepting edits too.
    for (const event of ['beforeinput', 'click', 'keydown']) body.addEventListener(event, e => {
      if (current() === 'up' && section.dataset.state === 'on') {
        e.preventDefault();
        e.stopImmediatePropagation();
        show();
      }
    }, true);
    addEventListener('storage', e => {
      if (e.key === key) sync();
      else if (e.key?.startsWith(key + ':' + state.attempt + ':')) {
        const a = answers.find(x => answerKey(x) === e.key);
        if (a) { restore(a, current()); draw(); }
      }
    });
    addEventListener('pageshow', e => { if (e.persisted) sync(); });
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden && current() === 'up' && section.dataset.state === 'on') show();
    });
    show();
  }
  // The site adds its answer boxes as the document arrives.
  addEventListener('DOMContentLoaded', () => all(document, 'section.exam').forEach(exam));
})();
