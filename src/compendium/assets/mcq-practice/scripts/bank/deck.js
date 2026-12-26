// A value of the bank as text, "" when it is left out.
function bankText(value) {
  return String(value ?? "").trim();
}

// The bank as the app uses it, made from the data in the page, which bank.py
// has checked.
function readDeck(raw) {
  const sections = raw.sections.map((section, sectionIndex) => {
    const title = bankText(section.title) || `Section ${sectionIndex + 1}`;
    const units = section.questions.map((entry, unitIndex) => {
      const id = `unit-${sectionIndex}-${unitIndex}`;
      const isSet = "questions" in entry;
      const entries = isSet ? entry.questions : [entry];
      return {
        id,
        kind: isSet ? "set" : "question",
        sectionIndex,
        questions: entries.map((question, setIndex) =>
          readQuestion(question, {
            unitId: id,
            unitKind: isSet ? "set" : "question",
            section: title,
            sectionIndex,
            setTitle: isSet ? bankText(entry.title) : "",
            setSetup: isSet ? bankText(entry.context) : "",
            setIndex,
            setSize: entries.length,
          }),
        ),
      };
    });
    return { title, questions: units.flatMap((unit) => unit.questions), units };
  });
  const units = sections.flatMap((section) => section.units);
  const questions = units.flatMap((unit) => unit.questions);
  nameQuestions(questions);
  return {
    title: bankText(raw.title) || "Untitled quiz",
    subtitle: bankText(raw.subtitle),
    sections,
    units,
    questions,
    byId: new Map(questions.map((question) => [question.id, question])),
    unitById: new Map(units.map((unit) => [unit.id, unit])),
  };
}

function readQuestion(entry, place) {
  const readOption = (value) =>
    typeof value == "object"
      ? { text: bankText(value.text), why: bankText(value.why) }
      : { text: bankText(value), why: "" };
  const answerText = bankText(entry.answer);
  const listed = "options" in entry;
  let ordered = listed
    ? entry.options.map(readOption)
    : [{ text: answerText, why: "" }, ...entry.wrong.map(readOption)];
  const byText = (a, b) => (a.text < b.text ? -1 : a.text > b.text ? 1 : 0);
  const sorted = ordered.slice().sort(byText);
  const sortedTexts = sorted.map((option) => option.text);
  // Shuffling a sorted copy with a seed derived from the texts gives every
  // question a stable option order (and letters) whatever order the file
  // lists its wrong options in.
  if (!listed) ordered = seededShuffle(sorted, JSON.stringify(sortedTexts));
  const options = {};
  const notes = {};
  let answer = "";
  ordered.forEach((option, index) => {
    const letter = String.fromCharCode(65 + index);
    options[letter] = option.text;
    if (option.why) notes[letter] = option.why;
    if (option.text === answerText) answer = letter;
  });
  const stem = bankText(entry.question);
  return {
    ...place,
    id: bankText(entry.id),
    // Names a question without an id: changing what is hashed loses its progress.
    hashId: hashString(
      JSON.stringify(["2", stem, place.setTitle, place.setSetup, sortedTexts]),
    ),
    stem,
    options,
    keys: Object.keys(options),
    answer,
    notes,
    explanation: bankText(entry.why),
    source: bankText(entry.source),
    shuffleOptions: entry.shuffle !== false,
  };
}

// Questions without an id take their content hash, numbered when it is taken.
function nameQuestions(questions) {
  const used = new Set(questions.map((question) => question.id));
  for (const question of questions) {
    if (question.id) continue;
    question.id = question.hashId;
    for (let suffix = 1; used.has(question.id); suffix += 1)
      question.id = `${question.hashId}-${suffix}`;
    used.add(question.id);
  }
}

// Mulberry32-style PRNG seeded from the seed string, so the same input always
// yields the same order.
function seededShuffle(items, seed) {
  let state = parseInt(hashString(seed), 36) >>> 0;
  return shuffle(items, () => {
    state = (state + 1831565813) >>> 0;
    let value = state;
    value = Math.imul(value ^ (value >>> 15), value | 1);
    value ^= value + Math.imul(value ^ (value >>> 7), value | 61);
    return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
  });
}
