const test = require('node:test');
const assert = require('node:assert/strict');
const W = require('./widgets.js');

test('priceLevel compares with the day\'s range', () => {
  assert.equal(W.priceLevel(50, 50, 300), 'low');
  assert.equal(W.priceLevel(130, 50, 300), 'low');
  assert.equal(W.priceLevel(175, 50, 300), 'mid');
  assert.equal(W.priceLevel(300, 50, 300), 'high');
});

test('priceLevel on a flat day is mid', () => {
  assert.equal(W.priceLevel(100, 100, 100), 'mid');
});

test('priceLevel without a current price', () => {
  assert.equal(W.priceLevel(null, 50, 300), 'mid');
});

test('shortDay gives Swedish weekday abbreviations', () => {
  assert.equal(W.shortDay('2026-12-11'), 'fre');
  assert.equal(W.shortDay('2026-12-13'), 'sön');
});

test('formatTemp shows the minus sign and degree', () => {
  assert.equal(W.formatTemp(-3), '−3°');
  assert.equal(W.formatTemp(0), '0°');
  assert.equal(W.formatTemp(4), '4°');
});
