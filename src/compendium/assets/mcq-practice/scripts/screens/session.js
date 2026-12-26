function sessionBar(session, entry, counts) {
  const isExam = session.type === "exam";
  const numbers = questionNumbers(session);
  const starred = recordFor(entry.qid).starred;
  const position = entry.retry
    ? `Retry of question ${numbers.get(entry.qid)}`
    : `Question ${numbers.get(entry.qid)} of ${counts.total}`;
  return h(
    "header",
    { class: "session-bar" },
    h(
      "div",
      { class: "session-bar-in" },
      h(
        "button",
        {
          class: "btn btn-quiet bar-exit",
          "aria-label": isExam ? "Leave the exam" : "Pause the session",
          title: isExam
            ? "Leave the exam (the clock keeps running)"
            : "Pause and go back",
          data: { fk: "exit" },
          onclick: leaveSession,
        },
        icon("back", 18),
        h("span", { text: isExam ? "Leave" : "Pause" }),
      ),
      h(
        "div",
        { class: "bar-progress" },
        h(
          "div",
          { class: "bar-where" },
          h("span", { class: "bar-position", text: position }),
          h("span", {
            class: "bar-note",
            text: [
              session.label || (isExam ? "Exam" : "Practice"),
              !isExam && counts.retriesLeft
                ? `${plural(counts.retriesLeft, "retry", "retries")} waiting`
                : "",
            ]
              .filter(Boolean)
              .join(", "),
          }),
        ),
        h(
          "div",
          {
            class: "track",
            role: "progressbar",
            "aria-label": "Questions answered",
            "aria-valuemin": "0",
            "aria-valuemax": String(counts.total),
            "aria-valuenow": String(counts.answered),
          },
          h("i", {
            style: {
              width: `${App.shown.done}%`,
              "--was": `${App.shown.was}%`,
            },
          }),
        ),
      ),
      h(
        "div",
        { class: "bar-tools" },
        isExam && session.deadline
          ? h(
              "span",
              {
                class: "timer",
                id: "timer",
                role: "timer",
                "aria-label": "Time left",
              },
              icon("clock", 16),
              renderClock(
                h("span", { id: "timer-text" }),
                Math.max(0, Math.ceil((session.deadline - Date.now()) / 1000)),
              ),
            )
          : null,
        h(
          "button",
          {
            class: `tb-btn star-btn${starred ? " is-on" : ""}`,
            "aria-pressed": String(starred),
            "aria-label": "Star this question",
            title: starred ? "Starred (S)" : "Star this question (S)",
            data: { fk: "star" },
            onclick: toggleStarCurrent,
          },
          icon("star", 20),
        ),
        h(
          "button",
          {
            class: "tb-btn",
            "aria-label": "Question list",
            "aria-pressed": wideLayoutQuery.matches
              ? String(App.prefs.rail)
              : null,
            title: "Question list (N)",
            data: { fk: "navigator" },
            onclick: toggleQuestionList,
          },
          icon("grid", 20),
        ),
        h(
          "button",
          {
            class: "btn btn-small bar-finish",
            data: { fk: "finish" },
            onclick: isExam ? confirmSubmitExam : confirmFinishPractice,
          },
          isExam ? "Submit" : "Finish",
        ),
      ),
    ),
  );
}

function optionButton(session, entry, question, optionKey, label, position) {
  const showOutcome = !(session.type === "exam") && entry.answered;
  const isSelected = entry.selected === optionKey;
  const isAnswer = optionKey === question.answer;
  let stateClass = "";
  let said = "";
  if (showOutcome) {
    if (isAnswer) {
      stateClass = " is-right";
      said = isSelected ? "Your answer, correct" : "Correct answer";
    } else if (isSelected) {
      stateClass = " is-wrong";
      said = "Your answer";
    } else {
      stateClass = " is-dim";
    }
  } else if (isSelected) {
    stateClass = " is-picked";
  }
  return h(
    "button",
    {
      class: `opt${stateClass}`,
      "aria-pressed": showOutcome ? null : String(isSelected),
      "aria-disabled": showOutcome ? "true" : null,
      // Letter shortcuts exist for the first six options, digits for nine.
      "aria-keyshortcuts":
        [
          position < 6 ? String.fromCharCode(65 + position) : "",
          position < 9 ? String(position + 1) : "",
        ]
          .filter(Boolean)
          .join(" ") || null,
      data: { fk: `opt-${optionKey}` },
      onclick: () => chooseOption(optionKey),
    },
    h("span", { class: "bubble", text: label }),
    rich(question.options[optionKey], "opt-text"),
    said
      ? h(
          "span",
          { class: "opt-said" },
          icon(isAnswer ? "check" : "close", 15),
          said,
        )
      : null,
    showOutcome && question.notes && question.notes[optionKey]
      ? rich(question.notes[optionKey], "opt-why")
      : null,
  );
}

function feedbackPanel(session, entry, question, labels) {
  const correct = entry.selected === question.answer;
  const dontKnow = entry.selected === null;
  const answerLabel = labels.get(question.answer);
  let verdict;
  if (correct) {
    verdict = entry.guess ? "Correct, counted as a guess." : "Correct.";
  } else {
    verdict = dontKnow
      ? `The answer is ${answerLabel}.`
      : `Not quite. The answer is ${answerLabel}.`;
  }
  const retryPending = session.entries.some(
    (other, index) =>
      index > session.index && other.qid === question.id && !other.answered,
  );
  return h(
    "section",
    {
      class: `feedback${correct ? (entry.guess ? " is-guess" : " is-right") : " is-wrong"}`,
      id: "feedback",
      role: "status",
      tabIndex: -1,
    },
    h("p", { class: "feedback-head", text: verdict }),
    question.explanation ? rich(question.explanation, "feedback-text") : null,
    question.source
      ? h("p", { class: "feedback-note", text: `Source: ${question.source}` })
      : null,
    retryPending
      ? h("p", {
          class: "feedback-note",
          text: "You’ll see this question again in this session.",
        })
      : null,
    window.libraryAsk
      ? h(
          "button",
          {
            class: "btn btn-ask btn-small feedback-ask",
            data: { fk: "ask" },
            onclick: () => askAboutAnswer(entry, question, labels),
          },
          "Ask about my answer",
        )
      : null,
  );
}

// In the Library: the question, its options and the answer given, for the student's agent.
function askAboutAnswer(entry, question, labels) {
  const options = entry.order.map(
    (key) => `${labels.get(key)}. ${question.options[key]}`,
  );
  const given =
    entry.selected === null
      ? "I did not know."
      : `I answered ${labels.get(entry.selected)}.`;
  libraryAsk.about(
    [
      {
        ...libraryAsk.page,
        selection: [
          question.setSetup,
          question.stem,
          ...options,
          `${given} The answer is ${labels.get(question.answer)}.`,
        ]
          .filter(Boolean)
          .join("\n"),
      },
    ],
    {
      fill:
        entry.selected === question.answer
          ? "Is there a quicker way to see this?"
          : `Why is it ${labels.get(question.answer)}${entry.selected === null ? "" : ` and not ${labels.get(entry.selected)}`}?`,
    },
  );
}

screenBuilders.session = () => {
  const session = activeSession();
  if (!session) return [];
  const { deck } = App.bank;
  const entry = currentEntry();
  const question = deck.byId.get(entry.qid);
  const isExam = session.type === "exam";
  const counts = sessionCounts(session);
  const labels = optionLabels(question, entry.order, entry.mixed);
  const showFeedback = entry.answered && !isExam;
  const record = recordFor(question.id);
  const chips = [h("span", { class: "chip", text: question.section })];
  if (entry.retry) {
    chips.push(h("span", { class: "chip is-unsure", text: "Retry" }));
  } else if (
    !isExam &&
    // Still "New" right after the first attempt has been recorded.
    (!record.attempts || (showFeedback && record.attempts === 1))
  ) {
    chips.push(h("span", { class: "chip", text: "New" }));
  }
  if (question.unitKind === "set") {
    chips.push(
      h("span", {
        class: "chip",
        text: `Part ${question.setIndex + 1} of ${question.setSize}`,
      }),
    );
  }
  if (entry.flag) {
    chips.push(
      h("span", { class: "chip is-unsure", text: "Marked for review" }),
    );
  }
  const guessToggle = (
    canMarkGuess()
      ? !(showFeedback && entry.selected !== question.answer)
      : false
  )
    ? h(
        "button",
        {
          class: `guess${entry.guess ? " is-on" : ""}`,
          "aria-pressed": String(entry.guess),
          "aria-keyshortcuts": "G",
          data: { fk: "guess" },
          onclick: toggleGuess,
        },
        h(
          "span",
          { class: "guess-box" },
          entry.guess ? icon("check", 14) : null,
        ),
        h("span", {
          text: showFeedback
            ? "That was a guess"
            : "I’m not sure, count this as a guess",
        }),
        h("kbd", { text: "G" }),
      )
    : null;
  const article = h(
    "article",
    { class: "question" },
    h("div", { class: "chips" }, chips),
    question.setTitle || question.setSetup
      ? h(
          "section",
          { class: "context", "aria-label": "Shared setup" },
          question.setTitle ? h("h3", { text: question.setTitle }) : null,
          question.setSetup ? rich(question.setSetup) : null,
        )
      : null,
    Object.assign(rich(question.stem, "stem"), { id: "stem", tabIndex: -1 }),
    h(
      "div",
      { class: "options", role: "group", "aria-label": "Options" },
      entry.order.map((optionKey, position) =>
        optionButton(
          session,
          entry,
          question,
          optionKey,
          labels.get(optionKey),
          position,
        ),
      ),
    ),
    guessToggle,
    showFeedback ? feedbackPanel(session, entry, question, labels) : null,
  );
  // Another question comes in from the side it lies on; what an answer brings, once it is given.
  const shown = App.shown.session === session.startedAt ? App.shown : {};
  if (shown.index !== undefined && shown.index !== session.index)
    article.classList.add(shown.index < session.index ? "from-next" : "from-back");
  else if (showFeedback && !shown.answered && shown.index === session.index)
    article.classList.add("is-told");
  App.shown = {
    session: session.startedAt,
    index: session.index,
    answered: showFeedback,
    done: percent(counts.answered, counts.total),
    was: shown.done || 0,
  };
  article.querySelector("#stem").setAttribute("role", "heading");
  article.querySelector("#stem").setAttribute("aria-level", "1");
  const isLast = session.index === session.entries.length - 1;
  const othersOpen = session.entries.some(
    (other, index) => index !== session.index && !other.answered,
  );
  const actions = [
    h(
      "button",
      {
        class: "btn btn-quiet",
        disabled: session.index === 0,
        "aria-label": "Previous question",
        "aria-keyshortcuts": "ArrowLeft",
        data: { fk: "previous" },
        onclick: goPrevious,
      },
      icon("back", 17),
      h("span", { class: "hide-narrow", text: "Previous" }),
    ),
  ];
  actions.push(h("span", { class: "grow" }));
  if (isExam) {
    if (entry.answered) {
      actions.push(
        h(
          "button",
          {
            class: "btn",
            data: { fk: "clear" },
            onclick: () => {
              if (clearAnswer()) rerenderSession({ focus: "flag" });
            },
          },
          "Clear answer",
        ),
      );
    }
    actions.push(
      h(
        "button",
        {
          class: `btn${entry.flag ? " is-flagged" : ""}`,
          "aria-pressed": String(entry.flag),
          "aria-keyshortcuts": "M",
          data: { fk: "flag" },
          onclick: toggleMarkForReview,
        },
        icon("flag", 17),
        h("span", { text: entry.flag ? "Marked" : "Mark" }),
      ),
    );
    actions.push(
      h(
        "button",
        {
          class: "btn btn-primary",
          "aria-keyshortcuts": "Enter",
          data: { fk: "next" },
          onclick: goNext,
        },
        h("span", { text: isLast ? "Review and submit" : "Next" }),
        h("kbd", { text: "Enter" }),
      ),
    );
  } else if (entry.answered) {
    actions.push(
      h(
        "button",
        {
          class: "btn btn-primary",
          "aria-keyshortcuts": "Enter",
          data: { fk: "next" },
          onclick: goNext,
        },
        h("span", { text: othersOpen ? "Next" : "See results" }),
        h("kbd", { text: "Enter" }),
      ),
    );
  } else {
    actions.push(
      h(
        "button",
        {
          class: "btn",
          "aria-keyshortcuts": "K",
          data: { fk: "skip" },
          onclick: skipQuestion,
        },
        "Skip for now",
      ),
    );
    actions.push(
      h(
        "button",
        {
          class: "btn",
          "aria-keyshortcuts": "X",
          data: { fk: "reveal" },
          onclick: revealAnswer,
        },
        "I don’t know",
      ),
    );
  }
  const showRail = App.prefs.rail && wideLayoutQuery.matches;
  return [
    sessionBar(session, entry, counts),
    h(
      "main",
      { class: `session${showRail ? " has-rail" : ""}`, id: "main" },
      storageBanner(),
      h(
        "div",
        { class: "session-grid" },
        article,
        showRail
          ? h(
              "aside",
              { class: "rail", "aria-label": "Question list" },
              h("h2", { text: isExam ? "Questions" : "This session" }),
              questionNavGrid(session, jumpToQuestion),
              questionNavLegend(session),
            )
          : null,
      ),
    ),
    h(
      "footer",
      { class: "action-bar" },
      h(
        "div",
        { class: "action-bar-in" },
        h("div", { class: `action-bar-actions${isExam ? " is-exam" : ""}` }, actions),
      ),
    ),
  ];
};
