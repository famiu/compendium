// A new password is long enough and typed twice the same. Removing the password (login.py) takes the current one alone.
(() => {
  const form = document.querySelector('form[data-post="/settings/password"]'), { new: fresh, again, current } = form.elements, remove = document.getElementById('remove-password');
  form.problems = () => [
    ...fresh.value && fresh.value.length < fresh.minLength ? [{ controls: [fresh], text: `At least ${fresh.minLength} characters` }] : [],
    ...again.value && again.value !== fresh.value ? [{ controls: [again], text: 'Passwords don’t match' }] : []];
  remove?.addEventListener('click', async () => {
    if (form.inert || forms.wrong(form, current)) return;
    if (!await askNear({ title: 'Remove the password?', note: 'Anyone who can reach Compendium will be able to open it.', action: 'Remove', danger: true })) return;
    form.inert = true;
    try {
      await forms.post(form.dataset.post, { remove: true, current: current.value });
      location.reload();
    } catch (error) { form.inert = false; if (!forms.refused(form, error)) forms.say(error.message); }
  });
})();
