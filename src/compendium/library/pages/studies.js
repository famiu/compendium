// Your studies: the field for a word of the student's own shows when none of the usual is theirs, and the time zone starts
// as the browser's. A browser that hides it says UTC, so that one is left to choose.
(() => {
  const form = document.querySelector('.is-studies').closest('form'), own = form.elements.own;
  const show = focus => { own.hidden = own.disabled = form.elements.term.value !== ''; if (focus && !own.hidden) own.focus(); };
  form.querySelector('.seg').addEventListener('change', () => show(true));
  show();
  const zone = form.elements.zone, here = Intl.DateTimeFormat().resolvedOptions().timeZone;
  if (!zone.value && here !== 'UTC' && [...zone.options].some(o => o.value === here)) {
    zone.value = here;
    zone.dispatchEvent(new Event('change', { bubbles: true }));
  }
})();
