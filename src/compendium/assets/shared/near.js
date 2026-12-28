// Small dialogs, which open beside the control that was pressed for them.
//   nearDialog(dialog)  shows a dialog there, modal, and in the middle when a key opened it
//   askNear({title, items, note, action, danger})  asks, and gives true for the button named
//     action, false for Cancel, Esc or a click outside. items are lines, each a string or its
//     nodes. Without action it is a message, with Close alone. Where danger, what cannot be undone, Enter cancels.
(() => {
  if (window.askNear) return;
  const GAP = 6, EDGE = 12;
  let pressed = null;
  const passed = e => e.target.closest?.('dialog.is-near, [role=menu], .site-menu');  // a menu closes, and its button stays
  addEventListener('click', e => { if (!passed(e)) pressed = e.target.closest?.('button, summary, a, label') || e.target; }, true);
  addEventListener('keydown', e => { if (!passed(e)) pressed = null; }, true);  // a button pressed with a key is clicked after it

  function place(dialog, control) {
    const at = control?.isConnected && control.getBoundingClientRect(), w = innerWidth, h = innerHeight;
    dialog.classList.toggle('is-placed', !!at?.width);
    if (!at?.width) { dialog.style.left = dialog.style.top = ''; return; }
    const { width, height } = dialog.getBoundingClientRect(), fit = (v, size, whole) => Math.max(EDGE, Math.min(v, whole - size - EDGE));
    const above = at.bottom + GAP + height > h - EDGE && at.top - GAP - height >= EDGE;
    dialog.style.left = fit(at.left + at.width / 2 > w / 2 ? at.right - width : at.left, width, w) + 'px';
    dialog.style.top = fit(above ? at.top - GAP - height : at.bottom + GAP, height, h) + 'px';
  }
  window.nearDialog = dialog => {
    const control = pressed, again = () => place(dialog, control);
    dialog.classList.add('is-near');
    dialog.showModal();
    again();
    addEventListener('resize', again);
    dialog.addEventListener('close', () => removeEventListener('resize', again), { once: true });
  };
  window.askNear = ({ title, items = [], note = '', action = '', danger = false }) => new Promise(done => {
    const make = (tag, props = {}, ...children) => { const e = Object.assign(document.createElement(tag), props); e.append(...children); return e; };
    const button = (text, value, kind = '') => make('button', { type: 'button', className: 'btn ' + kind, textContent: text, onclick: () => dialog.close(value) });
    const no = button(action ? 'Cancel' : 'Close', ''), yes = action && button(action, 'yes', danger ? 'btn-danger' : 'btn-primary');
    const dialog = make('dialog', { className: 'dialog dialog-ask' }, make('h2', { id: 'near-title', textContent: title }),
      ...(items.length ? [make('ul', {}, ...items.map(item => make('li', {}, ...[].concat(item))))] : []),
      ...(note ? [make('p', { textContent: note })] : []), make('div', { className: 'dialog-foot' }, no, ...(yes ? [yes] : [])));
    dialog.setAttribute('aria-labelledby', 'near-title');
    dialog.addEventListener('click', e => { if (e.target === dialog) dialog.close(''); });
    dialog.addEventListener('keydown', e => e.stopPropagation());  // the page's own shortcuts stay out of it
    dialog.addEventListener('close', () => { dialog.remove(); done(dialog.returnValue === 'yes'); });
    document.body.append(dialog);
    nearDialog(dialog);
    (yes && !danger ? yes : no).focus();
  });
})();
