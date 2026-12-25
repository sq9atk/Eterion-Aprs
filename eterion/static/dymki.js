'use strict';
// Dymki podpowiedzi z atrybutów „title”: wtyczka opTooltip (SQ9ATK, ta z vhf.com.pl, w vendor/, bez zmian).
// Wtyczka zapina się na istniejące elementy i wstawia treść jako HTML, więc tutaj: zapinamy ją dopiero
// przy pierwszym najechaniu (listy się przerysowują) i podajemy jej tekst zamieniony na bezpieczny.
(function ($) {
  var BOUND = 'data-dymek';
  var LOOK = { 'color': 'black', 'background-color': 'white', 'z-index': 3000, 'white-space': 'pre-line', 'pointer-events': 'none' };
  var current = null, watch = null;
  var options = { css: LOOK, text: function (e) { return $('<div>').text($(e).attr('title') || '').html(); } };

  function enabled() { return localStorage.getItem('dymki') !== '0'; }

  function hide() {
    clearInterval(watch);
    $('#opTooltip').html('').hide();
    if (!current) return;
    var title = $(current).data('title');
    if (title && !$(current).attr('title')) $(current).attr('title', title).data('title', '');
    current = null;
  }

  // faza przechwytywania: wtyczka zdąży się zapiąć, zanim to samo zdarzenie dojdzie do elementu
  document.addEventListener('mouseover', function (event) {
    // zjechaliśmy albo element zniknął przy przerysowaniu i wtyczka się o tym nie dowiedziała
    if (current && !$.contains(current, event.target) && current !== event.target) hide();
    if (!enabled()) return;
    var e = event.target;
    while (e && e.getAttribute && !e.getAttribute('title') && !e.hasAttribute(BOUND)) e = e.parentNode;
    if (!e || !e.getAttribute || e === current) return;
    current = e;
    if (!e.hasAttribute(BOUND)) {
      e.setAttribute(BOUND, '');
      $(e).opTooltip(options);
    }
    clearInterval(watch);
    watch = setInterval(function () { if (!document.body.contains(current)) hide(); }, 500);
  }, true);

  var option = document.getElementById('dymki');
  if (!option) return;
  option.checked = enabled();
  option.onchange = function () {
    localStorage.setItem('dymki', option.checked ? '1' : '0');
    if (option.checked) return;
    hide();
    $('[' + BOUND + ']').off('mouseenter mouseleave mousemove click').removeAttr(BOUND);
  };
})(window.jQuery);
