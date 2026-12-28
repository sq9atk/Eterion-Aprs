// Dokładane do strony panelu z serwera w trybie „interfejs”: widać, czyje to radio, i jest powrót do wyboru trybu.
(function () {
  'use strict';
  function tr(text) { return window.Jezyk ? Jezyk.t(text) : text; }
  var quit = document.getElementById('quit'), closed = document.querySelector('#closed p');
  fetch('/tryb/stan').then(function (r) { return r.json(); }).then(function (s) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'link';
    b.id = 'zdalny';
    b.textContent = '⇄ ' + s.ssh.user + '@' + s.ssh.host;
    b.title = tr('To panel z innego komputera: nadaje jego radio. Kliknij, żeby zmienić tryb pracy.');
    b.onclick = function () {  // panel otwiera okienko wyboru i odwołuje zdarzenie; starszy tego nie umie
      if (window.dispatchEvent(new Event('wybierz-tryb', { cancelable: true }))) location.href = '/tryb/';
    };
    var beacon = document.getElementById('beacon');
    beacon = document.getElementById('beacon-split') || beacon;  // starszy panel miał jeden przycisk
    if (beacon) beacon.parentNode.insertBefore(b, beacon.nextSibling);
    if (quit) quit.title = tr('Zamknij interfejs, serwer działa dalej');
    if (closed) closed.textContent = tr('Zamknięty jest tylko interfejs. Serwer działa dalej.');
  });
}());
