const BROWSE_FILTERS = [
  ["all", "All"],
  ["weak", "Needs work"],
  ["learning", "Learning"],
  ["solid", "Solid"],
  ["unseen", "New"],
  ["starred", "Starred"],
];

function browseQuestionItem(question, open) {
  const record = recordFor(question.id);
  const status = recordStatus(record);
  const body = h("div", { class: "q-item-body" });
  // The body is built on first open so long lists stay cheap to render.
  const fillBody = () => {
    if (body.childNodes.length) return;
    const unit = App.bank.deck.unitById.get(question.unitId);
    body.append(
      ...[
        contextBlock(question),
        optionRows(question, question.keys, false, null, false),
        question.explanation
          ? h(
              "div",
              { class: "explain" },
              h("h3", { text: "Explanation" }),
              rich(question.explanation),
            )
          : null,
        question.source
          ? h("p", { class: "source", text: `Source: ${question.source}` })
          : null,
        h(
          "div",
          { class: "q-item-foot" },
          h("p", { class: "muted", text: questionHistoryText(question) }),
          h(
            "div",
            { class: "row" },
            starToggleButton(question),
            h(
              "button",
              {
                class: "btn btn-small",
                onclick: () =>
                  confirmAndStartSession([unit], {
                    type: "practice",
                    shuffleMode: "both",
                    retries: true,
                    label: unit.kind === "set" ? "One set" : "One question",
                  }),
              },
              unit.kind === "set"
                ? `Practice this set of ${unit.questions.length}`
                : "Practice this question",
            ),
          ),
        ),
      ].filter(Boolean),
    );
  };
  const item = h(
    "details",
    { class: "q-item", id: `browse-${question.id}`, open },
    h(
      "summary",
      null,
      h("i", {
        class: `dot is-${status} is-large`,
        title: STATUS_LABELS[status],
      }),
      h(
        "span",
        { class: "q-item-main" },
        rich(question.stem, "q-item-stem"),
        h(
          "span",
          { class: "q-item-meta" },
          h("span", {
            class: `state is-${status}`,
            text: STATUS_LABELS[status],
          }),
          record.starred
            ? h("span", { class: "state is-star", text: "Starred" })
            : null,
          h("span", { text: question.section }),
        ),
      ),
    ),
    body,
  );
  item.addEventListener("toggle", () => {
    if (item.open) fillBody();
  });
  if (open) fillBody();
  return item;
}

screenBuilders.browse = () => {
  const { deck } = App.bank;
  const view =
    App.browse ||
    (App.browse = {
      search: "",
      filter: "all",
      section: -1,
      shown: 30,
      focus: "",
    });
  const countLine = h("p", {
    class: "muted browse-count",
    "aria-live": "polite",
  });
  const list = h("div", { class: "review-list" });
  const more = h("div", { class: "browse-more" });
  const renderList = () => {
    const query = view.search.trim().toLowerCase();
    const matches = deck.questions.filter(
      (question) =>
        (view.section < 0 || question.sectionIndex === view.section) &&
        matchesFilter(question, view.filter, query),
    );
    if (view.focus) {
      const focusIndex = matches.findIndex(
        (question) => question.id === view.focus,
      );
      // Grow the page in steps of 30 until the focused question is shown.
      if (focusIndex >= view.shown)
        view.shown = Math.ceil((focusIndex + 1) / 30) * 30;
    }
    countLine.textContent =
      matches.length === deck.questions.length
        ? plural(matches.length, "question")
        : `${matches.length} of ${plural(deck.questions.length, "question")}`;
    list.replaceChildren(
      ...(matches.length
        ? matches
            .slice(0, view.shown)
            .map((question) =>
              browseQuestionItem(question, question.id === view.focus),
            )
        : [
            h("p", {
              class: "empty-note",
              text: "No questions match. Clear the search or choose “All”.",
            }),
          ]),
    );
    more.replaceChildren(
      matches.length > view.shown
        ? h(
            "button",
            {
              class: "btn",
              onclick: () => {
                view.shown += 30;
                renderList();
              },
            },
            `Show ${Math.min(30, matches.length - view.shown)} more`,
          )
        : "",
    );
    if (view.focus) {
      const focusId = view.focus;
      view.focus = "";
      requestAnimationFrame(() => {
        const element = document.getElementById(`browse-${focusId}`);
        if (element) {
          element.scrollIntoView({ block: "center" });
          element.querySelector("summary").focus({ preventScroll: true });
        }
      });
    }
  };
  const renderListSoon = debounce(renderList, 140);
  const filterGroup = h("div", {
    class: "segmented is-wrap",
    role: "group",
    "aria-label": "Show",
  });
  const renderFilters = () =>
    filterGroup.replaceChildren(
      ...BROWSE_FILTERS.map(([filter, label]) =>
        h(
          "button",
          {
            class: "segment",
            "aria-pressed": String(view.filter === filter),
            onclick: (event) => {
              view.filter = filter;
              view.shown = 30;
              renderFilters();
              renderList();
              filterGroup.querySelector('[aria-pressed="true"]')?.focus();
              event.preventDefault();
            },
          },
          label,
        ),
      ),
    );
  renderFilters();
  renderList();
  return pageShell(
    h(
      "div",
      { class: "browse-bar" },
      h(
        "div",
        { class: "browse-controls" },
          h(
            "label",
            { class: "search" },
            icon("search", 18),
            h("span", { class: "visually-hidden", text: "Search questions" }),
            h("input", {
              class: "input",
              type: "search",
              value: view.search,
              placeholder: "Search questions, options and explanations",
              data: { fk: "browse-search" },
              oninput: (event) => {
                view.search = event.target.value;
                view.shown = 30;
                renderListSoon();
              },
            }),
          ),
          deck.sections.length > 1
            ? h(
                "select",
                {
                  class: "input",
                  "aria-label": "Section",
                  data: { fk: "browse-section" },
                  onchange: (event) => {
                    view.section = Number(event.target.value);
                    view.shown = 30;
                    renderList();
                  },
                },
                h("option", {
                  value: "-1",
                  text: "All sections",
                  selected: view.section < 0,
                }),
                deck.sections.map((section, index) =>
                  h("option", {
                    value: String(index),
                    text: section.title,
                    selected: view.section === index,
                  }),
                ),
              )
            : null,
      ),
      h("div", { class: "browse-filters" }, filterGroup, countLine),
    ),
    list,
    more,
  );
};
