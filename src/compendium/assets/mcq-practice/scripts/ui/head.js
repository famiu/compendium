function examRunning() {
  const session = activeSession();
  return !!(session && session.type === "exam");
}

function bankMenuItems() {
  return [
    {
      label: "Help",
      run: openHelp,
    },
    "rule",
    {
      label: "Advance after a correct answer",
      note: App.prefs.autoAdvance ? "On" : "Off",
      run: () => {
        App.prefs.autoAdvance = !App.prefs.autoAdvance;
        savePrefs();
        toast(
          App.prefs.autoAdvance
            ? "Practice now advances automatically after a correct answer."
            : "Practice now waits for you after every answer.",
        );
      },
    },
    "rule",
    {
      label: "Back up progress",
      run: downloadProgressBackup,
    },
    {
      label: "Restore progress",
      run: promptRestoreProgress,
    },
    "rule",
    {
      label: "Reset progress",
      danger: true,
      run: promptResetProgress,
    },
  ];
}

// The page's controls, beside the bank's title. Where the Library shows the page, its menu has
// those of the text and the theme (window.reading), and the rest go beside its trail.
function pageTools() {
  const isDark = effectiveTheme() === "dark";
  const reading = [
    h(
      "button",
      {
        class: "tb-btn",
        "aria-label": `Text size: ${TEXT_SIZE_LABELS[TEXT_SIZES.indexOf(App.prefs.size)].toLowerCase()}. Change`,
        title: "Text size",
        data: { fk: "size" },
        onclick: cycleTextSize,
      },
      "Aa",
    ),
    h(
      "button",
      {
        class: "tb-btn",
        "aria-label": isDark ? "Switch to light theme" : "Switch to dark theme",
        title: isDark ? "Light theme" : "Dark theme",
        data: { fk: "theme" },
        onclick: toggleTheme,
      },
      icon(isDark ? "sun" : "moon", 19),
    ),
  ];
  const bank = menuButton(
    h(
      "button",
      {
        class: "tb-btn",
        "aria-label": "Quiz options",
        title: "Quiz options",
        data: { fk: "bank-menu" },
      },
      icon("more", 20),
    ),
    bankMenuItems,
  );
  const beside = document.querySelector(".app-tools");
  if (!beside) return h("div", { class: "tools" }, reading, bank);
  beside.replaceChildren(bank);
  return null;
}

// The bank's title and the tabs of its screens, over all of them but a session.
function bankHead() {
  const { deck } = App.bank;
  const summary = summarize(deck, App.db);
  const accuracyText = summary.firstTries
    ? `${percent(summary.firstCorrect, summary.firstTries)}% right on the first try`
    : "";
  const tab = (screen, label) => {
    const locked =
      examRunning() && (screen === "browse" || screen === "results");
    return h(
      "button",
      {
        "aria-current": App.screen === screen ? "page" : null,
        "aria-disabled": locked ? "true" : null,
        title: locked ? "Available after you submit the exam" : null,
        data: { fk: `nav-${screen}` },
        onclick: () => go(screen, { replace: true }),
      },
      label,
    );
  };
  return [
    h(
      "header",
      { class: "bank-head" },
      h(
        "div",
        null,
        h("h1", { text: deck.title }),
        deck.subtitle
          ? h("p", { class: "bank-sub", text: deck.subtitle })
          : null,
        h("p", {
          class: "bank-meta",
          text: `${plural(summary.total, "question")} in ${plural(deck.sections.length, "section")}${summary.attempted ? `. ${summary.attempted === summary.total ? "All" : summary.attempted} seen, ${accuracyText}.` : ". Nothing answered yet."}${summary.solid === summary.total ? " Every question is solid." : ""}`,
        }),
      ),
      pageTools(),
    ),
    h(
      "div",
      { class: "tabrow" },
      h(
        "nav",
        { class: "tabs", "aria-label": "Sections of this quiz" },
        tab("study", "Study"),
        tab("browse", "Browse"),
        tab("results", "Results"),
      ),
    ),
  ];
}

function storageBanner() {
  if (App.storageOk) return null;
  return h(
    "div",
    {
      class: "notice is-bad",
      role: "alert",
    },
    h("span", {
      text: "This browser is not saving your progress. Back it up before you close this page.",
    }),
    h(
      "button",
      {
        class: "btn btn-small",
        onclick: downloadProgressBackup,
      },
      "Back up progress",
    ),
  );
}
