// The checks of a document (numeric.py): compares each form's values, in order, with its
// answers, and gives the clue of the first that does not match. What the reader enters
// stays in the form and is cleared when they leave the page.
(() => {
  const form = f => {
    const { places, fields } = JSON.parse(f.dataset.check);
    const inputs = [...f.querySelectorAll('input')], clues = [...f.querySelectorAll('.check-clue')];
    const button = f.querySelector('button'), result = f.querySelector('output'), live = f.querySelector('.check-live');
    const inline = f.closest('.part, .problem-set');
    if (inline) {
      button.classList.add('btn-small');
      const title = f.querySelector('.check-title');
      if (inputs.length === 1 && title.textContent === f.querySelector('label').textContent) title.hidden = true;
    }
    const check = inline ? 'Check' : button.textContent;
    const pattern = places ? /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/ : /^[+-]?\d+$/;
    const format = places ? `Enter a number to ${places} decimal place${places > 1 ? 's' : ''}, without units.`
      : 'Enter a whole number, without units.';

    // A decimal as a whole number of 10^-scale, so that nothing is rounded.
    const exact = text => {
      const [, sign, whole, part = ''] = /^([+-]?)(\d*)\.?(\d*)$/.exec(text);
      return { n: BigInt((sign === '-' ? '-' : '') + (whole + part || '0')), scale: part.length };
    };
    // Whether a and b differ by at most half a unit in the last place asked for.
    const match = (a, b) => {
      const scale = Math.max(a.scale, b.scale, places);
      const at = v => v.n * 10n ** BigInt(scale - v.scale);
      const gap = at(a) - at(b);
      return places ? (gap < 0n ? -gap : gap) * 2n <= 10n ** BigInt(scale - places) : gap === 0n;
    };

    const clear = () => {
      result.textContent = live.textContent = '';
      button.textContent = check;
      [f, ...inputs].forEach(e => e.classList.remove('is-right'));
      clues.forEach(c => { c.textContent = ''; });
      inputs.forEach(i => { i.removeAttribute('aria-invalid'); i.removeAttribute('aria-describedby'); });
    };
    f.addEventListener('input', clear);
    const wrong = (i, words) => {
      clues[i].textContent = words;
      inputs[i].setAttribute('aria-invalid', 'true');
      inputs[i].setAttribute('aria-describedby', clues[i].id);
    };
    const right = i => {
      const text = inputs[i].value.trim().replace('−', '-');
      return pattern.test(text) && match(exact(text), exact(fields[i][0]));
    };
    const grade = () => {
      clear();
      for (const [i, input] of inputs.entries()) {
        if (right(i)) { input.classList.add('is-right'); continue; }
        wrong(i, pattern.test(input.value.trim().replace('−', '-')) ? fields[i][1] : format);
        // Moving to the field reads its description; a field already in focus needs the live region.
        if (document.activeElement === input) live.textContent = clues[i].textContent;
        else input.focus();
        return;
      }
      result.textContent = 'All values match.';  // for a screen reader; the button shows it
      button.textContent = 'Correct';
      f.classList.add('is-right');
    };
    // A submitted exam says what every value is, as there is no next try.
    const mark = () => {
      inputs.forEach((input, i) => {
        if (right(i)) input.classList.add('is-right');
        else wrong(i, `${input.value.trim() ? '' : 'Not answered. '}The answer is ${fields[i][0]}.`);
      });
      return inputs.every((_, i) => right(i));
    };
    const exam = f.closest('.exam');
    f.addEventListener('submit', e => {
      e.preventDefault();
      if (!exam || exam.dataset.state === 'practice') grade();
    });
    if (exam) f.exam = {
      read: () => inputs.map(i => i.value),
      restore(values, stage) {
        clear();
        inputs.forEach((input, i) => {
          input.value = values?.[i] || '';
          input.readOnly = stage === 'up' || stage === 'done';
        });
        return stage === 'done' && mark();
      },
    };
    else addEventListener('pagehide', () => { f.reset(); clear(); });
    const actions = f.querySelector('.check-actions');
    button.textContent = check;
    actions.hidden = button.disabled = false;
  };
  const start = () => document.querySelectorAll('form.numeric[data-check]').forEach(form);
  if (document.readyState === 'loading') addEventListener('DOMContentLoaded', start); else start();
})();
