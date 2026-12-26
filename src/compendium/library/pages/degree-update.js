// Updating the degree (degree_pages.frame): the box that asks what is new, and while the agent works on it, the way to the job.
(() => {
  const button = document.querySelector('[data-update]'), under = document.querySelector('[data-updating]'), box = document.getElementById('dg-update');
  let now = !under.hidden;
  function open(on) {
    box.hidden = !on;
    button.hidden = on || now;
    under.hidden = on || !now;
    button.setAttribute('aria-expanded', on);
  }
  button.addEventListener('click', () => { open(true); box.querySelector('textarea').focus(); });
  const cancel = () => { open(false); button.focus(); };
  box.querySelector('[data-update-cancel]').addEventListener('click', cancel);
  box.addEventListener('keydown', e => { if (e.key === 'Escape' && !e.defaultPrevented) cancel(); });
  box.addEventListener('given', e => { e.preventDefault(); now = true; open(false); under.focus(); });
  document.addEventListener('asked', e => {
    if (!e.detail.length) return;
    now = e.detail.some(c => c.job && c.aside === 'degree' && c.state !== 'idle');
    if (box.hidden) open(false);
  });
})();
