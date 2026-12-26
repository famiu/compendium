// The Degree page: its sections one at a time, the what-if grades, and finding a course
// in Eligible courses. Without it every section shows, one after another.
(() => {
  const root = document.querySelector('.degree');
  const sections = [...root.querySelectorAll('.tabbed > section')];
  const tabs = [...root.querySelectorAll('.tabs a')];

  // A menu set from here: the event tells whatever shows its value, and the menu's own
  // listener when it is meant to act on it.
  let setting = false;
  const set = (select, value) => {
    if (select.value === value) return;
    setting = true;
    select.value = value;
    select.dispatchEvent(new Event('change', {bubbles: true}));
    setting = false;
  };

  // ---------- grades ----------
  // Project in term order so a choice carries into later cumulative averages.
  const boxes = [...root.querySelectorAll('.dg-term[data-current]')].reverse();
  const menus = [...root.querySelectorAll('.what-if')];
  const reset = () => { for (const s of menus) set(s, ''); };
  if (boxes.length) {
    const data = JSON.parse(document.getElementById('grades-data').textContent);
    const update = () => {
      const picked = {};
      let any = false;
      for (const box of boxes) {
        const number = Number(box.dataset.current);
        const choices = [...box.querySelectorAll('.what-if')].filter((s) => s.value && s.validity.valid);
        picked[number] = Object.fromEntries(choices.map((s) => [s.dataset.code, s.value]));
        any ||= choices.length > 0;
        const now = degreeRules.project(data, picked, number);
        box.classList.toggle('is-what-if', any);
        box.querySelector('.dg-projected').hidden = !any;
        box.querySelector('[data-gpa]').textContent = now.gpa;
        box.querySelector('[data-cgpa]').textContent = now.cgpa;
      }
    };
    for (const box of boxes) box.addEventListener('change', update);
    root.querySelector('[data-act="reset"]').addEventListener('click', reset);
    addEventListener('pageshow', (e) => { if (e.persisted) reset(); });
    update();
  }

  // ---------- eligible courses ----------
  const find = root.querySelector('.dg-find'), filter = root.querySelector('.dg-filter');
  const groups = [...root.querySelectorAll('.dg-group')].map((el) => ({
    el, count: el.querySelector('.count'),
    rows: [...el.querySelectorAll('.dg-opts > li')].map((li) => ({
      li, text: `${li.querySelector('.dg-code').textContent} ${li.querySelector('.dg-name').firstChild.textContent}`.toLowerCase()})),
  }));
  const refine = () => {
    const q = find.value.trim().toLowerCase();
    let total = 0;
    for (const g of groups) {
      let n = 0;
      for (const r of g.rows) {
        r.li.hidden = (filter.value && filter.value !== g.el.id) || !r.text.includes(q);
        if (!r.li.hidden) n++;
      }
      g.count.textContent = n;
      g.el.hidden = !n;
      total += n;
    }
    root.querySelector('.dg-none').hidden = total > 0;
  };
  if (find) {
    find.addEventListener('input', refine);
    // The address names the group picked, so that reloading the page keeps it.
    filter.addEventListener('change', () => {
      if (!setting) history.replaceState(history.state, '', '#' + (filter.value || 'next'));
      refine();
    });
    refine();
  }

  // ---------- the sections ----------
  // The address after # names a section, a group of courses (#next-<group>) or a course
  // (#c-<code>), which opens and is scrolled to, past any search that hides it.
  const show = (first) => {
    let id = location.hash.slice(1);
    try { id = decodeURIComponent(id); } catch (e) {}
    const target = id ? document.getElementById(id) : null;
    const section = sections.find((s) => target ? s.contains(target) : s.id === (id.startsWith('c-') ? 'next' : 'progress'));
    if (section.id !== 'grades') reset();
    for (const s of sections) s.hidden = s !== section;
    for (const a of tabs) {
      if (a.hash === '#' + section.id) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
    }
    const course = target && target.matches('.dg-opt') ? target : null;
    if (section.id === 'next' && filter) {
      if (!course) set(filter, target && target.matches('.dg-group') ? id : '');
      else if (course.closest('[hidden]')) { find.value = ''; set(filter, ''); refine(); }
    }
    const active = document.activeElement;
    if (course) {
      course.open = true;
      course.querySelector('summary').focus({preventScroll: true});
      course.scrollIntoView();
    } else if (!first) {
      if (active && active.closest('.tabbed > section[hidden]')) section.querySelector('h2').focus({preventScroll: true});
      scrollTo(0, 0);
    }
  };
  root.classList.add('is-tabbed');
  addEventListener('hashchange', () => show(false));
  // A link to where the address already is changes nothing in it, so no hashchange follows.
  root.addEventListener('click', (e) => {
    const a = e.target.closest('a[href^="#"]');
    if (a && a.hash === location.hash) { e.preventDefault(); show(false); }
  });
  show(true);
})();
