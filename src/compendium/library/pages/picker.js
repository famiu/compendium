// The picker: a button and a list in place of each select[data-picker]. The select stays
// in the page, hidden: it keeps the value, the options, the label and the change events,
// and is what shows without scripts.
//   data-picker="find"       the list has a field that filters it, named by data-picker-find
//   data-also                on an option, more words that find it, with spaces between
//   data-picker-align="end"  the list lines up with the right edge of its button
//   data-picker-width="<n>"  the list is at least n pixels wide
//   data-picker-key="<key>"  names the select, so that the focus goes to its successor when
//                            a change handler replaces it (an id does the same)
// enhancePickers(root) adds pickers to the selects under root and brings those already
// there up to date, after a script has changed a select's value or options.
(() => {
  const CHEVRON = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="m3.5 6 4.5 4.5L12.5 6"/></svg>';
  const CHECK = '<svg viewBox="0 0 18 18" aria-hidden="true"><path d="m3 9 4 4 8-8"/></svg>';
  const GAP = 4, EDGE = 12, TALLEST = 400;
  const buttons = new WeakMap();  // each select's button

  const menu = document.createElement('div');
  menu.className = 'picker-menu';
  menu.hidden = true;
  menu.innerHTML = '<input class="input picker-find" type="search" role="combobox" aria-controls="picker-list" aria-expanded="true" aria-autocomplete="list" autocomplete="off">'
    + '<div class="picker-list" id="picker-list" role="listbox"></div><p class="picker-none" role="status" hidden>No matches</p>';
  const [find, list, none] = menu.children;
  let open = null;  // {select, button, rows, at}
  let typed = '', typing;

  function labelOf(select) {
    if (select.getAttribute('aria-label')) return select.getAttribute('aria-label');
    const named = document.getElementById(select.getAttribute('aria-labelledby')) || (select.labels && select.labels[0]);
    if (!named) return 'Choose';
    const copy = named.cloneNode(true);
    copy.querySelectorAll('select, .picker').forEach(e => e.remove());
    return copy.textContent.trim();
  }

  function sync(select) {
    const button = buttons.get(select), chosen = select.selectedOptions[0];
    button.firstChild.textContent = chosen ? chosen.textContent.trim() : 'Choose';
    button.setAttribute('aria-label', labelOf(select));
    button.disabled = select.disabled;
  }

  window.enhancePickers = (root = document) => {
    const found = [...root.querySelectorAll('select[data-picker]')];
    if (root.matches && root.matches('select[data-picker]')) found.push(root);
    for (const select of found) {
      if (select.multiple || select.size > 1) continue;
      if (!buttons.has(select)) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'picker';
        button.innerHTML = '<span></span>' + CHEVRON;
        button.setAttribute('role', 'combobox');
        button.setAttribute('aria-haspopup', 'listbox');
        button.setAttribute('aria-expanded', 'false');
        button.setAttribute('aria-controls', 'picker-list');
        buttons.set(select, button);
        select.classList.add('has-picker');
        select.addEventListener('change', () => sync(select));
        select.addEventListener('click', () => button.focus());  // a click on its label
        button.addEventListener('click', () => open && open.select === select ? close(true) : show(select));
        button.addEventListener('keydown', e => {
          if (open || e.ctrlKey || e.metaKey || e.altKey && !e.key.startsWith('Arrow')) return;
          const letter = e.key.length === 1 && e.key !== ' ';
          if (!letter && !['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) return;
          e.preventDefault();
          e.stopPropagation();
          show(select);
          if (letter && !find.hidden) { find.value = e.key; draw(); }
          else if (letter || e.key === 'Home' || e.key === 'End') key(e);
        });
      }
      if (buttons.get(select).previousSibling !== select) select.after(buttons.get(select));
      sync(select);
    }
  };

  function close(focus = false) {
    if (!open) return;
    const {button} = open;
    open = null;
    typed = '';
    menu.hidden = true;
    list.replaceChildren();
    button.setAttribute('aria-expanded', 'false');
    button.removeAttribute('aria-activedescendant');
    if (focus && button.isConnected) button.focus({preventScroll: true});
  }

  function show(select) {
    close();
    const button = buttons.get(select);
    open = {select, button, rows: [], at: -1};
    (select.closest('dialog') || document.body).append(menu);  // a modal dialog covers what is outside it
    const label = labelOf(select);
    find.hidden = select.dataset.picker !== 'find';
    find.value = '';
    find.placeholder = select.dataset.pickerFind || 'Find';
    find.setAttribute('aria-label', find.placeholder);
    list.setAttribute('aria-label', label);
    menu.hidden = false;
    button.setAttribute('aria-expanded', 'true');
    if (!find.hidden) find.focus({preventScroll: true});
    draw();
    place();
  }

  function place() {
    const {select, button} = open, box = button.getBoundingClientRect();
    const wide = document.documentElement.clientWidth, high = innerHeight;
    const below = high - box.bottom - GAP - EDGE, above = box.top - GAP - EDGE;
    menu.style.width = 'max-content';
    menu.style.minWidth = Math.min(wide - 2 * EDGE, Math.max(box.width, Number(select.dataset.pickerWidth) || 132)) + 'px';
    menu.style.maxWidth = Math.min(wide - 2 * EDGE, Math.max(box.width, 420)) + 'px';
    menu.style.maxHeight = 'none';
    const tall = Math.min(TALLEST, menu.offsetHeight), up = below < tall && above > below;
    menu.style.maxHeight = Math.max(100, Math.min(TALLEST, up ? above : below)) + 'px';
    menu.style.width = menu.offsetWidth + 'px';  // filtering does not narrow it
    const left = select.dataset.pickerAlign === 'end' ? box.right - menu.offsetWidth : box.left;
    menu.style.left = Math.max(EDGE, Math.min(left, wide - menu.offsetWidth - EDGE)) + 'px';
    menu.style.top = up ? 'auto' : box.bottom + GAP + 'px';
    menu.style.bottom = up ? high - box.top + GAP + 'px' : 'auto';
    const row = open.rows[open.at];
    if (row) row.scrollIntoView({block: 'nearest'});
  }

  function draw() {
    const {select} = open, words = find.hidden ? '' : find.value.toLowerCase().trim();
    let group = null;
    list.replaceChildren();
    for (const option of select.options) {
      const text = option.textContent.trim(), parent = option.parentElement;
      const also = words && option.dataset.also?.split(' ').includes(words);
      if (option.hidden || !also && !text.toLowerCase().includes(words) || !find.hidden && !option.value) continue;
      if (parent.tagName === 'OPTGROUP' && parent !== group) {
        const head = document.createElement('div');
        head.className = 'picker-group';
        head.textContent = parent.label;
        list.append(head);
      }
      group = parent;
      const row = document.createElement('div');
      row.id = 'picker-' + option.index;
      row.setAttribute('role', 'option');
      row.setAttribute('aria-selected', option.selected);
      if (option.disabled || parent.disabled) row.setAttribute('aria-disabled', 'true');
      row.dataset.index = option.index;
      if (also) row.dataset.also = '';
      row.append(Object.assign(document.createElement('span'), {textContent: text}));
      if (option.selected) row.insertAdjacentHTML('beforeend', CHECK);
      list.append(row);
    }
    none.hidden = list.childElementCount > 0;
    open.rows = [...list.querySelectorAll('[role=option]:not([aria-disabled])')];
    const begins = r => r.textContent.toLowerCase().startsWith(words), is = [r => r.textContent.toLowerCase() === words, r => 'also' in r.dataset, begins];
    const best = words ? is.map(f => open.rows.findIndex(f)).find(i => i >= 0) : open.rows.findIndex(r => r.getAttribute('aria-selected') === 'true');
    mark(Math.max(0, best ?? 0));
  }

  function mark(i, scroll = true) {
    const control = find.hidden ? open.button : find;
    open.at = Math.max(0, Math.min(open.rows.length - 1, i));
    open.rows.forEach((r, j) => r.classList.toggle('is-at', j === open.at));
    const row = open.rows[open.at];
    if (!row) { control.removeAttribute('aria-activedescendant'); return; }
    control.setAttribute('aria-activedescendant', row.id);
    if (scroll) row.scrollIntoView({block: 'nearest'});
  }

  function choose(row) {
    if (!row) return;
    const {select, button} = open, index = Number(row.dataset.index);
    close(true);
    if (select.selectedIndex === index) return;
    select.selectedIndex = index;
    select.dispatchEvent(new Event('input', {bubbles: true}));
    select.dispatchEvent(new Event('change', {bubbles: true}));
    if (button.isConnected) return;
    window.enhancePickers();
    const next = select.id ? document.getElementById(select.id)
      : select.dataset.pickerKey && document.querySelector(`select[data-picker-key="${CSS.escape(select.dataset.pickerKey)}"]`);
    if (next && buttons.has(next)) buttons.get(next).focus({preventScroll: true});
  }

  function key(e) {
    const k = e.key;
    if (k === 'Tab') { close(true); return; }  // the browser then moves on from the button
    if (k === 'Escape') close(true);
    else if (k === 'Enter' || k === ' ' && find.hidden && !typed) choose(open.rows[open.at]);
    else if (k === 'ArrowDown' || k === 'ArrowUp') mark(open.at + (k === 'ArrowDown' ? 1 : -1));
    else if (find.hidden && (k === 'Home' || k === 'End')) mark(k === 'Home' ? 0 : open.rows.length - 1);
    else if (find.hidden && k.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
      clearTimeout(typing);
      typed += k.toLowerCase();
      typing = setTimeout(() => { typed = ''; }, 700);
      const i = open.rows.findIndex(r => r.textContent.trim().toLowerCase().startsWith(typed));
      if (i >= 0) mark(i);
    } else return;
    e.preventDefault();
    e.stopPropagation();
  }

  find.addEventListener('input', draw);
  list.addEventListener('pointermove', e => {
    const row = e.target.closest('[role=option]'), i = open ? open.rows.indexOf(row) : -1;
    if (i >= 0 && i !== open.at) mark(i, false);
  });
  list.addEventListener('click', e => {
    const row = e.target.closest('[role=option]');
    if (open && open.rows.includes(row)) choose(row);
  });
  menu.addEventListener('mousedown', e => { if (e.target !== find) e.preventDefault(); });  // keep the focus where it is
  document.addEventListener('keydown', e => { if (open) key(e); }, true);
  document.addEventListener('pointerdown', e => { if (open && !menu.contains(e.target) && !open.button.contains(e.target)) close(); }, true);
  document.addEventListener('scroll', e => { if (open && !menu.contains(e.target)) close(); }, true);
  document.addEventListener('focusin', e => { if (open && !menu.contains(e.target) && e.target !== open.button) close(); });
  addEventListener('resize', () => {
    if (!open) return;
    if (find.hidden) close(); else place();  // a phone's keyboard opening for the field resizes the page
  });
  addEventListener('pageshow', () => window.enhancePickers());  // the browser may restore other values
  window.enhancePickers();
})();
