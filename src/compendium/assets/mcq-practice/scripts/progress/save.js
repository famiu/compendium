function saveNow() {
  if (!App.db || !App.bank) return;
  saveSoon.cancel();
  App.db.session = App.session;
  App.db.config = App.config;
  App.db.updatedAt = Date.now();
  App.storageOk = writeStore(PREFIX + App.bank.ns, App.db);
}

const saveSoon = debounce(saveNow, 250);

function savePrefs() {
  writeStore(`${PREFIX}prefs`, App.prefs);
}

function mergeStoredDb(storedDb) {
  if (!storedDb || storedDb.version !== 3 || !App.db) return false;
  let changed = false;
  for (const question of App.bank.deck.questions) {
    const storedRecord = storedDb.records?.[question.id];
    if (!storedRecord) continue;
    const incoming = normalizeRecord(storedRecord);
    const current = App.db.records[question.id];
    if (
      !current ||
      incoming.lastSeen > current.lastSeen ||
      (incoming.lastSeen === current.lastSeen &&
        incoming.starred !== current.starred)
    ) {
      if (
        incoming.answerSignature &&
        !answerSignatureMatches(incoming.answerSignature, question)
      )
        continue;
      App.db.records[question.id] = incoming;
      changed = true;
    }
  }
  const history = normalizeHistory(storedDb.history);
  if (
    history.length &&
    (!App.db.history.length ||
      history[history.length - 1].at >
        App.db.history[App.db.history.length - 1].at)
  ) {
    App.db.history = history;
    const lastResult = restoreSession(storedDb.lastResult);
    if (lastResult?.finished) App.db.lastResult = lastResult;
    changed = true;
  }
  const daily = normalizeDaily(storedDb.daily);
  for (const day of Object.keys(daily))
    if ((App.db.daily[day] || 0) < daily[day]) {
      App.db.daily[day] = daily[day];
      changed = true;
    }
  return changed;
}
