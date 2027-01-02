// The choices of a document (questions.py): marks what was picked when it is checked, shows why each choice is
// right or wrong and opens the solution. In the Library, what was picked is kept in the browser. An answer in Ask
// may hold choices too: readyChoices(root) readies those in root, and what is picked there is not kept.
(() => {
  globalThis.readyChoices = root => {
    const data = document.getElementById('reader-data'), page = data && JSON.parse(data.textContent);
    const KEY = page?.dataset && 'compendium.choices:v1:' + page.dataset;
    const all = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } };
    for (const form of root.querySelectorAll('form.mcq')) {
      if (form.ready) continue;
      form.ready = true;
      const items = [...form.querySelectorAll('.mcq-choice')], inputs = items.map(e => e.querySelector('input'));
      const foot = form.querySelector('.mcq-foot'), button = foot.querySelector('button'), said = foot.querySelector('.mcq-said');
      const right = Number(form.dataset.right), whys = form.querySelectorAll('.mcq-why');
      const problem = form.closest('section.problem'), part = form.closest('.part'), id = [problem?.dataset.id, part?.dataset.id].filter(Boolean).join('/');
      const after = [];
      if (!problem) for (let e = form.nextElementSibling; e && !e.matches('form.mcq'); e = e.nextElementSibling) after.push(e);
      const solution = (problem ? [...(part || problem).children] : after).find(e => e.matches('details[data-kind="solution"]'));
      const words = i => items[i]?.querySelector('.mcq-text').textContent.replace(/\s+/g, ' ').trim();
      const exam = form.closest('.exam');
      let checked = false, lost = false;  // lost: what was picked in the exam is not among the choices now
      const picked = () => inputs.findIndex(i => i.checked);
      const keep = () => {
        if (exam) {
          form.dispatchEvent(new Event('choice-change', { bubbles: true }));
          return;
        }
        if (!KEY || !id) return;
        const now = all(), mine = now[page.reference] ??= {};
        if (picked() < 0) delete mine[id]; else mine[id] = { picked: words(picked()), checked };
        try { localStorage.setItem(KEY, JSON.stringify(now)); } catch {}
      };
      const draw = () => {
        const at = picked();
        items.forEach((e, i) => { e.classList.toggle('is-right', checked && i === right); e.classList.toggle('is-wrong', checked && i === at && i !== right); inputs[i].disabled = checked; });
        whys.forEach(e => { e.hidden = !checked; });
        form.classList.toggle('is-checked', checked);
        form.classList.toggle('is-correct', checked && at === right);
        button.disabled = at < 0;
        button.textContent = checked ? 'Try again' : 'Check';
        form.classList.toggle('is-lost', lost);
        said.textContent = (lost ? 'The answer saved for this question doesn’t match any of its choices now. ' : '') + (!checked ? '' : at === right ? 'Correct.'
          : `${lost ? '' : at < 0 ? 'Not answered. ' : 'Not quite. '}The answer is ${String.fromCharCode(65 + right)}.`);
      };
      form.addEventListener('change', () => { lost = false; keep(); draw(); });
      form.addEventListener('submit', e => {
        e.preventDefault();
        if (picked() < 0 || exam && exam.dataset.state !== 'practice') return;
        checked = !checked;
        if (!checked) form.reset();
        if (solution) solution.open = checked;
        keep();
        draw();
        if (!checked) inputs[0].focus();
      });
      const kept = !exam && KEY && id && all()[page.reference]?.[id], was = kept ? items.findIndex((_, i) => words(i) === kept.picked) : -1;
      form.reset();
      if (was >= 0) { inputs[was].checked = true; checked = !!kept.checked; }
      if (exam) form.exam = {
        // The order of the choices can change with the document, so what is saved names the choice itself.
        read: () => ({ picked: inputs[picked()]?.value ?? null, checked }),
        restore(value, stage) {
          form.reset();
          const input = inputs.find(i => i.value === value?.picked);
          if (input) input.checked = true;
          lost = !input && value?.picked != null;
          checked = stage === 'done' || stage === 'practice' && !lost && !!value?.checked;
          draw();
          if (stage === 'up') inputs.forEach(input => { input.disabled = true; });
          return lost ? null : picked() === right;
        },
      };
      foot.hidden = false;
      draw();
    }
  };
  const start = () => readyChoices(document);
  if (document.readyState === 'loading') addEventListener('DOMContentLoaded', start); else start();
})();
