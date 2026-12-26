const darkSchemeQuery = window.matchMedia(
    "(prefers-color-scheme: dark)",
  ),
  THEME_KEY = "compendium.theme", // shared with the documents and the Library
  TEXT_SIZES = [1, 1.12, 1.25],
  TEXT_SIZE_LABELS = ["Standard", "Large", "Largest"];

function effectiveTheme() {
  if (App.prefs.theme === "auto")
    return darkSchemeQuery.matches ? "dark" : "light";
  return App.prefs.theme;
}

function applyPrefs() {
  document.documentElement.dataset.theme = effectiveTheme();
  document.documentElement.style.setProperty(
    "--reading",
    String(App.prefs.size),
  );
}

function loadPrefs() {
  const saved = readStore(`${PREFIX}prefs`, null);
  if (saved && typeof saved == "object") {
    if (TEXT_SIZES.includes(saved.size)) App.prefs.size = saved.size;
    App.prefs.autoAdvance = saved.autoAdvance === true;
    App.prefs.rail = saved.rail === true;
  }
  App.prefs.theme = "auto";
  try {
    const theme = localStorage.getItem(THEME_KEY);
    if (theme === "light" || theme === "dark") App.prefs.theme = theme;
  } catch {
    // Without storage the page follows the system.
  }
  applyPrefs();
}

function toggleTheme() {
  App.prefs.theme = effectiveTheme() === "dark" ? "light" : "dark";
  // A choice that matches the system setting goes back to following it.
  if ((App.prefs.theme === "dark") === darkSchemeQuery.matches)
    App.prefs.theme = "auto";
  try {
    if (App.prefs.theme === "auto") localStorage.removeItem(THEME_KEY);
    else localStorage.setItem(THEME_KEY, App.prefs.theme);
  } catch {
    // The choice lasts until the page is left.
  }
  applyPrefs();
  render();
}

function setTextSize(index) {
  App.prefs.size = TEXT_SIZES[index];
  savePrefs();
  applyPrefs();
}

window.reading = {
  switchTheme: toggleTheme,
  size: {
    percent: () => Math.round(App.prefs.size * 100),
    can: (by) => TEXT_SIZES.indexOf(App.prefs.size) + by in TEXT_SIZES,
    set: (by) =>
      setTextSize(by ? TEXT_SIZES.indexOf(App.prefs.size) + by : 0),
  },
};

function cycleTextSize() {
  const next = (TEXT_SIZES.indexOf(App.prefs.size) + 1) % TEXT_SIZES.length;
  setTextSize(next);
  toast(`Text size: ${TEXT_SIZE_LABELS[next].toLowerCase()}`);
}
