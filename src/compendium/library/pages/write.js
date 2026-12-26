// <write-box>: a text field that also takes formulas and code. Ask and the answer boxes write
// in one. Its value is Markdown: a formula is $LaTeX$ and code a fenced block, so what is kept,
// sent and shown again is one text. It has the placeholder, focus and select of a text field, and
//   tools   the buttons for a formula and for code, to put beside it
//   keys    a row of signs for the formula being written, shown meanwhile. A phone has a keyboard of formulas instead.
// Typed, $$ begins a formula, and ``` with or without a language begins code on Enter.
// WriteBox.show(text, to) puts such a text in the page to be read.
const WriteBox = (() => {
  const make = (tag, props = {}, ...children) => { const e = Object.assign(document.createElement(tag), props); e.append(...children); return e; };
  const svg = d => `<svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="${d}"/></svg>`;
  const math = s => `<math>${s}</math>`, phone = matchMedia('(pointer: coarse)').matches;
  const SIGNS = [
    ['Fraction  /', '\\frac{#@}{#?}', math('<mfrac><mi>a</mi><mi>b</mi></mfrac>')], ['Power  ^', '#@^{#?}', math('<msup><mi>x</mi><mn>2</mn></msup>')],
    ['Index  _', '#@_{#?}', math('<msub><mi>x</mi><mn>1</mn></msub>')], ['Root', '\\sqrt{#0}', math('<msqrt><mi>x</mi></msqrt>')],
    ['Integral', '\\int_{#?}^{#?}', '∫'], ['Sum', '\\sum_{#?}^{#?}', '∑'], ['Derivative', '\\frac{d#?}{d#?}', math('<mfrac><mi>dy</mi><mi>dx</mi></mfrac>')],
    ['Matrix', '\\begin{pmatrix}#?&#?\\\\#?&#?\\end{pmatrix}', '[ ]'], ['Alpha', '\\alpha', 'α'], ['Pi', '\\pi', 'π'], ['Delta', '\\Delta', 'Δ'],
    ['Times', '\\times', '×'], ['Arrow', '\\rightarrow', '→'],
  ];

  // The languages offered for code, by name, and a short name that finds it too.
  const LANGUAGES = `ASM assembly, Bash sh, BibTeX bib, C, C# cs, C++ cpp, Clojure clj, CMake, COBOL, Common-Lisp lisp, CSS, CSV, Dart, Diff,
    Docker dockerfile, Elixir, Erlang erl, F# fs, Fortran f90, GDScript, Go, GraphQL gql, Groovy, Haskell hs, HLSL, HTML, INI, Java,
    JavaScript js, JSON, JSX, Julia jl, Kotlin kt, LaTeX tex, Lean, Lua, Make makefile, Markdown md, MATLAB, MIPSasm mips, Objective-C objc, OCaml ml,
    Octave, Pascal, Perl, PHP, PLSQL, PowerShell ps, Prolog, Python py, R, RISCV, Ruby rb, Rust rs, SAS, Scala, Scheme, SCSS,
    Solidity, SQL, Stata, Swift, System-Verilog, TOML, TSX, TypeScript ts, Verilog, VB, VHDL, Wasm, XML, YAML yml`.split(/,\s+/).map(l => l.split(' '));

  let library;
  const mathlive = () => library ??= new Promise((done, failed) => {
    document.head.append(make('script', { src: '/_library/mathlive.js', onerror: () => { library = null; failed(); }, onload: async () => {
      await customElements.whenDefined('math-field');
      Object.assign(MathfieldElement, { fontsDirectory: '/_library/fonts', soundsDirectory: null });
      // The page keeps what is being written clear of the keyboard (--keyboard in write.css).
      mathVirtualKeyboard.addEventListener('geometrychange', () => {
        document.documentElement.style.setProperty('--keyboard', mathVirtualKeyboard.boundingRect.height + 'px');
        document.activeElement?.scrollIntoView({ block: 'nearest' });
      });
      new MutationObserver(added).observe(document.body, { childList: true });
      done();
    } }));
  });
  // Puts a list of completions (.completions in write.css) at x, under what is written, or over it where there is no room under.
  function place(list, x, over, under) {
    const floor = innerHeight - mathVirtualKeyboard.boundingRect.height - 8, below = under + 4 + list.offsetHeight <= floor;
    list.style.setProperty('--x', Math.max(8, Math.min(x, document.documentElement.clientWidth - list.offsetWidth - 8)) + 'px');
    list.style.setProperty('--y', (below ? under + 4 : Math.max(8, over - 4 - list.offsetHeight)) + 'px');
  }
  // MathLive makes its list of commands anew each time, and puts it at the caret.
  function added() {
    const list = document.getElementById('mathlive-suggestion-popover');
    if (!list || list.classList.contains('completions')) return;
    list.classList.add('completions');
    const settle = () => {
      const field = document.activeElement?.closest('write-box math-field');
      if (!field || !list.offsetHeight) return;
      const { left, top, bottom } = field.getBoundingClientRect();
      let at = field.position;  // of the command's backslash
      while (at > 0 && field.getValue(at - 1, field.position, 'latex')[0] !== '\\') at--;
      place(list, Math.max(left, (field.getElementInfo(at)?.bounds?.left ?? left) - 9), top, bottom);
    };
    new MutationObserver(settle).observe(list, { attributes: true, attributeFilter: ['class', 'style'], childList: true });
    settle();
  }
  // What MathLive writes in ways of its own, as other programs read it.
  const plain = latex => latex.replace(/\\placeholder(\[[^\]]*\])?\{[^{}]*\}/g, '').replace(/\\m(left|right)(?![a-z])/g, '\\$1')
    .replace(/\\(?:differentialD|capitalDifferentialD|exponentialE|imaginaryI|imaginaryJ)(?![a-zA-Z])/g, c => `\\mathrm{${{ d: 'd', c: 'D', e: 'e', i: c.endsWith('J') ? 'j' : 'i' }[c[1]]}}`)
    .replace(/\s*\n\s*/g, ' ').trim();

  // MathLive puts only what follows a function over a new fraction: ln2/k would be ln(2/k). This selects
  // the function and the rest of its product too, for the fraction to take.
  const FUNCTION = /^\\(ln|log|lg|lb|exp|(arc|ar)?(sin|cos|tan|cot|sec|csc)h?|det|dim|gcd|max|min|arg)(?![a-z])/;
  const FACTOR = /^([\w.!'^_]|\\(left|frac|sqrt|mathrm|exponentialE|imaginaryI|infty|(var)?(alpha|beta|gamma|delta|epsilon|zeta|eta|theta|iota|kappa|lambda|mu|nu|xi|pi|rho|sigma|tau|upsilon|phi|chi|psi|omega))(?![a-z]))/i;
  function takeFunction(field) {
    const end = field.position, { depth } = field.getElementInfo(end) || {};
    let from = end, named = false;
    for (let at = end; field.selectionIsCollapsed && at >= 0; at--) {
      const atom = field.getElementInfo(at);
      if (atom?.depth > depth) continue;  // inside a bracket, a fraction or a power
      if (atom?.depth !== depth) break;
      from = at;
      const is = FUNCTION.test(atom.latex);
      if (!is && !FACTOR.test(atom.latex) || is && at === end) break;
      named ||= is;
    }
    if (named) field.selection = { ranges: [[from, end]] };
  }

  // A text as [kind, what, language of code]: 'text', 'math' and 'code'. A price is not a formula. One between $$ is as one between $.
  function parts(text) {
    const out = [], put = (kind, what, of) => { if (what || kind === 'code') out.push([kind, what, of]); };
    const words = text => {
      let at = 0;
      for (const m of text.matchAll(/(?<![\\$])(?:\$\$\s*((?:\\.|(?!\n\s*\n)[^$\\])+?)\s*\$\$(?!\$)|\$(?![\s$])((?:\\.|[^$\\\n])+?)(?<!\s)\$(?![\d$]))/g)) {
        put('text', text.slice(at, m.index));
        put('math', m[2] ?? m[1].replace(/\s*\n\s*/g, ' '));
        at = m.index + m[0].length;
      }
      put('text', text.slice(at));
    };
    let at = 0;
    for (const m of text.matchAll(/(?:^|\n)(`{3,})([\w+#-]*)\n(?:([\s\S]*?)\n)??\1(?:\n|$)/g)) { words(text.slice(at, m.index)); put('code', m[3] || '', m[2]); at = m.index + m[0].length; }
    words(text.slice(at));
    return out;
  }
  function written(nodes) {
    let out = '';
    for (const n of nodes) {
      if (n.nodeType === Node.TEXT_NODE) out += n.data.replaceAll('\u00a0', ' ');
      else if (n.nodeName === 'BR') out += '\n';
      else if (n.dataset.math != null) out += n.dataset.math && `$${n.dataset.math}$`;
      else if (n.dataset.code != null) {
        const fence = '`'.repeat(Math.max(3, ...[...n.dataset.code.matchAll(/`+/g)].map(m => m[0].length + 1)));
        out += `${out && !out.endsWith('\n') ? '\n' : ''}${fence}${n.dataset.lang}\n${n.dataset.code}\n${fence}\n`;
      } else out += written(n.childNodes);
    }
    return out;
  }

  // Code as HTML in the colours of its language, or null for one that has none. It is made in a worker:
  // the first code in a language takes a while.
  let painter, asked = 0;
  const waiting = new Map();
  function paint(code, lang) {
    if (!painter) {
      painter = new Worker('/_library/shiki.js');
      painter.onmessage = ({ data }) => { waiting.get(data.n)(data.html); waiting.delete(data.n); };
      painter.onerror = () => { waiting.forEach(done => done(null)); waiting.clear(); };
    }
    return new Promise(done => { waiting.set(++asked, done); painter.postMessage({ code, lang: lang.toLowerCase(), n: asked }); });
  }

  class Box extends HTMLElement {
    constructor() {
      super();
      // A button leaves the caret where it is, for what it adds to go there.
      const button = (title, d, act) => {
        const b = make('button', { type: 'button', className: 'icon-btn', title, innerHTML: svg(d), onclick: act, onpointerdown: e => e.preventDefault(), onmousedown: e => e.preventDefault() });
        b.setAttribute('aria-label', title.split('  ')[0]);
        return b;
      };
      this.tools = [button('Formula  Alt =', 'M1.8 9.2h1.6l2 4L8 2.8h6.2M9 7.2l4 5.2M13 7.2l-4 5.2', () => this.addMath()), button('Code  ```', 'm5.4 4.2-3.8 3.8 3.8 3.8M10.6 4.2l3.8 3.8-3.8 3.8', () => this.addCode())];
      this.keys = make('div', { className: 'write-keys', hidden: true });
      for (const [title, latex, face] of SIGNS) {
        const b = make('button', { type: 'button', title, innerHTML: face });
        b.setAttribute('aria-label', title.split('  ')[0]);
        b.onpointerdown = b.onmousedown = e => e.preventDefault();
        b.onclick = () => this.field?.insert(latex, { selectionMode: 'placeholder', focus: true });
        this.keys.append(b);
      }
      this.addEventListener('keydown', this.key);
      this.addEventListener('beforeinput', e => { if (e.target === this && /^insert(LineBreak|Paragraph)$/.test(e.inputType)) this.fence(e); });
      this.addEventListener('input', e => { this.draw(); if (e.target === this) this.typed(e); });
      for (const kind of ['copy', 'cut']) this.addEventListener(kind, e => {
        const s = getSelection();
        if (e.target.closest('[data-math], [data-code]') || s.isCollapsed) return;
        e.preventDefault();
        e.clipboardData.setData('text/plain', written(s.getRangeAt(0).cloneContents().childNodes));
        if (kind === 'cut') document.execCommand('delete');
      });
    }
    connectedCallback() {
      this.contentEditable = 'plaintext-only';
      this.setAttribute('role', 'textbox');
      this.setAttribute('aria-multiline', 'true');
      this.draw();
    }
    get value() { return written(this.childNodes).replace(/\n+$/, ''); }
    set value(text) {
      this.replaceChildren(...parts(text).map(([kind, what, lang]) => kind === 'math' ? this.math(what) : kind === 'code' ? this.code(what, lang) : what));
      if (this.lastElementChild === this.lastChild && this.lastChild) this.append(make('br'));
      this.draw();
    }
    get placeholder() { return this.getAttribute('placeholder') || ''; }
    set placeholder(text) { this.setAttribute('placeholder', text); this.setAttribute('aria-placeholder', text); }
    draw() { this.classList.toggle('is-empty', !this.querySelector('[data-math], [data-code]') && !this.textContent && this.querySelectorAll('br').length < 2); }
    changed() { this.dispatchEvent(new Event('input', { bubbles: true })); }

    // ----- the caret -----
    select() { this.focus(); getSelection().selectAllChildren(this); }
    toEnd() { this.focus(); getSelection().selectAllChildren(this); getSelection().collapseToEnd(); }
    // Past a formula or code, or before it.
    leave(from, before) {
      this.focus({ preventScroll: true });
      const r = document.createRange(), next = from.nextSibling;
      if (before) r.setStartBefore(from);
      else if (next?.data?.startsWith(' ') && from.dataset.math != null) r.setStart(next, 1);
      else r.setStartAfter(from);
      getSelection().removeAllRanges();
      getSelection().addRange(r);
    }
    // Where the next thing goes: at the caret, after the formula or code it is in, or at the end.
    here() {
      const s = getSelection(), r = document.createRange(), at = s.anchorNode, inside = document.activeElement?.closest?.('[data-math], [data-code]');
      if (inside && this.contains(inside)) r.setStartAfter(inside);
      else if (at && this.contains(at)) return s.getRangeAt(0).cloneRange();
      else { r.selectNodeContents(this); r.collapse(false); }
      return r;
    }

    // ----- formulas -----
    math(latex) {
      const holder = make('span', { contentEditable: 'false' });
      holder.dataset.math = latex;
      holder.ready = mathlive().then(() => {
        const field = make('math-field', { value: holder.dataset.math });
        field.setAttribute('aria-label', 'Formula');
        holder.append(field);
        field.mathVirtualKeyboardPolicy = phone ? 'auto' : 'manual';
        field.menuItems = [];
        field.inlineShortcuts = { ...field.inlineShortcuts, log: '\\log' };  // its own begins an index, so log_2 would have two
        field.addEventListener('input', () => { holder.dataset.math = plain(field.value); });
        field.addEventListener('beforeinput', e => { if (e.data?.startsWith('\\frac{#@}')) takeFunction(field); });
        field.addEventListener('focusin', () => { this.field = field; this.keys.hidden = phone; });
        // The keyboard of formulas takes the focus for a moment as it opens.
        field.addEventListener('focusout', () => setTimeout(() => {
          if (field.hasFocus()) return;
          if (this.field === field) { this.field = null; this.keys.hidden = true; }
          if (!holder.dataset.math && holder.isConnected) { holder.remove(); this.changed(); }
        }, 200));
        field.addEventListener('move-out', e => { e.preventDefault(); this.leave(holder, e.detail.direction === 'backward' || e.detail.direction === 'upward'); });
        // In a command (\alpha) the keys are MathLive's, which completes it on Enter, and no one else's.
        let command = false;
        field.addEventListener('keydown', e => { if (command) e.stopPropagation(); });
        field.addEventListener('keydown', e => {
          command = field.mode === 'latex';
          if (command) return;
          const empty = !field.value, back = empty && (e.key === 'Backspace' || e.key === 'z' && (e.ctrlKey || e.metaKey));
          if (!back && e.key !== 'Escape' && (e.key !== 'Enter' || e.ctrlKey || e.metaKey)) return;
          e.preventDefault();
          e.stopPropagation();
          this.leave(holder);
          if (back) this.unmath(holder);
        }, true);
        return field;
      }, () => { holder.textContent = `$${holder.dataset.math}$`; });
      return holder;
    }
    async addMath(typed) {
      const at = this.here();
      try { await mathlive(); } catch { return; }
      const holder = this.math('');
      holder.typed = typed;
      at.deleteContents();
      at.insertNode(holder);
      const next = holder.nextSibling;
      if (!/^\s/.test(next?.data || '')) holder.after(' ');
      this.draw();
      const field = await holder.ready;
      await new Promise(requestAnimationFrame);
      field.focus();
    }
    // An empty formula goes, and the $$ that began it is text again.
    unmath(holder) {
      const next = holder.nextSibling, text = holder.typed ? '$$' : '';
      if (next?.data?.startsWith(' ')) next.deleteData(0, 1);
      const put = document.createTextNode(text);
      holder.replaceWith(put);
      getSelection().collapse(put, text.length);
      this.changed();
    }

    // ----- code -----
    code(text, lang = '') {
      const area = make('textarea', { rows: 1, value: text, placeholder: 'Code', spellcheck: false }), layer = make('pre', { ariaHidden: 'true' }), holder = make('span', { contentEditable: 'false' }, area, layer);
      const language = this.language(holder, area, lang => { named(lang); colour(); this.changed(); });
      // What is read is the layer over the field, whose own text is clear: it has the colours, and marks
      // the lines that wrap. Code whose colours are late shows without them.
      let turn = 0;
      const put = html => {
        if (html == null) layer.textContent = area.value; else layer.innerHTML = html;
        codeWrap.lines(layer);
        fit();
      };
      const fit = () => {
        holder.classList.remove('is-long');
        holder.classList.toggle('is-long', area.scrollWidth > area.clientWidth + 1);
        layer.scrollLeft = area.scrollLeft;
      };
      const colour = async () => {
        const n = ++turn;
        if (!holder.dataset.lang || !area.value) { put(); return; }
        const late = setTimeout(put, 60), html = await paint(area.value, holder.dataset.lang);
        clearTimeout(late);
        if (n === turn) put(html);
      };
      area.addEventListener('scroll', () => { layer.scrollLeft = area.scrollLeft; });
      let width = 0;
      new ResizeObserver(() => { if (holder.clientWidth !== width) { width = holder.clientWidth; fit(); } }).observe(holder);
      const named = lang => { area.setAttribute('aria-label', lang ? `Code, ${lang}` : 'Code'); holder.dataset.lang = lang; language.show(lang); };
      const wrap = codeWrap.button();
      wrap.addEventListener('mousedown', e => e.preventDefault());  // the caret stays
      holder.prepend(language);
      holder.append(wrap);
      named(lang);
      holder.dataset.code = text;
      colour();
      area.addEventListener('input', () => {
        holder.dataset.code = area.value;
        colour();
      });
      area.addEventListener('keydown', e => {
        const { selectionStart: from, selectionEnd: to, value } = area;
        if (e.key === 'Tab' && !e.shiftKey) { e.preventDefault(); document.execCommand('insertText', false, '    '); }
        else if (e.key === 'Escape' || e.key === 'ArrowDown' && from === to && !value.slice(to).includes('\n')) { e.preventDefault(); this.leave(holder); }
        else if (e.key === 'ArrowUp' && from === to && !value.slice(0, from).includes('\n')) { e.preventDefault(); this.leave(holder, true); }
        else if (e.key === 'Backspace' && !value) { e.preventDefault(); this.leave(holder, true); holder.remove(); this.changed(); }
        else if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) return;
        e.stopPropagation();
      });
      return holder;
    }
    // The picker (picker.js) of the language of code. One that is not offered is an option while it is the language.
    language(holder, area, set) {
      const option = (value, text = value, also = '') => { const o = make('option', { value, textContent: text }); o.dataset.also = also; return o; };
      const none = option('none', 'None');
      const select = make('select', {}, option('', 'Language'), none, ...LANGUAGES.map(([name, also]) => option(name.toLowerCase(), name.replace('-', ' '), also)));
      Object.assign(select.dataset, { picker: 'find', pickerFind: 'Find a language', pickerWidth: 208 });
      select.setAttribute('aria-label', 'Language');
      const field = make('span', { className: 'code-language' }, select);
      field.show = lang => {
        const is = o => o.value === lang.toLowerCase() || o.dataset.also === lang.toLowerCase();
        select.querySelector('[data-own]')?.remove();
        if (![...select.options].some(is)) { const own = option(lang); own.dataset.own = ''; none.after(own); }
        [...select.options].find(is).selected = true;
        none.hidden = !lang;
        enhancePickers(field);
      };
      select.addEventListener('change', () => { set(select.value === 'none' ? '' : select.value); area.focus(); });
      field.addEventListener('input', e => e.stopPropagation());
      field.addEventListener('keydown', e => { if (e.key === 'Escape') { e.preventDefault(); area.focus(); } e.stopPropagation(); });
      return field;
    }
    addCode(lang = '') {
      const at = this.here(), holder = this.code('', lang);
      at.deleteContents();
      at.insertNode(holder);
      if (!holder.nextSibling || holder.nextSibling.data === '' && !holder.nextSibling.nextSibling) this.append(make('br'));
      this.changed();
      holder.querySelector('textarea').focus();
    }

    // ----- what is typed -----
    before() {  // the text of the line up to the caret, when that is in a text
      this.normalize();
      const s = getSelection(), n = s.anchorNode;
      return s.isCollapsed && n?.nodeType === Node.TEXT_NODE && this.contains(n) ? [n, n.data.slice(0, s.anchorOffset)] : [null, ''];
    }
    key(e) {
      if (e.target !== this || e.isComposing) return;
      if (e.altKey && e.code === 'Equal') { e.preventDefault(); e.stopImmediatePropagation(); this.addMath(); return; }
      if (e.key === 'Enter' && !e.ctrlKey && !e.metaKey && !e.altKey) { this.fence(e); return; }
      const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (step && !e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey) {  // into the formula beside the caret
        const r = this.here(), n = r.startContainer, end = step < 0 ? 0 : n.length;
        const beside = n === this ? this.childNodes[r.startOffset - (step < 0)] : r.startOffset === end ? n[step < 0 ? 'previousSibling' : 'nextSibling'] : null;
        const field = getSelection().isCollapsed && beside?.dataset?.math != null && beside.querySelector('math-field');
        if (field) { e.preventDefault(); field.focus(); field.position = step < 0 ? field.lastOffset : 0; }
      }
    }
    // Enter after ``` at the end of a line begins code, in the language named there.
    fence(e) {
      const [n, before] = this.before(), found = before.match(/(?:^|\s)```([\w+#-]*)$/);
      if (!found || !/^(\n|$)/.test(n.data.slice(before.length))) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      this.over(n, found.index, before.length + (n.data[before.length] === '\n'));
      this.addCode(found[1]);
    }
    over(n, from, to) {
      const r = document.createRange();
      r.setStart(n, from);
      r.setEnd(n, to);
      getSelection().removeAllRanges();
      getSelection().addRange(r);
    }
    typed(e) {
      if (!/^insert(Text|CompositionText)$/.test(e.inputType)) return;
      const [n, before] = this.before();
      if (before.endsWith('$')) mathlive().catch(() => {});
      if (!/(?<!\$)\$\$$/.test(before)) return;
      this.over(n, before.length - 2, before.length);
      this.addMath(true);
    }
  }
  customElements.define('write-box', Box);

  // The formulas are drawn as an answer's are.
  async function show(text, to) {
    const found = parts(text), formulas = [];
    to.replaceChildren(...found.map(([kind, what, lang]) => {
      if (kind === 'text') return what;
      if (kind === 'code') {
        const code = make('code', { textContent: what });
        const pre = make('pre', {}, code);
        if (!lang) return pre;
        pre.dataset.lang = lang;
        // The code may have been fitted, its lines made elements, before its colours arrive.
        paint(what, lang).then(html => { if (html == null) return; code.innerHTML = html; if (pre.matches('.is-long')) codeWrap.lines(code); });
        return pre;
      }
      const e = make('span', { textContent: `$${what}$` });
      formulas.push([e, what]);
      return e;
    }));
    if (!formulas.length) return;
    try {
      const reply = await fetch('/_library/ask/render', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: formulas.map(f => `$${f[1]}$`).join('\n\n') }) });
      const drawn = make('div', { innerHTML: (await reply.json()).html }).querySelectorAll('p');
      if (drawn.length === formulas.length) formulas.forEach(([e], i) => e.replaceChildren(...drawn[i].childNodes));
    } catch {}
  }
  return { show };
})();
