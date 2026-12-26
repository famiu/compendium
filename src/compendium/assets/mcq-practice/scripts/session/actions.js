let autoAdvanceTimer = 0;
let lastClockSeconds = Infinity;

const wideLayoutQuery = window.matchMedia("(min-width: 1120px)");

function questionNumbers(session) {
  const numbers = new Map();
  let count = 0;
  for (const entry of session.entries) {
    if (!entry.retry) numbers.set(entry.qid, (count += 1));
  }
  return numbers;
}

function rerenderSession(options) {
  clearTimeout(autoAdvanceTimer);
  render(options);
}

function jumpToQuestion(index) {
  goToEntry(index);
  rerenderSession({ top: true });
  document.getElementById("stem")?.focus({ preventScroll: true });
}

function leaveSession() {
  clearTimeout(autoAdvanceTimer);
  const session = activeSession();
  saveNow();
  go("study");
  if (session && session.type === "exam" && session.deadline) {
    toast("The exam clock is still running.");
  }
}

function showSessionResults(message) {
  clearTimeout(autoAdvanceTimer);
  App.review = { filter: "needs", open: true };
  go("results", { replace: true });
  document
    .querySelector('[data-fk="next-round"]')
    ?.focus({ preventScroll: true });
  if (message) toast(message);
}

async function confirmFinishPractice() {
  const session = activeSession();
  if (!session) return;
  const counts = sessionCounts(session);
  if (
    counts.unanswered &&
    (!(await confirmBox(
      "Finish this session?",
      `${plural(counts.unanswered, "question")} ${counts.unanswered === 1 ? "is" : "are"} still unanswered.`,
      "Finish",
    )) ||
      activeSession() !== session)
  ) {
    return;
  }
  finishSession();
  showSessionResults("");
}

function confirmSubmitExam() {
  const session = activeSession();
  if (!session) return;
  const numbers = questionNumbers(session);
  const unanswered = [];
  const flagged = [];
  session.entries.forEach((entry, index) => {
    if (!entry.answered) unanswered.push(index);
    if (entry.flag) flagged.push(index);
  });
  let dialog;
  const bubbleGroup = (heading, indexes) =>
    indexes.length
      ? h(
          "div",
          { class: "submit-group" },
          h("p", { text: heading }),
          h(
            "div",
            { class: "bubble-grid" },
            indexes.map((index) =>
              h(
                "button",
                {
                  class: `nav-bubble${session.entries[index].answered ? " is-answered" : ""}${session.entries[index].flag ? " is-flagged" : ""}`,
                  "aria-label": `Go to question ${numbers.get(session.entries[index].qid)}`,
                  onclick: () => {
                    dialog.close(false);
                    jumpToQuestion(index);
                  },
                },
                String(numbers.get(session.entries[index].qid)),
              ),
            ),
          ),
        )
      : null;
  const answeredCount = session.entries.length - unanswered.length;
  dialog = openDialog({
    title: "Submit this exam?",
    near: true,
    dismissLabel: "Keep working",
    body: [
      h("p", {
        text: unanswered.length
          ? `You have answered ${answeredCount} of ${session.entries.length} questions. Unanswered questions score nothing.`
          : `All ${session.entries.length} questions are answered.`,
      }),
      bubbleGroup("Unanswered", unanswered),
      bubbleGroup("Marked for review", flagged),
      h("p", {
        class: "muted",
        text: "After submitting you can see every answer and explanation, and your answers are added to your history.",
      }),
    ],
    actions: [
      { label: "Keep working", value: false },
      {
        label: "Submit",
        value: true,
        kind: "primary",
        autofocus: !unanswered.length && !flagged.length,
      },
    ],
  });
  dialog.result.then((confirmed) => {
    if (confirmed !== true || activeSession() !== session) return;
    finishSession();
    showSessionResults("");
  });
}

function chooseOption(optionKey) {
  const session = activeSession();
  if (!session) return;
  // Choosing after the deadline lets the clock tick submit the exam now.
  if (examTimeUp()) {
    tickSessionClock();
    return;
  }
  if (!recordChoice(optionKey)) return;
  if (session.type === "exam") {
    rerenderSession();
    return;
  }
  rerenderSession({ focus: "next" });
  const feedback = document.getElementById("feedback");
  if (feedback)
    feedback.scrollIntoView({ block: "nearest", behavior: "smooth" });
  const entry = currentEntry();
  const question = App.bank.deck.byId.get(entry.qid);
  if (
    App.prefs.autoAdvance &&
    entry.selected === question.answer &&
    !entry.guess
  ) {
    autoAdvanceTimer = setTimeout(() => {
      if (
        activeSession() === session &&
        currentEntry() === entry &&
        !entry.guess &&
        App.screen === "session" &&
        !isDialogOpen()
      ) {
        goNext();
      }
    }, 1300);
  }
}

function revealAnswer() {
  if (!answerDontKnow()) return;
  rerenderSession({ focus: "next" });
  document
    .getElementById("feedback")
    ?.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function goNext() {
  const session = activeSession();
  if (!session) return;
  const entry = currentEntry();
  if (session.type === "practice" && !entry.answered) return;
  const outcome = advanceSession();
  if (outcome === "done") {
    if (session.type === "exam") confirmSubmitExam();
    else confirmFinishPractice();
    return;
  }
  rerenderSession({ top: true });
  document.getElementById("stem")?.focus({ preventScroll: true });
  if (outcome === "wrapped") toast("Back to a question you skipped.");
}

function goPrevious() {
  const session = activeSession();
  if (session && session.index > 0) jumpToQuestion(session.index - 1);
}

function skipQuestion() {
  const session = activeSession();
  if (!session || session.type !== "practice" || currentEntry().answered)
    return;
  if (skipEntry() === "last") {
    rerenderSession();
    toast("This is the only question left. Answer it, or finish without it.");
  } else {
    rerenderSession({ top: true });
    document.getElementById("stem")?.focus({ preventScroll: true });
  }
}

function toggleGuess() {
  const entry = currentEntry();
  if (!entry || !canMarkGuess()) return;
  if (setGuess(!entry.guess)) rerenderSession();
}

function toggleStarCurrent() {
  const entry = currentEntry();
  if (!entry) return;
  toggleStar(entry.qid);
  rerenderSession();
}

function toggleMarkForReview() {
  const session = activeSession();
  if (!session || session.type !== "exam") return;
  toggleFlag();
  rerenderSession();
}

function questionNavGrid(session, onPick) {
  const numbers = questionNumbers(session);
  const byId = App.bank.deck.byId;
  const isExam = session.type === "exam";
  return h(
    "div",
    { class: "bubble-grid" },
    session.entries.map((entry, index) => {
      const question = byId.get(entry.qid);
      let state = "open";
      let stateText = "not answered";
      if (isExam) {
        if (entry.answered) {
          state = "answered";
          stateText = "answered";
        }
      } else if (entry.answered) {
        const correct = entry.selected === question.answer;
        state = correct ? (entry.guess ? "guess" : "right") : "wrong";
        stateText = correct
          ? entry.guess
            ? "correct, guessed"
            : "correct"
          : "incorrect";
      } else if (entry.skipped) {
        state = "skipped";
        stateText = "skipped";
      }
      const number = numbers.get(entry.qid);
      return h(
        "button",
        {
          class: `nav-bubble is-${state}${entry.flag ? " is-flagged" : ""}${entry.retry ? " is-retry" : ""}`,
          "aria-current": index === session.index ? "true" : null,
          "aria-label": `${entry.retry ? "Retry of question" : "Question"} ${number}, ${stateText}${entry.flag ? ", marked for review" : ""}`,
          title: entry.retry ? `Retry of question ${number}` : null,
          data: { fk: `nav-${index}` },
          onclick: () => onPick(index),
        },
        String(number),
      );
    }),
  );
}

function questionNavLegend(session) {
  const legendKey = (bubbleClass, label) =>
    h(
      "span",
      { class: "legend-key" },
      h("i", { class: `nav-bubble is-tiny ${bubbleClass}` }),
      label,
    );
  return h(
    "p",
    { class: "nav-legend" },
    session.type === "exam"
      ? [
          legendKey("is-answered", "answered"),
          legendKey("is-open", "not yet"),
          legendKey("is-open is-flagged", "marked"),
        ]
      : [
          legendKey("is-right", "correct"),
          legendKey("is-wrong", "missed"),
          legendKey("is-guess", "guessed"),
          legendKey("is-skipped", "skipped"),
          legendKey("is-open is-retry", "retry"),
        ],
  );
}

function toggleQuestionList() {
  const session = activeSession();
  if (!session) return;
  if (wideLayoutQuery.matches) {
    App.prefs.rail = !App.prefs.rail;
    savePrefs();
    rerenderSession();
    return;
  }
  let dialog;
  dialog = openDialog({
    title: session.type === "exam" ? "Questions" : "This session",
    near: true,
    body: [
      questionNavGrid(session, (index) => {
        dialog.close();
        jumpToQuestion(index);
      }),
      questionNavLegend(session),
    ],
  });
}

function setLastClockSeconds(value) {
  lastClockSeconds = value;
}
