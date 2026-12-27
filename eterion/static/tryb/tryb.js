// Strona /tryb/: ten sam wybór co w panelu, gdy panelu jeszcze nie ma (pierwszy start, brak połączenia z serwerem).
(function () {
  'use strict';
  window.WyborTrybu(document.getElementById('wybor'), function (s) {
    if (s.mode === 'serwer') localStorage.setItem('nowy-serwer', '1');  // panel powie, że program działa w tle
    location.replace('/');
  }).open(location.search === '?czekam');
  fetch('/tryb/stan').then(function (r) { return r.json(); }).then(function (s) { window.wyglad(s.theme); }, function () {});
}());
