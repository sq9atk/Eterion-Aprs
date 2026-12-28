'use strict';
// Ustawienia → „Dostęp z telefonu”. Dotyczy tego komputera, także gdy strona idzie z serwera.
(function () {
  function tr(text) { return window.Jezyk ? Jezyk.t(text) : text; }
  var $ = function (id) { return document.getElementById(id); };
  if (!$('set-telefon')) return;  // strona ze starszego serwera
  function call(data) {
    return fetch('/tryb/dostep', data ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) } : { cache: 'no-store' })
      .then(function (r) { return r.json().then(function (s) { if (!r.ok) throw new Error(s.error); return s; }); });
  }
  function say(text, bad) {
    $('telefon-stan').textContent = text;
    $('telefon-stan').classList.toggle('bad', !!bad);
  }
  function show(s) {
    $('telefon-wlacz').checked = s.enabled;
    $('telefon-haslo').placeholder = s.password ? tr('ustawione; wpisz, żeby zmienić') : '';
    if (s.error) return say(s.error, true);
    say(!s.enabled ? tr('Wyłączony.') : s.addresses.length ? tr('Na telefonie otwórz:') + ' ' + s.addresses.join(' ' + tr('albo') + ' ') : tr('Włączony, ale ten komputer nie ma adresu w sieci lokalnej.'));
  }
  function failed(e) { say(e.message || tr('Program nie odpowiada.'), true); }
  $('telefon-zapisz').onclick = function () {
    call({ enabled: $('telefon-wlacz').checked, password: $('telefon-haslo').value }).then(function (s) { $('telefon-haslo').value = ''; show(s); }, failed);
  };
  $('telefon-haslo').onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); $('telefon-zapisz').click(); } };
  $('set-telefon').addEventListener('toggle', function () { if (this.open) call().then(show, failed); });
}());
