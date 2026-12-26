function questionSignature(question) {
  return hashString(JSON.stringify([question.options, question.answer]));
}

function makeEntry(question, retry, shuffleMode) {
  const mixed =
    question.shuffleOptions &&
    (shuffleMode === "both" || shuffleMode === "options");
  return {
    qid: question.id,
    order: mixed ? shuffle(question.keys) : question.keys.slice(),
    selected: null,
    answered: false,
    guess: false,
    flag: false,
    retry: retry,
    skipped: false,
    at: 0,
    mixed: mixed,
    sig: questionSignature(question),
  };
}

function optionLabels(question, order, mixed) {
  const inOriginalOrder = order.every(
    (key, index) => key === question.keys[index],
  );
  const useOwnKeys =
    mixed !== true &&
    inOriginalOrder &&
    question.keys.every((key) => key.length <= 3);
  return new Map(
    order.map((key, index) => [
      key,
      useOwnKeys ? key : String.fromCharCode(65 + index),
    ]),
  );
}

function restoreSession(session) {
  const byId = App.bank.deck.byId;
  if (
    !session ||
    session.version !== 3 ||
    !Array.isArray(session.entries) ||
    !session.entries.length ||
    session.entries.length > 15e3 ||
    !["exam", "practice"].includes(session.type)
  )
    return null;
  const isValidEntry = (entry) => {
    if (
      !entry ||
      !byId.has(entry.qid) ||
      !Array.isArray(entry.order) ||
      typeof entry.answered != "boolean" ||
      typeof entry.retry != "boolean" ||
      typeof entry.guess != "boolean"
    )
      return false;
    const options = byId.get(entry.qid).options;
    return (
      entry.order.length === Object.keys(options).length &&
      new Set(entry.order).size === entry.order.length &&
      entry.order.every((key) => Object.hasOwn(options, key)) &&
      (entry.selected === null || Object.hasOwn(options, entry.selected))
    );
  };
  const finished = session.finished === true;
  if (!["both", "questions", "options", "none"].includes(session.shuffleMode))
    session.shuffleMode = "";
  let index = Math.max(
    0,
    Math.min(session.entries.length - 1, Number(session.index) || 0),
  );
  // Entries carry per-question signatures, so only the questions that
  // changed or disappeared are dropped (or rebuilt, for live first tries).
  const staleIds = new Set();
  for (const entry of session.entries) {
    const question = byId.get(entry.qid);
    if (
      !question ||
      !isValidEntry(entry) ||
      entry.sig !== questionSignature(question)
    )
      staleIds.add(entry.qid);
  }
  if (staleIds.size) {
    const kept = [];
    session.entries.forEach((entry, entryIndex) => {
      const question = byId.get(entry.qid);
      if (
        staleIds.has(entry.qid) &&
        (!question || finished || entry.retry === true)
      ) {
        if (entryIndex < index) index -= 1;
        return;
      }
      kept.push(
        staleIds.has(entry.qid)
          ? {
              ...makeEntry(question, false, session.shuffleMode || "none"),
              flag: entry.flag === true,
            }
          : entry,
      );
    });
    if (!kept.length) return null;
    session.entries = kept;
    index = Math.max(0, Math.min(kept.length - 1, index));
  }
  session.index = index;
  session.originalCount = session.entries.filter(
    (entry) => !entry.retry,
  ).length;
  if (!session.originalCount) return null;
  session.deadline = Number.isFinite(session.deadline)
    ? Math.max(0, session.deadline)
    : 0;
  session.startedAt = Number.isFinite(session.startedAt)
    ? session.startedAt
    : Date.now();
  session.elapsed = Number.isFinite(session.elapsed)
    ? Math.max(0, session.elapsed)
    : 0;
  session.finished = finished;
  session.label =
    typeof session.label == "string" ? session.label.slice(0, 60) : "";
  return session;
}
