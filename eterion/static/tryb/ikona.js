'use strict';
// Ustawienia → Wygląd → „Ikona w obszarze powiadomień”. Dotyczy tego komputera, także gdy strona idzie z serwera,
// i działa od razu po wyborze, bez „Zapisz”.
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
  list.oninput = function (e) { e.stopPropagation(); };  // to nie jest pole do „Zapisz”
  list.onchange = function (e) {
    e.stopPropagation();
    call({ miejsce: list.value }).then(show, function (error) {
      list.value = last;
      info.textContent = error.message || tr('Program nie odpowiada.');
    });
  };
}());
