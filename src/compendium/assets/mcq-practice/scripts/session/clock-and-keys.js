function tickSessionClock() {
  const session = activeSession();
  if (!session) return;
  if (App.screen === "session" && !document.hidden) {
    session.elapsed = (session.elapsed || 0) + 1000;
  }
  if (session.type !== "exam" || !session.deadline) return;
  const secondsLeft = Math.max(
    0,
    Math.ceil((session.deadline - Date.now()) / 1000),
  );
  const timer = document.getElementById("timer");
  if (timer) {
    renderClock(document.getElementById("timer-text"), secondsLeft);
    timer.classList.toggle("is-urgent", secondsLeft <= 60);
  }
  const resumeClock = document.getElementById("resume-clock");
  if (resumeClock) renderClock(resumeClock, secondsLeft);
  if (secondsLeft === 0) {
    for (const dialog of document.querySelectorAll("dialog[open]")) {
      dialog.close();
    }
    finishSession();
    showSessionResults("Time is up. Your exam was submitted.");
    return;
  }
  // Warn once when crossing each threshold; the 5-second window keeps a
  // warning from firing when an exam is resumed long after it passed.
  for (const threshold of [300, 60]) {
    if (
      secondsLeft <= threshold &&
      lastClockSeconds > threshold &&
      secondsLeft > threshold - 5
    ) {
      toast(threshold === 300 ? "5 minutes left." : "1 minute left.");
    }
  }
  setLastClockSeconds(secondsLeft);
}

function handleSessionKeydown(event) {
  if (
    App.screen !== "session" ||
    event.ctrlKey ||
    event.metaKey ||
    event.altKey ||
    event.repeat ||
    isDialogOpen()
  )
    return;
  const session = activeSession();
  if (!session) return;
  const target = event.target;
  if (
    target.closest &&
    target.closest('input,select,textarea,[contenteditable="true"],.menu-list')
  )
    return;
  const entry = currentEntry();
  const key = event.key;
  const onControl = !!(target.closest && target.closest("button,a,summary"));
  const inCode = !!(target.closest && target.closest("pre"));
  const consume = () => event.preventDefault();
  if (/^[1-9]$/.test(key)) {
    const optionKey = entry.order[Number(key) - 1];
    if (optionKey) {
      consume();
      chooseOption(optionKey);
    }
  } else if (key === "Enter") {
    const option = target.closest ? target.closest(".opt") : null;
    const optionInert =
      option &&
      (option.getAttribute("aria-disabled") === "true" ||
        option.getAttribute("aria-pressed") === "true");
    // Let Enter activate a focused control unless it is an option that
    // clicking would not change.
    if (onControl && !optionInert) return;
    if (entry.answered || session.type === "exam") {
      consume();
      goNext();
    }
  } else if (key === "ArrowRight" && !inCode) {
    if (entry.answered || session.type === "exam") {
      consume();
      goNext();
    }
  } else if (key === "ArrowLeft" && !inCode) {
    consume();
    goPrevious();
  } else if (key === "Escape") {
    consume();
    leaveSession();
  } else if (key === "?") {
    // The Library's Ask stays closed to this key while an exam runs.
    if (session.type === "exam") consume();
  } else {
    const letter = key.length === 1 ? key.toLowerCase() : "";
    const actions = {
      g: toggleGuess,
      k: skipQuestion,
      x: revealAnswer,
      s: toggleStarCurrent,
      m: toggleMarkForReview,
      n: toggleQuestionList,
    };
    if (/^[a-f]$/.test(letter)) {
      const question = App.bank.deck.byId.get(entry.qid);
      const labels = optionLabels(question, entry.order, entry.mixed);
      // Match the displayed label first; fall back to the option at that
      // position.
      const optionKey =
        entry.order.find(
          (candidate) => labels.get(candidate).toLowerCase() === letter,
        ) || entry.order[letter.charCodeAt(0) - 97];
      if (optionKey) {
        consume();
        chooseOption(optionKey);
      }
    } else if (actions[letter]) {
      consume();
      actions[letter]();
    }
  }
}
