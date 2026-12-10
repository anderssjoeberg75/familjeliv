/* "Skriv vad som helst – jag sorterar det": turns free text into suggestions
   (shopping, event, meal, message, idea, note). Rule based and pure, so it is fully testable and
   the user always confirms before anything is saved. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory(require('./dates.js'));
  else root.FLQuickSort = factory(root.FLDates);
})(typeof self !== 'undefined' ? self : this, function (D) {
  const L = '(?<![\\p{L}\\d])';   // start of a word (JS \b does not know å, ä, ö)
  const R = '(?![\\p{L}\\d])';    // end of a word
  const WEEKDAYS = ['måndag', 'tisdag', 'onsdag', 'torsdag', 'fredag', 'lördag', 'söndag'];
  const MONTHS = D.MONTHS;
  const ABBR = '(?:mån|tis|ons|tor|tors|fre|lör|sön)';
  const re = (src) => new RegExp(src, 'iu');

  const RANGE = re(`${L}${ABBR}\\p{L}*\\s*[–-]\\s*${ABBR}\\p{L}*${R}`);
  const TIME = re(`${L}(?:kl\\.?\\s*)(\\d{1,2})(?:[:.](\\d{2}))?${R}|${L}(\\d{1,2})[:.](\\d{2})${R}`);
  const RELATIVE = re(`${L}(idag|i dag|imorgon|i morgon|i övermorgon|övermorgon)${R}`);
  const NUMERIC = re(`${L}(\\d{1,2})/(\\d{1,2})(?:/(\\d{2,4}))?${R}`);
  const MONTHNAME = re(`${L}(\\d{1,2})\\s+(${MONTHS.join('|')}|jan|feb|mar|apr|jun|jul|aug|sep|sept|okt|nov|dec)${R}`);
  const WEEKDAY = re(`${L}(?:på\\s+)?(${WEEKDAYS.join('|')})(?:\\s+(?:den\\s+)?(\\d{1,2})${R})?${R}`);

  function inFuture(month, day, today) {
    let d = new Date(today.getFullYear(), month, day, 12);
    if (D.daysBetween(today, d) < 0) d = new Date(today.getFullYear() + 1, month, day, 12);
    return d;
  }

  /** Finds a single date (and maybe a time) in the text. Returns {date, time, rest} or null. */
  function resolveDate(text, today) {
    let rest = text;
    let date = null;
    let m;
    if ((m = rest.match(RELATIVE))) {
      const w = m[1].toLowerCase();
      date = D.addDays(today, w.includes('över') ? 2 : w.includes('morgon') ? 1 : 0);
    } else if ((m = rest.match(NUMERIC))) {
      const day = +m[1], month = +m[2] - 1;
      date = m[3] ? new Date(+(m[3].length === 2 ? '20' + m[3] : m[3]), month, day, 12) : inFuture(month, day, today);
    } else if ((m = rest.match(MONTHNAME))) {
      const key = m[2].toLowerCase().slice(0, 3);
      date = inFuture(MONTHS.findIndex((x) => x.startsWith(key)), +m[1], today);
    } else if ((m = rest.match(WEEKDAY))) {
      if (m[2]) {
        const day = +m[2];
        date = new Date(today.getFullYear(), today.getMonth(), day, 12);
        if (day < today.getDate()) date = new Date(today.getFullYear(), today.getMonth() + 1, day, 12);
      } else {
        const target = (WEEKDAYS.indexOf(m[1].toLowerCase()) + 1) % 7;
        date = D.addDays(today, (target - today.getDay() + 7) % 7);
      }
    }
    if (m) rest = rest.replace(m[0], ' ');

    let time = null;
    const t = rest.match(TIME);
    if (t) {
      const h = +(t[1] || t[3]), min = +(t[2] || t[4] || 0);
      if (h < 24 && min < 60) {
        time = `${String(h).padStart(2, '0')}:${String(min).padStart(2, '0')}`;
        rest = rest.replace(t[0], ' ');
        if (!date) date = today;
      }
    }
    if (!date) return null;
    return { date: D.toISO(date), time, rest: tidy(rest) };
  }

  function tidy(s) {
    return s.replace(/\s+/g, ' ').trim()
      .replace(re(`(?:\\s|^)(?:på|den|i|kl|till|vid|,|:)+$`), '').trim();
  }

  const findMember = (name, members) =>
    members.find((m) => m.toLowerCase() === name.toLowerCase()) || null;

  function classify(part, today, members) {
    let m;
    if ((m = part.match(/^@(\S+)\s+(.+)$/u))) {
      return [{ type: 'message', to: findMember(m[1], members) || m[1], text: m[2].trim() }];
    }
    if ((m = part.match(/^id[ée]\s*:\s*(.+)$/iu))) return [{ type: 'idea', text: m[1].trim() }];
    if ((m = part.match(/^(?:anteckning|notis|kom ihåg)\s*:\s*(.+)$/iu))) return [{ type: 'note', text: m[1].trim() }];
    if (RANGE.test(part)) return [{ type: 'note', text: part }];

    const when = resolveDate(part, today);
    if (when && re(`${L}middag(?:ar)?${R}`).test(part)) {
      const colon = part.split(':');
      const title = colon.length > 1 ? colon.slice(1).join(':').trim()
        : tidy(when.rest.replace(re(`${L}(?:till|på|som)\\s+middag${R}|${L}middag${R}`), ' '));
      return [{ type: 'meal', date: when.date, title }];
    }
    if (when) {
      const first = when.rest.split(' ')[0] || '';
      return [{ type: 'event', title: when.rest, date: when.date, time: when.time,
        who: findMember(first, members) || '' }];
    }
    return part.replace(re(`\\s+till\\s+.+$`), '')
      .split(re(`\\s+och\\s+`))
      .map((s) => s.trim()).filter(Boolean)
      .map((text) => ({ type: 'shopping', text }));
  }

  function sortText(text, today = new Date(), members = []) {
    return text.split(/\n+|(?<!\d),|,(?!\d)/).map((p) => p.trim()).filter(Boolean)
      .flatMap((p) => classify(p, today, members));
  }

  return { sortText, resolveDate };
});
