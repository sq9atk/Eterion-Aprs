// Dokładane do strony panelu z serwera w trybie „interfejs”: widać, czyje to radio, i jest powrót do wyboru trybu.
(function () {
  'use strict';
  var quit = document.getElementById('quit'), closed = document.querySelector('#closed p');
  fetch('/tryb/stan').then(function (r) { return r.json(); }).then(function (s) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'link';
    b.id = 'zdalny';
    b.textContent = '⇄ ' + s.ssh.user + '@' + s.ssh.host;
    b.title = 'To panel z innego komputera: nadaje jego radio. Kliknij, żeby zmienić tryb pracy.';
    b.onclick = function () {
      // starszy panel na serwerze sam nie zapisuje wyglądu
      var look = document.documentElement.classList;
      localStorage.setItem('wyglad', look.contains('wojsko') ? 'wojskowy' : look.contains('droid') ? 'aprsdroid' : look.contains('aprsdroid') ? 'ciemny' : look.contains('morski') ? 'morski' : look.contains('lcd') ? 'lcd' : look.contains('lab') ? 'lab' : look.contains('las') ? 'las' : look.contains('moro') ? 'moro' : 'jasny');
      location.href = '/tryb/';
    };
    var beacon = document.getElementById('beacon');
    if (beacon) beacon.parentNode.insertBefore(b, beacon);
    if (quit) quit.title = 'Zamknij interfejs, serwer działa dalej';
    if (closed) closed.textContent = 'Zamknięty jest tylko interfejs. Serwer działa dalej.';
  });
}());
