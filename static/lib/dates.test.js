const test = require('node:test');
const assert = require('node:assert/strict');
const D = require('./dates.js');

const d = (s) => new Date(s + 'T12:00:00');

test('isoWeek', () => {
  assert.deepEqual(D.isoWeek(d('2026-12-07')), { year: 2026, week: 50 });
  assert.deepEqual(D.isoWeek(d('2027-01-01')), { year: 2026, week: 53 });
  assert.deepEqual(D.isoWeek(d('2026-01-01')), { year: 2026, week: 1 });
});

test('isoWeekString pads week', () => {
  assert.equal(D.isoWeekString(d('2026-03-02')), '2026-W10');
  assert.equal(D.isoWeekString(d('2026-01-05')), '2026-W02');
});

test('weekDates returns Monday..Sunday', () => {
  const days = D.weekDates('2026-W50').map(D.toISO);
  assert.equal(days[0], '2026-12-07');
  assert.equal(days[6], '2026-12-13');
});

test('shiftWeek moves across year boundary', () => {
  assert.equal(D.shiftWeek('2026-W53', 1), '2027-W01');
  assert.equal(D.shiftWeek('2027-W01', -1), '2026-W53');
});

test('swedishLongDate', () => {
  assert.equal(D.swedishLongDate(d('2026-12-07')), 'Måndag 7 december');
});

test('greeting by hour', () => {
  assert.equal(D.greeting(6), 'God morgon');
  assert.equal(D.greeting(12), 'Hej');
  assert.equal(D.greeting(19), 'God kväll');
  assert.equal(D.greeting(2), 'God natt');
});

test('daysBetween ignores time of day', () => {
  assert.equal(D.daysBetween(new Date('2026-12-07T23:00:00'), new Date('2026-12-08T01:00:00')), 1);
});

test('nextCelebration picks the nearest upcoming day', () => {
  assert.deepEqual(D.nextCelebration(d('2026-12-07')), { name: 'Lucia', days: 6 });
  assert.deepEqual(D.nextCelebration(d('2026-12-14')), { name: 'Julafton', days: 10 });
  assert.deepEqual(D.nextCelebration(d('2026-12-24')), { name: 'Julafton', days: 0 });
  assert.deepEqual(D.nextCelebration(d('2026-12-25')), { name: 'Nyårsafton', days: 6 });
  assert.deepEqual(D.nextCelebration(d('2027-01-01')).name, 'Valborg');
});

test('midsummer eve is the Friday between 19 and 25 June', () => {
  assert.equal(D.toISO(D.midsummerEve(2026)), '2026-06-19');
  assert.equal(D.toISO(D.midsummerEve(2027)), '2027-06-25');
});

test('dayLabel', () => {
  const today = d('2026-12-07');
  assert.equal(D.dayLabel(d('2026-12-07'), today), 'Idag');
  assert.equal(D.dayLabel(d('2026-12-08'), today), 'Imorgon');
  assert.equal(D.dayLabel(d('2026-12-09'), today), 'Onsdag');
});

test('monthGrid is 6 weeks, Monday first, covering the month', () => {
  const grid = D.monthGrid(2026, 11); // December 2026
  assert.equal(grid.length, 42);
  assert.equal(D.toISO(grid[0]), '2026-11-30');
  assert.equal(D.toISO(grid[41]), '2027-01-10');
  assert.ok(grid.some((x) => D.toISO(x) === '2026-12-31'));
});

test('monthGrid when the month starts on a Monday', () => {
  assert.equal(D.toISO(D.monthGrid(2027, 1)[0]), '2027-02-01');
});

test('shiftMonth', () => {
  assert.deepEqual(D.shiftMonth({ year: 2026, month: 11 }, 1), { year: 2027, month: 0 });
  assert.deepEqual(D.shiftMonth({ year: 2027, month: 0 }, -1), { year: 2026, month: 11 });
});

test('repeatLabel', () => {
  assert.equal(D.repeatLabel('weekly', D.parseISO('2026-12-03')), 'Varje torsdag');
  assert.equal(D.repeatLabel('biweekly', D.parseISO('2026-12-03')), 'Varannan torsdag');
  assert.equal(D.repeatLabel('monthly', D.parseISO('2026-12-03')), 'Den 3:e varje månad');
  assert.equal(D.repeatLabel('yearly', D.parseISO('2026-12-03')), 'Varje år 3 december');
  assert.equal(D.repeatLabel('daily', D.parseISO('2026-12-03')), 'Varje dag');
  assert.equal(D.repeatLabel('none', D.parseISO('2026-12-03')), '');
});
