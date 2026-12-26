// The Agents page: how each agent is, looked at again while the page is open and in view. A row changes only
// when its agent has, and not while text in it is selected. Once an agent is ready the panel says so with an
// "agent-ready" event, whose detail is the agent's id: setup goes on from there.
(() => {
  const EVERY = 4000, panel = document.querySelector('[data-agents]');
  let waiting = 0, busy = false;

  function show({ id, state, said, steps }) {
    const row = panel.querySelector(`[data-agent="${id}"]`), now = row.querySelector('em'), next = document.createElement('em'), selected = getSelection();
    next.innerHTML = said;
    if (row.dataset.state === state && now.textContent === next.textContent) return;
    if (!selected.isCollapsed && row.contains(selected.anchorNode)) return;
    const body = row.lastElementChild, focused = body.contains(document.activeElement);
    row.dataset.state = state;
    now.innerHTML = said;
    body.innerHTML = steps;
    if (focused) row.firstElementChild.focus({ preventScroll: true });
    if (state === 'ready') panel.dispatchEvent(new CustomEvent('agent-ready', { bubbles: true, detail: id }));
  }
  async function check() {
    clearTimeout(waiting);
    if (document.hidden || busy) return;
    busy = true;
    try { (await forms.post(panel.dataset.agents, { do: 'check', setup: 'setup' in panel.dataset })).agents.forEach(show); } catch {}
    busy = false;
    waiting = setTimeout(check, EVERY);
  }
  document.addEventListener('visibilitychange', check);
  check();
})();
