/* Date helpers for the dashboard (pure functions, local time). Works in the browser and Node. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.FLDates = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  const WEEKDAYS = ['Söndag', 'Måndag', 'Tisdag', 'Onsdag', 'Torsdag', 'Fredag', 'Lördag'];
  const MONTHS = ['januari', 'februari', 'mars', 'april', 'maj', 'juni', 'juli', 'augusti',
    'september', 'oktober', 'november', 'december'];
  const DAY = 86400000;

  const atNoon = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate(), 12);
  const pad = (n) => String(n).padStart(2, '0');
  const toISO = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const parseISO = (s) => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d, 12); };
  const addDays = (d, n) => { const x = atNoon(d); x.setDate(x.getDate() + n); return x; };
  const daysBetween = (a, b) => Math.round((atNoon(b) - atNoon(a)) / DAY);

  function isoWeek(date) {
    const d = atNoon(date);
    const dow = (d.getDay() + 6) % 7; // Monday = 0
    const thursday = addDays(d, 3 - dow);
    const year = thursday.getFullYear();
    const week = 1 + Math.floor(daysBetween(new Date(year, 0, 1, 12), thursday) / 7);
    return { year, week };
  }

  const isoWeekString = (date) => { const { year, week } = isoWeek(date); return `${year}-W${pad(week)}`; };

  function weekDates(isoWeekStr) {
    const [y, w] = isoWeekStr.split('-W').map(Number);
    const jan4 = new Date(y, 0, 4, 12);
    const monday1 = addDays(jan4, -((jan4.getDay() + 6) % 7));
    const monday = addDays(monday1, (w - 1) * 7);
    return Array.from({ length: 7 }, (_, i) => addDays(monday, i));
  }

  const shiftWeek = (isoWeekStr, n) => isoWeekString(addDays(weekDates(isoWeekStr)[0], n * 7));

  const swedishLongDate = (d) => `${WEEKDAYS[d.getDay()]} ${d.getDate()} ${MONTHS[d.getMonth()]}`;

  function greeting(hour) {
    if (hour >= 5 && hour < 10) return 'God morgon';
    if (hour >= 10 && hour < 18) return 'Hej';
    if (hour >= 18 && hour < 23) return 'God kväll';
    return 'God natt';
  }

  function midsummerEve(year) {
    for (let day = 19; day <= 25; day++) {
      const d = new Date(year, 5, day, 12);
      if (d.getDay() === 5) return d;
    }
    return null;
  }

  function celebrations(year) {
    return [
      { name: 'Valborg', date: new Date(year, 3, 30, 12) },
      { name: 'Nationaldagen', date: new Date(year, 5, 6, 12) },
      { name: 'Midsommarafton', date: midsummerEve(year) },
      { name: 'Halloween', date: new Date(year, 9, 31, 12) },
      { name: 'Lucia', date: new Date(year, 11, 13, 12) },
      { name: 'Julafton', date: new Date(year, 11, 24, 12) },
      { name: 'Nyårsafton', date: new Date(year, 11, 31, 12) },
    ];
  }

  function nextCelebration(today) {
    const all = [...celebrations(today.getFullYear()), ...celebrations(today.getFullYear() + 1)];
    const next = all.map((c) => ({ name: c.name, days: daysBetween(today, c.date) }))
      .filter((c) => c.days >= 0)
      .sort((a, b) => a.days - b.days)[0];
    return next;
  }

  function dayLabel(d, today) {
    const diff = daysBetween(today, d);
    if (diff === 0) return 'Idag';
    if (diff === 1) return 'Imorgon';
    return WEEKDAYS[d.getDay()];
  }

  /** 42 dates (6 weeks, Monday first) for a month view. month is 0-based. */
  function monthGrid(year, month) {
    const first = new Date(year, month, 1, 12);
    const start = addDays(first, -((first.getDay() + 6) % 7));
    return Array.from({ length: 42 }, (_, i) => addDays(start, i));
  }

  function shiftMonth({ year, month }, n) {
    const d = new Date(year, month + n, 1, 12);
    return { year: d.getFullYear(), month: d.getMonth() };
  }

  function repeatLabel(repeat, start) {
    const wd = WEEKDAYS[start.getDay()].toLowerCase();
    return {
      daily: 'Varje dag',
      weekly: `Varje ${wd}`,
      biweekly: `Varannan ${wd}`,
      monthly: `Den ${start.getDate()}:e varje månad`,
      yearly: `Varje år ${start.getDate()} ${MONTHS[start.getMonth()]}`,
    }[repeat] || '';
  }

  return { monthGrid, shiftMonth, repeatLabel, WEEKDAYS, MONTHS, toISO, parseISO, addDays, daysBetween, isoWeek, isoWeekString,
    weekDates, shiftWeek, swedishLongDate, greeting, midsummerEve, nextCelebration, dayLabel };
});
