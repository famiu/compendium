// The reports of runs (reports.py), on their own page and in the Inbox: what the agent said is
// fitted to its width once it shows, and an address with a run's id opens its report.
(() => {
  const fit = () => document.querySelectorAll('.batch[open] .ask-said').forEach(e => fitContent(e));
  document.addEventListener('toggle', fit, true);
  addEventListener('resize', fit);
  function find() {
    const report = location.hash && document.querySelector(`.batch[data-run="${CSS.escape(location.hash.slice(1))}"]`);
    if (!report) return;
    report.open = true;
    report.scrollIntoView({ block: 'nearest' });
  }
  addEventListener('hashchange', find);
  find();
  fit();
})();
