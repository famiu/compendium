function kbd(...keys) {
  return h(
    "span",
    {
      class: "keys",
    },
    keys.map((key) =>
      h("kbd", {
        text: key,
      }),
    ),
  );
}

function openHelp() {
  const shortcuts = [
    [kbd("A", "\u2013", "F"), "Choose an answer by its letter"],
    [kbd("1", "\u2013", "9"), "Choose an answer by its position"],
    [kbd("Enter"), "Next question"],
    [kbd("\u2190"), "Previous question"],
    [kbd("G"), "Mark or unmark as a guess"],
    [kbd("K"), "Skip for now"],
    [kbd("X"), "I don\u2019t know, show the answer"],
    [kbd("S"), "Star the question"],
    [kbd("M"), "Mark for review in an exam"],
    [kbd("N"), "Show or hide the question list"],
    [kbd("Esc"), "Leave the session (exam clocks keep running)"],
    ...(window.libraryAsk
      ? [
          [kbd("/"), "Search"],
          [kbd("?"), "Ask, except during an exam"],
        ]
      : []),
    [
      kbd(/Mac|iP/.test(navigator.platform) ? "\u2318" : "Ctrl", "/"),
      "Open this help",
    ],
  ];
  const body = h(
    "div",
    {
      class: "help",
    },
    h("h3", {
      text: "Practice",
    }),
    h("p", {
      text: "After each question you see the answer and any explanation. With retries on, missed or guessed questions return up to twice in the same session. \u201CSkip for now\u201D leaves the question for the end. \u201CI don\u2019t know\u201D shows the answer and counts as a miss.",
    }),
    h("p", {
      text: "Mark a guess just before or after answering. Even a correct guess brings the question back sooner.",
    }),
    h("h3", {
      text: "Exams",
    }),
    h("p", {
      text: "Answers and explanations stay hidden until you submit. You can move between questions, change answers and mark questions to come back to. A timed exam keeps running if you close the page and submits itself when time is up.",
    }),
    h("h3", {
      text: "Rounds",
    }),
    h("p", {
      text: "Study in many short rounds over a day or two. \u201CNext round\u201D selects questions that need work first, then new ones, then those marked Learning and finally Solid. Ties go to the question you haven’t seen for the longest time. Sets stay together. The selected questions and sets are shuffled. Keep going until you fill in the progress chart at the top.",
    }),
    h("p", {
      text: "Only first attempts count toward these labels. A question stays New until you answer it. You’ll see Needs work if your last answer was wrong or a guess, or if at least half your recent answers were wrong. This check uses up to six of your latest answers. Otherwise, two correct answers in a row without guessing earn Solid. Until then you’ll see Learning.",
    }),
    h("h3", {
      text: "Keyboard",
    }),
    h(
      "table",
      {
        class: "key-table",
      },
      h(
        "tbody",
        null,
        shortcuts.map(([keys, action]) =>
          h(
            "tr",
            null,
            h("td", null, keys),
            h("td", {
              text: action,
            }),
          ),
        ),
      ),
    ),
    h("h3", {
      text: "Your data",
    }),
    h("p", {
      text: "Progress is stored in this browser only, and a session you leave is kept so you can resume it. Use \u201CBack up progress\u201D in the quiz menu to move it to another browser or device, and before clearing browser data.",
    }),
  );
  openDialog({
    title: "Help",
    body: body,
    className: "dialog-wide",
  });
}
