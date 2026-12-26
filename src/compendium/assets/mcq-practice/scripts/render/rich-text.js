// Every text of the bank as HTML, by the text itself. bank.py renders them with
// the document builder when it makes the page.
const rendered = JSON.parse(document.getElementById("bank-html").textContent);

function rich(text, extraClass) {
  const element = h("div", {
    class: `rich${extraClass ? ` ${extraClass}` : ""}`,
  });
  const source = String(text ?? "").trim();
  if (Object.hasOwn(rendered, source)) element.innerHTML = rendered[source];
  else element.textContent = source;
  return element;
}

// Wide tables, code and formulas are fitted to their boxes (fitContent, from
// assets/shared/content.js) whenever the page draws something or changes size.
const root = document.getElementById("root");
let fitTimer = 0;
function refit() {
  clearTimeout(fitTimer);
  fitTimer = setTimeout(() => window.fitContent(root), 60);
}
new MutationObserver(refit).observe(root, { childList: true, subtree: true });
window.addEventListener("resize", refit);
document.fonts.ready.then(refit);
