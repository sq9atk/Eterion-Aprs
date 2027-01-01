'use strict';
// Obrazek na całe okno: dwa szybkie stuknięcia albo kliknięcia w podgląd wysyłanego obrazka lub w obrazek z rozmowy.
// Zamyka go jedno stuknięcie, kliknięcie albo Esc. Dwa stuknięcia liczymy sami, bo „dblclick” nie wszędzie działa na dotyku.
(function () {
  var box = null, last = 0, since = 0;
  function close() {
    if (box) document.body.removeChild(box);
    box = null;
  }
  function open(canvas) {
    var copy = Pomoc.el('canvas');
    copy.width = canvas.width;
    copy.height = canvas.height;
    copy.getContext('2d').drawImage(canvas, 0, 0);
    box = document.body.appendChild(Pomoc.el('div', 'caly-obrazek'));
    box.appendChild(copy);
    since = Date.now();
    box.onclick = function () { if (Date.now() - since > 300) close(); };  // trzecie stuknięcie z rozpędu nie zamyka
  }
  document.addEventListener('click', function (e) {
    if (box || !e.target.matches || !e.target.matches('#image-view, #photo, #messages .obrazek canvas')) return;
    var now = Date.now(), twice = now - last < 400;
    last = twice ? 0 : now;
    if (twice && e.target.width) open(e.target);
  });
  Pomoc.onEscape(9, function () { return !!box; }, close);
}());
