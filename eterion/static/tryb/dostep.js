'use strict';
// Ustawienia → „Tryb pracy i dostęp zdalny”. Dotyczy tego komputera, także gdy strona idzie z serwera.
(function () {
  function tr(text) { return window.Jezyk ? Jezyk.t(text) : text; }
  var $ = function (id) { return document.getElementById(id); };
  if (!$('telefon-wlacz')) return;  // strona ze starszego serwera
  function call(data) {
    return fetch('/tryb/dostep', data ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) } : { cache: 'no-store' })
      .then(function (r) { return r.json().then(function (s) { if (!r.ok) throw new Error(s.error); return s; }); });
  }
  function say(text, bad) {
    $('telefon-stan').textContent = text;
    $('telefon-stan').classList.toggle('bad', !!bad);
  }
  // Hasła program nie oddaje, więc zapisane udaje stała liczba kropek. Wejście w pole je czyści, a puste nie zmienia hasła.
  var field = $('telefon-haslo'), MASK = '********', saved = false, standard = 0;
  function mask() { if (saved && !field.value) field.value = MASK; }
  field.onfocus = function () { if (field.value === MASK) field.value = ''; };
  field.onblur = mask;
  function show(s) {
    saved = s.password;
    if (document.activeElement !== field) mask();
    $('telefon-wlacz').checked = s.enabled;
    $('telefon-internet').checked = s.internet;
    $('telefon-port').value = s.port;
    standard = s.default;
    if (s.error) return say(s.error, true);
    var outside = s.enabled && s.internet ? ' ' + tr('Z internetu: przekieruj na routerze port na ten komputer:') + ' ' + s.port : '';
    say((!s.enabled ? tr('Wyłączony.') : s.addresses.length ? tr('Na telefonie otwórz:') + ' ' + s.addresses.join(' ' + tr('albo') + ' ') : tr('Włączony, ale ten komputer nie ma adresu w sieci lokalnej.')) + outside);
  }
  function failed(e) { say(e.message || tr('Program nie odpowiada.'), true); }
  $('telefon-zapisz').onclick = function () {
    var password = field.value === MASK ? '' : field.value;
    call({ enabled: $('telefon-wlacz').checked, internet: $('telefon-internet').checked, port: Number($('telefon-port').value), password: password }).then(function (s) { field.value = ''; field.blur(); show(s); }, failed);
  };
  field.onkeydown = $('telefon-port').onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); $('telefon-zapisz').click(); } };
  $('telefon-port-domyslny').onclick = function () { $('telefon-port').value = standard || ''; $('telefon-zapisz').click(); };
  $('telefon-wlacz').closest('details').addEventListener('toggle', function () { if (this.open) call().then(show, failed); });
}());
