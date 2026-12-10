(function () {
  const form = document.getElementById('login-form');
  const error = document.getElementById('auth-error');
  const TEXT = {
    login: ['Välkommen hem', 'Logga in för att se veckan, middagarna och inköpslistan.', 'Logga in'],
    create: ['Skapa ert hushåll', 'Du blir hushållets administratör och får en inbjudningskod till resten av familjen.', 'Skapa hushåll'],
    join: ['Gå med i ett hushåll', 'Skriv inbjudningskoden du fått och skapa din egen inloggning.', 'Gå med'],
  };
  let mode = 'login';

  function setMode(m) {
    mode = m;
    document.querySelectorAll('[data-mode]').forEach((b) => b.classList.toggle('on', b.dataset.mode === m));
    form.querySelectorAll('.mode-create, .mode-join').forEach((el) => el.classList.toggle('hidden', !el.classList.contains('mode-' + m)));
    const [title, sub, btn] = TEXT[m];
    document.getElementById('auth-title').textContent = title;
    document.getElementById('auth-sub').textContent = sub;
    document.getElementById('auth-submit').textContent = btn;
    form.password.autocomplete = m === 'login' ? 'current-password' : 'new-password';
    error.textContent = '';
  }

  document.querySelectorAll('[data-mode]').forEach((b) => b.addEventListener('click', () => setMode(b.dataset.mode)));

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    error.textContent = '';
    const body = { email: form.email.value.trim(), password: form.password.value };
    if (mode !== 'login') {
      body.name = form.name.value.trim();
      if (!body.name) { error.textContent = 'Skriv ditt namn.'; return; }
      if (body.password.length < 8) { error.textContent = 'Lösenordet behöver minst 8 tecken.'; return; }
      if (mode === 'create') body.household = form.household.value.trim() || 'Familjen';
      if (mode === 'join') {
        body.invite_code = form.invite_code.value.trim();
        if (!body.invite_code) { error.textContent = 'Skriv inbjudningskoden.'; return; }
      }
    }
    const res = await fetch(mode === 'login' ? '/api/auth/login' : '/api/auth/register', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    });
    if (res.ok) { location.href = '/'; return; }
    const data = await res.json().catch(() => ({}));
    error.textContent = window.FLErrors.errorMessage(data,
      res.status === 422 ? 'Kontrollera e-post och lösenord (minst 8 tecken).' : 'Något gick fel.');
  });

  const code = window.FLInvite.readInviteCode(location);
  // Keep the code out of the history (and old ?kod= links out of later requests).
  if (code) history.replaceState(null, '', '/login');
  if (code) { setMode('join'); form.invite_code.value = code; } else setMode('login');
  fetch('/api/auth/me').then((r) => { if (r.ok) location.href = '/'; });
})();
