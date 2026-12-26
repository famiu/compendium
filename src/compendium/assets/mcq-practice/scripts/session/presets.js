const STUDY_PRESETS = [
  {
    id: "smart",
    filter: "priority",
    title: "Next round",
    text: "Favor questions that need work, then new ones.",
  },
  {
    id: "weak",
    filter: "weak",
    title: "Weak spots",
    text: "Recent misses, guesses and questions you often get wrong.",
  },
  {
    id: "new",
    filter: "unseen",
    title: "New questions",
    text: "Questions you haven’t answered yet.",
  },
  {
    id: "starred",
    filter: "starred",
    title: "Starred",
    text: "Practice the questions you starred.",
  },
];

const FILTER_LABELS = {
  all: "All questions",
  priority: "What I need most",
  weak: "Weak or guessed",
  missed: "Last answered incorrectly",
  unseen: "Not attempted yet",
  starred: "Starred",
};

function sessionSizeLabel(count) {
  return Number(count) ? `${count}` : "All";
}

async function confirmAndStartSession(units, options) {
  if (!units.length) {
    toast(
      "No questions match. Select more sections or pick another kind of session.",
    );
    return false;
  }
  const current = activeSession();
  if (current) {
    const counts = sessionCounts(current);
    if (
      !(await confirmBox(
        "Start a new session?",
        current.type === "exam"
          ? `This discards your current exam, with ${counts.answered} of ${counts.total} answered.`
          : `This ends your current practice session, with ${counts.answered} of ${counts.total} answered.${counts.answered ? " Those answers are kept." : ""}`,
        "Start",
      ))
    )
      return false;
  }
  startSession(units, options);
  go("session");
  return true;
}

function countRoundsToday() {
  return App.db.history.filter(
    (entry) => isToday(entry.at) && /^Round \d+$/.test(entry.label),
  ).length;
}

// `preset.section` marks a single-section practice, which is not numbered as a round.
function startPreset(preset, sections = App.config.sections) {
  const pickConfig = {
    filter: preset.filter,
    search: "",
    sections: sections,
    count: App.config.count,
    shuffleMode: "both",
    balanced: true,
  };
  const label =
    preset.id === "smart" && !preset.section
      ? `Round ${countRoundsToday() + 1}`
      : preset.title;
  return confirmAndStartSession(pickUnits(pickConfig), {
    type: "practice",
    shuffleMode: "both",
    retries: true,
    label: label,
  });
}
