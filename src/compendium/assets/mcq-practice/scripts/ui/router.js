const SCREENS = ["study", "session", "browse", "results"],
  screenBuilders = {};

let lastRenderedScreen = "";

function screenFromHash() {
  const name = location.hash.replace(/^#\/?/, "");
  return SCREENS.includes(name) ? name : "";
}

function allowedScreen(screen) {
  if (!App.bank) return "study";
  if (
    !SCREENS.includes(screen) ||
    (screen === "session" && !activeSession()) ||
    ((screen === "browse" || screen === "results") && examRunning())
  )
    return "study";
  return screen || "study";
}

function go(screen, { replace = false } = {}) {
  if ((screen === "browse" || screen === "results") && examRunning()) {
    toast("Submit your exam first. Answers stay hidden until then.");
    return;
  }
  const target = allowedScreen(screen);
  App.screen = target;
  const hash = `#/${target}`;
  if (location.hash !== hash)
    try {
      if (replace) history.replaceState(null, "", hash);
      else history.pushState(null, "", hash);
    } catch {
      location.hash = hash;
    }
  render({
    top: true,
  });
}

// Focus is carried across re-renders through data-fk keys on elements.
function render({ top = false, focus = "" } = {}) {
  const root = document.getElementById("root");
  if (!root) return;
  const active = document.activeElement;
  const focusKey =
    focus ||
    (active && active !== document.body ? active.dataset.fk : "");
  const scrollY = window.scrollY;
  const screenChanged = lastRenderedScreen !== App.screen;
  document.body.dataset.screen = App.screen;
  const build = screenBuilders[App.screen];
  root.replaceChildren(...[].concat(build ? build() : []).filter(Boolean));
  lastRenderedScreen = App.screen;
  if (top || screenChanged) window.scrollTo(0, 0);
  else window.scrollTo(0, scrollY);
  if (focusKey) {
    const target = document.querySelector(`[data-fk="${CSS.escape(focusKey)}"]`);
    if (target)
      target.focus({
        preventScroll: true,
      });
  }
}

function pageShell(...content) {
  return [
    h(
      "main",
      {
        class: "page",
        id: "main",
      },
      storageBanner(),
      bankHead(),
      h("div", { class: "tabbed" }, content),
    ),
  ];
}

function setLastRenderedScreen(value) {
  lastRenderedScreen = value;
}
