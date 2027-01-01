'use strict';
// Pozycja z tej przeglądarki (w telefonie GPS) dla beaconów, które mają to zaznaczone. O nadawaniu decyduje program.
window.Lokalizacja = function (app) {
  var EVERY = 5000, OPTIONS = { enableHighAccuracy: true, maximumAge: 0, timeout: 60000 };
  var id = localStorage.getItem('przegladarka'), watch = null, timer = 0, fix = null, sending = false, lock = null, trouble = '';
  if (!id) {
    id = Array.prototype.map.call(crypto.getRandomValues(new Uint8Array(8)), function (b) { return ('0' + b.toString(16)).slice(-2); }).join('');
    localStorage.setItem('przegladarka', id);
  }

  function say(text) {
    if (text === trouble) return;
    trouble = text;
    app.note(text, !!text);
  }
  function failed(e) {
    say(e.code === 1 ? 'Przeglądarka nie ma zgody na podawanie lokalizacji' : 'Przeglądarka nie podaje teraz lokalizacji');
  }
  function send() {
    if (!fix || sending) return;
    var c = fix.coords;
    fix = null;
    sending = true;
    // bez Pomoc.api, bo kręciołek migałby co 5 sekund
    fetch('/api/place', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source: id, lat: c.latitude, lon: c.longitude, accuracy: c.accuracy }) })
      .then(function (r) { return r.json().then(function (body) { say(r.ok ? '' : body.error); }); })
      .then(null, function () {}).then(function () { sending = false; });
  }
  // zgaszony ekran zatrzymuje stronę w telefonie, a z nią GPS
  function keepAwake() {
    if (watch === null || lock || document.hidden || !navigator.wakeLock) return;
    navigator.wakeLock.request('screen').then(function (l) {
      if (watch === null) { l.release(); return; }
      lock = l;
      l.addEventListener('release', function () { if (lock === l) lock = null; });
    }, function () {});
  }
  document.addEventListener('visibilitychange', keepAwake);

  // po każdej zmianie ustawień: włącza albo wyłącza odczyt
  function update(beacons) {
    var on = beacons.some(function (b) { return b.enabled && b.gps === id; });
    if (on && watch === null) {
      if (!window.isSecureContext || !navigator.geolocation) { app.note('Przeglądarka podaje lokalizację tylko stronie otwartej przez https', true); return; }
      watch = navigator.geolocation.watchPosition(function (p) { fix = p; }, failed, OPTIONS);
      timer = setInterval(send, EVERY);
      keepAwake();
    } else if (!on && watch !== null) {
      navigator.geolocation.clearWatch(watch);
      clearInterval(timer);
      watch = fix = null;
      if (lock) lock.release();
      trouble = '';
    } else if (trouble) app.note(trouble, true);  // odrysowana lista beaconów starła napis
  }
  // jeden odczyt zaraz po zaznaczeniu: przeglądarka pyta wtedy o zgodę
  function once(done, bad) {
    navigator.geolocation.getCurrentPosition(function (p) { done(p.coords.latitude, p.coords.longitude); }, bad, OPTIONS);
  }
  return { id: id, update: update, once: once };
};
