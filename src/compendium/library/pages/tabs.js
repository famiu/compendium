// The tabs of a page (views.tabbed): its sections show one at a time, the one the address names or holds
// else the first. The others stay findable by the browser's own search (until-found).
(() => {
  const root = document.querySelector('[data-tabs]');
  if (!root) return;
  const sections = [...root.children].filter(e => e.matches('section[id]'));
  const links = [...document.querySelectorAll('main .tabs a')];
  const at = hash => {
    let target = null;
    try { target = hash.length > 1 && document.getElementById(decodeURIComponent(hash.slice(1))); } catch (e) {}
    return target && sections.some(s => s.contains(target)) ? target : null;
  };
  function show(section) {
    for (const s of sections) {
      if (s === section) s.removeAttribute('hidden'); else s.setAttribute('hidden', 'until-found');
    }
    for (const a of links) {
      if (a.hash === '#' + section.id) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
    }
    document.dispatchEvent(new Event('tab'));  // pick.html selects from the tab shown
  }
  function follow() {
    const target = at(location.hash), section = target ? sections.find(s => s.contains(target)) : sections[0];
    show(section);
    if (!target || target === section) return;
    for (let d = target.closest('details'); d; d = d.parentElement.closest('details')) d.open = true;
    target.scrollIntoView();
  }
  for (const a of links) {
    a.addEventListener('click', e => {
      if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();  // the section takes the place of the one shown: nothing to scroll to
      history.replaceState(history.state, '', a.hash);  // Back leaves the page, and coming back finds this tab
      show(sections.find(s => '#' + s.id === a.hash));
    });
  }
  for (const s of sections) s.addEventListener('beforematch', () => show(s));
  addEventListener('popstate', follow);
  addEventListener('hashchange', follow);
  root.classList.add('is-tabbed');
  follow();
})();
