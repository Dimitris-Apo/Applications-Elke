/*
 * Search, sorting and paging for every table.js-datatable, with DataTables.
 * The texts come from the page (#datatable-language), so they follow the
 * language of the site. Searching ignores Greek accents and case.
 */
(function ($) {
  'use strict';

  function plain(text) {
    return String(text).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  }

  $.fn.dataTable.ext.type.search.string = function (data) {
    return data ? plain(data) : '';
  };

  $.fn.dataTable.ext.type.search.html = function (data) {
    return data ? plain(String(data).replace(/<[^>]*>/g, ' ')) : '';
  };

  $(function () {
    var language = JSON.parse(document.getElementById('datatable-language').textContent);

    $('table.js-datatable').each(function () {
      var table = $(this).DataTable({
        language: language,
        pageLength: 25,
        lengthMenu: [10, 25, 50, 100],
        autoWidth: false,
        dom: "<'row px-3 pt-3'<'col-sm-6'l><'col-sm-6'f>>" +
             "<'table-responsive't>" +
             "<'row px-3 pb-3 align-items-center'<'col-sm-5'i><'col-sm-7'p>>"
      });

      // The term is searched without accents, like the data above
      $(table.table().container()).find('.dataTables_filter input')
        .off()
        .on('input', function () {
          table.search(plain(this.value)).draw();
        });
    });
  });
})(jQuery);
