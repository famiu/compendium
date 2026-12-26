// The start panel, clock and marks for one exam. Keep the controls in place while answers
// change, including when time runs out with a confirmation open.
window.examView = (section, { practice, start, quit, submit, finish, again, selector, written }) => {
  const make = (tag, props = {}, ...children) => {
    const el = Object.assign(document.createElement(tag), props);
    el.append(...children);
    return el;
  };
  const button = (textContent, onclick, kind = '') => make('button', { type: 'button', className: ('btn btn-small ' + kind).trim(), textContent, onclick });
  const count = (n, word) => n + ' ' + word + (n === 1 ? '' : 's');
  const problems = [...section.querySelectorAll('section.problem')], minutes = Number(section.dataset.time);
  const full = p => Number(p.dataset.marks);
  const total = problems.reduce((n, p) => n + full(p), 0);
  const panel = section.querySelector('.exam-panel');
  const practise = button('Practice', practice), begin = button('Start exam', start, 'btn-primary');
  const intro = make('div', { className: 'exam-intro' },
    make('b', { textContent: [count(problems.length, 'problem'), count(total, 'mark'), count(minutes, 'minute')].join(' · ') }),
    make('p', {}, ...(written
      ? ['Write until time runs out or press ', make('strong', { textContent: 'Finish writing' }), ' to stop early. You can then add photos of any work on paper before you press ', make('strong', { textContent: 'Submit' }), '.']
      : ['Answer the problems before the time runs out, then submit.'])),
    make('p', { textContent: 'The clock keeps running if you close the page.' }));
  panel.append(intro, ...(selector ? [selector] : []), make('div', { className: 'exam-actions' }, practise, begin));

  const progress = make('span'), timer = make('span', { role: 'timer' }), live = make('span', { className: 'exam-live', role: 'status' });
  const clock = make('span', { className: 'exam-clock' });
  clock.innerHTML = '<svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"><circle cx="8" cy="8" r="5.6"/><path d="M8 4.8V8l2.2 1.4"/></svg>';
  clock.append(timer);
  const note = make('p', { textContent: 'Take as long as you need to add photos of your work. Then submit your exam.' });
  const stop = button('Finish writing', finish, 'btn-primary'), hand = button('Submit', submit, 'btn-primary');
  const bar = make('div', { className: 'exam-bar' }, progress, clock, button('Quit', quit, 'btn-quiet'), stop, hand, note);
  const ring = make('div', { className: 'exam-ring' }), percent = make('b'), score = make('b'), summary = make('p');
  ring.innerHTML = '<svg aria-hidden="true" viewBox="0 0 92 92"><circle cx="46" cy="46" r="40"/><circle cx="46" cy="46" r="40" pathLength="100"/></svg>';
  ring.append(percent);
  const retake = button('Take it again', again);
  const result = make('div', { className: 'exam-panel exam-result' }, ring, make('div', { className: 'exam-score', role: 'status' }, score, summary), retake);
  panel.after(bar, result, live);

  function tick(seconds) {
    const left = Math.max(0, Math.ceil(seconds));
    if (!left) {
      if (timer.textContent !== 'Time’s up') timer.textContent = live.textContent = 'Time’s up';
    } else {
      const hours = Math.floor(left / 3600), mins = Math.floor(left / 60) % 60;
      const pair = n => String(n).padStart(2, '0');
      timer.textContent = (hours ? hours + ':' + pair(mins) : mins) + ':' + pair(left % 60);
      if (left <= 60 && !clock.classList.contains('is-urgent')) live.textContent = '1 minute left.';
    }
    clock.classList.toggle('is-urgent', left <= 60);
  }

  const labels = new Set();
  function badge(label, earned, possible, short = false) {
    if (!label) return;
    if (!labels.has(label)) {
      label.dataset.original = label.textContent;
      labels.add(label);
    }
    label.dataset.grade = earned == null ? 'waiting' : earned === possible ? 'full' : earned ? 'part' : 'none';
    label.textContent = (earned ?? '–') + (short ? '/' : ' of ') + possible;
  }

  function showMarks(marks, pending, elapsed) {
    let earned = 0, possible = 0;
    for (const problem of problems) {
      const parts = [...problem.querySelectorAll('.part')];
      let sum = 0, complete = true;
      for (const item of parts.length ? parts : [problem]) {
        const value = marks.get(item);
        if (value == null) complete = false;
        else { sum += value; possible += full(item); }
        if (item !== problem) badge(item.querySelector('.part-marks'), value, full(item));
      }
      earned += sum;
      const toc = document.querySelector('#toc .row[data-id="' + problem.querySelector('h3').id + '"] .rx > span');
      badge(problem.querySelector('.pm-marks'), complete ? sum : null, full(problem));
      badge(toc, complete ? sum : null, full(problem), true);
    }
    const value = !pending && possible ? Math.round(100 * earned / possible) : null;
    percent.textContent = value == null ? '–' : value + '%';
    ring.dataset.grade = value == null ? 'waiting' : value >= 80 ? 'full' : value >= 50 ? 'part' : 'none';
    ring.querySelector('circle + circle').setAttribute('stroke-dasharray', (value || 0) + ' 100');
    score.textContent = pending ? 'Checking written answers…' : possible ? earned + ' of ' + count(possible, 'mark') : 'No answers marked';
    const time = elapsed >= minutes * 60 ? 'Time ran out.' : 'Finished in ' + Math.max(1, Math.round(elapsed / 60)) + ' of ' + count(minutes, 'minute') + '.';
    summary.textContent = time + (!pending && possible < total ? ' The other ' + count(total - possible, 'mark') + (total - possible === 1 ? ' wasn’t marked.' : ' weren’t marked.') : '');
    retake.disabled = pending;
  }

  function draw({ stage, answered, answerable, elapsed, took, pending, marks }) {
    const running = stage === 'on' || stage === 'up';
    panel.hidden = running || stage === 'done';
    practise.hidden = stage !== 'wait';
    bar.hidden = !running;
    stop.hidden = stage !== 'on' || !written;
    hand.hidden = !stop.hidden;
    if (stage === 'up' && took != null) {
      if (timer.textContent !== 'Clock stopped') timer.textContent = live.textContent = 'Clock stopped';
      clock.classList.remove('is-urgent');
    }
    note.hidden = stage !== 'up' || !written;
    result.hidden = stage !== 'done';
    const text = answerable ? answered + ' of ' + answerable + ' answered' : '';
    if (progress.textContent !== text) progress.textContent = text;
    if (!running) {
      live.textContent = '';
      clock.classList.remove('is-urgent');
    }
    if (stage === 'done') showMarks(marks, pending, elapsed);
    else if (labels.size) {
      for (const label of labels) {
        label.textContent = label.dataset.original;
        delete label.dataset.original;
        delete label.dataset.grade;
      }
      labels.clear();
    }
  }

  return { draw, tick };
};
