// The boxes in which the student gives an agent something to work on.
//   giveBox(box, { kept, add, forget, changed })  takes the text and the files of a .give box: files chosen with its clip, pasted or
//     dropped on it are added. kept is what it holds, {text, files}, and may have something already; add(file) keeps
//     one and gives its {name, …}; forget(file) undoes that; and changed() is called as what it holds changes. Gives show(),
//     which draws it again
//   .give[data-give]  is the box of a job (give.py), which starts it
const giveBox = (box, { kept, add, forget, changed = () => {} }) => {
  const make = (tag, props) => Object.assign(document.createElement(tag), props), CROSS = '<svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="m4 4 8 8M12 4l-8 8"/></svg>';
  const list = box.querySelector('.files-in'), text = box.querySelector('textarea'), pick = box.querySelector('[type="file"]'), example = text.placeholder;
  const has = e => pick && e.dataTransfer.types.includes('Files');
  const show = () => {
    list.replaceChildren(...kept.files.map(f => {
      const x = make('button', { type: 'button', innerHTML: CROSS, onclick: () => { kept.files.splice(kept.files.indexOf(f), 1); forget(f); show(); text.focus(); } }), chip = make('span', { className: 'file-in' });
      x.setAttribute('aria-label', `Remove ${f.name}`);
      chip.append(f.name, x);
      return chip;
    }));
    text.value = kept.text;
    text.placeholder = kept.files.length ? '' : example;
    changed();
  };
  async function take(files) {
    for (const f of files) try { kept.files.push(await add(f)); } catch (error) { libraryAsk.say(error.message); }
    show();
  }
  text.oninput = () => { kept.text = text.value; changed(); };
  if (pick) {
    box.querySelector('[data-clip]').onclick = () => pick.click();
    pick.onchange = () => { take([...pick.files]); pick.value = ''; };
    text.onpaste = e => { if (e.clipboardData.files.length) { e.preventDefault(); take([...e.clipboardData.files]); } };
  }
  box.ondragover = e => { if (has(e)) { e.preventDefault(); box.classList.add('is-over'); } };
  box.ondragleave = e => { if (!box.contains(e.relatedTarget)) box.classList.remove('is-over'); };
  box.ondrop = e => { if (has(e)) { e.preventDefault(); box.classList.remove('is-over'); take([...e.dataTransfer.files]); } };
  show();
  return { show };
};

for (const box of document.querySelectorAll('.give[data-give]')) {
  const { give: job, title, request, then } = box.dataset, go = box.querySelector('[data-send]'), kept = { text: '', files: [] };
  const using = libraryAsk.chooser(job, `[data-give="${job}"] .ask-using`);
  const given = () => !!kept.text.trim() || kept.files.length > 0;
  const drawn = giveBox(box, { kept, add: libraryAsk.attach, forget: libraryAsk.detach, changed: () => { go.disabled = !given(); } });
  Object.assign(box, { draft: () => kept, restore: was => { Object.assign(kept, was); drawn.show(); } });  // for setup.js
  // The page is not made anew while the box holds something.
  document.addEventListener('asked-changed', e => { if (given()) e.preventDefault(); });
  go.addEventListener('click', async () => {
    go.disabled = true;
    const choice = await using.choice(), text = kept.text.trim(), about = kept.files.map(f => ({ path: f.path, title: f.name }));
    if (!choice) { go.disabled = false; libraryAsk.about(about, { fill: [request, text].filter(Boolean).join('\n') }); return; }  // without an agent, the panel has the request to copy and how to connect one
    try { await libraryAsk.send(text || request, about, null, choice.agent, { ...choice, aside: job, title }); } catch (error) { libraryAsk.say(error.message); go.disabled = false; return; }
    Object.assign(kept, { text: '', files: [] });
    drawn.show();
    if (box.dispatchEvent(new CustomEvent('given', { bubbles: true, cancelable: true }))) location.href = then;
  });
}
