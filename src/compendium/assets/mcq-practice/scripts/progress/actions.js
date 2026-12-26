function downloadProgressBackup() {
  download(
    serializeProgressBackup(),
    `${safeName(App.bank.deck.title)}-progress.json`,
    "application/json",
  );
  toast("Progress backup saved to your downloads.");
}

function pickFile(accept) {
  return new Promise((resolve) => {
    const input = h("input", {
      type: "file",
      accept: accept,
      class: "visually-hidden",
      tabIndex: -1,
    });
    input.addEventListener("change", () => {
      resolve(input.files[0] || null);
      input.remove();
    });
    // Fired by browsers that report a dismissed file picker.
    input.addEventListener("cancel", () => {
      resolve(null);
      input.remove();
    });
    document.body.append(input);
    input.click();
  });
}

async function promptRestoreProgress() {
  const file = await pickFile(".json,application/json");
  if (file)
    try {
      if (file.size > 10 * 1024 * 1024)
        throw new Error("The backup file is larger than 10 MB.");
      const backup = parseProgressBackup(await file.text());
      if (!backup.matching)
        throw new Error("This backup has no questions in common with this quiz.");
      if (
        !(await confirmBox(
          "Restore progress?",
          `${plural(backup.matching, "question")} from this quiz found in the backup. Restoring replaces progress for matching questions unless the answer changed. It can also replace your session, results, settings and history.`,
          "Restore",
        ))
      )
        return;
      const result = applyProgressBackup(backup);
      if (!result.restored) {
        toast(
          "Nothing was restored. The answers to all matching questions have changed since the backup.",
        );
        return;
      }
      go(allowedScreen(App.screen), { replace: true });
      toast(
        `Restored ${plural(result.restored, "question")}${result.changed ? `; skipped ${result.changed} whose answer has changed` : ""}.`,
      );
    } catch (error) {
      toast(`Could not restore progress. ${error.message}`);
    }
}

async function promptResetProgress() {
  if (
    await confirmBox(
      "Reset progress for this quiz?",
      "This removes every saved answer, star, session and result for this quiz from this browser. It cannot be undone. Back up your progress first if you might want it back.",
      "Reset",
      "danger",
    )
  ) {
    clearAllProgress();
    go("study", { replace: true });
    toast("Progress reset.");
  }
}
