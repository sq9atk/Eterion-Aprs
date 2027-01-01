'use strict';
// Ustawienia → Wygląd → „Ikona w obszarze powiadomień”. Dotyczy tego komputera, także gdy strona idzie z serwera,
// i czeka na „Zapisz”; na stronie ze starszego serwera działa od razu po wyborze.
(function () {
  function tr(text) { return window.Jezyk ? Jezyk.t(text) : text; }
  var list = document.getElementById('ikona'), info = document.getElementById('ikona-info'), last = 'samo';
  if (!list) return;  // strona ze starszego serwera
  function call(data) {
    return fetch('/tryb/ikona', data ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) } : { cache: 'no-store' })
      .then(function (r) { return r.json().then(function (s) { if (!r.ok) throw new Error(s.error); return s; }); });
  }
  function show(s) {
    last = list.value = s.miejsce;
    info.textContent = '';
  }
  // z telefonu i przy starszym programie na tym komputerze wybór zostaje ukryty
  call().then(function (s) { show(s); document.getElementById('ikona-row').hidden = false; }, function () {});
  function save() { return call({ miejsce: list.value }).then(show); }
  if (window.Pomoc && Pomoc.task) {
    list.onchange = function () { Pomoc.task(list, 'ikona', save); };
    return;
  }
  list.oninput = function (e) { e.stopPropagation(); };
  list.onchange = function (e) {
    e.stopPropagation();
    save().then(null, function (error) {
      list.value = last;
      info.textContent = error.message || tr('Program nie odpowiada.');
    });
  };
}());
