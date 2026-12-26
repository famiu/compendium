function openSessionBuilder(sessionType) {
  const { deck } = App.bank;
  const draft = { ...App.config, sections: App.config.sections.slice() };
  if (sessionType) draft.sessionType = sessionType;
  if (sessionType === "exam") {
    draft.filter = "all";
    draft.search = "";
  }
  const fields = h("div", { class: "builder" });
  const note = h("p", { class: "builder-note", "aria-live": "polite" });
  let startButton;
  let units = [];
  const updateSummary = () => {
    units = pickUnits(draft);
    const total = countUnitQuestions(units);
    note.textContent = total
      ? `${plural(total, "question")}${units.some((unit) => unit.kind === "set") ? ". Questions that share a setup stay together." : ""}`
      : "No questions match these choices.";
    if (startButton) {
      startButton.disabled = !total;
      startButton.textContent =
        draft.sessionType === "exam" ? "Start exam" : "Start practice";
    }
  };
  const field = (label, control, hint) =>
    h(
      "div",
      { class: "field" },
      h("span", { class: "field-label", text: label }),
      control,
      hint ? h("p", { class: "field-hint", text: hint }) : null,
    );
  // Rebuilds every field; the focused control is restored from fields.dataset.focus.
  const renderFields = () => {
    const isExam = draft.sessionType === "exam";
    const ticked = new Set(draft.sections);
    const setMinutesPerQuestion = (minutesEach) => {
      const total = countUnitQuestions(pickUnits(draft));
      draft.minutes = String(
        Math.min(600, Math.max(1, Math.round(total * minutesEach))),
      );
      renderFields();
    };
    fields.replaceChildren(
      ...[
        field(
          "Mode",
          segmented(
            "Mode",
            [
              ["practice", "Practice"],
              ["exam", "Exam"],
            ],
            draft.sessionType,
            (mode) => {
              draft.sessionType = mode;
              renderFields();
            },
            "b-mode",
          ),
          isExam
            ? "See answers and available explanations after you submit."
            : "See the answer and any explanation after each question.",
        ),
        field(
          "Questions to include",
          h(
            "select",
            {
              class: "input",
              "aria-label": "Questions to include",
              data: { fk: "b-filter" },
              onchange: (event) => {
                draft.filter = event.target.value;
                renderFields();
              },
            },
            FILTERS.map((filter) =>
              h("option", {
                value: filter,
                selected: draft.filter === filter,
                text: FILTER_LABELS[filter],
              }),
            ),
          ),
        ),
        field(
          "Only questions containing",
          h("input", {
            class: "input",
            type: "search",
            value: draft.search,
            placeholder: "A word from the question, options or explanation",
            "aria-label": "Only questions containing",
            data: { fk: "b-search" },
            oninput: (event) => {
              draft.search = event.target.value;
              updateSummary();
            },
          }),
        ),
        deck.sections.length > 1
          ? field(
              "Sections",
              h(
                "div",
                { class: "builder-sections" },
                h(
                  "div",
                  { class: "builder-sections-tools" },
                  h(
                    "button",
                    {
                      class: "btn btn-quiet btn-small",
                      data: { fk: "b-all" },
                      onclick: () => {
                        draft.sections = deck.sections.map(
                          (section, index) => index,
                        );
                        renderFields();
                      },
                    },
                    "Select all",
                  ),
                  h(
                    "button",
                    {
                      class: "btn btn-quiet btn-small",
                      data: { fk: "b-none" },
                      onclick: () => {
                        draft.sections = [];
                        renderFields();
                      },
                    },
                    "Deselect all",
                  ),
                ),
                deck.sections.map((section, sectionIndex) =>
                  h(
                    "label",
                    { class: "check-row" },
                    h("input", {
                      type: "checkbox",
                      class: "check",
                      checked: ticked.has(sectionIndex),
                      data: { fk: `b-sec-${sectionIndex}` },
                      onchange: (event) => {
                        const next = new Set(draft.sections);
                        if (event.target.checked) next.add(sectionIndex);
                        else next.delete(sectionIndex);
                        draft.sections = [...next].sort((a, b) => a - b);
                        updateSummary();
                      },
                    }),
                    h("span", { text: section.title }),
                    h("small", { text: String(section.questions.length) }),
                  ),
                ),
              ),
            )
          : null,
        field(
          "How many",
          segmented(
            "How many questions",
            COUNT_CHOICES.map((count) => [count, sessionSizeLabel(count)]),
            draft.count,
            (count) => {
              draft.count = count;
              renderFields();
            },
            "b-count",
          ),
        ),
        field(
          "Shuffle",
          h(
            "select",
            {
              class: "input",
              "aria-label": "Shuffle",
              data: { fk: "b-shuffle" },
              onchange: (event) => {
                draft.shuffleMode = event.target.value;
                updateSummary();
              },
            },
            [
              ["both", "Questions and options"],
              ["questions", "Questions only"],
              ["options", "Options only"],
              ["none", "Keep the quiz’s order"],
            ].map(([mode, label]) =>
              h("option", {
                value: mode,
                selected: draft.shuffleMode === mode,
                text: label,
              }),
            ),
          ),
        ),
        h(
          "div",
          { class: "field" },
          h(
            "label",
            { class: "check-row" },
            h("input", {
              type: "checkbox",
              class: "check",
              checked: draft.balanced && draft.filter !== "priority",
              disabled: draft.filter === "priority" || !Number(draft.count),
              data: { fk: "b-balanced" },
              onchange: (event) => {
                draft.balanced = event.target.checked;
                updateSummary();
              },
            }),
            h("span", { text: "Weight sections by number of matching questions" }),
          ),
          isExam
            ? null
            : h(
                "label",
                { class: "check-row" },
                h("input", {
                  type: "checkbox",
                  class: "check",
                  checked: draft.retries,
                  data: { fk: "b-retries" },
                  onchange: (event) => {
                    draft.retries = event.target.checked;
                  },
                }),
                h("span", {
                  text: "Bring back missed and guessed questions later in the session",
                }),
              ),
        ),
        isExam
          ? field(
              "Time limit",
              h(
                "div",
                { class: "time-row" },
                h("input", {
                  class: "input input-number",
                  type: "number",
                  min: "0",
                  max: "600",
                  inputmode: "numeric",
                  value: draft.minutes,
                  "aria-label": "Time limit in minutes",
                  data: { fk: "b-minutes" },
                  oninput: (event) => {
                    draft.minutes = event.target.value;
                  },
                }),
                h("span", { text: "minutes" }),
                h(
                  "button",
                  {
                    class: "btn btn-quiet btn-small",
                    data: { fk: "b-t1" },
                    onclick: () => setMinutesPerQuestion(1),
                  },
                  "1 min each",
                ),
                h(
                  "button",
                  {
                    class: "btn btn-quiet btn-small",
                    data: { fk: "b-t15" },
                    onclick: () => setMinutesPerQuestion(1.5),
                  },
                  "1\xBD min each",
                ),
                h(
                  "button",
                  {
                    class: "btn btn-quiet btn-small",
                    data: { fk: "b-t0" },
                    onclick: () => {
                      draft.minutes = "0";
                      renderFields();
                    },
                  },
                  "No limit",
                ),
              ),
              Number(draft.minutes) > 0
                ? "The clock keeps running if you leave the page, and the exam submits itself at zero."
                : "No time limit. Enter minutes to add one.",
            )
          : null,
      ].filter(Boolean),
    );
    updateSummary();
    const focusKey = fields.dataset.focus;
    if (focusKey) fields.querySelector(`[data-fk="${focusKey}"]`)?.focus();
  };
  fields.addEventListener("focusin", (event) => {
    fields.dataset.focus = event.target.dataset?.fk || "";
  });
  const dialog = openDialog({
    title: sessionType === "exam" ? "Mock exam" : "Custom session",
    className: "dialog-wide",
    body: [fields],
    actions: [
      { label: "Cancel", value: false },
      {
        label: "Start",
        kind: "primary",
        run: async (close) => {
          const minutes = Math.floor(Number(draft.minutes));
          draft.minutes = minutes > 0 && minutes <= 600 ? String(minutes) : "0";
          if (!draft.sections.length)
            draft.sections = deck.sections.map((section, index) => index);
          const picked = pickUnits(draft);
          if (
            !picked.length ||
            !(await confirmAndStartSession(picked, {
              type: draft.sessionType,
              shuffleMode: draft.shuffleMode,
              retries: draft.retries,
              minutes: draft.minutes,
              label:
                draft.sessionType === "exam"
                  ? "Mock exam"
                  : draft.filter === "all"
                    ? "Custom practice"
                    : FILTER_LABELS[draft.filter],
            }))
          )
            return;
          App.config = normalizeConfig(draft, deck);
          saveSoon();
          close(true);
        },
      },
    ],
  });
  startButton = dialog.dialog.querySelector(".dialog-foot .btn-primary");
  dialog.dialog.querySelector(".dialog-foot").prepend(note);
  renderFields();
}
