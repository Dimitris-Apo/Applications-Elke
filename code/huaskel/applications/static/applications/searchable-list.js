/*
 * Search box and counter for the SearchableCheckboxList widget. Rows that do
 * not match are hidden, never removed, so their checkboxes are still sent
 * with the form. Searching ignores Greek accents and case.
 */
(function () {
  'use strict';

  function plain(text) {
    return text.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  }

  document.querySelectorAll('[data-searchable-list]').forEach(function (list) {
    var search = list.querySelector('[data-search]');
    var selectedOnly = list.querySelector('[data-selected-only]');
    var items = Array.prototype.slice.call(list.querySelectorAll('[data-item]'));
    var noMatch = list.querySelector('[data-no-match]');
    var count = list.querySelector('[data-count]');

    function update() {
      var term = plain(search.value.trim());
      var visible = 0;
      var selected = 0;

      items.forEach(function (item) {
        var box = item.querySelector('input');
        var show = plain(item.textContent).indexOf(term) !== -1 && (!selectedOnly.checked || box.checked);
        item.hidden = !show;
        item.classList.toggle('is-checked', box.checked);
        visible += show ? 1 : 0;
        selected += box.checked ? 1 : 0;
      });

      noMatch.hidden = visible > 0;
      count.textContent = count.dataset.template
        .replace('{selected}', selected)
        .replace('{total}', items.length);
    }

    search.addEventListener('input', update);
    list.addEventListener('change', update);
    // Enter in the search box must not submit the form
    search.addEventListener('keydown', function (event) {
      if (event.key === 'Enter') {
        event.preventDefault();
      }
    });
    update();
  });
})();
