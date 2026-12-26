const SOLID_STREAK = 2;

function emptyRecord() {
  return {
    attempts: 0,
    correct: 0,
    wrong: 0,
    streak: 0,
    lastSeen: 0,
    lastAnswerCorrect: null,
    starred: false,
    recent: [],
    guessed: false,
    due: 0,
    interval: 0,
    retryAttempts: 0,
    retryCorrect: 0,
    answerSignature: "",
  };
}

function normalizeRecord(stored) {
  const record = emptyRecord();
  if (!stored || typeof stored != "object") return record;
  for (const field of [
    "attempts",
    "correct",
    "wrong",
    "streak",
    "lastSeen",
    "due",
    "interval",
    "retryAttempts",
    "retryCorrect",
  ])
    record[field] = Math.floor(
      Math.min(
        Number.MAX_SAFE_INTEGER,
        Math.max(0, Number(stored[field]) || 0),
      ),
    );
  record.correct = Math.min(record.correct, record.attempts);
  record.wrong = record.attempts - record.correct;
  record.retryCorrect = Math.min(record.retryCorrect, record.retryAttempts);
  record.lastAnswerCorrect =
    typeof stored.lastAnswerCorrect == "boolean"
      ? stored.lastAnswerCorrect
      : null;
  record.starred = stored.starred === true;
  record.guessed = stored.guessed === true;
  record.recent = Array.isArray(stored.recent)
    ? stored.recent.filter((result) => typeof result == "boolean").slice(-6)
    : [];
  record.answerSignature =
    typeof stored.answerSignature == "string" ? stored.answerSignature : "";
  return record;
}

function isWeakRecord(record) {
  return (
    record.attempts > 0 &&
    (record.lastAnswerCorrect === false ||
      record.guessed ||
      record.recent.filter((correct) => !correct).length >=
        Math.max(1, record.recent.length / 2))
  );
}

function recordStatus(record) {
  if (!record.attempts) return "new";
  if (isWeakRecord(record)) return "weak";
  if (record.streak >= SOLID_STREAK) return "solid";
  return "learning";
}

const STATUS_LABELS = {
  new: "New",
  weak: "Needs work",
  learning: "Learning",
  solid: "Solid",
};

function recordAnswer(record, question, correct, guessed, retry) {
  const updated = {
    ...record,
    recent: record.recent.slice(),
  };
  const now = Date.now();
  updated.lastSeen = now;
  updated.answerSignature = answerSignature(question);
  if (retry) {
    updated.retryAttempts += 1;
    if (correct) updated.retryCorrect += 1;
    if (!correct || guessed) {
      updated.due = now + 86400000;
      updated.interval = 1;
    }
  } else {
    updated.attempts += 1;
    if (correct) updated.correct += 1;
    else updated.wrong += 1;
    updated.lastAnswerCorrect = correct;
    updated.guessed = guessed;
    updated.recent = [...updated.recent, correct].slice(-6);
    updated.streak = correct && !guessed ? updated.streak + 1 : 0;
    // Interval is in days (86400000 ms): it starts at 2, grows 2.2x per
    // confident correct answer up to 60, and drops to 1 on a miss or guess.
    updated.interval =
      correct && !guessed
        ? Math.min(
            60,
            updated.interval
              ? Math.max(2, Math.round(updated.interval * 2.2))
              : 2,
          )
        : 1;
    updated.due = now + updated.interval * 86400000;
  }
  return updated;
}

function normalizeHistory(stored) {
  return Array.isArray(stored)
    ? stored
        .filter(
          (entry) =>
            entry &&
            Number.isFinite(entry.at) &&
            Number.isFinite(entry.n) &&
            entry.n > 0,
        )
        .slice(-60)
        .map((entry) => ({
          at: entry.at,
          type: entry.type === "exam" ? "exam" : "practice",
          label: typeof entry.label == "string" ? entry.label.slice(0, 60) : "",
          n: Math.floor(entry.n),
          answered: Math.floor(Number(entry.answered) || 0),
          correct: Math.floor(Number(entry.correct) || 0),
          guessed: Math.floor(Number(entry.guessed) || 0),
          ms: Math.max(0, Number(entry.ms) || 0),
        }))
    : [];
}

function normalizeDaily(stored) {
  const daily = {};
  if (!stored || typeof stored != "object") return daily;
  const days = Object.keys(stored)
    .filter((day) => /^\d{4}-\d{2}-\d{2}$/.test(day))
    .sort()
    .slice(-90);
  for (const day of days)
    daily[day] = Math.max(0, Math.floor(Number(stored[day]) || 0));
  return daily;
}

function loadProgress(deck, ns) {
  const stored = readStore(PREFIX + ns, null);
  const db = {
    version: 3,
    title: deck.title,
    records: {},
    session: null,
    lastResult: null,
    config: null,
    manifest: {},
    history: [],
    daily: {},
  };
  if (stored && stored.version === 3) {
    db.config = stored.config;
    db.lastResult = stored.lastResult;
    db.session = stored.session;
    db.history = normalizeHistory(stored.history);
    db.daily = normalizeDaily(stored.daily);
    for (const question of deck.questions) {
      if (stored.records?.[question.id])
        db.records[question.id] = normalizeRecord(stored.records[question.id]);
    }
  }
  let reset = 0;
  for (const question of deck.questions) {
    const record = db.records[question.id];
    if (record) {
      // The question's answer changed since this record was written:
      // start over, keeping only the star.
      if (
        record.answerSignature &&
        !answerSignatureMatches(record.answerSignature, question)
      ) {
        db.records[question.id] = {
          ...emptyRecord(),
          starred: record.starred,
        };
        reset += 1;
      }
      db.records[question.id].answerSignature = answerSignature(question);
    }
    db.manifest[question.id] = answerSignature(question);
  }
  return {
    db: db,
    reset: reset,
  };
}

function summarize(deck, db) {
  const summary = {
    total: deck.questions.length,
    attempted: 0,
    new: 0,
    weak: 0,
    learning: 0,
    solid: 0,
    starred: 0,
    firstTries: 0,
    firstCorrect: 0,
    lastSeen: 0,
  };
  for (const question of deck.questions) {
    const record = db.records[question.id] || emptyRecord();
    summary[recordStatus(record)] += 1;
    if (record.attempts) summary.attempted += 1;
    if (record.starred) summary.starred += 1;
    summary.firstTries += record.attempts;
    summary.firstCorrect += record.correct;
    if (record.lastSeen > summary.lastSeen) summary.lastSeen = record.lastSeen;
  }
  return summary;
}

const FILTERS = [
  "all",
  "priority",
  "weak",
  "missed",
  "unseen",
  "starred",
];
// "0" means every matching question.
const COUNT_CHOICES = ["10", "20", "30", "50", "0"];

function normalizeConfig(stored, deck) {
  const config = {
    sessionType: "practice",
    filter: "all",
    search: "",
    count: "0",
    shuffleMode: "both",
    balanced: true,
    retries: true,
    minutes: "0",
    sections: deck.sections.map((_section, index) => index),
    sectionCount: deck.sections.length,
  };
  if (!stored || typeof stored != "object") return config;
  if (["practice", "exam"].includes(stored.sessionType))
    config.sessionType = stored.sessionType;
  if (FILTERS.includes(stored.filter)) config.filter = stored.filter;
  else if (stored.filter === "due") config.filter = "priority";
  if (typeof stored.search == "string")
    config.search = stored.search.slice(0, 200);
  if (COUNT_CHOICES.includes(String(stored.count)))
    config.count = String(stored.count);
  if (["both", "questions", "options", "none"].includes(stored.shuffleMode))
    config.shuffleMode = stored.shuffleMode;
  if (typeof stored.balanced == "boolean") config.balanced = stored.balanced;
  if (typeof stored.retries == "boolean") config.retries = stored.retries;
  const minutes = Math.floor(Number(stored.minutes));
  if (minutes > 0 && minutes <= 600) config.minutes = String(minutes);
  // Saved section indexes only apply while the deck has the same number of
  // sections.
  if (
    Array.isArray(stored.sections) &&
    (stored.sectionCount === undefined ||
      stored.sectionCount === deck.sections.length)
  ) {
    const sections = stored.sections
      .map(Number)
      .filter(
        (index) =>
          Number.isInteger(index) && index >= 0 && index < deck.sections.length,
      );
    if (sections.length)
      config.sections = [...new Set(sections)].sort((a, b) => a - b);
  }
  return config;
}
