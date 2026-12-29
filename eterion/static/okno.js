// Okno programu bez ramki systemu: przyciski okna na górnej belce i opcja w Ustawieniach → Wygląd.
// Ramkę zdejmuje eterion/okno.py na prośbę strony; w przeglądarce i w starszym oknie nic się nie pokazuje.
(function () {
  'use strict';
  var $ = window.Pomoc.$, handlers = window.webkit && window.webkit.messageHandlers, edge;
  if (!window.aprsOkno || !handlers || !handlers.oknoBezRamki) return;

  function tell(command) { handlers[command].postMessage(''); }
  function hidden() { return localStorage.getItem('ramka') !== '1'; }
  function show() {
    $('window-buttons').hidden = !hidden();
    tell(hidden() ? 'oknoBezRamki' : 'oknoZRamka');
  }
  // ramka okna w kolorze motywu (--ramka w style.css), także po jego zmianie (klasy na <html>)
  function paintEdge() {
    var hex = getComputedStyle(document.documentElement).getPropertyValue('--ramka').trim();
    var color = 'rgb(' + [1, 3, 5].map(function (i) { return parseInt(hex.substr(i, 2), 16); }).join(', ') + ')';
    if (color === edge) return;
    edge = color;
    window.alert('APRS-BRZEG ' + color);  // okno przechwytuje to i nic nie pokazuje
  }
  function drag(e) {
    if (e.button !== 0 || !hidden()) return;
    e.preventDefault();
    tell(e.detail === 2 ? 'oknoPowieksz' : 'oknoPrzesun');
  }

  $('window-move').onmousedown = drag;
  // puste miejsce belki działa jak zwykła belka okna
  document.querySelector('header').addEventListener('mousedown', function (e) { if (e.target === this) drag(e); });
  $('window-min').onclick = function () { tell('oknoZmniejsz'); };
  $('window-max').onclick = function () { tell('oknoPowieksz'); };
  $('window-close').onclick = function () { tell('oknoZamknij'); };

  $('ramka-row').hidden = false;
  // okno nie pokazuje PDF-ów: instrukcję otwiera program do PDF
  Array.prototype.forEach.call(document.querySelectorAll('[data-instrukcja]'), function (a) {
    a.onclick = function (e) {
      e.preventDefault();
      fetch('/tryb/instrukcja', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ lang: a.getAttribute('data-instrukcja') }) });
    };
  });
  $('ramka').checked = hidden();
  $('ramka').onchange = function () {
    localStorage.setItem('ramka', this.checked ? '0' : '1');
    show();
  };
  show();
  if (window.aprsBrzeg) {  // starsze okno pokazałoby ten alert
    paintEdge();
    new MutationObserver(paintEdge).observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
  }
}());
