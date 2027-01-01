'use strict';
// „O programie”: nowa wersja z GitHuba. Dotyczy tego komputera, także gdy strona idzie z serwera.
(function () {
  function tr(text) { return window.Jezyk ? Jezyk.t(text) : text; }
  var $ = function (id) { return document.getElementById(id); }, timer = 0, began = '';
  if (!$('nowa-wersja')) return;  // strona ze starszego serwera
  function call(post) {
    return fetch('/tryb/aktualizacja', post ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ what: post }) } : { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); });
  }
  function show(s) {
    $('nowa-stan').textContent = s.text || (!s.newest ? '' : s.available ? tr('Jest nowa wersja {0}, masz {1}.').replace('{0}', s.newest).replace('{1}', s.version)
      + (s.place === 'zrodla' ? ' ' + tr('Program działa ze źródeł, zaktualizuje go git pull.') : '') : tr('Masz najnowszą wersję, {0}.').replace('{0}', s.version));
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
    $('nowa-stan').textContent = tr('Sprawdzam…');
    call('sprawdz').then(show, function () { $('nowa-stan').textContent = tr('Program nie odpowiada.'); });
  }
  $('nowa-auto').checked = localStorage.getItem('nowe-wersje') !== '0';
  $('nowa-auto').onchange = function () {
    var value = this.checked ? '1' : '0';
    if (window.Pomoc && Pomoc.task) Pomoc.later(this, 'nowe-wersje', value); else localStorage.setItem('nowe-wersje', value);  // strona ze starszego serwera nie ma tu „Zapisz”
    if (this.checked) check();
  };
  $('nowa-sprawdz').onclick = check;
  $('nowa-instaluj').onclick = function () { call('instaluj').then(show, watch); };
  $('set-about').addEventListener('toggle', function () { if (this.open && $('nowa-auto').checked) check(); });
}());
