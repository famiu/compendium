function afterOpen(opened) {
  const session = activeSession();
  let screen = screenFromHash() || "study";
  if (session && session.type === "exam" && session.deadline)
    screen = "session";
  App.browse = null;
  App.review = null;
  App.sheetStatus = sheetStatus(App.bank.deck);
  setLastRenderedScreen("");
  go(allowedScreen(screen), { replace: true });
  if (opened.reset)
    toast(
      `${plural(opened.reset, "question")} had ${opened.reset === 1 ? "its" : "their"} answer changed in the quiz and ${opened.reset === 1 ? "starts" : "start"} fresh.`,
    );
  else if (session && App.screen === "session")
    toast("Your exam is still running.");
}

function showStartupError(message) {
  document
    .getElementById("root")
    .replaceChildren(
      h(
        "main",
        { class: "page" },
        h(
          "section",
          { class: "empty" },
          h("h1", { text: "Couldn’t open this quiz" }),
          h("p", { text: message }),
        ),
      ),
    );
}

function routeFromHash() {
  const screen = allowedScreen(screenFromHash());
  if (`#/${screen}` !== location.hash)
    history.replaceState(null, "", `#/${screen}`);
  // Re-render unless this screen is already the one drawn.
  if (!(screen === App.screen && lastRenderedScreen === screen)) {
    clearTimeout(autoAdvanceTimer);
    App.screen = screen;
    render({ top: true });
  }
}

function onStorageChange(event) {
  if (event.key === `${PREFIX}prefs` || event.key === THEME_KEY) {
    loadPrefs();
    render();
    return;
  }
  if (!App.bank || event.key !== PREFIX + App.bank.ns || !event.newValue)
    return;
  let stored = null;
  try {
    stored = JSON.parse(event.newValue);
  } catch {
    return;
  }
  if (mergeStoredDb(stored) && App.screen !== "session" && !isDialogOpen())
    render();
}

// A page keeps its progress under a key derived from its own path: rebuilding
// the page in place keeps it, and pages at other paths never share it, even in
// browsers where every file: page shares one storage area.
function pageProgressKey() {
  return `page-${hashString(decodeURIComponent(location.pathname))}`;
}

function boot() {
  loadPrefs();
  darkSchemeQuery.addEventListener("change", () => {
    if (App.prefs.theme === "auto") {
      applyPrefs();
      render();
    }
  });
  wideLayoutQuery.addEventListener("change", () => {
    if (App.screen === "session") render();
  });
  document.addEventListener("keydown", handleSessionKeydown);
  // Caught first: a text field and the Library's Ask keep other keys to themselves.
  window.addEventListener(
    "keydown",
    (event) => {
      if (event.key !== "/" || !(event.ctrlKey || event.metaKey) || event.altKey)
        return;
      event.preventDefault();
      if (!event.repeat && !isDialogOpen()) openHelp();
    },
    true,
  );
  window.addEventListener("popstate", routeFromHash);
  window.addEventListener("hashchange", routeFromHash);
  window.addEventListener("pagehide", saveNow);
  window.addEventListener("storage", onStorageChange);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) saveNow();
    else tickSessionClock();
  });
  setInterval(tickSessionClock, 1e3);
  const embedded = document.getElementById("bank-data");
  if (embedded)
    try {
      afterOpen(
        openBank(JSON.parse(embedded.textContent), pageProgressKey()),
      );
    } catch (error) {
      showStartupError(
        `The quiz inside this file is damaged. ${error.message}`,
      );
    }
  else showStartupError("There is no quiz inside this file.");
}
