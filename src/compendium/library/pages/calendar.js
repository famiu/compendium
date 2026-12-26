// The Calendar page: it can be turned on once GitHub's command is signed in, which is looked for while the
// page is open and in view; what is chosen on it is saved at once.
(() => {
  const EVERY = 4000, box = document.querySelector('[data-calendar]'), ask = body => forms.post(box.dataset.calendar, body), turn = box.querySelector('[data-on]');
  let waiting = 0;

  async function check() {
    clearTimeout(waiting);
    waiting = 0;
    if (document.hidden || !turn.disabled) return;
    let ready = false;
    try { ({ ready } = await ask({ do: 'check' })); } catch {}
    if (ready) {
      turn.disabled = false;
      turn.previousElementSibling.textContent = '';
    } else if (!waiting) waiting = setTimeout(check, EVERY);
  }
  if (turn?.disabled) {
    waiting = setTimeout(check, EVERY);
    document.addEventListener('visibilitychange', () => { if (waiting || !document.hidden) check(); });
  }

  // Turns it on or off, with the button at rest meanwhile.
  async function change(button, what) {
    button.disabled = true;
    try { await ask({ do: what }); location.reload(); } catch (error) { button.disabled = false; forms.say(error.message); }
  }
  turn?.addEventListener('click', () => change(turn, 'on'));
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
