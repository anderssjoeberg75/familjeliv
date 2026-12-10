const test = require('node:test');
const assert = require('node:assert');
const { errorMessage } = require('./errors.js');

test('string detail is shown as is', () => {
  assert.strictEqual(errorMessage({ detail: 'Fel lösenord' }, 'x'), 'Fel lösenord');
});

test('validation error shows the first message without the "Value error, " prefix', () => {
  const data = { detail: [{ loc: ['body'], msg: 'Value error, En händelse kan vara högst ett år lång', type: 'value_error' }] };
  assert.strictEqual(errorMessage(data, 'x'), 'En händelse kan vara högst ett år lång');
});

test('field errors from pydantic fall back (they are in English)', () => {
  const data = { detail: [{ loc: ['body', 'title'], msg: 'String should have at least 1 character', type: 'string_too_short' }] };
  assert.strictEqual(errorMessage(data, 'Något gick fel'), 'Något gick fel');
});

test('missing or odd data falls back', () => {
  assert.strictEqual(errorMessage(null, 'F'), 'F');
  assert.strictEqual(errorMessage({}, 'F'), 'F');
  assert.strictEqual(errorMessage({ detail: [] }, 'F'), 'F');
});
