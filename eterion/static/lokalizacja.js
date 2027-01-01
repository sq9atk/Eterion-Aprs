'use strict';
// Pozycja z tej przeglądarki (w telefonie GPS) dla beaconów, które mają to zaznaczone. O nadawaniu decyduje program.
// Także opcja „Nie wygaszaj ekranu”.
window.Lokalizacja = function (app) {
  var EVERY = 5000, OPTIONS = { enableHighAccuracy: true, maximumAge: 0, timeout: 60000 };
  var id = localStorage.getItem('przegladarka'), watch = null, timer = 0, fix = null, sending = false, lock = null, asking = false, trouble = '';
  var phone = Pomoc.phone();  // komputer pozycji nie podaje
  if (!id) {
    id = Array.prototype.map.call(crypto.getRandomValues(new Uint8Array(8)), function (b) { return ('0' + b.toString(16)).slice(-2); }).join('');
    localStorage.setItem('przegladarka', id);
  }

  function say(text) {
    if (text === trouble) return;
    trouble = text;
    app.note(text, !!text);
  }
  function reason(e) {
    return e.code === 1 ? 'Przeglądarka nie ma zgody na podawanie lokalizacji' : 'Przeglądarka nie podaje teraz lokalizacji';
  }
  function failed(e) {
    if (e.code !== 3) fix = null;  // 3: dłużej nie było nowego odczytu, bo telefon stoi
    say(reason(e));
  }
  // Ostatnia pozycja idzie co 5 s także na postoju: po ciszy program poznaje, że telefon zgasł albo strona jest schowana
  function send() {
    if (!fix || sending || document.hidden) return;
    var c = fix.coords;
    sending = true;
    // bez Pomoc.api, bo kręciołek migałby co 5 sekund
    fetch('/api/place', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source: id, lat: c.latitude, lon: c.longitude, accuracy: c.accuracy }) })
      .then(function (r) { return r.json().then(function (body) { say(r.ok ? '' : body.error); }); })
      .then(null, function () {}).then(function () { sending = false; });
  }
  // Ekran nie gaśnie, gdy tak wybrano w Ustawieniach albo gdy telefon podaje pozycję: zgaszony zatrzymuje stronę, a z nią GPS.
  // Przeglądarka zdejmuje blokadę po schowaniu strony, więc po powrocie prosimy o nią od nowa.
  function awake() { return watch !== null || phone && Pomoc.kept('nie-wygaszaj') === '1'; }
  function keepAwake() {
    if (!awake()) { if (lock) lock.release(); return; }
    if (lock || asking || document.hidden || !navigator.wakeLock) return;
    asking = true;
    navigator.wakeLock.request('screen').then(function (l) {
      asking = false;
      lock = l;
      l.addEventListener('release', function () { if (lock === l) lock = null; });
      if (!awake()) l.release();  // w międzyczasie przestała być potrzebna
    }, function () { asking = false; });
  }
  document.addEventListener('visibilitychange', keepAwake);
  if (phone) {
    var box = Pomoc.$('nie-wygaszaj');
    box.parentNode.hidden = false;
    box.disabled = !navigator.wakeLock;
    Pomoc.$('nie-wygaszaj-info').hidden = !box.disabled;
    box.checked = Pomoc.kept('nie-wygaszaj') === '1';
    box.onchange = function () {
      Pomoc.later(this, 'nie-wygaszaj', this.checked ? '1' : '0');
      keepAwake();
    };
    keepAwake();
  }

  // po każdej zmianie ustawień: włącza albo wyłącza odczyt
  function update(beacons) {
    var on = phone && beacons.some(function (b) { return b.enabled && b.gps === id; });
    if (on && watch === null) {
      if (!window.isSecureContext || !navigator.geolocation) { app.note('Przeglądarka podaje lokalizację tylko stronie otwartej przez https', true); return; }
      watch = navigator.geolocation.watchPosition(function (p) { fix = p; }, failed, OPTIONS);
      timer = setInterval(send, EVERY);
      keepAwake();
    } else if (!on && watch !== null) {
      navigator.geolocation.clearWatch(watch);
      clearInterval(timer);
      watch = fix = null;
      keepAwake();
      trouble = '';
    } else if (trouble) app.note(trouble, true);  // odrysowana lista beaconów starła napis
  }
  // odczyt na mapkę otwartego okienka beacona, aż do wywołania zwróconej funkcji; przy pierwszym przeglądarka pyta o zgodę
  function preview(done, bad) {
    var seen = navigator.geolocation.watchPosition(function (p) { done(p.coords); }, function (e) { bad(reason(e)); }, OPTIONS);
    return function () { navigator.geolocation.clearWatch(seen); };
  }
  return { id: id, phone: phone, update: update, preview: preview };
};
