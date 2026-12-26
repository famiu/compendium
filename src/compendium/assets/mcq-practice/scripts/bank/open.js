// `ns` is the storage key suffix the bank's progress is kept under.
function openBank(raw, ns) {
  const deck = readDeck(raw);
  const progress = loadProgress(deck, ns);
  App.bank = { deck, ns };
  App.db = progress.db;
  App.config = normalizeConfig(progress.db.config, deck);
  App.undo = null;
  const session = restoreSession(progress.db.session);
  App.session = session && !session.finished ? session : null;
  const lastResult = restoreSession(progress.db.lastResult);
  App.db.lastResult =
    lastResult && lastResult.finished
      ? lastResult
      : session && session.finished
        ? session
        : null;
  saveNow();
  return { reset: progress.reset };
}
