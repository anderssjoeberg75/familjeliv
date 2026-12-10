/* Invite links. The code goes in the URL fragment (#kod=...), which the browser never sends to the
   server, so it cannot end up in access logs (#19). */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.FLInvite = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  function inviteLink(origin, code) {
    return `${origin}/login#kod=${encodeURIComponent(code)}`;
  }

  /** The invite code from a location ({search, hash}): the fragment first, then old ?kod= links. */
  function readInviteCode(loc) {
    const fromHash = new URLSearchParams((loc.hash || '').replace(/^#/, '')).get('kod');
    if (fromHash) return fromHash;
    return new URLSearchParams(loc.search || '').get('kod') || null;
  }

  return { inviteLink, readInviteCode };
});
