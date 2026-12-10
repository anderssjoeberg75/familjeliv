/* Familjeliv – single page app. All user text goes through esc() before it reaches innerHTML. */
(function () {
  const D = window.FLDates;
  const QS = window.FLQuickSort;
  const W = window.FLWidgets;
  const E = window.FLErrors;
  const Inv = window.FLInvite;
  const Pg = window.FLPaging;
  const view = document.getElementById('view');
  const dialog = document.getElementById('dialog');
  const now0 = new Date();
  const state = { me: null, members: [], week: D.isoWeekString(now0), month: { year: now0.getFullYear(), month: now0.getMonth() }, calMode: 'month' };

  // ---- helpers --------------------------------------------------------------
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const today = () => new Date();
  const initials = (name) => name.split(/\s+/).map((p) => p[0]).join('').slice(0, 2).toUpperCase();

  const colorOf = (who) => {
    const m = state.members.find((x) => x.name === who);
    return /^#[0-9A-Fa-f]{6}$/.test(m && m.color) ? m.color : '#8E9AB0';
  };
  const evChip = (e, compact = false) => `<div class="ev" data-ev="${e.id}" data-date="${e.date}" style="--c:${colorOf(e.who)}">`
    + `${e.time && e.date === e.start_date ? `<span class="t">${esc(e.time)}${e.end_time && !compact ? '–' + esc(e.end_time) : ''}</span>` : ''}`
    + `${e.recurring ? '<span class="rep" title="Återkommande">↻</span> ' : ''}${esc(e.title)}`
    + `${e.who ? ` <span class="who">· ${esc(e.who)}</span>` : ''}</div>`;

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      method: opts.method || 'GET',
      headers: opts.body ? { 'Content-Type': 'application/json' } : {},
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    if (res.status === 401) { location.href = '/login'; throw new Error('401'); }
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      const msg = E.errorMessage(data, 'Något gick fel');
      toast(msg); throw new Error(msg);
    }
    return res.status === 204 ? null : res.json();
  }

  function toast(text) {
    const t = document.createElement('div');
    t.className = 'toast'; t.textContent = text;
    document.body.appendChild(t);
    setTimeout(() => t.remove(), 2600);
  }

  function openDialog(html, onSubmit) {
    dialog.innerHTML = html;
    dialog.showModal();
    dialog.querySelectorAll('[data-close]').forEach((b) => b.addEventListener('click', () => dialog.close()));
    const form = dialog.querySelector('form');
    if (form && onSubmit) {
      form.addEventListener('submit', async (e) => {
        e.preventDefault();
        try { await onSubmit(new FormData(form), e.submitter); dialog.close(); render(); } catch (_) { /* toast shown */ }
      });
    }
  }

  const lines = (s) => s.split('\n').map((x) => x.trim()).filter(Boolean);

  // ---- data -------------------------------------------------------------------
  async function refreshCounts() {
    const [shop, msgs] = await Promise.all([api('/api/shopping'), api('/api/notes?kind=message')]);
    const open = shop.items.filter((i) => !i.checked).length;
    const unread = msgs.notes.filter((n) => !n.done && (!n.to || n.to === state.me.name)).length;
    for (const [id, n] of [['shop-count', open], ['msg-count', unread]]) {
      const el = document.getElementById(id);
      el.textContent = n; el.classList.toggle('hidden', n === 0);
    }
  }

  // ---- shared week widgets ---------------------------------------------------------
  function mealWeekHTML(days) {
    const t = D.toISO(today());
    return `<div class="week">${days.map((d) => {
      const date = D.parseISO(d.date);
      const isToday = d.date === t;
      const weekend = [0, 6].includes(date.getDay());
      return `<button class="day meal-day glass-free ${isToday ? 'today-col' : ''} ${weekend ? 'weekend' : ''}" data-meal="${d.date}">
        <span class="dname">${isToday ? 'Ikväll' : esc(D.WEEKDAYS[date.getDay()])}</span>
        <span class="ddate">${date.getDate()}/${date.getMonth() + 1}</span>
        ${d.title ? `<span class="emoji">${esc(d.emoji || '🍽️')}</span><span class="dish">${esc(d.title)}</span>`
                  : '<span class="empty">＋ Vad blir det?</span>'}
      </button>`;
    }).join('')}</div>`;
  }

  function bindMealDays(root, days) {
    root.querySelectorAll('[data-meal]').forEach((el) => el.addEventListener('click', () => {
      const day = days.find((d) => d.date === el.dataset.meal);
      mealDialog(day);
    }));
  }

  async function mealDialog(day) {
    const [{ recipes }, { suggestions }] = await Promise.all([
      api('/api/recipes'), api('/api/recipes/suggestions?count=6'),
    ]);
    const date = D.parseISO(day.date);
    openDialog(`
      <h2>${esc(D.swedishLongDate(date))}</h2>
      <form>
        <label class="field">Skriv en rätt
          <input class="input" name="title" value="${day.recipe_id ? '' : esc(day.title || '')}" placeholder="t.ex. Pyttipanna"></label>
        <label class="field">…eller välj ett recept
          <select class="input" name="recipe_id"><option value="">—</option>
          ${recipes.map((r) => `<option value="${r.id}" ${r.id === day.recipe_id ? 'selected' : ''}>${esc(r.emoji)} ${esc(r.name)}</option>`).join('')}
          </select></label>
        <p class="dim" style="font-size:13px;margin:6px 0">Tips som ni inte ätit på ett tag:</p>
        <div class="tags" style="margin-bottom:16px">${suggestions.map((s, i) =>
          `<button type="button" class="btn ghost small" data-tip="${i}">${esc(s.emoji)} ${esc(s.name)}</button>`).join('')}</div>
        <div class="row">
          ${day.title ? '<button type="button" class="btn danger" id="clear-meal">Rensa dagen</button>' : ''}
          <span class="grow"></span>
          <button type="button" class="btn ghost" data-close>Avbryt</button>
          <button class="btn">Spara</button>
        </div>
      </form>`, async (fd) => {
      const recipe_id = fd.get('recipe_id') ? Number(fd.get('recipe_id')) : null;
      await api(`/api/meals/${day.date}`, { method: 'PUT', body: { title: fd.get('title'), recipe_id } });
    });
    dialog.querySelectorAll('[data-tip]').forEach((b) => b.addEventListener('click', async () => {
      const s = suggestions[Number(b.dataset.tip)];
      const id = s.source === 'tips' ? (await api(`/api/recipebank/${s.id}/save`, { method: 'POST' })).id : s.id;
      await api(`/api/meals/${day.date}`, { method: 'PUT', body: { recipe_id: id } });
      dialog.close(); toast(`${s.name} planerad`); render();
    }));
    const clear = dialog.querySelector('#clear-meal');
    if (clear) clear.addEventListener('click', async () => { await api(`/api/meals/${day.date}`, { method: 'DELETE' }); dialog.close(); render(); });
  }

  function eventsWeekHTML(dates, events, opts = {}) {
    const t = D.toISO(today());
    return `<div class="week">${dates.map((date) => {
      const iso = D.toISO(date);
      const evs = events.filter((e) => e.date === iso);
      const label = opts.relative ? D.dayLabel(date, today()) : D.WEEKDAYS[date.getDay()];
      return `<div class="day ${iso === t ? 'today-col' : ''} ${[0, 6].includes(date.getDay()) ? 'weekend' : ''}">
        <div class="row" style="justify-content:space-between"><span class="dname">${esc(label)}</span><span class="ddate">${date.getDate()}/${date.getMonth() + 1}</span></div>
        ${evs.map((e) => evChip(e)).join('')}
      </div>`;
    }).join('')}</div>`;
  }

  const REPEAT_OPTS = [['none', 'Upprepas inte'], ['daily', 'Varje dag'], ['weekly', 'Varje vecka'],
    ['biweekly', 'Varannan vecka'], ['monthly', 'Varje månad'], ['yearly', 'Varje år']];

  function eventDialog(ev = {}, occurrence = null) {
    const series = ev.series_date || ev.date || D.toISO(today());
    openDialog(`
      <h2>${ev.id ? 'Ändra händelse' : 'Ny händelse'}</h2>
      ${ev.recurring ? `<p class="dim" style="margin-top:-8px">↻ ${esc(D.repeatLabel(ev.repeat, D.parseISO(series)))} – ändringar gäller hela serien. Ändras datum eller upprepning kommer borttagna tillfällen tillbaka.</p>` : ''}
      <form>
        <label class="field">Vad<input class="input" name="title" required value="${esc(ev.title || '')}" placeholder="t.ex. Gympa, tandläkare, julbord"></label>
        <div class="row">
          <label class="field grow">Datum<input class="input" type="date" name="date" required value="${esc(series)}"></label>
          <label class="field grow">Från (tid)<input class="input" type="time" name="time" value="${esc(ev.time || '')}"></label>
          <label class="field grow">Till (tid)<input class="input" type="time" name="end_time" value="${esc(ev.end_time || '')}"></label>
        </div>
        <div class="row">
          <label class="field grow">Slutdatum (flera dagar)<input class="input" type="date" name="end_date" value="${esc(ev.end_date || '')}"></label>
          <label class="field grow">Plats<input class="input" name="place" value="${esc(ev.place || '')}"></label>
        </div>
        <div class="row">
          <label class="field grow">Vem<select class="input" name="who"><option value="">Hela familjen</option>
            ${state.members.map((m) => `<option ${m.name === ev.who ? 'selected' : ''}>${esc(m.name)}</option>`).join('')}</select></label>
          <label class="field grow">Upprepa<select class="input" name="repeat">
            ${REPEAT_OPTS.map(([v, l]) => `<option value="${v}" ${v === (ev.repeat || 'none') ? 'selected' : ''}>${l}</option>`).join('')}</select></label>
          <label class="field grow">Upprepa till och med<input class="input" type="date" name="repeat_until" value="${esc(ev.repeat_until || '')}"></label>
        </div>
        <div class="row">
          ${ev.id && ev.recurring && occurrence ? '<button type="button" class="btn danger" id="skip-ev">Ta bort detta tillfälle</button>' : ''}
          ${ev.id ? `<button type="button" class="btn danger" id="del-ev">${ev.recurring ? 'Ta bort hela serien' : 'Ta bort'}</button>` : ''}
          <span class="grow"></span>
          <button type="button" class="btn ghost" data-close>Avbryt</button><button class="btn">Spara</button>
        </div>
      </form>`, async (fd) => {
      const v = (k) => fd.get(k) || null;
      const body = { title: fd.get('title'), date: fd.get('date'), time: v('time'), end_time: v('end_time'),
        end_date: v('end_date'), place: fd.get('place'), who: fd.get('who'), repeat: fd.get('repeat'),
        repeat_until: v('repeat_until') };
      await api(ev.id ? `/api/events/${ev.id}` : '/api/events', { method: ev.id ? 'PUT' : 'POST', body });
    });
    const del = dialog.querySelector('#del-ev');
    if (del) del.addEventListener('click', async () => {
      if (ev.recurring && !confirm(`Ta bort alla tillfällen av "${ev.title}"?`)) return;
      await api(`/api/events/${ev.id}`, { method: 'DELETE' }); dialog.close(); render();
    });
    const skip = dialog.querySelector('#skip-ev');
    if (skip) skip.addEventListener('click', async () => {
      await api(`/api/events/${ev.id}/skip`, { method: 'POST', body: { date: occurrence } }); dialog.close(); toast('Tillfället borttaget'); render();
    });
  }

  function bindEvents(root, events) {
    root.querySelectorAll('[data-ev]').forEach((el) => el.addEventListener('click', (e) => {
      e.stopPropagation();
      const ev = events.find((x) => String(x.id) === el.dataset.ev && x.date === el.dataset.date);
      eventDialog(ev, ev.start_date);
    }));
  }

  // ---- views ---------------------------------------------------------------------------
  const KIND_LABEL = { shopping: '🛒 Handla', event: '📅 Händelse', meal: '🍽️ Middag', message: '💬 Meddelande', idea: '💡 Idé', note: '📝 Anteckning' };

  function describe(s) {
    if (s.type === 'event') return `${s.title} – ${D.swedishLongDate(D.parseISO(s.date))}${s.time ? ' kl ' + s.time : ''}${s.who ? ' (' + s.who + ')' : ''}`;
    if (s.type === 'meal') return `${s.title} – ${D.swedishLongDate(D.parseISO(s.date))}`;
    if (s.type === 'message') return `till ${s.to}: ${s.text}`;
    return s.text;
  }

  async function saveSuggestion(s) {
    if (s.type === 'shopping') return api('/api/shopping', { method: 'POST', body: { name: s.text } });
    if (s.type === 'event') return api('/api/events', { method: 'POST', body: { title: s.title || 'Händelse', date: s.date, time: s.time, who: s.who } });
    if (s.type === 'meal') return api(`/api/meals/${s.date}`, { method: 'PUT', body: { title: s.title } });
    if (s.type === 'message') return api('/api/notes', { method: 'POST', body: { kind: 'message', text: s.text, to: s.to } });
    return api('/api/notes', { method: 'POST', body: { kind: s.type, text: s.text } });
  }

  async function overview() {
    const now = today();
    const dates7 = Array.from({ length: 7 }, (_, i) => D.addDays(now, i + 1));
    const [{ days }, todayEv, weekEv, shop] = await Promise.all([
      api(`/api/meals?week=${D.isoWeekString(now)}`),
      api(`/api/events?start=${D.toISO(now)}&end=${D.toISO(now)}`),
      api(`/api/events?start=${D.toISO(dates7[0])}&end=${D.toISO(dates7[6])}`),
      api('/api/shopping'),
    ]);
    const cel = D.nextCelebration(now);
    const open = shop.items.filter((i) => !i.checked).length;
    const tonight = days.find((d) => d.date === D.toISO(now));
    view.innerHTML = `
      <section class="hero glass card">
        <div>
          <div class="hello">${esc(D.greeting(now.getHours()))}, ${esc(state.me.name)}</div>
          <h1>${esc(D.swedishLongDate(now))}</h1>
          <div class="row">
            <span class="pill wk">Vecka ${D.isoWeek(now).week}</span>
            <span class="pill count">🎉 ${esc(cel.name)} ${cel.days === 0 ? 'idag!' : `om ${cel.days} ${cel.days === 1 ? 'dag' : 'dagar'}`}</span>
          </div>
          <div class="row hero-facts">
            <span>🍽️ Ikväll: <b>${tonight && tonight.title ? `${esc(tonight.emoji || '')} ${esc(tonight.title)}` : 'inget planerat'}</b></span>
            <a href="#/handla">🛒 <b>${open}</b> ${open === 1 ? 'vara' : 'varor'} på listan</a>
          </div>
        </div>
        <div class="stats">
          <div class="stat weather" id="weather-card"><div class="label">Väder</div><div class="dim">Hämtar…</div></div>
          <div class="stat power" id="power-card"><div class="label">Elpris</div><div class="dim">Hämtar…</div></div>
        </div>
      </section>

      <section class="glass card quick">
        <div class="card-head"><span>✨</span><h2>Skriv vad som helst – jag sorterar det åt dig</h2></div>
        <textarea class="input" id="quick" placeholder="Glögg och pepparkakor till jul, middag fredag: tacos, Sickan dyk tisdag 18, @Tobbe kolla däcken, idé: hylla i garaget…"></textarea>
        <div class="foot"><p>Varor, middagar, händelser, anteckningar och meddelanden. Du får se förslagen innan något sparas. Ctrl+Enter sorterar.</p>
          <button class="btn" id="sort-btn">✨ Sortera</button></div>
        <div class="suggestions" id="suggestions"></div>
      </section>

      <div class="today"><b>🕒 Idag</b>${todayEv.events.length
        ? todayEv.events.map((e) => `<span class="chip">${e.time ? `<b>${esc(e.time)}</b>` : ''}${esc(e.title)}</span>`).join('')
        : '<span class="chip">Inget inbokat – njut!</span>'}</div>

      <section class="glass card">
        <div class="card-head"><span>🍽️</span><h2>Veckans middagar</h2><span class="badge">v. ${D.isoWeek(now).week}</span><span class="spacer"></span>
          <a class="btn ghost small" href="#/middagar">Planera →</a></div>
        <div id="meal-week">${mealWeekHTML(days)}</div>
      </section>

      <section class="glass card">
        <div class="card-head"><span>🗓️</span><h2>Kommande veckan</h2><span class="spacer"></span>
          <button class="btn ghost small" id="add-ev">＋ Händelse</button><a class="btn ghost small" href="#/kalender">Kalendern →</a></div>
        <div id="ev-week">${eventsWeekHTML(dates7, weekEv.events, { relative: true })}</div>
      </section>`;

    bindMealDays(view, days);
    bindEvents(view, weekEv.events);
    loadWidgets();
    view.querySelector('#add-ev').addEventListener('click', () => eventDialog());

    const quick = view.querySelector('#quick');
    const box = view.querySelector('#suggestions');
    const doSort = () => {
      const list = QS.sortText(quick.value, today(), state.members.map((m) => m.name));
      if (!list.length) { box.innerHTML = ''; return; }
      box.innerHTML = list.map((s, i) => `<label class="sugg"><input type="checkbox" checked data-i="${i}">
        <span class="kind ${s.type}">${KIND_LABEL[s.type]}</span><span>${esc(describe(s))}</span></label>`).join('')
        + `<div class="row"><span class="grow"></span><button class="btn ghost" id="sugg-cancel">Avbryt</button><button class="btn" id="sugg-save">Spara ${list.length} st</button></div>`;
      box.querySelector('#sugg-cancel').addEventListener('click', () => { box.innerHTML = ''; });
      box.querySelector('#sugg-save').addEventListener('click', async () => {
        const chosen = [...box.querySelectorAll('input[data-i]:checked')].map((c) => list[Number(c.dataset.i)]);
        for (const s of chosen) await saveSuggestion(s);
        toast(`Sparade ${chosen.length} st`); quick.value = ''; render();
      });
    };
    view.querySelector('#sort-btn').addEventListener('click', doSort);
    quick.addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) doSort(); });
  }

  const SETUP_HINT = () => state.me.role === 'admin'
    ? '<a href="#/hushall" class="dim">Välj ort under Hushåll →</a>'
    : '<span class="dim">En administratör väljer ort under Hushåll</span>';

  async function widget(path) {
    const res = await fetch(path);
    const data = await res.json().catch(() => ({}));
    return res.ok ? data : { error: E.errorMessage(data, 'Kunde inte hämtas just nu') };
  }

  async function loadWidgets() {
    const [w, e] = await Promise.all([widget('/api/widgets/weather'), widget('/api/widgets/electricity')]);
    const wc = document.getElementById('weather-card');
    const pc = document.getElementById('power-card');
    if (!wc || !pc) return; // the user has navigated away
    if (w.error) wc.innerHTML = `<div class="label">Väder</div><div class="dim">${esc(w.error)}</div>`;
    else if (!w.configured) wc.innerHTML = `<div class="label">Väder</div>${SETUP_HINT()}`;
    else {
      wc.innerHTML = `<div class="wx-now"><span class="wx-icon" aria-hidden="true">${esc(w.icon)}</span>
          <div><div class="wx-temp">${esc(W.formatTemp(w.temp))}</div>
          <div class="wx-desc">${esc(w.text)} · känns som ${esc(W.formatTemp(w.feels_like))}</div>
          <div class="wx-desc dim">${esc(w.location)} · ${esc(String(w.wind).replace('.', ','))} m/s</div></div></div>
        <div class="wx-days">${w.days.map((d) => `<div><span class="dim">${esc(W.shortDay(d.date))}</span>
          <span title="${esc(d.text)}">${esc(d.icon)}</span><b>${esc(W.formatTemp(d.max))}</b><span class="dim">${esc(W.formatTemp(d.min))}</span></div>`).join('')}</div>`;
    }
    if (e.error) pc.innerHTML = `<div class="label">Elpris</div><div class="dim">${esc(e.error)}</div>`;
    else if (!e.configured) pc.innerHTML = `<div class="label">Elpris</div>${SETUP_HINT()}`;
    else {
      const level = W.priceLevel(e.now, e.min, e.max);
      pc.innerHTML = `<div class="label">⚡ Elpris nu · ${esc(e.area)}</div>
        <div class="value price-${level}">${e.now ?? '–'} <small>öre/kWh inkl. moms</small></div>
        <div class="wx-desc dim">Idag ${e.min}–${e.max} öre · billigast kvar kl ${esc(e.cheapest_hour)} (${e.cheapest} öre)</div>`;
    }
  }

  async function calendar() {
    const t = D.toISO(today());
    let dates, title;
    if (state.calMode === 'month') {
      dates = D.monthGrid(state.month.year, state.month.month);
      title = `${D.MONTHS[state.month.month]} ${state.month.year}`;
    } else {
      dates = D.weekDates(state.week);
      title = `Vecka ${Number(state.week.split('-W')[1])}`;
    }
    const { events } = await api(`/api/events?start=${D.toISO(dates[0])}&end=${D.toISO(dates[dates.length - 1])}`);
    const legend = state.members.map((m) => `<span class="legend"><i style="--c:${colorOf(m.name)}"></i>${esc(m.name)}</span>`).join('');
    const body = state.calMode === 'month'
      ? `<div class="month-head">${['Mån', 'Tis', 'Ons', 'Tor', 'Fre', 'Lör', 'Sön'].map((d) => `<span>${d}</span>`).join('')}</div>
         <div class="month">${dates.map((d) => {
           const iso = D.toISO(d);
           const evs = events.filter((e) => e.date === iso);
           const other = d.getMonth() !== state.month.month;
           return `<div class="mcell ${other ? 'other' : ''} ${iso === t ? 'today-col' : ''} ${[0, 6].includes(d.getDay()) ? 'weekend' : ''}" data-day="${iso}">
             <span class="mnum">${d.getDate()}</span>${evs.slice(0, 4).map((e) => evChip(e, true)).join('')}
             ${evs.length > 4 ? `<span class="more">+${evs.length - 4} till</span>` : ''}</div>`;
         }).join('')}</div>`
      : eventsWeekHTML(dates, events);
    view.innerHTML = `<section class="glass card">
      <div class="card-head"><span>📅</span><h2 class="cal-title">${esc(title)}</h2><span class="spacer"></span>
        <div class="seg"><button class="${state.calMode === 'month' ? 'on' : ''}" data-mode="month">Månad</button><button class="${state.calMode === 'week' ? 'on' : ''}" data-mode="week">Vecka</button></div>
        <button class="btn ghost icon" id="prev" aria-label="Föregående">‹</button>
        <button class="btn ghost small" id="this">Idag</button>
        <button class="btn ghost icon" id="next" aria-label="Nästa">›</button>
        <button class="btn small" id="add-ev">＋ Händelse</button></div>
      ${body}
      <div class="row" style="margin-top:14px">${legend}<span class="grow"></span><span class="dim" style="font-size:12px">Klicka på en dag för att lägga till · ↻ = återkommande</span></div>
      </section>`;
    view.querySelectorAll('[data-mode]').forEach((b) => b.addEventListener('click', () => { state.calMode = b.dataset.mode; render(); }));
    view.querySelector('#prev').addEventListener('click', () => step(-1));
    view.querySelector('#next').addEventListener('click', () => step(1));
    view.querySelector('#this').addEventListener('click', () => {
      state.week = D.isoWeekString(today()); state.month = { year: today().getFullYear(), month: today().getMonth() }; render();
    });
    view.querySelectorAll('[data-day]').forEach((c) => c.addEventListener('click', () => eventDialog({ date: c.dataset.day })));
    bindEvents(view, events);
    view.querySelector('#add-ev').addEventListener('click', () => eventDialog());
  }

  function step(n) {
    if (state.calMode === 'month') state.month = D.shiftMonth(state.month, n);
    else state.week = D.shiftWeek(state.week, n);
    render();
  }

  function bindWeekNav() {
    view.querySelector('#prev').addEventListener('click', () => { state.week = D.shiftWeek(state.week, -1); render(); });
    view.querySelector('#next').addEventListener('click', () => { state.week = D.shiftWeek(state.week, 1); render(); });
    view.querySelector('#this').addEventListener('click', () => { state.week = D.isoWeekString(today()); render(); });
  }

  function recipeDialog(r = {}) {
    openDialog(`<h2>${r.id ? 'Ändra recept' : 'Nytt recept'}</h2>
      <form>
        <div class="row"><label class="field" style="width:80px">Ikon<input class="input" name="emoji" value="${esc(r.emoji || '🍽️')}"></label>
          <label class="field grow">Namn<input class="input" name="name" required value="${esc(r.name || '')}"></label></div>
        <label class="field">Ingredienser (en per rad)<textarea class="input" name="ingredients" rows="5">${esc((r.ingredients || []).join('\n'))}</textarea></label>
        <label class="field">Gör så här<textarea class="input" name="instructions" rows="4">${esc(r.instructions || '')}</textarea></label>
        <label class="field">Taggar (kommaseparerade)<input class="input" name="tags" value="${esc((r.tags || []).join(', '))}"></label>
        <label class="check"><input type="checkbox" name="shared" ${r.shared ? 'checked' : ''}> 📚 Dela i receptbanken så att alla användare kan hitta och spara receptet</label>
        <div class="row">${r.id ? '<button type="button" class="btn danger" id="del-r">Ta bort</button>' : ''}<span class="grow"></span>
          <button type="button" class="btn ghost" data-close>Avbryt</button><button class="btn">Spara</button></div>
      </form>`, async (fd) => {
      const body = { name: fd.get('name'), emoji: fd.get('emoji'), ingredients: lines(fd.get('ingredients')),
        instructions: fd.get('instructions'), tags: fd.get('tags').split(',').map((t) => t.trim()).filter(Boolean),
        shared: fd.get('shared') === 'on' };
      await api(r.id ? `/api/recipes/${r.id}` : '/api/recipes', { method: r.id ? 'PUT' : 'POST', body });
    });
    const del = dialog.querySelector('#del-r');
    if (del) del.addEventListener('click', async () => { await api(`/api/recipes/${r.id}`, { method: 'DELETE' }); dialog.close(); render(); });
  }

  const recipeCard = (r, i, kind) => `<div class="recipe"><span class="emoji">${esc(r.emoji || '🍽️')}</span><h3>${esc(r.name)}</h3>
    <div class="tags">${r.shared ? '<span class="tag shared">📚 Delat</span>' : ''}${r.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</div>
    <p class="dim" style="font-size:13px;margin:0">${esc(r.ingredients.slice(0, 4).join(', '))}${r.ingredients.length > 4 ? '…' : ''}</p>
    <div class="row" style="margin-top:auto"><button class="btn ghost small" data-edit="${i}">Visa / ändra</button></div></div>`;

  async function meals() {
    const [{ days }, { recipes }] = await Promise.all([
      api(`/api/meals?week=${state.week}`), api('/api/recipes'),
    ]);
    view.innerHTML = `
      <section class="glass card">
        <div class="card-head"><span>🍽️</span><h2>Veckans middagar</h2><span class="badge">v. ${state.week.split('-W')[1]}</span><span class="spacer"></span>
          <button class="btn ghost icon" id="prev" aria-label="Föregående vecka">‹</button><button class="btn ghost small" id="this">Denna vecka</button>
          <button class="btn ghost icon" id="next" aria-label="Nästa vecka">›</button>
          <button class="btn small" id="to-shop">🛒 Lägg ingredienser på listan</button></div>
        ${mealWeekHTML(days)}
      </section>
      <section class="glass card">
        <div class="card-head"><span>📖</span><h2>Våra recept</h2><span class="badge">${recipes.length}</span><span class="spacer"></span>
          <button class="btn small" id="new-r">＋ Nytt recept</button></div>
        ${recipes.length ? `<div class="grid2">${recipes.map((r, i) => recipeCard(r, i, 'own')).join('')}</div>`
          : '<p class="empty-state">Inga egna recept än. Hämta några från <a href="#/receptbank">receptbanken</a> eller skapa ett nytt.</p>'}
      </section>
      <a class="glass card bank-cta" href="#/receptbank"><span style="font-size:28px">📚</span>
        <span class="grow"><b>Receptbanken</b><br><span class="dim">Recept som alla användare delat – sök, inspireras och spara till era recept.</span></span><span>→</span></a>`;
    bindWeekNav(); bindMealDays(view, days);
    view.querySelector('#new-r').addEventListener('click', () => recipeDialog());
    view.querySelectorAll('[data-edit]').forEach((b) => b.addEventListener('click', () => recipeDialog(recipes[Number(b.dataset.edit)])));
    view.querySelector('#to-shop').addEventListener('click', async () => {
      const { added } = await api(`/api/shopping/from-meals?week=${state.week}`, { method: 'POST' });
      toast(added ? `${added} ingredienser lades till` : 'Inget nytt att lägga till (bara recept-kopplade middagar räknas)');
      refreshCounts();
    });
  }

  function bankRecipeDialog(r) {
    openDialog(`<div class="row"><span style="font-size:40px">${esc(r.emoji || '🍽️')}</span>
        <div class="grow"><h2 style="margin:0">${esc(r.name)}</h2><span class="dim">Delat av ${esc(r.author)}</span></div></div>
      <div class="tags" style="margin:12px 0">${r.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</div>
      <h3>Ingredienser</h3><ul class="ingredients">${r.ingredients.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>
      ${r.instructions ? `<h3>Gör så här</h3><p class="instructions">${esc(r.instructions)}</p>` : ''}
      <form><div class="row"><label class="field grow">Planera till middag (valfritt)<input class="input" type="date" name="date"></label></div>
        <div class="row"><span class="grow"></span><button type="button" class="btn ghost" data-close>Stäng</button>
        <button class="btn">${r.mine ? 'Planera' : r.saved ? 'Planera (redan sparat)' : '＋ Spara till våra recept'}</button></div></form>`,
    async (fd) => {
      const copy = await api(`/api/recipebank/${r.id}/save`, { method: 'POST' });
      if (fd.get('date')) await api(`/api/meals/${fd.get('date')}`, { method: 'PUT', body: { recipe_id: copy.id } });
      toast(fd.get('date') ? `${r.name} planerad` : `${r.name} sparat i era recept`);
    });
  }

  async function loadBankPage(offset) {
    const params = new URLSearchParams({ limit: '60', offset: String(offset) });
    if (state.bankQ) params.set('q', state.bankQ);
    if (state.bankTag) params.set('tag', state.bankTag);
    const page = await api(`/api/recipebank?${params}`);
    const merged = Pg.mergePage(state.bankLoaded || [], page);
    state.bankLoaded = merged.recipes; state.bankMore = merged.more; state.bankTotal = page.total;
  }

  async function recipeBank(opts = {}) {
    const [{ tags, count }] = await Promise.all([api('/api/recipebank/tags'), opts.more ? null : loadBankPage(0)]);
    const recipes = state.bankLoaded;
    view.innerHTML = `<section class="glass card">
      <div class="card-head"><span>📚</span><h2>Receptbanken</h2><span class="badge">${count} recept</span><span class="spacer"></span>
        <button class="btn small" id="share-new">＋ Dela ett recept</button></div>
      <p class="dim" style="margin-top:-6px">Recept som alla användare kan se. Spara en kopia till era egna recept – den kan ni sedan ändra fritt.</p>
      <form class="row" id="bank-search" style="margin-bottom:12px"><input class="input grow" name="q" value="${esc(state.bankQ || '')}" placeholder="Sök på rätt, ingrediens eller tagg…" autocomplete="off"><button class="btn ghost">Sök</button></form>
      <div class="tags" style="margin-bottom:18px"><button class="chip-btn ${state.bankTag ? '' : 'on'}" data-tag="">Alla</button>${tags.map((t) => `<button class="chip-btn ${t === state.bankTag ? 'on' : ''}" data-tag="${esc(t)}">${esc(t)}</button>`).join('')}</div>
      ${recipes.length ? `<div class="grid2">${recipes.map((r, i) => `<div class="recipe">
          <div class="row"><span class="emoji">${esc(r.emoji || '🍽️')}</span><span class="grow"></span>
            ${r.mine ? '<span class="tag shared">Ert recept</span>' : r.saved ? '<span class="tag saved">✓ Sparat</span>' : ''}</div>
          <h3>${esc(r.name)}</h3><span class="src">av ${esc(r.author)}</span>
          <div class="tags">${r.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</div>
          <p class="dim" style="font-size:13px;margin:0">${esc(r.ingredients.slice(0, 4).join(', '))}${r.ingredients.length > 4 ? '…' : ''}</p>
          <div class="row" style="margin-top:auto"><button class="btn ghost small" data-open="${i}">Visa recept</button>
            ${!r.mine && !r.saved ? `<button class="btn small" data-save="${i}">＋ Spara</button>` : ''}</div></div>`).join('')}</div>`
        : '<p class="empty-state">Inga recept matchar sökningen.</p>'}
      ${state.bankMore ? `<div class="row" style="justify-content:center;margin-top:16px"><button class="btn ghost" id="bank-more">Visa fler (${recipes.length} av ${state.bankTotal})</button></div>` : ''}
    </section>`;
    view.querySelector('#bank-search').addEventListener('submit', (e) => { e.preventDefault(); state.bankQ = e.target.q.value.trim(); render(); });
    view.querySelectorAll('[data-tag]').forEach((b) => b.addEventListener('click', () => { state.bankTag = b.dataset.tag; render(); }));
    view.querySelectorAll('[data-open]').forEach((b) => b.addEventListener('click', () => bankRecipeDialog(recipes[Number(b.dataset.open)])));
    view.querySelectorAll('[data-save]').forEach((b) => b.addEventListener('click', async () => {
      const r = recipes[Number(b.dataset.save)];
      await api(`/api/recipebank/${r.id}/save`, { method: 'POST' }); toast(`${r.name} sparat i era recept`); render();
    }));
    view.querySelector('#share-new').addEventListener('click', () => recipeDialog({ shared: true }));
    const more = view.querySelector('#bank-more');
    if (more) more.addEventListener('click', async () => {
      more.disabled = true; await loadBankPage(state.bankLoaded.length); recipeBank({ more: true });
    });
  }

  async function shopping() {
    const { items } = await api('/api/shopping');
    const open = items.filter((i) => !i.checked);
    const done = items.filter((i) => i.checked);
    const groups = {};
    open.forEach((i) => { (groups[i.category] = groups[i.category] || []).push(i); });
    const li = (i) => `<li class="${i.checked ? 'done' : ''}"><input type="checkbox" data-check="${i.id}" ${i.checked ? 'checked' : ''} aria-label="Bocka av ${esc(i.name)}">
      <span class="grow">${i.quantity ? `<span class="qty">${esc(i.quantity)}</span>` : ''}${esc(i.name)} ${i.source ? `<span class="src">· ${esc(i.source)}</span>` : ''}</span>
      <button class="btn ghost icon" data-del="${i.id}" aria-label="Ta bort">✕</button></li>`;
    view.innerHTML = `<section class="glass card">
      <div class="card-head"><span>🛒</span><h2>Inköpslistan</h2><span class="badge">${open.length} kvar</span><span class="spacer"></span>
        <button class="btn ghost small" id="from-meals">＋ Från veckans middagar</button></div>
      <form class="row" id="add-form"><input class="input grow" name="name" placeholder="Lägg till… (komma för flera: mjölk, bröd, 2 kg potatis)" autocomplete="off"><button class="btn">Lägg till</button></form>
      ${open.length ? Object.keys(groups).sort().map((c) => `<div class="cat-title">${esc(c)}</div><ul class="list">${groups[c].map(li).join('')}</ul>`).join('')
        : '<p class="empty-state">Listan är tom 🎉</p>'}
      ${done.length ? `<div class="row" style="margin-top:20px"><div class="cat-title grow">I korgen (${done.length})</div>
        <button class="btn ghost small" id="clear">Rensa avbockade</button></div><ul class="list">${done.map(li).join('')}</ul>` : ''}
    </section>`;
    view.querySelector('#add-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const v = e.target.name.value.trim();
      if (!v) return;
      await api('/api/shopping', { method: 'POST', body: { name: v } }); render();
    });
    view.querySelectorAll('[data-check]').forEach((c) => c.addEventListener('change', async () => {
      await api(`/api/shopping/${c.dataset.check}`, { method: 'PATCH', body: { checked: c.checked } }); render();
    }));
    view.querySelectorAll('[data-del]').forEach((b) => b.addEventListener('click', async () => {
      await api(`/api/shopping/${b.dataset.del}`, { method: 'DELETE' }); render();
    }));
    const clear = view.querySelector('#clear');
    if (clear) clear.addEventListener('click', async () => { await api('/api/shopping/checked', { method: 'DELETE' }); render(); });
    view.querySelector('#from-meals').addEventListener('click', async () => {
      const { added } = await api(`/api/shopping/from-meals?week=${D.isoWeekString(today())}`, { method: 'POST' });
      toast(added ? `${added} ingredienser lades till` : 'Inget nytt att lägga till'); render();
    });
  }

  async function notesView(kind, title, icon, placeholder) {
    const { notes } = await api(`/api/notes?kind=${kind}`);
    const isMsg = kind === 'message';
    view.innerHTML = `<section class="glass card">
      <div class="card-head"><span>${icon}</span><h2>${title}</h2><span class="badge">${notes.length}</span></div>
      <form class="row" id="note-form" style="margin-bottom:12px">
        ${isMsg ? `<select class="input" name="to" style="width:auto"><option value="">Till alla</option>${state.members.filter((m) => m.id !== state.me.id).map((m) => `<option>${esc(m.name)}</option>`).join('')}</select>` : ''}
        <input class="input grow" name="text" placeholder="${esc(placeholder)}" autocomplete="off"><button class="btn">Spara</button></form>
      ${notes.length ? `<ul class="list">${notes.map((n) => `<li class="${n.done ? 'done' : ''}">
        ${isMsg ? `<input type="checkbox" data-done="${n.id}" ${n.done ? 'checked' : ''} aria-label="Klar">` : ''}
        <span class="avatar" title="${esc(n.author || '')}">${esc(initials(n.author || '?'))}</span>
        <span class="grow">${isMsg && n.to ? `<b>@${esc(n.to)}</b> ` : ''}${esc(n.text)}<br><span class="src">${esc(n.author || '')} · ${esc(n.created_at.slice(0, 16))}</span></span>
        <button class="btn ghost icon" data-del="${n.id}" aria-label="Ta bort">✕</button></li>`).join('')}</ul>`
        : '<p class="empty-state">Inget här än.</p>'}
    </section>`;
    view.querySelector('#note-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const text = e.target.text.value.trim();
      if (!text) return;
      await api('/api/notes', { method: 'POST', body: { kind, text, to: isMsg ? e.target.to.value : '' } }); render();
    });
    view.querySelectorAll('[data-done]').forEach((c) => c.addEventListener('change', async () => {
      await api(`/api/notes/${c.dataset.done}`, { method: 'PATCH', body: { done: c.checked } }); render();
    }));
    view.querySelectorAll('[data-del]').forEach((b) => b.addEventListener('click', async () => {
      await api(`/api/notes/${b.dataset.del}`, { method: 'DELETE' }); render();
    }));
  }

  async function users() {
    const h = await api('/api/household');
    state.members = h.members;
    const admin = h.role === 'admin';
    const link = admin ? Inv.inviteLink(location.origin, h.invite_code) : '';
    view.innerHTML = `<section class="glass card">
      <div class="card-head"><span>🏡</span><h2>${esc(h.name)}</h2><span class="badge">${h.members.length} ${h.members.length === 1 ? 'medlem' : 'medlemmar'}</span><span class="spacer"></span>
        ${admin ? '<button class="btn ghost small" id="rename">Byt namn</button>' : ''}</div>
      <p class="dim" style="margin-top:-6px">🔒 All data i hushållet är krypterad med hushållets egen nyckel. Bara inloggade medlemmar kan läsa den.</p>
      ${admin ? `<div class="invite">
        <div><div class="label">Inbjudningskod</div><div class="code mono" id="code">${esc(h.invite_code)}</div>
          <p class="dim" style="font-size:13px;margin:6px 0 0">Ge koden eller länken till den som ska gå med. De skapar sin egen inloggning under <b>Gå med</b>. Koden byts automatiskt när någon tas bort ur hushållet.</p></div>
        <div class="row"><button class="btn ghost small" id="copy-code">Kopiera kod</button><button class="btn ghost small" id="copy-link">Kopiera länk</button>
          <button class="btn danger small" id="renew">Ny kod</button></div>
      </div>` : '<p class="dim">Vill du bjuda in någon? Be en administratör om inbjudningskoden.</p>'}
      <h3 style="margin:24px 0 6px">Väder och elpris</h3>
      ${admin ? `<form class="row" id="settings-form">
          <label class="field grow">Ort<input class="input" name="city" value="${esc(h.settings.city || '')}" placeholder="t.ex. Linköping" autocomplete="address-level2"></label>
          <label class="field">Elområde<select class="input" name="price_area">${['SE1', 'SE2', 'SE3', 'SE4'].map((a) =>
            `<option ${a === h.settings.price_area ? 'selected' : ''}>${a}</option>`).join('')}</select></label>
          <button class="btn" style="margin-top:8px">Spara</button></form>
        <p class="dim" style="font-size:13px;margin:0">Orten används för vädret och föreslår elområde (SE1 norra – SE4 södra Sverige). Den sparas krypterad.</p>`
        : `<p class="dim">${h.settings.city ? `${esc(h.settings.city)} · elområde ${esc(h.settings.price_area)}` : 'Ingen ort vald än.'}</p>`}
      <h3 style="margin:24px 0 6px">Medlemmar</h3>
      <ul class="list">${h.members.map((u) => `<li><span class="avatar" style="background:${esc(u.color)}">${esc(initials(u.name))}</span>
        <span class="grow"><b>${esc(u.name)}</b>${u.id === state.me.id ? ' <span class="dim">(du)</span>' : ''}<br><span class="src">${esc(u.email)}</span></span>
        <span class="tag ${u.role === 'admin' ? 'shared' : ''}">${u.role === 'admin' ? 'Administratör' : 'Medlem'}</span>
        ${admin && u.id !== state.me.id ? `<button class="btn ghost small" data-role="${u.id}" data-to="${u.role === 'admin' ? 'member' : 'admin'}">${u.role === 'admin' ? 'Gör till medlem' : 'Gör till admin'}</button>
          <button class="btn ghost icon" data-remove="${u.id}" aria-label="Ta bort ${esc(u.name)}">✕</button>` : ''}</li>`).join('')}</ul>
      ${admin ? `<h3 style="margin:24px 0 10px">Lägg till en medlem direkt</h3>
      <form id="member-form">
        <div class="row"><label class="field grow">Namn<input class="input" name="name" required></label>
          <label class="field grow">E-post<input class="input" name="email" type="email" required></label>
          <label class="field grow">Lösenord<input class="input" name="password" type="password" minlength="8" required autocomplete="new-password"></label></div>
        <button class="btn">Lägg till</button>
      </form>` : ''}
      <h3 style="margin:24px 0 10px">Ditt konto</h3>
      <form id="password-form">
        <div class="row"><label class="field grow">Nuvarande lösenord<input class="input" name="current" type="password" required autocomplete="current-password"></label>
          <label class="field grow">Nytt lösenord<input class="input" name="next" type="password" minlength="8" required autocomplete="new-password"></label></div>
        <div class="row"><button class="btn">Byt lösenord</button><span class="grow"></span>
          <button type="button" class="btn ghost" id="logout-all">Logga ut från alla enheter</button></div>
      </form></section>`;
    const copy = async (text, msg) => { try { await navigator.clipboard.writeText(text); toast(msg); } catch (_) { toast(text); } };
    view.querySelector('#password-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const f = e.target;
      await api('/api/auth/password', { method: 'POST', body: { current_password: f.current.value, new_password: f.next.value } });
      f.reset(); toast('Lösenordet är bytt. Andra enheter har loggats ut.');
    });
    view.querySelector('#logout-all').addEventListener('click', async () => {
      if (!confirm('Logga ut från alla enheter, även den här?')) return;
      await api('/api/auth/logout-all', { method: 'POST' }); location.href = '/login';
    });
    if (!admin) return;
    view.querySelector('#copy-code').addEventListener('click', () => copy(h.invite_code, 'Koden kopierad'));
    view.querySelector('#copy-link').addEventListener('click', () => copy(link, 'Länken kopierad'));
    view.querySelector('#settings-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const city = e.target.city.value.trim();
      const body = { price_area: e.target.price_area.value };
      if (city && city !== h.settings.city) { body.city = city; delete body.price_area; }
      const r = await api('/api/household/settings', { method: 'PUT', body });
      toast(`${r.city || 'Sparat'} · elområde ${r.price_area}`); render();
    });
    view.querySelector('#rename').addEventListener('click', () => openDialog(`<h2>Byt namn på hushållet</h2><form>
      <label class="field">Namn<input class="input" name="name" required value="${esc(h.name)}"></label>
      <div class="row"><span class="grow"></span><button type="button" class="btn ghost" data-close>Avbryt</button><button class="btn">Spara</button></div></form>`,
      async (fd) => { await api('/api/household', { method: 'PATCH', body: { name: fd.get('name') } }); }));
    view.querySelector('#renew').addEventListener('click', async () => {
      if (!confirm('Skapa en ny kod? Den gamla koden och länken slutar fungera.')) return;
      await api('/api/household/invite-code', { method: 'POST' }); toast('Ny kod skapad'); render();
    });
    view.querySelectorAll('[data-role]').forEach((b) => b.addEventListener('click', async () => {
      await api(`/api/household/members/${b.dataset.role}`, { method: 'PATCH', body: { role: b.dataset.to } }); render();
    }));
    view.querySelectorAll('[data-remove]').forEach((b) => b.addEventListener('click', async () => {
      const m = h.members.find((x) => String(x.id) === b.dataset.remove);
      if (!confirm(`Ta bort ${m.name} ur hushållet? Inloggningen slutar fungera. Det ${m.name} skrivit finns kvar.`)) return;
      await api(`/api/household/members/${m.id}`, { method: 'DELETE' }); toast(`${m.name} borttagen – en ny inbjudningskod har skapats`); render();
    }));
    view.querySelector('#member-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const f = e.target;
      await api('/api/users', { method: 'POST', body: { name: f.name.value, email: f.email.value, password: f.password.value } });
      toast('Medlem tillagd'); render();
    });
  }

  // ---- router ------------------------------------------------------------------------
  const ROUTES = {
    '': ['overview', overview],
    kalender: ['calendar', calendar],
    middagar: ['meals', meals],
    receptbank: ['bank', recipeBank],
    handla: ['shopping', shopping],
    anteckningar: ['notes', () => notesView('note', 'Anteckningar', '📝', 'Skriv en anteckning…')],
    ideer: ['ideas', () => notesView('idea', 'Projekt & idéer', '💡', 'Hylla i garaget, måla staketet…')],
    meddelanden: ['messages', () => notesView('message', 'Meddelanden', '🔔', 'Kolla däcken…')],
    hushall: ['users', users],
    anvandare: ['users', users],
  };

  async function render() {
    const key = location.hash.replace(/^#\/?/, '');
    const [name, fn] = ROUTES[key] || ROUTES[''];
    document.querySelectorAll('#nav a').forEach((a) => a.classList.toggle('active', a.dataset.view === name));
    try { state.members = (await api('/api/users')).users; await fn(); await refreshCounts(); } catch (e) { if (e.message !== '401') console.error(e); }
  }

  async function boot() {
    const { user } = await api('/api/auth/me');
    state.me = user;
    state.members = (await api('/api/users')).users;
    document.getElementById('me-name').textContent = user.name;
    document.getElementById('me-household').textContent = user.household_name;
    document.getElementById('me-avatar').textContent = initials(user.name);
    document.getElementById('logout').addEventListener('click', async () => {
      await fetch('/api/auth/logout', { method: 'POST' }); location.href = '/login';
    });
    window.addEventListener('hashchange', render);
    render();
  }

  boot().catch(() => {});
})();
