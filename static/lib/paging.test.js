const test = require('node:test');
const assert = require('node:assert');
const { mergePage } = require('./paging.js');

test('first page: its recipes, and more when the total is larger', () => {
  const r = mergePage([], { recipes: [{ id: 1 }, { id: 2 }], total: 5, offset: 0 });
  assert.deepStrictEqual(r.recipes.map((x) => x.id), [1, 2]);
  assert.strictEqual(r.more, true);
  assert.strictEqual(r.nextOffset, 2);
});

test('a later page is appended, without duplicates', () => {
  const r = mergePage([{ id: 1 }, { id: 2 }], { recipes: [{ id: 2 }, { id: 3 }], total: 3, offset: 2 });
  assert.deepStrictEqual(r.recipes.map((x) => x.id), [1, 2, 3]);
  assert.strictEqual(r.more, false);
});

test('offset 0 starts over (new search)', () => {
  const r = mergePage([{ id: 9 }], { recipes: [{ id: 1 }], total: 1, offset: 0 });
  assert.deepStrictEqual(r.recipes.map((x) => x.id), [1]);
  assert.strictEqual(r.more, false);
});

test('an empty page ends paging even if total says more', () => {
  assert.strictEqual(mergePage([{ id: 1 }], { recipes: [], total: 10, offset: 1 }).more, false);
});
