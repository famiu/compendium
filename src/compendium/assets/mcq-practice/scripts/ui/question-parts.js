function starToggleButton(question, onChange) {
  const button = h("button", {
    class: "icon-btn star-toggle",
    "aria-label": "Star this question",
    data: { fk: `star-${question.id}` },
  }, icon("star", 20));
  const update = () => {
    const starred = recordFor(question.id).starred;
    button.setAttribute("aria-pressed", String(starred));
    button.classList.toggle("is-on", starred);
    button.title = starred ? "Starred" : "Star this question";
  };
  button.addEventListener("click", () => {
    toggleStar(question.id);
    update();
    if (onChange) onChange();
  });
  update();
  return button;
}

function contextBlock(question) {
  if (!question.setTitle && !question.setSetup) return null;
  return h(
    "section",
    { class: "context", "aria-label": "Shared setup" },
    question.setTitle ? h("h3", { text: question.setTitle }) : null,
    question.setSetup ? rich(question.setSetup) : null,
  );
}

function optionRows(question, order, mixed, selected, showSelected) {
  const labels = optionLabels(question, order, mixed);
  return h(
    "ul",
    { class: "options is-static" },
    order.map((optionKey) => {
      const isAnswer = optionKey === question.answer;
      const isSelected = showSelected && selected === optionKey;
      const said = isAnswer
        ? isSelected
          ? "Your answer, correct"
          : "Correct answer"
        : isSelected
          ? "Your answer"
          : "";
      return h(
        "li",
        {
          class: `opt${isAnswer ? " is-right" : isSelected ? " is-wrong" : " is-dim"}`,
        },
        h("span", { class: "bubble", text: labels.get(optionKey) }),
        rich(question.options[optionKey], "opt-text"),
        said
          ? h(
              "span",
              { class: "opt-said" },
              icon(isAnswer ? "check" : "close", 15),
              said,
            )
          : null,
        question.notes && question.notes[optionKey]
          ? rich(question.notes[optionKey], "opt-why")
          : null,
      );
    }),
  );
}

function questionHistoryText(question) {
  const record = recordFor(question.id);
  return record.attempts
    ? `${`Answered ${record.attempts === 1 ? "once" : `${record.attempts} times`}, ${record.correct} correct`}. Last seen ${agoText(record.lastSeen)}.`
    : "Not attempted yet.";
}

function entryOutcome(entry, question) {
  if (!entry.answered) return { state: "open", text: "Unanswered" };
  if (entry.selected === null) return { state: "wrong", text: "Did not know" };
  if (entry.selected !== question.answer) {
    return { state: "wrong", text: "Missed" };
  }
  if (entry.guess) return { state: "guess", text: "Correct, guessed" };
  return { state: "right", text: "Correct" };
}
