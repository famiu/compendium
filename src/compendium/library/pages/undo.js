// Undoing what a page did: a message at its foot with Undo, whose border runs down with the
// time left. Ctrl+Z does the same. Once a change is undone, the one before it is offered; when
// the time of the last one is up, none is any more.
// A message that leads somewhere looks the same, with a button of its own: name is what it says and act what it does.
// offerUndo({ text: what happened, undo: takes it back and may return what to say then,
//             seconds: how long that is possible, of: how long it was at first })
const offerUndo = (() => {
  const make = (tag, props) => Object.assign(document.createElement(tag), props), offers = [];
  const toast = make('p', { className: 'toast is-fixed undo' });
  toast.setAttribute('role', 'status');
  document.body.append(toast);
  let timer = 0, working = Promise.resolve();
  function show() {
    clearTimeout(timer);
    const offer = offers.at(-1);
    if (!offer) { toast.replaceChildren(); return; }
    toast.innerHTML = '<svg aria-hidden="true"><rect/><rect class="left"/></svg>';
    toast.append(make('span', { textContent: offer.text }), offer.act ? make('button', { type: 'button', textContent: offer.name, onclick: () => { offers.splice(offers.indexOf(offer), 1); show(); offer.act(); } })
      : make('button', { type: 'button', textContent: 'Undo', title: 'Undo  Ctrl Z', onclick: undo }));
    const { seconds, of = seconds } = offer;
    toast.style.width = '';
    toast.style.width = 2 * Math.ceil(toast.offsetWidth / 2 + .5) + 'px';
    toast.style.setProperty('--line', Math.max(1, Math.round(1.25 * devicePixelRatio)) / devicePixelRatio + 'px');  // whole pixels, or it blurs
    const line = toast.querySelector('.left'), all = line.getTotalLength();
    line.style.strokeDasharray = `${all} ${all + 2}`;
    line.animate([{ strokeDashoffset: `${all * (1 - seconds / of)}px` }, { strokeDashoffset: `${all}px` }], { duration: seconds * 1000, fill: 'forwards' });
    timer = setTimeout(() => { offers.length = 0; show(); }, seconds * 1000);
  }
  const undo = () => { working = working.then(takeBack); };
  async function takeBack() {
    const offer = offers.findLast(o => !o.act);
    if (!offer) return;
    offers.splice(offers.indexOf(offer), 1);
    clearTimeout(timer);
    try {
      const done = await offer.undo();
      if (done && !offers.length) libraryAsk.say(done);
    } catch (error) { libraryAsk.say([error.message, ...(error.problems || [])].join(' ')); }
    show();
  }
  document.addEventListener('keydown', e => {
    if (e.key.toLowerCase() !== 'z' || !(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey || !offers.some(o => !o.act)) return;
    if (e.target.closest('input, textarea, select, [contenteditable], dialog')) return;  // a text's own undo
    e.preventDefault();
    undo();
  });
  return offer => { offers.push({ seconds: 10, ...offer }); show(); };
})();
