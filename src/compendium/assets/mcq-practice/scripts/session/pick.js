function recordFor(questionId) {
  return App.db?.records[questionId] || emptyRecord();
}

function matchesFilter(question, filter, search) {
  const record = recordFor(question.id);
  return filter === "all" ||
    filter === "priority" ||
    (filter === "weak" && isWeakRecord(record)) ||
    (filter === "unseen" && !record.attempts) ||
    (filter === "starred" && record.starred) ||
    (filter === "missed" && record.lastAnswerCorrect === false) ||
    (filter === "solid" && recordStatus(record) === "solid") ||
    (filter === "learning" && recordStatus(record) === "learning")
    ? !search || searchHaystack(question).includes(search)
    : false;
}

const STATUS_PRIORITY = {
  weak: 0,
  new: 1,
  learning: 2,
  solid: 3,
};

function priorityKey(question) {
  const record = recordFor(question.id);
  return {
    rank: STATUS_PRIORITY[recordStatus(record)],
    seen: record.lastSeen,
  };
}

function countUnitQuestions(units) {
  return units.reduce((total, unit) => total + unit.questions.length, 0);
}

function countMatching(filter, sections, search = "") {
  const sectionSet = new Set(sections);
  const query = search.trim().toLowerCase();
  let count = 0;
  for (const question of App.bank.deck.questions)
    if (
      sectionSet.has(question.sectionIndex) &&
      matchesFilter(question, filter, query)
    )
      count += 1;
  return count;
}

function pickUnits(config) {
  const deck = App.bank.deck;
  const sectionSet = new Set(config.sections);
  const query = (config.search || "").trim().toLowerCase();
  let units = deck.units.filter(
    (unit) =>
      sectionSet.has(unit.sectionIndex) &&
      unit.questions.some((question) =>
        matchesFilter(question, config.filter, query),
      ),
  );
  const shuffleQuestions =
    config.shuffleMode === "both" || config.shuffleMode === "questions";
  if (shuffleQuestions) units = shuffle(units);
  if (config.filter === "priority") {
    // A unit ranks by its most urgent question; ties go to the one seen
    // longest ago.
    const unitKeys = new Map(
      units.map((unit) => [
        unit,
        unit.questions
          .map(priorityKey)
          .reduce((best, key) =>
            key.rank < best.rank ||
            (key.rank === best.rank && key.seen < best.seen)
              ? key
              : best,
          ),
      ]),
    );
    units.sort(
      (a, b) =>
        unitKeys.get(a).rank - unitKeys.get(b).rank ||
        unitKeys.get(a).seen - unitKeys.get(b).seen,
    );
  }
  const limit = Number(config.count);
  if (!limit) return units;
  if (!config.balanced || config.filter === "priority") {
    const picked = [];
    let questionCount = 0;
    for (const unit of units) {
      if (questionCount >= limit) break;
      picked.push(unit);
      questionCount += unit.questions.length;
    }
    return shuffleQuestions && config.filter === "priority"
      ? shuffle(picked)
      : picked;
  }
  // Balanced: repeatedly take the next unit from the section that is furthest
  // below its share (its fraction of all matching questions).
  const unitsBySection = new Map();
  for (const unit of units) {
    if (!unitsBySection.has(unit.sectionIndex))
      unitsBySection.set(unit.sectionIndex, []);
    unitsBySection.get(unit.sectionIndex).push(unit);
  }
  const totalQuestions = countUnitQuestions(units);
  const takenBySection = new Map(
    [...unitsBySection.keys()].map((section) => [section, 0]),
  );
  const shareBySection = new Map(
    [...unitsBySection].map(([section, sectionUnits]) => [
      section,
      countUnitQuestions(sectionUnits) / totalQuestions,
    ]),
  );
  const picked = [];
  let questionCount = 0;
  while (
    questionCount < limit &&
    [...unitsBySection.values()].some((sectionUnits) => sectionUnits.length)
  ) {
    const candidates = [...unitsBySection.keys()].filter(
      (section) => unitsBySection.get(section).length,
    );
    candidates.sort(
      (a, b) =>
        takenBySection.get(a) / shareBySection.get(a) -
        takenBySection.get(b) / shareBySection.get(b),
    );
    const section = candidates[0];
    const unit = unitsBySection.get(section).shift();
    picked.push(unit);
    questionCount += unit.questions.length;
    takenBySection.set(
      section,
      takenBySection.get(section) + unit.questions.length,
    );
  }
  if (shuffleQuestions) return shuffle(picked);
  const deckOrder = new Map(deck.units.map((unit, index) => [unit, index]));
  return picked.sort((a, b) => deckOrder.get(a) - deckOrder.get(b));
}
