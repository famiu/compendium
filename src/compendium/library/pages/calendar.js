// The Calendar page: what is still to do before it can be turned on, which is looked at again while the page
// is open and in view; what is chosen on it is saved at once.
(() => {
  const EVERY = 4000, box = document.querySelector('[data-calendar]'), ask = body => forms.post(box.dataset.calendar, body);
  let waiting = 0, busy = false;

  // The panel changes only when what is still to do has, and not while text in it is selected.
  function show({ state, panel }) {
    const selected = getSelection();
    if (box.dataset.state === state || !selected.isCollapsed && box.contains(selected.anchorNode)) return;
    const focused = box.contains(document.activeElement);
    box.dataset.state = state;
    box.innerHTML = panel;
    if (focused) box.querySelector('button').focus({ preventScroll: true });
  }
  async function check() {
    clearTimeout(waiting);
    if (document.hidden || busy || ['on', 'ready'].includes(box.dataset.state)) return;
    busy = true;
    try { show(await ask({ do: 'check' })); } catch (error) {
      box.dataset.state = '';
      box.querySelector('[role=status]').textContent = error.message;
    }
    busy = false;
    waiting = setTimeout(check, EVERY);
  }
  document.addEventListener('visibilitychange', check);
  check();

  async function change(button, what) {
    button.disabled = true;
    try { await ask({ do: what }); location.reload(); } catch (error) { button.disabled = false; forms.say(error.message); }
  }
  box.addEventListener('click', e => {
    const turn = e.target.closest('[data-on]');
    if (turn) change(turn, 'on');
  });
  const off = box.querySelector('[data-off]');
  off?.addEventListener('click', async () => {
    if (await askNear({ title: 'Turn off the calendar?', note: 'This calendar address will stop working permanently. Turning the calendar back on creates a new address.', action: 'Turn off', danger: true })) change(off, 'off');
  });

  // Saves a choice, and shows whether a last day of classes is still to add.
  async function save(body) {
    const { note, fault } = await ask(body), old = box.querySelector('.cal-note');
    if (old && old.outerHTML !== note) old.outerHTML = note;
    if (fault) forms.say(fault);
  }
  for (const select of box.querySelectorAll('.cal-remind select')) {
    let was = select.value;
    select.addEventListener('change', async () => {
      const value = select.value;
      try { await save({ do: 'remind', kind: select.name, value }); was = value; } catch (error) {
        forms.say(error.message);
        if (select.value === value) { select.value = was; enhancePickers(select); }
      }
    });
  }
  box.addEventListener('click', async e => {
    const add = e.target.closest('[data-last]');
    if (!add) return;
    const day = await forms.day(add, { near: add.dataset.near, min: add.dataset.min });
    if (!day) return;
    add.disabled = true;
    try { await save({ do: 'last', term: add.dataset.last, day }); } catch (error) { forms.say(error.message); }
    add.disabled = false;
  });
})();
