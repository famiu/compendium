"""The embedded JavaScript engine (V8), with what pages are drawn with: KaTeX, Graphviz
(viz.js) and Shiki."""

import asyncio
import atexit
import contextlib
import html
import os
import threading
import time
from functools import cache, wraps

from compendium import ASSETS


class WrittenTo(asyncio.SelectorEventLoop):  # ty: ignore[unsupported-base]  # another class on each system
    """An event loop that other threads wake with write instead of send, which an agent's
    sandbox may refuse; the loop would then sleep for ever."""

    def _write_to_self(self) -> None:
        if self._csock is not None:
            with contextlib.suppress(OSError):
                os.write(self._csock.fileno(), b"\0")


@contextlib.contextmanager
def v8():
    """A bare V8 context."""
    from py_mini_racer import mini_racer

    if os.name != "posix":
        with mini_racer() as ctx:
            yield ctx
        return
    loop = WrittenTo()
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()
    try:
        with mini_racer(loop) as ctx:
            yield ctx
    finally:
        loop.call_soon_threadsafe(loop.stop)
        thread.join()
        loop.close()


def once(start):
    """start, run by the first thread to call it while the others wait for what it returns, which is kept."""
    lock, kept = threading.Lock(), cache(start)

    @wraps(start)
    def get():
        with lock:
            return kept()

    return get


@once
def engine():
    """One V8 context per process with KaTeX and Graphviz (viz.js) loaded."""
    made = v8()
    ctx = made.__enter__()
    atexit.register(made.__exit__, None, None, None)
    # viz.js decodes its WebAssembly with atob, which a bare V8 lacks.
    ctx.eval("""globalThis.atob = function (s) {
      var c = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/', o = [], b = 0, n = 0;
      for (var i = 0; i < s.length; i++) { var v = c.indexOf(s[i]); if (v < 0) continue;
        b = (b << 6) | v; n += 6; if (n >= 8) { n -= 8; o.push(String.fromCharCode((b >> n) & 255)); } }
      return o.join(''); };""")
    ctx.eval((ASSETS / "js" / "katex.min.js").read_text(encoding="utf-8"))
    ctx.eval((ASSETS / "js" / "viz-standalone.js").read_text(encoding="utf-8"))
    ctx.eval("globalThis.viz = null; Viz.instance().then(v => { viz = v; });")
    for _ in range(500):
        if ctx.eval("viz !== null"):
            break
        time.sleep(0.01)
    else:
        raise RuntimeError("Graphviz (viz.js) did not start")
    ctx.eval("""globalThis.tex = function (src, display) {
      try { return {html: katex.renderToString(src, {displayMode: display, output: 'mathml',
                    throwOnError: true, strict: 'ignore'})}; }
      catch (e) { return {error: String(e.message || e)}; } };
    globalThis.texs = function (items) { return items.map(function (i) { return tex(i[0], i[1]); }); };
    globalThis.graph = function (src) {
      // Graphviz measures text with the metrics it has built in; Helvetica's are close to
      // those of IBM Plex Sans, which the page draws its labels in (content.css).
      var font = {fontname: 'Helvetica', fontsize: 12};
      var r = viz.render(src, {format: 'svg', graphAttributes: font, nodeAttributes: font, edgeAttributes: font});
      // An edge or a label that it could not draw is an error in a drawing that otherwise succeeds.
      if (r.status !== 'success' || r.errors.some(function (e) { return e.level === 'error'; }))
        return {error: r.errors.map(function (e) { return e.message.trim(); }).join('; ')};
      return {svg: r.output}; };""")
    return ctx


@once
def shiki():
    """The engine with Shiki loaded too, for colouring code; loaded the first
    time a page has code in a language."""
    ctx = engine()
    ctx.eval((ASSETS / "js" / "shiki.min.js").read_text(encoding="utf-8") + "\n0")
    return ctx


def highlight(code: str, lang: str) -> str:
    """The code as HTML, its tokens in spans of the classes that tokens.css colours when
    Shiki has the language."""
    out = shiki().call("highlight", code, lang.lower()) if lang else None
    return html.escape(code) if out is None else out
