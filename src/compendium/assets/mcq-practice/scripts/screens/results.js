screenBuilders.results = () => {
  const result = App.db.lastResult;
  const { deck } = App.bank;
  if (!result)
    return pageShell(
      h(
        "section",
        { class: "empty" },
        h("h2", { text: "No results yet" }),
        h("p", {
          text: "Finish practice or an exam to review your answers and any explanations here.",
        }),
        h(
          "button",
          { class: "btn btn-primary", onclick: () => go("study") },
          "Go to Study",
        ),
      ),
    );
  const review = App.review || (App.review = { filter: "needs", open: true });
  // Only first attempts are scored; retries are reported separately.
  const items = result.entries
    .filter((entry) => !entry.retry && deck.byId.has(entry.qid))
    .map((entry, index) => ({
      entry,
      q: deck.byId.get(entry.qid),
      number: index + 1,
      ...entryOutcome(entry, deck.byId.get(entry.qid)),
    }));
  const correctCount = items.filter(
    (item) => item.state === "right" || item.state === "guess",
  ).length;
  const answeredCount = items.filter((item) => item.entry.answered).length;
  const guessCount = items.filter((item) => item.state === "guess").length;
  const unansweredCount = items.length - answeredCount;
  const missedCount = answeredCount - correctCount;
  const toGoOver = items.filter((item) => item.state !== "right");
  const isExam = result.type === "exam";
  const endedAt = result.finishedAt || result.startedAt;
  const duration = isExam
    ? endedAt - result.startedAt
    : result.elapsed || endedAt - result.startedAt;
  const shortfalls = [];
  if (missedCount) shortfalls.push(`${missedCount} missed`);
  if (guessCount) shortfalls.push(`${guessCount} guessed correctly`);
  if (unansweredCount) shortfalls.push(`${unansweredCount} unanswered`);
  const whenLabel = `${whenText(endedAt)}, ${timeOfDay(endedAt)}`;
  const bubbleStrip = h(
    "div",
    {
      class: `bubble-grid result-strip${lastRenderedScreen === "session" ? " is-fresh" : ""}`,
    },
    items.map((item, index) =>
      h(
        "button",
        {
          class: `nav-bubble is-${item.state}`,
          style: { "--i": String(index), "--n": String(items.length) },
          "aria-label": `Question ${item.number}, ${item.text.toLowerCase()}. Show in the review`,
          title: clip(item.q.stem, 80),
          onclick: () => {
            if (
              review.filter !== "all" &&
              !(review.filter === "needs" && item.state !== "right")
            )
              review.filter = "all";
            review.focus = item.entry.qid;
            render();
          },
        },
        String(item.number),
      ),
    ),
  );
  const retries = result.entries.filter(
    (entry) => entry.retry && entry.answered && deck.byId.has(entry.qid),
  );
  const retriesCorrect = retries.filter(
    (entry) => entry.selected === deck.byId.get(entry.qid).answer,
  ).length;
  const bySection = new Map();
  for (const item of items) {
    if (!bySection.has(item.q.sectionIndex))
      bySection.set(item.q.sectionIndex, {
        title: item.q.section,
        n: 0,
        right: 0,
      });
    const sectionTally = bySection.get(item.q.sectionIndex);
    sectionTally.n += 1;
    if (item.state === "right" || item.state === "guess")
      sectionTally.right += 1;
  }
  const shownItems = items.filter(
    (item) =>
      review.filter === "all" ||
      (review.filter === "needs" && item.state !== "right") ||
      (review.filter === "starred" && recordFor(item.entry.qid).starred),
  );
  const starredCount = items.filter(
    (item) => recordFor(item.entry.qid).starred,
  ).length;
  const reviewList = h(
    "div",
    { class: "review-list" },
    shownItems.length
      ? shownItems.map((item) => {
          const { q: question, entry } = item;
          const isOpen = review.open || review.focus === question.id;
          const lastRetry = result.entries
            .filter(
              (other) =>
                other.qid === question.id && other.retry && other.answered,
            )
            .at(-1);
          return h(
            "details",
            { class: "q-item", open: isOpen, id: `review-${question.id}` },
            h(
              "summary",
              { data: { fk: `sum-${question.id}` } },
              h(
                "span",
                { class: `nav-bubble is-${item.state} is-label` },
                String(item.number),
              ),
              h(
                "span",
                { class: "q-item-main" },
                rich(question.stem, "q-item-stem"),
                h(
                  "span",
                  { class: "q-item-meta" },
                  h("span", {
                    class: `state is-${item.state}`,
                    text: item.text,
                  }),
                  h("span", { text: question.section }),
                ),
              ),
            ),
            h(
              "div",
              { class: "q-item-body" },
              contextBlock(question),
              optionRows(
                question,
                entry.order,
                entry.mixed,
                entry.selected,
                true,
              ),
              question.explanation
                ? h(
                    "div",
                    { class: "explain" },
                    h("h3", { text: "Explanation" }),
                    rich(question.explanation),
                  )
                : null,
              question.source
                ? h("p", {
                    class: "source",
                    text: `Source: ${question.source}`,
                  })
                : null,
              h(
                "div",
                { class: "q-item-foot" },
                h("p", {
                  class: "muted",
                  text: `${lastRetry ? `Retried later in the session: ${lastRetry.selected === question.answer ? "correct" : "missed again"}. ` : ""}${questionHistoryText(question)}`,
                }),
                h(
                  "div",
                  { class: "row" },
                  starToggleButton(question),
                ),
              ),
            ),
          );
        })
      : h("p", {
          class: "empty-note",
          text:
            review.filter === "needs"
              ? "You got every question right without guessing."
              : "No questions here.",
        }),
  );
  const recentHistory = App.db.history.slice(-12).reverse();
  const page = pageShell(
    h(
      "div",
      { class: "result-top" },
      h(
        "header",
        { class: "result-head" },
        h("p", {
          class: "result-kind",
          text: `${result.label || (isExam ? "Exam" : "Practice")}, ${whenLabel.charAt(0).toLowerCase()}${whenLabel.slice(1)}, ${durationText(duration)}`,
        }),
        h("h2", null, `${correctCount} of ${items.length} correct`),
        h("p", {
          class: "result-sub",
          text: `${percent(correctCount, items.length)}% on the first attempt${shortfalls.length ? `: ${shortfalls.join(", ")}` : ", with no guesses"}.`,
        }),
      ),
      h(
        "div",
        { class: "result-top-side" },
        h(
          "section",
          { class: "sheet", "aria-label": "Each question in this session" },
          bubbleStrip,
          h(
            "p",
            { class: "nav-legend" },
            h(
              "span",
              { class: "legend-key" },
              h("i", { class: "nav-bubble is-tiny is-right" }),
              "correct",
            ),
            h(
              "span",
              { class: "legend-key" },
              h("i", { class: "nav-bubble is-tiny is-wrong" }),
              "missed",
            ),
            guessCount
              ? h(
                  "span",
                  { class: "legend-key" },
                  h("i", { class: "nav-bubble is-tiny is-guess" }),
                  "guessed",
                )
              : null,
            unansweredCount
              ? h(
                  "span",
                  { class: "legend-key" },
                  h("i", { class: "nav-bubble is-tiny is-open" }),
                  "unanswered",
                )
              : null,
          ),
        ),
        retries.length
          ? h("p", {
              class: "block-note",
              text: `${retriesCorrect} of ${plural(retries.length, "retry", "retries")} in this session ${retries.length === 1 ? "was" : "were"} correct. Retries do not change the score above.`,
            })
          : null,
      ),
      h(
        "div",
        { class: "result-actions" },
        h(
          "button",
          {
            class: "btn btn-primary",
            data: { fk: "next-round" },
            title:
              "Prioritizes questions that need work, then new ones",
            onclick: () => startPreset(STUDY_PRESETS[0]),
          },
          "Next round",
        ),
        toGoOver.length
          ? h(
              "button",
              {
                class: "btn",
                data: { fk: "redo" },
                onclick: () => {
                  const unitIds = new Set(toGoOver.map((item) => item.q.unitId));
                  confirmAndStartSession(
                    shuffle(deck.units.filter((unit) => unitIds.has(unit.id))),
                    {
                      type: "practice",
                      shuffleMode: "both",
                      retries: true,
                      label: "Mistakes and guesses",
                    },
                  );
                },
              },
              toGoOver.length === 1
                ? "Practice this question"
                : `Practice these ${toGoOver.length} again`,
            )
          : null,
        h(
          "button",
          {
            class: "btn",
            data: { fk: "to-study" },
            onclick: () => go("study"),
          },
          "Back to Study",
        ),
      ),
    ),
    h(
      "div",
      { class: "columns" },
      h(
        "div",
        { class: "col-main" },
        h(
          "section",
          { class: "block", "aria-labelledby": "review-title" },
          h(
            "div",
            { class: "block-head" },
            h("h2", { id: "review-title", text: "Answers" }),
            h(
              "div",
              { class: "review-tools" },
              segmented(
                "Which answers to show",
                [
                  ["needs", `To go over (${toGoOver.length})`],
                  ["all", `All (${items.length})`],
                  ...(starredCount
                    ? [["starred", `Starred (${starredCount})`]]
                    : []),
                ],
                review.filter,
                (filter) => {
                  review.filter = filter;
                  review.focus = "";
                  render();
                },
                "rv",
              ),
              h(
                "button",
                {
                  class: "btn btn-quiet btn-small",
                  data: { fk: "expand" },
                  onclick: () => {
                    review.open = !review.open;
                    review.focus = "";
                    render();
                  },
                },
                review.open ? "Collapse all" : "Expand all",
              ),
            ),
          ),
          reviewList,
        ),
      ),
      h(
        "aside",
        { class: "col-side" },
        bySection.size > 1
          ? h(
              "section",
              { class: "block", "aria-labelledby": "by-section" },
              h("h2", { id: "by-section", text: "By section" }),
              h(
                "table",
                { class: "table" },
                h(
                  "thead",
                  null,
                  h(
                    "tr",
                    null,
                    h("th", { text: "Section" }),
                    h("th", { class: "num", text: "Correct" }),
                    h("th", { class: "num", text: "Score" }),
                  ),
                ),
                h(
                  "tbody",
                  null,
                  [...bySection.values()].map((sectionTally) =>
                    h(
                      "tr",
                      null,
                      h("td", { text: sectionTally.title }),
                      h("td", {
                        class: "num",
                        text: `${sectionTally.right} of ${sectionTally.n}`,
                      }),
                      h(
                        "td",
                        { class: "num" },
                        h(
                          "span",
                          { class: "score-cell" },
                          h(
                            "span",
                            { class: "score-bar", "aria-hidden": "true" },
                            h("i", {
                              style: {
                                width: `${percent(sectionTally.right, sectionTally.n)}%`,
                              },
                            }),
                          ),
                          `${percent(sectionTally.right, sectionTally.n)}%`,
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            )
          : null,
        recentHistory.length > 1
          ? h(
              "section",
              { class: "block", "aria-labelledby": "past-title" },
              h("h2", { id: "past-title", text: "Earlier sessions" }),
              h(
                "table",
                { class: "table" },
                h(
                  "thead",
                  null,
                  h(
                    "tr",
                    null,
                    h("th", { text: "When" }),
                    h("th", { text: "Session" }),
                    h("th", { class: "num", text: "Correct" }),
                    h("th", { class: "num", text: "Score" }),
                  ),
                ),
                h(
                  "tbody",
                  null,
                  recentHistory.map((past) =>
                    h(
                      "tr",
                      null,
                      h("td", {
                        text: isToday(past.at)
                          ? timeOfDay(past.at)
                          : whenText(past.at),
                      }),
                      h("td", {
                        text:
                          past.label ||
                          (past.type === "exam" ? "Exam" : "Practice"),
                      }),
                      h("td", {
                        class: "num",
                        text: `${past.correct} of ${past.n}`,
                      }),
                      h("td", {
                        class: "num",
                        text: `${percent(past.correct, past.n)}%`,
                      }),
                    ),
                  ),
                ),
              ),
              h("p", {
                class: "muted",
                text: "Only the latest session keeps its full answer review.",
              }),
            )
          : null,
      ),
    ),
  );
  if (review.focus) {
    const focusId = review.focus;
    requestAnimationFrame(() => {
      const element = document.getElementById(`review-${focusId}`);
      if (element) {
        element.scrollIntoView({ block: "start", behavior: "smooth" });
        element.querySelector("summary").focus({ preventScroll: true });
      }
    });
    review.focus = "";
  }
  return page;
};
