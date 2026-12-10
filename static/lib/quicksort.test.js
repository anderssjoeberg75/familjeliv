const test = require('node:test');
const assert = require('node:assert/strict');
const { sortText, resolveDate } = require('./quicksort.js');

const TODAY = new Date('2026-12-07T09:00:00'); // Monday
const MEMBERS = ['Johanna', 'Tobbe', 'Sickan'];
const sort = (t) => sortText(t, TODAY, MEMBERS);

test('plain things become shopping items, split on "och"', () => {
  assert.deepEqual(sort('Glögg och pepparkakor till jul'), [
    { type: 'shopping', text: 'Glögg' },
    { type: 'shopping', text: 'pepparkakor' },
  ]);
});

test('comma and newline separate entries', () => {
  assert.deepEqual(sort('mjölk,\nbröd').map((s) => s.text), ['mjölk', 'bröd']);
});

test('@Name gives a message to that member', () => {
  assert.deepEqual(sort('@Tobbe kolla däcken'), [{ type: 'message', to: 'Tobbe', text: 'kolla däcken' }]);
});

test('idé: gives an idea', () => {
  assert.deepEqual(sort('idé: hylla i garaget'), [{ type: 'idea', text: 'hylla i garaget' }]);
  assert.deepEqual(sort('Ide: ny soffa'), [{ type: 'idea', text: 'ny soffa' }]);
});

test('anteckning: gives a note', () => {
  assert.deepEqual(sort('anteckning: wifi-lösen står på routern'),
    [{ type: 'note', text: 'wifi-lösen står på routern' }]);
});

test('weekday + day number gives an event on that date', () => {
  assert.deepEqual(sort('Sickan dyk tisdag 18'), [
    { type: 'event', title: 'Sickan dyk', date: '2026-12-18', time: null, who: 'Sickan' },
  ]);
});

test('weekday alone gives the next such day', () => {
  assert.equal(sort('tandläkare torsdag')[0].date, '2026-12-10');
  assert.equal(sort('gympa måndag')[0].date, '2026-12-07');
});

test('time is picked up', () => {
  const [e] = sort('Hämta Willys-order idag kl 15');
  assert.equal(e.type, 'event');
  assert.equal(e.title, 'Hämta Willys-order');
  assert.equal(e.date, '2026-12-07');
  assert.equal(e.time, '15:00');
  assert.equal(sort('möte imorgon 09:30')[0].time, '09:30');
});

test('dd/mm and "d månad" dates', () => {
  assert.equal(sort('Lucia 13/12')[0].date, '2026-12-13');
  assert.equal(sort('Skidresa 3 februari')[0].date, '2027-02-03');
});

test('middag + day gives a dinner for that day', () => {
  assert.deepEqual(sort('middag fredag: tacos'), [{ type: 'meal', date: '2026-12-11', title: 'tacos' }]);
  assert.deepEqual(sort('Tacos till middag på fredag'), [{ type: 'meal', date: '2026-12-11', title: 'Tacos' }]);
});

test('a vague planning reminder without a single date becomes a note', () => {
  assert.deepEqual(sort('hitta på middagar fre–sön'), [{ type: 'note', text: 'hitta på middagar fre–sön' }]);
});

test('the example from the dashboard', () => {
  const types = sort('Glögg och pepparkakor till jul, hitta på middagar fre–sön, Sickan dyk tisdag 18, @Tobbe kolla däcken, idé: hylla i garaget')
    .map((s) => s.type);
  assert.deepEqual(types, ['shopping', 'shopping', 'note', 'event', 'message', 'idea']);
});

test('empty input gives nothing', () => {
  assert.deepEqual(sort('  ,  \n'), []);
});

test('resolveDate returns null when there is no date', () => {
  assert.equal(resolveDate('köp mjölk', TODAY), null);
});

test('a decimal comma does not split an entry (bug #7)', () => {
  assert.deepEqual(sort('1,5 dl grädde, mjölk').map((s) => s.text), ['1,5 dl grädde', 'mjölk']);
});

// Bug #11: new Date() rolled impossible dates over (31/2 became 3 March).
const NOV10 = new Date(2026, 10, 10, 12);
const sortNov = (t) => sortText(t, NOV10, MEMBERS);

test('an impossible numeric date is not turned into another date (bug #11)', () => {
  assert.ok(!sortNov('31/2 tandläkare').some((s) => s.type === 'event'));
  assert.ok(!sortNov('45/13 möte').some((s) => s.type === 'event'));
});

test('29/2 means the next leap day (bug #11)', () => {
  assert.equal(sortNov('29/2 skottdag')[0].date, '2028-02-29');
});

test('an impossible date with an explicit year is ignored (bug #11)', () => {
  assert.ok(!sortNov('30/2/2027 möte').some((s) => s.type === 'event'));
});

test('"fredag den 31" in November is the next 31st, not 1 December (bug #11)', () => {
  const [s] = sortNov('fredag den 31 fest');
  assert.equal(s.type, 'event');
  assert.equal(s.date, '2026-12-31');
  assert.equal(s.title, 'fest');
});

test('"fredag den 13" in the current month stays (bug #11)', () => {
  assert.equal(sortNov('fredag den 13 fest')[0].date, '2026-11-13');
});

test('"fredag den 40" falls back to the weekday (bug #11)', () => {
  assert.equal(sortNov('fredag den 40 fest')[0].date, '2026-11-13');
});
