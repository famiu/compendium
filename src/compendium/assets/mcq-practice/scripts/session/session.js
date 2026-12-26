function activeSession() {
  return App.session && !App.session.finished ? App.session : null;
}

function currentEntry() {
  const session = App.session;
  return session ? session.entries[session.index] : null;
}

function startSession(sets, options) {
  const minutes =
    options.type === "exam"
      ? Math.max(0, Math.min(600, Math.floor(Number(options.minutes) || 0)))
      : 0;
  const entries = sets.flatMap((set) =>
    set.questions.map((question) =>
      makeEntry(question, false, options.shuffleMode),
    ),
  );
  const now = Date.now();
  App.undo = null;
  App.session = {
    version: 3,
    type: options.type,
    entries,
    index: 0,
    startedAt: now,
    deadline: minutes ? now + minutes * 60000 : 0,
    finished: false,
    retries: options.type === "practice" && options.retries !== false,
    deferred: [],
    originalCount: entries.length,
    shuffleMode: options.shuffleMode,
    label: options.label || "",
    elapsed: 0,
  };
  saveNow();
  return App.session;
}

// Returns the record as it was before this answer, so a later guess mark can
// re-record the answer from the same starting point.
function recordEntryResult(entry) {
  const question = App.bank.deck.byId.get(entry.qid);
  const previous = recordFor(question.id);
  App.db.records[question.id] = recordAnswer(
    previous,
    question,
    entry.selected === question.answer,
    entry.guess,
    entry.retry,
  );
  entry.at = Date.now();
  const day = localDateKey(entry.at);
  App.db.daily[day] = (App.db.daily[day] || 0) + 1;
  return previous;
}

function queueRetry(entry) {
  const session = App.session;
  if (!session.retries) return;
  const byId = App.bank.deck.byId;
  const question = byId.get(entry.qid);
  const attempts = session.entries.filter(
    (other) => other.qid === question.id && other.answered,
  );
  if (
    !attempts.some(
      (attempt) => attempt.selected !== question.answer || attempt.guess,
    ) ||
    attempts.length >= 3 ||
    session.entries.some(
      (other) => other.qid === question.id && !other.answered,
    )
  )
    return;
  const lastTwo = attempts.slice(-2);
  if (
    lastTwo.length === 2 &&
    lastTwo.every(
      (attempt) => attempt.selected === question.answer && !attempt.guess,
    )
  )
    return;
  const retry = makeEntry(question, true, session.shuffleMode || "none");
  if (!session.shuffleMode)
    retry.order = session.entries
      .find((other) => other.qid === question.id)
      .order.slice();
  // Come back 4-6 questions later, but not in the middle of a run of
  // questions from the same unit.
  let position = Math.min(
    session.entries.length,
    session.index + 4 + Math.floor(Math.random() * 3),
  );
  while (
    position > 0 &&
    position < session.entries.length &&
    byId.get(session.entries[position - 1].qid).unitId ===
      byId.get(session.entries[position].qid).unitId
  )
    position += 1;
  session.entries.splice(position, 0, retry);
}

function examTimeUp() {
  const session = activeSession();
  return !!(
    session &&
    session.type === "exam" &&
    session.deadline &&
    Date.now() >= session.deadline
  );
}

function recordChoice(optionKey) {
  const session = activeSession();
  if (!session || examTimeUp()) return false;
  const entry = currentEntry();
  const question = App.bank.deck.byId.get(entry.qid);
  if (
    !Object.hasOwn(question.options, optionKey) ||
    (session.type === "practice" && entry.answered)
  )
    return false;
  entry.selected = optionKey;
  entry.answered = true;
  entry.skipped = false;
  if (session.type === "practice") {
    App.undo = {
      entry,
      before: recordEntryResult(entry),
    };
    queueRetry(entry);
  }
  saveSoon();
  return true;
}

function clearAnswer() {
  const session = activeSession();
  const entry = currentEntry();
  if (!session || session.type !== "exam" || !entry.answered || examTimeUp())
    return false;
  entry.selected = null;
  entry.answered = false;
  saveSoon();
  return true;
}

function answerDontKnow() {
  const session = activeSession();
  if (!session || session.type !== "practice") return false;
  const entry = currentEntry();
  if (entry.answered) return false;
  entry.answered = true;
  entry.selected = null;
  entry.skipped = false;
  entry.guess = false;
  recordEntryResult(entry);
  App.undo = null;
  queueRetry(entry);
  saveSoon();
  return true;
}

function canMarkGuess() {
  const session = activeSession();
  const entry = currentEntry();
  if (!session || !entry) return false;
  if (session.type === "exam" || !entry.answered) return true;
  return entry.selected !== null && App.undo?.entry === entry;
}

function setGuess(guess) {
  const session = activeSession();
  const entry = currentEntry();
  if (!canMarkGuess() || entry.guess === guess) return false;
  entry.guess = guess;
  if (session.type === "practice" && entry.answered) {
    const question = App.bank.deck.byId.get(entry.qid);
    App.db.records[question.id] = recordAnswer(
      App.undo.before,
      question,
      entry.selected === question.answer,
      entry.guess,
      entry.retry,
    );
    // Drop retries already queued for this question; queueRetry decides anew.
    const kept = session.entries.filter(
      (other, position) =>
        !(
          position > session.index &&
          other.qid === question.id &&
          other.retry &&
          !other.answered
        ),
    );
    if (kept.length !== session.entries.length) session.entries = kept;
    queueRetry(entry);
  }
  saveSoon();
  return true;
}

function toggleFlag() {
  const entry = currentEntry();
  if (!activeSession() || !entry) return false;
  entry.flag = !entry.flag;
  saveSoon();
  return true;
}

function goToEntry(index) {
  const session = App.session;
  if (session) {
    session.index = Math.max(0, Math.min(session.entries.length - 1, index));
    App.undo = null;
    saveSoon();
  }
}

function advanceSession() {
  const session = activeSession();
  if (!session) return "done";
  const current = session.index;
  if (session.type === "exam") {
    if (current < session.entries.length - 1) {
      goToEntry(current + 1);
      return "moved";
    }
    return "done";
  }
  const nextUnanswered = session.entries.findIndex(
    (entry, position) => position > current && !entry.answered,
  );
  if (nextUnanswered >= 0) {
    goToEntry(nextUnanswered);
    return "moved";
  }
  const firstUnanswered = session.entries.findIndex((entry) => !entry.answered);
  if (firstUnanswered >= 0 && firstUnanswered !== current) {
    goToEntry(firstUnanswered);
    return "wrapped";
  }
  return firstUnanswered === current ? "stay" : "done";
}

function skipEntry() {
  const session = activeSession();
  const entry = currentEntry();
  if (!session || entry.answered) return "moved";
  entry.skipped = true;
  const nextUnanswered = session.entries.findIndex(
    (other, position) => position > session.index && !other.answered,
  );
  const earlierUnanswered = session.entries.findIndex(
    (other, position) => position < session.index && !other.answered,
  );
  if (nextUnanswered >= 0) goToEntry(nextUnanswered);
  else if (earlierUnanswered >= 0) goToEntry(earlierUnanswered);
  else {
    saveSoon();
    return "last";
  }
  return "moved";
}

function sessionCounts(session = App.session) {
  const byId = App.bank.deck.byId;
  const firstAttempts = session.entries.filter((entry) => !entry.retry);
  const answered = firstAttempts.filter((entry) => entry.answered);
  return {
    total: firstAttempts.length,
    answered: answered.length,
    correct: answered.filter(
      (entry) => entry.selected === byId.get(entry.qid).answer,
    ).length,
    guessed: firstAttempts.filter((entry) => entry.guess && entry.answered)
      .length,
    flagged: session.entries.filter((entry) => entry.flag).length,
    retriesLeft: session.entries.filter(
      (entry) => entry.retry && !entry.answered,
    ).length,
    unanswered: firstAttempts.length - answered.length,
  };
}

function finishSession() {
  const session = activeSession();
  if (!session) return null;
  // Exam answers can change until submission, so they are recorded only now.
  if (session.type === "exam")
    for (const entry of session.entries) {
      if (entry.answered) recordEntryResult(entry);
    }
  session.finished = true;
  session.finishedAt = Date.now();
  App.undo = null;
  const counts = sessionCounts(session);
  App.db.history = [
    ...App.db.history,
    {
      at: session.finishedAt,
      type: session.type,
      label: session.label || "",
      n: counts.total,
      answered: counts.answered,
      correct: counts.correct,
      guessed: counts.guessed,
      ms:
        session.type === "exam"
          ? session.finishedAt - session.startedAt
          : session.elapsed || session.finishedAt - session.startedAt,
    },
  ].slice(-60);
  App.db.lastResult = cloneJson(session);
  App.session = null;
  saveNow();
  return App.db.lastResult;
}

function sessionDiscard() {
  App.session = null;
  App.undo = null;
  saveNow();
}

function toggleStar(questionId) {
  const record = recordFor(questionId);
  App.db.records[questionId] = {
    ...record,
    starred: !record.starred,
  };
  saveSoon();
  return App.db.records[questionId].starred;
}
