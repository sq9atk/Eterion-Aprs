'use strict';
// Dymki podpowiedzi z atrybutów „title”: wtyczka opTooltip (SQ9ATK, ta z vhf.com.pl, w vendor/, bez zmian).
// Wtyczka zapina się na istniejące elementy i wstawia treść jako HTML, więc tutaj: zapinamy ją dopiero
// przy pierwszym najechaniu (listy się przerysowują) i podajemy jej tekst zamieniony na bezpieczny.
(function ($) {
  var BOUND = 'data-dymek';
  var LOOK = { 'color': 'black', 'background-color': 'white', 'z-index': 3000, 'position': 'fixed', 'box-sizing': 'border-box', 'white-space': 'pre-line', 'pointer-events': 'none' };
  var current = null, watch = null, mouse = null;  // mouse: gdzie ostatnio była myszka
  var options = { css: LOOK, text: function (e) { return $('<div>').text($(e).attr('title') || '').html(); } };

  function enabled() { return localStorage.getItem('dymki') !== '0'; }

  // Wtyczka przerzuca dymek w lewo i w górę bez sprawdzania, czy tam jest miejsce, więc w małym oknie
  // wychodził poza nie. Podmieniamy jej ustawianie: druga strona, a zawsze w granicach okna.
  function place(event) {
    mouse = { x: event.clientX, y: event.clientY };
    var tip = $('#opTooltip'), view = document.documentElement;
    tip.css({ 'left': 0, 'top': 0, 'max-width': Math.min(280, view.clientWidth - 8) });
    var w = tip.outerWidth(), h = tip.outerHeight(), x = event.clientX, y = event.clientY;
    var left = x + 13 + w > view.clientWidth - 4 ? x - w - 13 : x + 13;
    var top = y + 25 + h > view.clientHeight - 4 ? y - h - 15 : y + 25;
    tip.css({ 'left': Math.max(4, Math.min(left, view.clientWidth - w - 4)), 'top': Math.max(4, top) });
  }

  function hide() {
    clearInterval(watch);
    $('#opTooltip').html('').hide();
    if (!current) return;
    var title = $(current).data('title');
    if (title && !$(current).attr('title')) $(current).attr('title', title).data('title', '');
    current = null;
  }

  // Myszka stoi, a strona się przesunęła albo przerysowała: przeglądarka nie zgłasza wtedy zjechania z elementu
  function check() {
    var under = document.elementFromPoint(mouse.x, mouse.y);
    if (!under || !current.contains(under)) hide();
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
    mouse = { x: event.clientX, y: event.clientY };
    if (!e.hasAttribute(BOUND)) {
      e.setAttribute(BOUND, '');
      $(e).opTooltip(options);
    }
    $.fn.opTooltip.move = place;  // każde zapięcie wtyczki przywraca jej własne
    clearInterval(watch);
    watch = setInterval(check, 500);
  }, true);
  document.documentElement.addEventListener('mouseleave', hide);
  window.addEventListener('blur', hide);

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
