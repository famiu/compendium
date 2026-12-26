// A job of the agent that this page shows (run.py): what it asks to be allowed, a line that runs along under
// its title while it works, and what it has done. show() fills in a card that is new on the page, read() and
// latest() keep the place in the list of what it has done, and begin() starts a job,
// titled as the first thing it is about.
const agentRun = (() => {
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  function show(card) {
    const asks = card?.querySelector('[data-allow]');
    if (asks && !asks.firstChild) libraryAsk.permission(asks, asks.dataset.c, JSON.parse(asks.dataset.allow));
    if (!card || asks || card.querySelector('.runs, .held')) return;
    card.querySelector('.card-head').insertAdjacentHTML('afterend', '<div class="runs" aria-hidden="true"><i></i></div>');
    if (still.matches) return;
    const run = card.querySelector('.runs i').animate([{ transform: 'translateX(-100%)' }, { transform: 'translateX(455%)' }], { duration: 2600, iterations: Infinity, easing: 'ease-in-out' });
    for (const moving of [run, ...card.getAnimations({ subtree: true })]) moving.startTime = 0;  // so that a renewed page goes on where the last one was
  }
  // The list scrolls, and stays at the latest unless the student has scrolled up.
  const atEnd = list => list.scrollHeight - list.scrollTop - list.clientHeight < 8;
  function read(section) {
    const list = section.querySelector('.doing ol');
    return list && !atEnd(list) ? list.scrollTop : null;
  }
  function latest(section, place = null) {
    const list = section.querySelector('.doing ol');
    if (list) list.scrollTop = place ?? list.scrollHeight;
  }
  document.addEventListener('click', e => {
    const doing = e.target.closest('.doing > summary');
    if (doing) setTimeout(latest, 0, doing.closest('.at-work'));
  });
  async function begin(text, about, aside, choice) {
    if (choice) return libraryAsk.send(text, about, null, choice.agent, { ...choice, aside, title: about[0].title });
    libraryAsk.about(about, { fill: text });  // without an agent, the panel has the request to copy and how to connect one
  }
  return { show, read, latest, begin };
})();
