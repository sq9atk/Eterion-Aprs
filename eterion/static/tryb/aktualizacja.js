'use strict';
// „O programie”: nowa wersja z GitHuba. Dotyczy tego komputera, także gdy strona idzie z serwera.
(function () {
  var $ = function (id) { return document.getElementById(id); }, timer = 0, began = '';
  if (!$('nowa-wersja')) return;  // strona ze starszego serwera
  function call(post) {
    return fetch('/tryb/aktualizacja', post ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ what: post }) } : { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); });
  }
  function show(s) {
    $('nowa-stan').textContent = s.text || (!s.newest ? '' : s.available ? 'Jest nowa wersja ' + s.newest + ', masz ' + s.version + '.'
      + (s.place === 'zrodla' ? ' Program działa ze źródeł, zaktualizuje go git pull.' : '') : 'Masz najnowszą wersję, ' + s.version + '.');
    $('nowa-stan').classList.toggle('bad', s.failed);
    $('nowa-instaluj').hidden = !s.available || s.busy || s.place === 'zrodla';
    $('nowa-sprawdz').disabled = s.busy;
    clearTimeout(timer);
    if (began && s.version !== began) return location.reload();
    if (s.busy) { began = began || s.version; timer = setTimeout(watch, 1000); }
  }
  // w czasie ponownego uruchamiania program przez chwilę nie odpowiada
  function watch() { call().then(show, function () { timer = setTimeout(watch, 1500); }); }
  function check() {
    $('nowa-stan').textContent = 'Sprawdzam…';
    call('sprawdz').then(show, function () { $('nowa-stan').textContent = 'Program nie odpowiada.'; });
  }
  $('nowa-auto').checked = localStorage.getItem('nowe-wersje') !== '0';
  $('nowa-auto').onchange = function () { localStorage.setItem('nowe-wersje', this.checked ? '1' : '0'); if (this.checked) check(); };
  $('nowa-sprawdz').onclick = check;
  $('nowa-instaluj').onclick = function () { call('instaluj').then(show, watch); };
  $('set-about').addEventListener('toggle', function () { if (this.open && $('nowa-auto').checked) check(); });
}());
