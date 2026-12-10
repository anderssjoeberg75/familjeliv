/* Turns an API error body into a message to show the user. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.FLErrors = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  const PREFIX = 'Value error, ';

  /** A string detail as is; our own (Swedish) validation messages from a 422; otherwise the fallback. */
  function errorMessage(data, fallback) {
    const detail = data && data.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail.length && typeof detail[0].msg === 'string'
        && detail[0].msg.startsWith(PREFIX)) {
      return detail[0].msg.slice(PREFIX.length);
    }
    return fallback;
  }

  return { errorMessage };
});
