let toastTimer = 0;

function toast(message, action) {
  let container = document.getElementById("toasts");
  if (!container) {
    container = h("div", {
      id: "toasts",
      role: "status",
      "aria-live": "polite",
    });
    document.body.append(container);
  }
  const item = h(
    "div",
    {
      class: "toast",
    },
    h("span", {
      text: message,
    }),
  );
  if (action)
    item.append(
      h(
        "button",
        {
          class: "toast-action",
          onclick: () => {
            container.replaceChildren();
            action.run();
          },
        },
        action.label,
      ),
    );
  container.replaceChildren(item);
  // Inside an open modal dialog the toast must live in the dialog to be seen.
  (document.querySelector("dialog[open]") || document.body).append(container);
  clearTimeout(toastTimer);
  toastTimer = setTimeout(
    () => container.replaceChildren(),
    action ? 8000 : 4500,
  );
}

function openDialog({
  title,
  body,
  actions = [],
  className = "",
  near = false, // beside the control that was pressed for it
  dismissLabel = "Close",
  canDismiss = () => true,
}) {
  let resolveResult;
  const result = new Promise((resolve) => {
    resolveResult = resolve;
  });
  const titleId = `dialog-title-${Math.random().toString(36).slice(2, 8)}`;
  const dialog = h("dialog", {
    class: `dialog ${className}`.trim(),
    "aria-labelledby": titleId,
  });
  let returnValue;
  const close = (value) => {
    returnValue = value;
    dialog.close();
  };
  const header = h(
    "header",
    {
      class: "dialog-head",
    },
    h("h2", {
      id: titleId,
      text: title,
    }),
    h(
      "button",
      {
        class: "icon-btn",
        "aria-label": dismissLabel,
        title: dismissLabel,
        onclick: () => close(undefined),
      },
      icon("close"),
    ),
  );
  const footer = actions.length
    ? h(
        "footer",
        {
          class: "dialog-foot",
        },
        actions.map((action) =>
          h(
            "button",
            {
              class: `btn ${action.kind ? `btn-${action.kind}` : ""}`.trim(),
              autofocus: action.autofocus,
              onclick: () =>
                action.run ? action.run(close) : close(action.value),
            },
            action.label,
          ),
        ),
      )
    : null;
  dialog.append(
    header,
    h(
      "div",
      {
        class: "dialog-body",
      },
      body,
    ),
  );
  if (footer) dialog.append(footer);
  dialog.addEventListener("close", () => {
    const toasts = document.getElementById("toasts");
    if (toasts && dialog.contains(toasts)) document.body.append(toasts);
    dialog.remove();
    resolveResult(returnValue);
  });
  // A click on the dialog element itself is a click on the backdrop.
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog && canDismiss()) close(undefined);
  });
  dialog.addEventListener("cancel", (event) => {
    if (!canDismiss()) event.preventDefault();
  });
  document.body.append(dialog);
  near ? nearDialog(dialog) : dialog.showModal();
  return {
    dialog,
    close,
    result,
  };
}

function confirmBox(title, message, confirmLabel, kind = "primary") {
  return askNear({
    title,
    note: message,
    action: confirmLabel,
    danger: kind === "danger",
  });
}

function isDialogOpen() {
  return !!document.querySelector("dialog[open]");
}

function menuButton(button, getItems) {
  const wrapper = h("div", {
    class: "menu",
  });
  const list = h("div", {
    class: "menu-list",
    role: "menu",
    hidden: true,
  });
  const closeMenu = (returnFocus) => {
    if (!list.hidden) {
      list.hidden = true;
      button.setAttribute("aria-expanded", "false");
      document.removeEventListener("pointerdown", onOutsidePointer, true);
      if (returnFocus) button.focus();
    }
  };
  const onOutsidePointer = (event) => {
    if (!wrapper.contains(event.target)) closeMenu(false);
  };
  const openMenu = () => {
    list.replaceChildren(
      ...getItems()
        .filter(Boolean)
        .map((item) =>
          item === "rule"
            ? h("hr")
            : h(
                "button",
                {
                  class: `menu-item${item.danger ? " is-danger" : ""}`,
                  role: "menuitem",
                  onclick: () => {
                    closeMenu(true);
                    item.run();
                  },
                },
                h("span", {
                  text: item.label,
                }),
                item.note
                  ? h("small", {
                      text: item.note,
                    })
                  : null,
              ),
        ),
    );
    list.hidden = false;
    button.setAttribute("aria-expanded", "true");
    document.addEventListener("pointerdown", onOutsidePointer, true);
    list.querySelector("button")?.focus();
  };
  button.setAttribute("aria-haspopup", "menu");
  button.setAttribute("aria-expanded", "false");
  button.addEventListener("click", () =>
    list.hidden ? openMenu() : closeMenu(true),
  );
  wrapper.addEventListener("keydown", (event) => {
    if (list.hidden) return;
    const items = [...list.querySelectorAll("button")];
    const focused = items.indexOf(document.activeElement);
    if (event.key === "Escape") {
      event.stopPropagation();
      closeMenu(true);
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      items[(focused + step + items.length) % items.length]?.focus();
    } else if (event.key === "Tab") closeMenu(false);
  });
  wrapper.append(button, list);
  return wrapper;
}
