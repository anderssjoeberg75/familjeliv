const test = require('node:test');
const assert = require('node:assert');
const { inviteLink, readInviteCode } = require('./invite.js');

test('inviteLink puts the code in the fragment, never in the query string (#19)', () => {
  const link = inviteLink('https://familj.example', 'ABCD-EFGHJKMNPQ');
  assert.strictEqual(link, 'https://familj.example/login#kod=ABCD-EFGHJKMNPQ');
  assert.ok(!link.includes('?'));
});

test('readInviteCode reads the fragment', () => {
  assert.strictEqual(readInviteCode({ search: '', hash: '#kod=ABCD-EFGH' }), 'ABCD-EFGH');
});

test('readInviteCode still reads old ?kod= links', () => {
  assert.strictEqual(readInviteCode({ search: '?kod=ABCD-EFGH', hash: '' }), 'ABCD-EFGH');
});

test('readInviteCode prefers the fragment and returns null without a code', () => {
  assert.strictEqual(readInviteCode({ search: '?kod=OLD', hash: '#kod=NEW' }), 'NEW');
  assert.strictEqual(readInviteCode({ search: '', hash: '' }), null);
  assert.strictEqual(readInviteCode({ search: '?x=1', hash: '#annat' }), null);
});
