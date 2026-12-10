/* "Visa fler" paging for lists the server sends one page at a time ({recipes, total, offset}). */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.FLPaging = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  /** The loaded list after one more page: a page at offset 0 starts over; ids are not repeated. */
  function mergePage(loaded, page) {
    const base = page.offset === 0 ? [] : loaded;
    const ids = new Set(base.map((r) => r.id));
    const recipes = base.concat(page.recipes.filter((r) => !ids.has(r.id)));
    return { recipes, more: page.recipes.length > 0 && recipes.length < page.total, nextOffset: recipes.length };
  }

  return { mergePage };
});
