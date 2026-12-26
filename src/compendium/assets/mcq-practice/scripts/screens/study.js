function segmented(label, choices, current, onChange, focusPrefix) {
  return h(
    "div",
    { class: "segmented", role: "group", "aria-label": label },
    choices.map(([value, text]) =>
      h(
        "button",
        {
          class: "segment",
          "aria-pressed": String(value === current),
          data: { fk: `${focusPrefix}-${value}` },
          onclick: () => onChange(value),
        },
        text,
      ),
    ),
  );
}

function sheetStatus(deck) {
  return new Map(
    deck.questions.map((question) => [
      question.id,
      recordStatus(recordFor(question.id)),
    ]),
  );
}

// Coming back to Study, the dots whose status changed since it was last shown start as they
// were and fill with the new status one by one.
function fillChangedDots(field, before) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const changed = [...field.querySelectorAll(".dot")].filter((dot) => {
    dot.status = App.sheetStatus.get(dot.dataset.q);
    return before.get(dot.dataset.q) !== dot.status;
  });
  const step = Math.min(110, 1800 / changed.length);
  changed.forEach((dot, index) => {
    const fill = h("i", { class: `dot is-${dot.status}` });
    fill.style.animationDelay = `${600 + index * step}ms`;
    dot.className = `dot is-${before.get(dot.dataset.q)}`;
    dot.append(fill);
    fill.addEventListener("animationend", () => {
      dot.className = `dot is-${dot.status}`;
      fill.remove();
    });
  });
}

function progressSheet(deck, summary) {
  const before = App.sheetStatus;
  App.sheetStatus = sheetStatus(deck);
  const legend = [
    ["solid", summary.solid, "solid"],
    ["learning", summary.learning, "learning"],
    ["weak", summary.weak, summary.weak === 1 ? "needs work" : "need work"],
    ["new", summary.new, "new"],
  ];
  const browseStatus = (filter) => {
    App.browse = {
      search: "",
      filter: filter,
      section: -1,
      shown: 30,
      focus: "",
    };
    go("browse");
  };
  let field;
  // Above 900 questions individual dots get too small, so a proportional bar is shown instead.
  if (deck.questions.length <= 900) {
    field = h(
      "div",
      {
        class: "sheet-field",
        role: "img",
        "aria-label": `${summary.solid} solid, ${summary.learning} learning, ${summary.weak} needing work, ${summary.new} new`,
      },
      deck.sections.map((section) =>
        h(
          "span",
          { class: "sheet-group", title: section.title },
          section.questions.map((question) =>
            h("i", {
              class: `dot is-${recordStatus(recordFor(question.id))}`,
              title: `${clip(question.stem, 90)} (${STATUS_LABELS[recordStatus(recordFor(question.id))].toLowerCase()})`,
              data: { q: question.id },
            }),
          ),
        ),
      ),
    );
    field.addEventListener("click", (event) => {
      const questionId = event.target.dataset?.q;
      if (!questionId || examRunning()) return;
      App.browse = {
        search: "",
        filter: "all",
        section: -1,
        shown: 30,
        focus: questionId,
      };
      go("browse");
    });
    // --i staggers the dots' entrance animation.
    let index = 0;
    for (const dot of field.querySelectorAll(".dot"))
      dot.style.setProperty("--i", String(index++));
    if (lastRenderedScreen !== "study") fillChangedDots(field, before);
  } else
    field = h(
      "div",
      {
        class: "sheet-bar",
        role: "img",
        "aria-label": `${summary.solid} solid, ${summary.learning} learning, ${summary.weak} needing work, ${summary.new} new`,
      },
      legend
        .filter(([, count]) => count)
        .map(([status, count]) =>
          h("i", {
            class: `is-${status}`,
            style: { "flex-grow": String(count) },
          }),
        ),
    );
  const density =
    deck.questions.length <= 80
      ? " is-roomy"
      : deck.questions.length <= 300
        ? " is-medium"
        : "";
  return h(
    "section",
    {
      class: `sheet${density}${lastRenderedScreen !== "study" ? " is-fresh" : ""}`,
      "aria-label": "How well you know this quiz",
    },
    field,
    h(
      "div",
      { class: "sheet-legend" },
      legend.map(([status, count, text]) =>
        h(
          "button",
          {
            class: "legend-item",
            disabled: examRunning() || !count,
            title: count
              ? `Browse these ${count === 1 ? "question" : "questions"}`
              : null,
            data: { fk: `legend-${status}` },
            onclick: () => browseStatus(status === "new" ? "unseen" : status),
          },
          h("i", { class: `dot is-${status}` }),
          h("b", { text: String(count) }),
          ` ${text}`,
        ),
      ),
    ),
  );
}

function resumeBlock() {
  const session = activeSession();
  if (!session) return null;
  const counts = sessionCounts(session);
  const isExam = session.type === "exam";
  const secondsLeft =
    isExam && session.deadline
      ? Math.max(0, Math.ceil((session.deadline - Date.now()) / 1e3))
      : 0;
  const progressText = `${counts.answered} of ${counts.total} answered${counts.retriesLeft ? `, ${plural(counts.retriesLeft, "retry", "retries")} waiting` : ""}`;
  return h(
    "section",
    { class: "resume", "aria-label": "Session in progress" },
    h(
      "div",
      { class: "resume-text" },
      h("strong", {
        text: isExam
          ? "Exam in progress"
          : `${session.label || "Practice"} in progress`,
      }),
      h(
        "span",
        null,
        progressText,
        isExam && session.deadline
          ? h(
              "span",
              { class: "resume-clock" },
              ", ",
              renderClock(h("span", { id: "resume-clock" }), secondsLeft),
              " left",
            )
          : null,
      ),
    ),
    h(
      "div",
      { class: "resume-actions" },
      h(
        "button",
        {
          class: "btn",
          data: { fk: "discard" },
          onclick: async () => {
            if (
              await confirmBox(
                "Discard this session?",
                isExam
                  ? "You’ll lose your exam answers. They won’t count toward your score."
                  : "The remaining questions are dropped. Answers you already gave stay in your history.",
                "Discard",
                "danger",
              )
            ) {
              sessionDiscard();
              render();
            }
          },
        },
        "Discard",
      ),
      h(
        "button",
        {
          class: "btn btn-primary",
          data: { fk: "resume" },
          onclick: () => go("session"),
        },
        isExam ? "Return to exam" : "Resume",
      ),
    ),
  );
}

function studyNowBlock() {
  const config = App.config;
  const allCount = countMatching("all", config.sections);
  const sessionSize = Number(config.count) || allCount;
  const rows = STUDY_PRESETS.map((preset) => {
    const available =
      preset.id === "smart"
        ? allCount
        : countMatching(preset.filter, config.sections);
    if (preset.id === "starred" && !available) return null;
    const shown = Math.min(sessionSize, available);
    let text = preset.text;
    if (!available) {
      if (preset.id === "weak")
        text = "No questions need work in these sections.";
      else if (preset.id === "new")
        text = "You’ve answered every question in these sections.";
    }
    return h(
      "button",
      {
        class: `study-row${preset.id === "smart" ? " is-lead" : ""}`,
        disabled: !available,
        data: { fk: `preset-${preset.id}` },
        onclick: () => startPreset(preset),
      },
      h("span", { class: "study-name", text: preset.title }),
      h("span", { class: "study-text", text: text }),
      h(
        "span",
        { class: "study-count" },
        available
          ? [
              h("b", { text: String(shown) }),
              preset.id !== "smart" && available > shown
                ? h("small", { text: `of ${available}` })
                : h("small", {
                    text: shown === 1 ? "question" : "questions",
                  }),
            ]
          : h("small", { text: "None" }),
      ),
    );
  });
  rows.push(
    h(
      "button",
      {
        class: "study-row",
        data: { fk: "preset-exam" },
        onclick: () => openSessionBuilder("exam"),
      },
      h("span", { class: "study-name", text: "Mock exam" }),
      h("span", {
        class: "study-text",
        text: "Answers stay hidden until you submit. Set a time limit if you like.",
      }),
      h("span", { class: "study-count" }, h("small", { text: "Set up" })),
    ),
    h(
      "button",
      {
        class: "study-row",
        data: { fk: "preset-custom" },
        onclick: () => openSessionBuilder(""),
      },
      h("span", { class: "study-name", text: "Custom session" }),
      h("span", {
        class: "study-text",
        text: "Choose the mode, questions, order and session length.",
      }),
      h("span", { class: "study-count" }, h("small", { text: "Set up" })),
    ),
  );
  return h(
    "section",
    { class: "block", "aria-labelledby": "study-now" },
    h(
      "div",
      { class: "block-head" },
      h("h2", { id: "study-now", text: "Study now" }),
      h(
        "div",
        { class: "size-pick" },
        h("span", { text: "Questions per session", "aria-hidden": "true" }),
        segmented(
          "Questions per session",
          COUNT_CHOICES.map((count) => [count, sessionSizeLabel(count)]),
          config.count,
          (count) => {
            config.count = count;
            saveSoon();
            render();
          },
          "size",
        ),
      ),
    ),
    h("div", { class: "study-list" }, rows),
  );
}

function miniBar(counts) {
  return h(
    "span",
    { class: "mini-bar", "aria-hidden": "true" },
    ["solid", "learning", "weak", "new"]
      .filter((status) => counts[status])
      .map((status) =>
        h("i", {
          class: `is-${status}`,
          style: { "flex-grow": String(counts[status]) },
        }),
      ),
  );
}

function sectionsBlock() {
  const { deck } = App.bank;
  const config = App.config;
  const canChoose = deck.sections.length > 1;
  const ticked = new Set(config.sections);
  const allTicked = ticked.size === deck.sections.length;
  const setSections = (sections) => {
    config.sections = sections.length
      ? sections
      : deck.sections.map((section, index) => index);
    saveSoon();
    render();
  };
  const rows = deck.sections.map((section, sectionIndex) => {
    const counts = { solid: 0, learning: 0, weak: 0, new: 0 };
    for (const question of section.questions)
      counts[recordStatus(recordFor(question.id))] += 1;
    const total = section.questions.length;
    const checkboxId = `section-${sectionIndex}`;
    const countsText = `${counts.solid} solid, ${counts.learning} learning, ${counts.weak} needing work, ${counts.new} new`;
    return h(
      "li",
      { class: `section-row${ticked.has(sectionIndex) ? "" : " is-off"}` },
      canChoose
        ? h("input", {
            type: "checkbox",
            id: checkboxId,
            class: "check",
            checked: ticked.has(sectionIndex),
            data: { fk: checkboxId },
            onchange: (event) => {
              const next = new Set(config.sections);
              if (event.target.checked) next.add(sectionIndex);
              else next.delete(sectionIndex);
              if (!next.size) {
                toast("Select at least one section.");
                render();
                return;
              }
              setSections([...next].sort((a, b) => a - b));
            },
          })
        : null,
      h(canChoose ? "label" : "span", {
        class: "section-name",
        htmlFor: canChoose ? checkboxId : null,
        text: section.title,
      }),
      h(
        "span",
        { class: "section-meter", title: countsText },
        miniBar(counts),
        h("span", { class: "visually-hidden", text: countsText }),
      ),
      h(
        "span",
        { class: "section-count" },
        `${counts.solid} of ${total} solid`,
        counts.weak ? h("em", { text: `${counts.weak} to fix` }) : null,
      ),
      h(
        "button",
        {
          class: "btn btn-small",
          "aria-label": `Practice ${section.title}`,
          data: { fk: `practice-${sectionIndex}` },
          onclick: () =>
            startPreset(
              { ...STUDY_PRESETS[0], title: section.title, section: true },
              [sectionIndex],
            ),
        },
        "Practice",
      ),
    );
  });
  return h(
    "section",
    { class: "block", "aria-labelledby": "sections-title" },
    h(
      "div",
      { class: "block-head" },
      h("h2", { id: "sections-title", text: "Sections" }),
      canChoose && !allTicked
        ? h(
            "button",
            {
              class: "btn btn-quiet btn-small",
              data: { fk: "sections-all" },
              onclick: () =>
                setSections(deck.sections.map((section, index) => index)),
            },
            "Select all",
          )
        : null,
    ),
    canChoose
      ? h("p", {
          class: "block-note",
          text: allTicked
            ? "“Study now” uses all sections. Deselect any you want to skip."
            : `“Study now” draws from the ${plural(ticked.size, "ticked section")} only.`,
        })
      : null,
    h("ul", { class: "section-list" }, rows),
  );
}

function todayBlock() {
  const todays = App.db.history.filter((entry) => isToday(entry.at));
  const answeredToday = App.db.daily[localDateKey(Date.now())] || 0;
  const recent = (todays.length ? todays : App.db.history).slice(-6).reverse();
  const entryLabel = (entry) =>
    entry.label || (entry.type === "exam" ? "Exam" : "Practice");
  return h(
    "section",
    { class: "block side-block", "aria-labelledby": "today-title" },
    h("h2", { id: "today-title", text: "Today" }),
    h(
      "p",
      { class: "today-total" },
      answeredToday
        ? [
            h("b", { text: String(answeredToday) }),
            ` ${answeredToday === 1 ? "answer" : "answers"}`,
            todays.length
              ? [
                  " in ",
                  h("b", { text: String(todays.length) }),
                  ` finished ${todays.length === 1 ? "session" : "sessions"}`,
                ]
              : null,
          ]
        : "Nothing answered yet today.",
    ),
    recent.length
      ? [
          todays.length
            ? null
            : h("h3", { class: "side-sub", text: "Earlier" }),
          h(
            "ul",
            { class: "history" },
            recent.map((entry) =>
              h(
                "li",
                null,
                h(
                  "span",
                  { class: "history-what" },
                  h("b", { text: entryLabel(entry) }),
                  h("small", {
                    text: todays.length
                      ? timeOfDay(entry.at)
                      : whenText(entry.at),
                  }),
                ),
                h(
                  "span",
                  { class: "history-score" },
                  h(
                    "span",
                    { class: "score-bar", "aria-hidden": "true" },
                    h("i", {
                      style: { width: `${percent(entry.correct, entry.n)}%` },
                    }),
                  ),
                  h("b", { text: `${entry.correct} of ${entry.n}` }),
                ),
              ),
            ),
          ),
        ]
      : null,
    App.db.lastResult
      ? h(
          "button",
          {
            class: "btn btn-quiet btn-small",
            disabled: examRunning(),
            data: { fk: "last-results" },
            onclick: () => go("results"),
          },
          "Open the latest results",
        )
      : null,
  );
}

screenBuilders.study = () => {
  const { deck } = App.bank;
  const summary = summarize(deck, App.db);
  return pageShell(
    resumeBlock(),
    progressSheet(deck, summary),
    h(
      "div",
      { class: "columns" },
      h("div", { class: "col-main" }, studyNowBlock(), sectionsBlock()),
      h("aside", { class: "col-side" }, todayBlock()),
    ),
    h(
      "footer",
      { class: "page-foot" },
      h("p", {
        text: "This browser saves progress separately for each quiz.",
      }),
    ),
  );
};
