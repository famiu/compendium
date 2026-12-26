// Code with a line too long for its box (.is-long) has a button that wraps such lines, or lets
// them scroll sideways: one choice for all code, kept in this browser. Each line is an element,
// so that the part of it that wraps can be set apart (Code in controls.css).
window.codeWrap ??= (() => {
  const root = document.documentElement, key = 'compendium.wrap', all = () => document.querySelectorAll('.wrap-btn');
  const on = () => root.dataset.wrap !== 'off';
  const name = b => { b.setAttribute('aria-pressed', on()); b.title = on() ? 'Stop wrapping lines' : 'Wrap lines'; };
  const set = off => { if (off) root.dataset.wrap = 'off'; else delete root.dataset.wrap; all().forEach(name); };
  try { set(localStorage.getItem(key) === 'off'); } catch {}
  addEventListener('storage', e => { if (e.key === key) set(e.newValue === 'off'); });
  document.addEventListener('click', e => {
    if (!e.target.closest?.('.wrap-btn')) return;
    set(on());
    try { if (on()) localStorage.removeItem(key); else localStorage.setItem(key, 'off'); } catch {}
  });
  // At the end of its lines nothing more lies beyond the edge.
  document.addEventListener('scroll', ({ target: e }) => {
    if (e.matches?.('.is-long > :is(code, textarea)')) e.parentNode.classList.toggle('at-end', e.scrollLeft + e.clientWidth > e.scrollWidth - 2);
  }, true);
  return {
    button() {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'icon-btn wrap-btn';
      b.setAttribute('aria-label', 'Wrap lines');
      b.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m16 16-3 3 3 3M3 12h14.5a1 1 0 0 1 0 7H13M3 19h6M3 5h18"/></svg>';
      name(b);
      return b;
    },
    lines(code) {
      if (code.querySelector(':scope > .code-line')) return;
      const lines = [];
      let line = null;
      const add = n => {
        if (!line) { line = document.createElement('span'); line.className = 'code-line'; lines.push(line); }
        line.append(n);
      };
      for (const n of [...code.childNodes]) {
        if (n.childElementCount || !n.textContent.includes('\n')) { add(n); continue; }
        for (const part of n.textContent.match(/[^\n]*\n|[^\n]+/g)) {
          const e = n.cloneNode(false);
          e.textContent = part;
          add(e);
          if (part.endsWith('\n')) line = null;
        }
      }
      lines.forEach(l => l.style.setProperty('--in', Math.min(l.textContent.match(/^[ \t]*/)[0].replaceAll('\t', '    ').length, 16) + 2 + 'ch'));
      code.replaceChildren(...lines);
    },
  };
})();

// Fits the wide content inside root to the space it has. Formulas set apart by
// \quad that do not fit side by side take a line each. A table, code block,
// display formula or diagram wider than its column (.scroll-x, pre) is measured at its
// plain size, then given only what it needs: the room to its right that
// room(el, rect) allows, in pixels; then a table wraps every cell, code its lines, and maths shrinks
// to no less than 80%. A wrapped formula is narrowed to its longest line, and a
// formula in running text that reaches past limit(), a distance from the left of
// the window, shrinks until it fits.
function fitContent(root, { room = () => 0, limit = () => innerWidth - 16 } = {}) {
  const all = sel => [...root.querySelectorAll(sel)];
  const boxes = all('.scroll-x, pre:has(> code)'), flows = all('.math-flow');
  const inline = all('math').filter(m => !m.closest('.scroll-x'));
  const inner = el => el.matches('pre') ? el.querySelector('code') : el;  // what scrolls
  boxes.forEach(el => { el.style.marginRight = el.style.fontSize = ''; el.classList.remove('fit-tight', 'is-long'); });
  flows.forEach(f => {
    f.style.width = ''; f.classList.remove('mf-stack');
    const g = [...f.children].map(n => n.getBoundingClientRect());
    f.classList.toggle('mf-stack', g.some((r, i) => i && r.left < g[i - 1].right));
  });
  const over = () => boxes.filter(el => { const e = inner(el); return e.clientWidth && e.scrollWidth - e.clientWidth > 1; });
  const widen = over().map(el => {
    const need = inner(el).scrollWidth - inner(el).clientWidth, by = room(el, el.getBoundingClientRect());
    // A table takes a little more than its narrowest, so its wrapped cells are not cramped.
    return by < 16 ? null : [el, Math.min(by, el.matches('.table-wrap') ? need * 1.3 + 24 : need + 2)];
  }).filter(Boolean);
  widen.forEach(([el, by]) => { el.style.marginRight = -by + 'px'; });
  const tighten = over().map(el => [el, inner(el).clientWidth / inner(el).scrollWidth]);
  tighten.forEach(([el, ratio]) => {
    if (el.matches('.table-wrap')) el.classList.add('fit-tight');
    else if (el.matches('.math-display')) el.style.fontSize = Math.max(.8, ratio - .005) * 100 + '%';
  });
  const still = new Set(over());
  still.forEach(el => {
    if (!el.matches('pre')) return;
    codeWrap.lines(inner(el));
    if (!el.querySelector('.wrap-btn')) el.append(codeWrap.button());
    el.classList.add('is-long');
  });
  boxes.forEach(el => el.classList.toggle('fits', !still.has(el)));
  flows.filter(f => !f.matches('.mf-stack'))
    .map(f => [f, Math.max(...[...f.querySelectorAll('math')].map(m => m.getBoundingClientRect().right)) - f.getBoundingClientRect().left])
    .filter(([f, w]) => w > 0 && w < f.clientWidth - 2).forEach(([f, w]) => {
      const h = f.offsetHeight;
      f.style.width = Math.ceil(w) + 1 + 'px';
      if (f.offsetHeight > h) f.style.width = '';
    });
  inline.forEach(m => { m.style.fontSize = ''; });
  if (document.documentElement.scrollWidth > innerWidth) {
    const right = limit();
    inline.map(m => [m, m.getBoundingClientRect()]).filter(([, r]) => r.width && r.right > right)
      .forEach(([m, r]) => { m.style.fontSize = Math.max(.6, (right - r.left) / r.width) * 1.12 + 'em'; });
  }
}

// Shows el, an image or a drawing, whole in view, which has a size of its own, and lets it be zoomed at the
// pointer, by scrolling, pinching or a click, and dragged. show(width, height) begins with an el of that size,
// refit() follows a change of the view's size, to() and by() zoom, and move() moves it; a zoom event on the view tells of changes.
function zoomable(view, el) {
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  // el, nw by nh pixels, is shown at scale fit × zoom (fit: all of it in view) and moved by
  // (x, y). While it zooms or moves only its transform changes, which the browser does
  // smoothly; once a zoom settles, it is laid out at its new size, which the browser
  // draws more sharply than a scaled one.
  let nw = 0, nh = 0, fit = 1, zoom = 1, x = 0, y = 0, laid = 0;
  const most = () => Math.max(4, 2 / fit);  // 4 times all of it, or twice its own size
  function place(settle) {
    if (!nw) return;
    // Smaller than the view, it is centred in it; larger, it moves no further than its edges.
    const s = fit * zoom, w = nw * s, h = nh * s, vw = view.clientWidth, vh = view.clientHeight;
    x = w <= vw ? (vw - w) / 2 : Math.min(0, Math.max(vw - w, x));
    y = h <= vh ? (vh - h) / 2 : Math.min(0, Math.max(vh - h, y));
    if (settle || !laid) { laid = s; el.style.width = nw * s + 'px'; }
    el.style.transform = `translate(${x}px, ${y}px) scale(${s / laid})`;
    view.classList.toggle('zoomed', zoom > 1.001);
    view.dispatchEvent(new Event('zoom'));
  }
  // Zoom to z keeping the point (px, py) of the view where it is.
  function zoomAt(z, px, py, settle) {
    const k = z / zoom;
    x = px - (px - x) * k;
    y = py - (py - y) * k;
    zoom = z;
    place(settle);
  }
  // Zooming eases to its goal: the same share of the way, in proportion, each moment.
  // Scrolling further while it moves sets the goal further.
  let goal = 1, anchor = [0, 0], frame = 0, last = 0;
  function to(z, px = view.clientWidth / 2, py = view.clientHeight / 2) {
    if (!nw) return;
    goal = Math.min(Math.max(z, 1), most());
    anchor = [px, py];
    if (still.matches) { zoomAt(goal, px, py, true); return; }
    if (!frame) { last = performance.now(); frame = requestAnimationFrame(ease); }
  }
  function ease(now) {
    const k = 1 - Math.pow(0.72, Math.min(now - last, 100) / 16.7);
    last = now;
    const done = Math.abs(Math.log(goal / zoom)) < 0.002;
    zoomAt(done ? goal : zoom * (goal / zoom) ** k, anchor[0], anchor[1], done);
    frame = done ? 0 : requestAnimationFrame(ease);
  }
  function halt() { cancelAnimationFrame(frame); frame = 0; }
  function refit(whole) {
    if (!nw) return;
    halt();
    fit = Math.min(view.clientWidth / nw, view.clientHeight / nh) || 1;
    zoom = goal = whole ? 1 : Math.min(zoom, most());
    place(true);
  }
  view.addEventListener('wheel', e => {
    e.preventDefault();
    const dy = e.deltaY * (e.deltaMode === 1 ? 40 : e.deltaMode === 2 ? view.clientHeight : 1);  // lines or pages to pixels
    const r = view.getBoundingClientRect();
    to(goal * Math.exp(-dy / 350), e.clientX - r.left, e.clientY - r.top);
  }, { passive: false });
  // One pointer drags it when zoomed, or with a click zooms in there or back to all of
  // it; two pinch.
  const pointers = new Map();
  let drag = null, pinch = null;
  const spread = () => { const [a, b] = [...pointers.values()]; return [Math.hypot(a[0] - b[0], a[1] - b[1]), (a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; };
  view.addEventListener('pointerdown', e => {
    if (e.button !== 0 || !nw) return;
    view.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, [e.clientX, e.clientY]);
    view.focus({ preventScroll: true });
    halt();
    goal = zoom;
    if (pointers.size === 1) drag = { px: e.clientX, py: e.clientY, x, y, moved: false };
    if (pointers.size === 2) { pinch = { d: spread()[0], zoom }; drag = null; }
    e.preventDefault();
  });
  view.addEventListener('pointermove', e => {
    if (!pointers.has(e.pointerId)) return;
    pointers.set(e.pointerId, [e.clientX, e.clientY]);
    if (pinch && pointers.size === 2) {
      const [d, mx, my] = spread(), r = view.getBoundingClientRect();
      goal = Math.min(Math.max(pinch.zoom * d / pinch.d, 1), most());
      zoomAt(goal, mx - r.left, my - r.top, false);
    } else if (drag) {
      const dx = e.clientX - drag.px, dy = e.clientY - drag.py;
      if (!drag.moved && Math.hypot(dx, dy) < 5) return;
      drag.moved = true;
      view.classList.add('dragging');
      x = drag.x + dx;
      y = drag.y + dy;
      place(false);
    }
  });
  const lift = e => {
    if (!pointers.delete(e.pointerId)) return;
    view.classList.remove('dragging');
    if (pinch) {
      if (!pointers.size) { pinch = null; place(true); }
    } else if (drag && !drag.moved && e.type === 'pointerup') {
      const r = view.getBoundingClientRect();
      to(zoom > 1.001 ? 1 : 2.5, e.clientX - r.left, e.clientY - r.top);
    }
    drag = null;
  };
  view.addEventListener('pointerup', lift);
  view.addEventListener('pointercancel', lift);
  return {
    view, to, by: k => to(goal * k), refit: () => refit(false),
    show(w, h) { nw = w; nh = h; refit(true); },
    move(dx, dy) { x += dx; y += dy; place(false); },
    get zoom() { return zoom; }, get full() { return zoom > most() - 0.001; },
  };
}
// Puts the buttons that zoom what zoomable() gave, all of it together, in box. key() takes the keys for it: +, - and 0.
function zoomButtons(box, all, fit = 'Fit') {
  const icon = d => `<svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="${d}"/></svg>`;
  box.innerHTML = `<button type="button" class="icon-btn" aria-label="Zoom out" title="Zoom out  −">${icon('M3 8h10')}</button><button type="button" class="icon-btn" title="${fit}  0">Fit</button>`
    + `<button type="button" class="icon-btn" aria-label="Zoom in" title="Zoom in  +">${icon('M8 3v10M3 8h10')}</button>`;
  const [less, whole, more] = box.children;
  const act = { '+': () => all.forEach(z => z.by(1.5)), '-': () => all.forEach(z => z.by(1 / 1.5)), 0: () => all.forEach(z => z.to(1)) };
  act['='] = act['+'];
  less.onclick = act['-'];
  whole.onclick = act[0];
  more.onclick = act['+'];
  const tell = () => {
    const most = Math.max(...all.map(z => z.zoom));
    whole.textContent = most < 1.001 ? 'Fit' : Math.round(most * 100) + '%';
    less.disabled = most < 1.001;
    more.disabled = all.every(z => z.full);
  };
  for (const z of all) z.view.addEventListener('zoom', tell);
  return { key(e) { if (act[e.key] && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); act[e.key](); } } };
}

// The larger view of a figure or table, opened by the button in it (.larger): a copy, in
// a dialog as large as the window allows, where each diagram can be zoomed.
if (!window.largerView) {
  const view = window.largerView = document.createElement('dialog');
  view.className = 'dialog larger-view';
  view.setAttribute('aria-labelledby', 'larger-title');
  view.innerHTML = '<div class="dialog-head"><h2 id="larger-title"></h2><span class="zoom-btns"></span><button type="button" class="icon-btn larger-close" title="Close  Esc" aria-label="Close">'
    + '<svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="m4 4 8 8M12 4l-8 8"/></svg></button></div><div class="dialog-body"><div></div></div>';
  view.addEventListener('click', e => { if (e.target === view || e.target.closest('.larger-close')) view.close(); });
  let zooms = null, drawings = [];
  view.addEventListener('keydown', e => {
    e.stopPropagation();  // the page's own shortcuts stay out of it
    zooms?.key(e);
    const [dx, dy] = { ArrowLeft: [60, 0], ArrowRight: [-60, 0], ArrowUp: [0, 60], ArrowDown: [0, -60] }[e.key] || [];
    const zoomed = drawings.filter(d => d.zoom.zoom > 1.001);
    if (dx === undefined || !zoomed.length) return;
    e.preventDefault();
    zoomed.forEach(d => d.zoom.move(dx, dy));
  });
  // A diagram's view is as tall as the diagram at the width there is, with some room to zoom in.
  function size({ box, w, h, alone }) {
    box.style.height = Math.min(Math.max(box.clientWidth * h / w, innerHeight * (alone ? .55 : .3)), innerHeight * (alone ? .72 : .6)) + 'px';
  }
  addEventListener('resize', () => { if (view.open) for (const d of drawings) { size(d); d.zoom.refit(); } });
  document.addEventListener('click', e => {
    const from = e.target.closest?.('.larger')?.closest('figure, .table-wrap');
    if (!from) return;
    const copy = from.cloneNode(true), title = copy.querySelector(':scope > .figure-title'), body = view.querySelector('.dialog-body > div');
    copy.classList.remove('fit-tight');
    copy.removeAttribute('id');
    copy.style.marginRight = '';
    view.querySelector('h2').textContent = title?.textContent || '';
    title?.remove();
    body.className = from.closest('.ask-said, .rich') ? from.closest('.ask-said, .rich').classList[0] : 'doc';
    body.replaceChildren(copy);
    view.classList.toggle('is-table', from.matches('.table-wrap'));
    document.body.append(view);
    view.showModal();
    drawings = [...body.querySelectorAll('.diagram-box:has(> svg[viewBox])')].map(box => {
      const svg = box.firstElementChild, { width: w, height: h } = svg.viewBox.baseVal;
      box.className = 'diagram-box zoom-view';
      box.tabIndex = 0;
      box.setAttribute('aria-label', 'Diagram. Scroll or press plus and minus to zoom, and drag or press the arrow keys to move it.');
      return { box, w, h, alone: !box.closest('.figure-panels'), zoom: zoomable(box, svg) };
    });
    zooms = drawings.length ? zoomButtons(view.querySelector('.zoom-btns'), drawings.map(d => d.zoom)) : null;
    drawings.forEach(size);
    drawings.forEach(d => d.zoom.show(d.w, d.h));
    fitContent(body);
  });
}
