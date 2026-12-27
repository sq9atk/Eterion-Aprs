// Okno programu bez ramki systemu: przyciski okna na górnej belce i opcja w Ustawieniach → Wygląd.
// Ramkę zdejmuje eterion/okno.py na prośbę strony; w przeglądarce i w starszym oknie nic się nie pokazuje.
(function () {
  'use strict';
  var $ = window.Pomoc.$, handlers = window.webkit && window.webkit.messageHandlers;
  if (!window.aprsOkno || !handlers || !handlers.oknoBezRamki) return;

  function tell(command) { handlers[command].postMessage(''); }
  function hidden() { return localStorage.getItem('ramka') !== '1'; }
  function show() {
    $('window-buttons').hidden = !hidden();
    tell(hidden() ? 'oknoBezRamki' : 'oknoZRamka');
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
  $('ramka').checked = hidden();
  $('ramka').onchange = function () {
    localStorage.setItem('ramka', this.checked ? '0' : '1');
    show();
  };
  show();
}());
