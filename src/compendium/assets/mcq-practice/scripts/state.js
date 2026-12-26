const App = {
  bank: null,
  db: null,
  config: null,
  session: null,
  undo: null,
  shown: {},  // the question last drawn: its session, place and whether its answer was
  screen: "study",
  storageOk: true,
  prefs: {
    theme: "auto",
    size: 1,
    autoAdvance: false,
    rail: false,
  },
};
