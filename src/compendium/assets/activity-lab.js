// window.lab: sliders, choices, buttons and a drawing on a coordinate plane, for an
// activity whose script uses them (document-format.md, "Drawing with lab"). Nothing is
// added to the activity until its script calls one of them.
(() => {
  'use strict';
  const SVG = 'http://www.w3.org/2000/svg';
  const WIDTH = 600, HEIGHT = 360, UNIT = 30;  // of the drawing, in its own units; UNIT is 1 on the axes
  const TEXT = 17, MIN_TEXT_PX = 13.5, HANDLE_PX = 44;
  const COLORS = {
    ink: 'var(--ink)', accent: 'var(--accent)', muted: 'var(--ink-3)', rule: 'var(--rule-strong)', blue: 'var(--d-blue)',
  };
  const PARTS = ['drawing', 'controls', 'actions', 'note', 'readings'];  // in the order shown

  const parts = {};
  const labels = [];  // each shows its control's value
  const resets = [];  // each puts its control back
  let root, paint, painting = false, failed = false, paintedWidth = 0, scale = 1;
  let handles = [], drag = null, ids = 0;

  function element(parent, name, className, text = '') {
    const el = document.createElement(name);
    if (className) el.className = className;
    el.textContent = text;
    parent.append(el);
    return el;
  }

  function part(name, tag) {
    if (parts[name]) return parts[name];
    root ??= element(document.body, 'div', 'lab');
    const el = tag === 'svg' ? document.createElementNS(SVG, 'svg') : document.createElement(tag);
    el.setAttribute('class', 'lab-' + name);
    const next = PARTS.slice(PARTS.indexOf(name) + 1).find(p => parts[p]);
    root.insertBefore(el, next ? parts[next] : null);
    return parts[name] = el;
  }

  function need(ok, message) { if (!ok) throw new TypeError(message); }
  const named = s => typeof s === 'string' && s.trim() !== '';
  const beforeDraw = what => need(!paint, `add every ${what} before lab.draw`);

  // ---------------------------------------------------------------- numbers as text

  const signed = s => String(s).replace(/^-/, '−');
  const withUnit = (text, unit) => unit ? text + (/^[°%]$/.test(unit) ? '' : ' ') + unit : text;
  function shown(v) {
    if (typeof v !== 'number') return String(v);
    if (Number.isNaN(v)) return 'undefined';
    return Number.isFinite(v) ? signed(Number(v.toFixed(2))) : v > 0 ? '∞' : '−∞';
  }

  // ---------------------------------------------------------------- controls

  function slider(label, min, max, initial, step = 1, unit = '') {
    beforeDraw('slider');
    need(named(label), 'a slider needs a label');
    need([min, max, initial, step].every(Number.isFinite) && min < max && step > 0 && initial >= min && initial <= max,
      `slider "${label}" needs numbers: min < max, an initial value between them and a step above 0`);
    const wrap = element(part('controls', 'div'), 'div', 'lab-slider');
    const row = element(wrap, 'label', 'lab-label', label), value = element(row, 'span');
    const input = element(wrap, 'input');
    input.type = 'range';
    Object.assign(input, { min, max, step, id: 'lab-' + ++ids });
    input.defaultValue = input.value = initial;
    input.setAttribute('aria-label', label);
    row.htmlFor = input.id;
    const show = () => {
      value.textContent = withUnit(signed(input.valueAsNumber), unit);
      input.setAttribute('aria-valuetext', value.textContent);
    };
    show();
    labels.push(show);
    resets.push(() => { input.value = input.defaultValue; });
    input.addEventListener('input', render);
    return Object.freeze({
      get value() { return input.valueAsNumber; },
      set(n) {
        need(!painting, `set slider "${label}" from a button or a drag, not while drawing`);
        if (Number.isNaN(Number(n))) return;
        input.value = Math.min(max, Math.max(min, n));
        render();
      },
    });
  }

  function choice(label, options) {
    beforeDraw('choice');
    need(named(label) && Array.isArray(options) && options.length > 1 && options.every(named),
      'a choice needs a label and a list of two or more names');
    const wrap = element(part('controls', 'div'), 'div', 'lab-choice');
    const name = element(wrap, 'span', 'lab-label', label);
    const group = element(wrap, 'div');
    name.id = 'lab-' + ++ids;
    group.setAttribute('role', 'group');
    group.setAttribute('aria-labelledby', name.id);
    let value = 0;
    const buttons = options.map((text, i) => {
      const b = element(group, 'button', '', text);
      b.type = 'button';
      b.addEventListener('click', () => { value = i; render(); });
      return b;
    });
    const show = () => buttons.forEach((b, i) => b.setAttribute('aria-pressed', String(i === value)));
    show();
    labels.push(show);
    resets.push(() => { value = 0; });
    return Object.freeze({ get value() { return value; } });
  }

  function button(label, action) {
    need(named(label) && typeof action === 'function', 'a button needs a label and a function to run');
    const b = element(part('actions', 'div'), 'button', '', label);
    b.type = 'button';
    b.addEventListener('click', () => action());
    return b;
  }

  // ---------------------------------------------------------------- the drawing

  const X = x => WIDTH / 2 + UNIT * x, Y = y => HEIGHT / 2 - UNIT * y;

  function shape(tag, attrs) {
    const el = document.createElementNS(SVG, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    parts.drawing.append(el);
    return el;
  }

  function color(name = 'ink') {
    need(Object.hasOwn(COLORS, name), `"${name}" is not a colour; use ${Object.keys(COLORS).join(', ')}`);
    return COLORS[name];
  }

  const numbers = (what, ...values) => need(values.every(Number.isFinite), `g.${what} needs finite numbers`);
  const stroke = name => ({
    fill: 'none', stroke: color(name), 'stroke-width': name === 'rule' ? 1.25 : 2.5, 'vector-effect': 'non-scaling-stroke',
    'stroke-linecap': 'round', 'stroke-linejoin': 'round',
  });

  const g = Object.freeze({
    line(x1, y1, x2, y2, name) {
      numbers('line', x1, y1, x2, y2);
      shape('line', { x1: X(x1), y1: Y(y1), x2: X(x2), y2: Y(y2), ...stroke(name) });
    },
    arrow(x1, y1, x2, y2, name) {
      numbers('arrow', x1, y1, x2, y2);
      const length = Math.hypot(x2 - x1, y2 - y1), angle = Math.atan2(y2 - y1, x2 - x1);
      if (length < 1e-6) return;
      const head = Math.min(.42 * scale, length * .5);
      const side = t => [X(x2 - head * Math.cos(angle + t)), Y(y2 - head * Math.sin(angle + t))];
      const tip = [X(x2), Y(y2)];
      shape('path', { d: `M${[X(x1), Y(y1)]}L${tip}M${side(.46)}L${tip}L${side(-.46)}`, ...stroke(name) });
    },
    // A gap where a point is not a finite number, as where a function has no value.
    path(points, name) {
      need(Array.isArray(points), 'g.path needs a list of [x, y] points');
      const far = v => Math.max(-1e4, Math.min(1e4, v));
      let d = '', down = false;
      for (const [x, y] of points) {
        const ok = Number.isFinite(x) && Number.isFinite(y);
        if (ok) d += `${down ? 'L' : 'M'}${far(X(x))},${far(Y(y))}`;
        down = ok;
      }
      if (d) shape('path', { d, ...stroke(name) });
    },
    dot(x, y, name) {
      numbers('dot', x, y);
      shape('circle', { cx: X(x), cy: Y(y), r: 5 * Math.min(scale, 1.6), fill: color(name) });
    },
    text(x, y, string, name) {
      numbers('text', x, y);
      const el = shape('text', {
        x: X(x), y: Y(y), 'text-anchor': 'middle', 'dominant-baseline': 'central', fill: color(name),
        'font-size': Math.max(TEXT, MIN_TEXT_PX * scale), stroke: 'var(--sheet)', 'stroke-width': 4 * scale,
        'stroke-linejoin': 'round', 'paint-order': 'stroke',
      });
      el.textContent = typeof string === 'number' ? shown(string) : string;
      // A label that reaches past an edge moves in, so that it shows whole.
      const b = el.getBBox(), into = (at, size, end) => at < 2 ? 2 - at : at + size > end - 2 ? Math.max(end - 2 - at - size, 2 - at) : 0;
      const dx = into(b.x, b.width, WIDTH), dy = into(b.y, b.height, HEIGHT);
      if (dx) el.setAttribute('x', X(x) + dx);
      if (dy) el.setAttribute('y', Y(y) + dy);
    },
    drag(x, y, move) {
      numbers('drag', x, y);
      need(typeof move === 'function', 'g.drag needs a function of the new x and y');
      need(root.querySelector('.lab-slider'), 'a drag needs a slider for the same quantity, for the keyboard');
      const index = handles.push({ x, y, move }) - 1;
      shape('circle', { cx: X(x), cy: Y(y), r: 9 * Math.min(scale, 1.6), ...stroke('accent'), fill: 'var(--sheet)' });
      shape('circle', { class: 'lab-handle', 'data-handle': index, cx: X(x), cy: Y(y), r: HANDLE_PX / 2 * scale, fill: 'transparent' });
    },
    read(label, value, unit = '') {
      const row = element(part('readings', 'dl'), 'div');
      element(row, 'dt', '', label);
      element(row, 'dd', '', withUnit(shown(value), unit));
    },
    note(string) { part('note', 'p').textContent = string; },
  });

  function clear() {
    parts.drawing.replaceChildren();
    parts.readings?.replaceChildren();
    if (parts.note) parts.note.textContent = '';
    handles = [];
  }

  // Draws the figure as the controls are now. An error leaves the controls, so that
  // another setting can be tried, and reaches the frame, which says the figure failed.
  function render() {
    if (!paint) return;
    need(!painting, 'the drawing cannot start another drawing');
    painting = true;
    try {
      paintedWidth = parts.drawing.getBoundingClientRect().width;
      scale = WIDTH / (paintedWidth || WIDTH);
      clear();
      labels.forEach(show => show());
      paint(g);
      for (const name of ['readings', 'note']) if (parts[name]) parts[name].hidden = !parts[name].childNodes.length;
      if (failed) document.querySelector('.activity-error')?.remove();
      failed = false;
    } catch (e) {
      clear();
      failed = true;
      reportError(e);
    } finally {
      painting = false;
    }
  }

  function draw(callback) {
    need(typeof callback === 'function', 'lab.draw needs a function');
    need(!paint, 'call lab.draw once');
    const svg = part('drawing', 'svg');
    svg.setAttribute('viewBox', `0 0 ${WIDTH} ${HEIGHT}`);
    svg.setAttribute('aria-hidden', 'true');  // the readings, the note and the text say what it shows
    const at = e => {
      const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
      return [(p.x - WIDTH / 2) / UNIT, (HEIGHT / 2 - p.y) / UNIT];
    };
    // The drawing holds the pointer, not the handle, which each redraw replaces.
    svg.addEventListener('pointerdown', e => {
      const handle = e.target.closest('.lab-handle');
      if (!handle || drag || !e.isPrimary || e.button !== 0) return;
      const index = Number(handle.dataset.handle), [x, y] = at(e);
      svg.setPointerCapture(e.pointerId);
      drag = { pointer: e.pointerId, index, dx: handles[index].x - x, dy: handles[index].y - y };
      svg.classList.add('is-dragging');
      e.preventDefault();
    });
    svg.addEventListener('pointermove', e => {
      if (!drag || e.pointerId !== drag.pointer || !handles[drag.index]) return;
      const [x, y] = at(e);
      handles[drag.index].move(x + drag.dx, y + drag.dy);
    });
    const release = e => {
      if (!drag || e.pointerId !== drag.pointer) return;
      drag = null;
      svg.classList.remove('is-dragging');
    };
    for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) svg.addEventListener(type, release);
    if (resets.length) {
      const reset = button('Reset', () => { resets.forEach(f => f()); render(); });
      reset.className = 'lab-reset';
    }
    paint = callback;
    render();
    new ResizeObserver(() => {
      if (Math.abs(svg.getBoundingClientRect().width - paintedWidth) > .5) render();
    }).observe(svg);
  }

  window.lab = Object.freeze({ slider, choice, button, draw });
})();
