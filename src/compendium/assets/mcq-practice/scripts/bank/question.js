// Option letters are assigned by shuffling, so a signature holds only the
// answer text, after an empty slot for the letter.
function answerSignature(question) {
  return JSON.stringify(["", question.options[question.answer]]);
}

function answerSignatureMatches(storedSignature, question) {
  return storedSignature === answerSignature(question);
}

function searchHaystack(question) {
  if (!question.haystack)
    question.haystack = [
      question.stem,
      question.section,
      question.setTitle,
      question.setSetup,
      question.explanation,
      question.source,
      ...Object.values(question.options),
      ...Object.values(question.notes || {}),
    ]
      .join(" ")
      .toLowerCase();
  return question.haystack;
}
