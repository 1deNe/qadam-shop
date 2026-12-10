document.querySelector('.menu-toggle')?.addEventListener('click', event => {
  const button = event.currentTarget;
  const open = document.querySelector('.nav-links').classList.toggle('open');
  button.setAttribute('aria-expanded', String(open));
});
document.querySelectorAll('form[data-confirm]').forEach(form => {
  form.addEventListener('submit', event => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});
document.querySelectorAll('form[data-loading]').forEach(form => {
  form.addEventListener('submit', () => {
    const button = form.querySelector('button[type=submit],button:not([type])');
    if (button) {
      button.textContent = form.dataset.loading;
      button.classList.add('loading-button');
      button.setAttribute('aria-busy', 'true');
    }
  });
});
