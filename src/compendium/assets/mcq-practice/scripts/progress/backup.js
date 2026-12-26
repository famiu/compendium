function serializeProgressBackup() {
  saveNow();
  const { deck } = App.bank;
  return JSON.stringify(
    {
      format: "mcq-practice-progress",
      version: 3,
      deckTitle: deck.title,
      exportedAt: new Date().toISOString(),
      manifest: App.db.manifest,
      progress: App.db.records,
      session: App.session,
      lastResult: App.db.lastResult,
      config: App.config,
      history: App.db.history,
      daily: App.db.daily,
    },
    null,
    2,
  );
}

function parseProgressBackup(text) {
  let data;
  try {
    data = JSON.parse(text);
  } catch {
    throw new Error("This file is not a progress backup.");
  }
  if (
    !data ||
    data.format !== "mcq-practice-progress" ||
    data.version !== 3 ||
    !data.progress ||
    typeof data.progress != "object" ||
    Array.isArray(data.progress)
  )
    throw new Error("This file is not a progress backup.");
  const { deck } = App.bank;
  let matching = 0;
  for (const question of deck.questions) {
    if (data.progress[question.id]) matching += 1;
  }
  return {
    data,
    matching,
  };
}

function applyProgressBackup({ data }) {
  const { deck } = App.bank;
  let restored = 0;
  let changed = 0;
  for (const question of deck.questions) {
    const saved = data.progress[question.id];
    if (!saved) continue;
    if (
      data.manifest?.[question.id] &&
      !answerSignatureMatches(data.manifest[question.id], question)
    ) {
      changed += 1;
      continue;
    }
    const record = normalizeRecord(saved);
    record.answerSignature = answerSignature(question);
    App.db.records[question.id] = record;
    restored += 1;
  }
  if (restored) {
    // A saved session or result may refer to questions whose answers changed.
    if (!changed) {
      const session = restoreSession(data.session);
      if (session && !session.finished) {
        App.session = session;
        App.undo = null;
      }
      const lastResult = restoreSession(data.lastResult);
      if (lastResult?.finished) App.db.lastResult = lastResult;
    }
    if (data.config) App.config = normalizeConfig(data.config, deck);
    const history = normalizeHistory(data.history);
    if (history.length) App.db.history = history;
    const daily = normalizeDaily(data.daily);
    for (const day of Object.keys(daily))
      App.db.daily[day] = Math.max(App.db.daily[day] || 0, daily[day]);
    saveNow();
  }
  return {
    restored,
    changed,
  };
}

function clearAllProgress() {
  App.db.records = {};
  App.db.lastResult = null;
  App.db.history = [];
  App.db.daily = {};
  App.session = null;
  App.undo = null;
  saveNow();
}
