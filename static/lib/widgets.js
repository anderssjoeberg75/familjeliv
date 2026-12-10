/* Small display helpers for the weather and electricity cards. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.FLWidgets = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  const DAYS = ['sön', 'mån', 'tis', 'ons', 'tor', 'fre', 'lör'];

  /** 'low' | 'mid' | 'high': where the price sits in the day's range, in thirds. */
  function priceLevel(now, min, max) {
    if (now == null || max <= min) return 'mid';
    const pos = (now - min) / (max - min);
    if (pos < 1 / 3) return 'low';
    if (pos > 2 / 3) return 'high';
    return 'mid';
  }

  function shortDay(iso) {
    const [y, m, d] = iso.split('-').map(Number);
    return DAYS[new Date(y, m - 1, d, 12).getDay()];
  }

  const formatTemp = (t) => `${t < 0 ? '−' : ''}${Math.abs(t)}°`;

  return { priceLevel, shortDay, formatTemp };
});
