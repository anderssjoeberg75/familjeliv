(function () {
  const form = document.getElementById('login-form');
  const error = document.getElementById('auth-error');
  let register = false;

  function setMode(isRegister) {
    register = isRegister;
    document.querySelectorAll('.register-only').forEach((el) => el.classList.toggle('hidden', !register));
    document.getElementById('auth-title').textContent = register ? 'Skapa ert hushåll' : 'Välkommen hem';
    document.getElementById('auth-sub').textContent = register
      ? 'Du blir första medlemmen. Resten av familjen lägger du till sedan.'
      : 'Logga in för att se veckan, middagarna och inköpslistan.';
    document.getElementById('auth-submit').textContent = register ? 'Skapa konto' : 'Logga in';
    document.getElementById('switch-text').textContent = register ? 'Har du redan ett konto?' : 'Ny här?';
    document.getElementById('switch-mode').textContent = register ? 'Logga in' : 'Skapa ett hushåll';
    form.password.autocomplete = register ? 'new-password' : 'current-password';
    error.textContent = '';
  }

  document.getElementById('switch-mode').addEventListener('click', () => setMode(!register));

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    error.textContent = '';
    const body = { email: form.email.value.trim(), password: form.password.value };
    if (register) {
      body.name = form.name.value.trim();
      body.household = form.household.value.trim() || 'Familjen';
      if (!body.name) { error.textContent = 'Skriv ditt namn.'; return; }
      if (body.password.length < 8) { error.textContent = 'Lösenordet behöver minst 8 tecken.'; return; }
    }
    const res = await fetch(register ? '/api/auth/register' : '/api/auth/login', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    });
    if (res.ok) { location.href = '/'; return; }
    const data = await res.json().catch(() => ({}));
    error.textContent = typeof data.detail === 'string' ? data.detail
      : res.status === 422 ? 'Kontrollera e-post och lösenord (minst 8 tecken).' : 'Något gick fel.';
  });

  fetch('/api/auth/me').then((r) => { if (r.ok) location.href = '/'; });
})();
