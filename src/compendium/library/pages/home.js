// The document left last (document-template.html, "where to continue"), with a way to dismiss it.
(() => {
  const box = document.getElementById('continue-reading');
  if (!box) return;
  const key = 'compendium.reading:v1:' + document.body.dataset.dataset, week = 7 * 86400000;
  let turn = 0;
  const read = () => { try { return JSON.parse(localStorage.getItem(key))?.last; } catch { return null; } };
  const valid = s => s && typeof s.path === 'string' && /^\/(?!\/)[^\\?#\s]+$/.test(s.path) && typeof s.title === 'string' &&
    Date.now() - s.at >= 0 && Date.now() - s.at < week;
  // Whether the Library still has a page there. It counts as there when that cannot be told.
  const exists = async path => { try { return (await fetch(path, { method: 'HEAD' })).status !== 404; } catch { return true; } };
  async function show() {
    const last = read(), mine = ++turn, on = valid(last) && await exists(last.path);
    if (mine !== turn) return;  // a later call has taken over
    box.hidden = !on;
    if (!on) return;
    const link = box.querySelector('a');
    link.href = last.path + '?continue';
    link.querySelector('b').textContent = last.title;
    link.querySelector('small').textContent = last.headingText || last.course || '';
  }
  box.querySelector('button').addEventListener('click', () => {
    try { localStorage.setItem(key, '{}'); } catch {}
    box.hidden = true;
  });
  addEventListener('storage', e => { if (!e.key || e.key === key) show(); });
  addEventListener('pageshow', e => { if (e.persisted) show(); });
  show();
})();
// The menu of terms closes on a click elsewhere or Esc.
(() => {
  const menu = document.querySelector('.terms');
  if (!menu) return;
  document.addEventListener('click', e => { if (!menu.contains(e.target)) menu.open = false; });
  menu.addEventListener('keydown', e => { if (e.key === 'Escape') { menu.open = false; menu.querySelector('summary').focus(); } });
})();
